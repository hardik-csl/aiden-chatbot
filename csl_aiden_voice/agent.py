import os
import asyncio
import logging
import json
import xmlrpc.client
from livekit.agents import JobContext, JobRequest, WorkerOptions, cli, llm, AutoSubscribe
from livekit.agents.pipeline import VoicePipelineAgent
from livekit.plugins import openai, silero

try:
    from config import load_project_env
except ImportError:  # pragma: no cover - allows direct execution from package contexts
    from ..config import load_project_env

load_project_env()

# --- HARDCODED ODOO CREDENTIALS FROM SENIOR DEV'S SERVER ---
ODOO_URL = 'https://cslforce.com/'
ODOO_DB = 'cslforce_live'
ODOO_USER = 'ram@cloudsciencelabs.com'
ODOO_PASS = 'Secure@089'
# -----------------------------------------------------------

class OdooLLMStream(llm.LLMStream):
    def __init__(self, llm_instance: "OdooLLM", chat_ctx: llm.ChatContext, session_id, text, room, odoo_models, uid):
        super().__init__(llm=llm_instance, chat_ctx=chat_ctx, fnc_ctx=None)
        self.llm = llm_instance
        self.session_id = session_id
        self.text = text
        self.room = room
        self.odoo_models = odoo_models
        self.uid = uid
        self._custom_queue = asyncio.Queue()
        self._is_aborted = False
        self._task = asyncio.create_task(self._main_task())

    async def _main_task(self) -> None:
        try:
            # Yield briefly so aborted streams can fully cancel before lock check
            await asyncio.sleep(0.05)
            
            async with self.llm.request_lock:
                status_json = json.dumps({"role": "system", "status": "thinking"})
                await self.room.local_participant.publish_data(status_json.encode('utf-8'))
                print(f"\n⏳ [AGENT] Sending query to Odoo via XML-RPC... (Text: {self.text})")

                # Start a background task for the filler audio
                filler_task = asyncio.create_task(self._play_filler_after_delay())

                try:
                    # Use XML-RPC for maximum reliability in multi-DB environments
                    response_data = await asyncio.to_thread(
                        self.odoo_models.execute_kw,
                        ODOO_DB, self.uid, ODOO_PASS,
                        'ai.chat.session', 'action_get_ai_response_voice',
                        [self.session_id],
                        {'text_prompt': self.text, 'is_livekit': True}
                    )

                    if not filler_task.done():
                        filler_task.cancel()
                    
                    if response_data and isinstance(response_data, dict):
                        clean_text = response_data.get('ai_text', 'I encountered a server error.')
                        
                        status_done = json.dumps({"role": "system", "status": "done"})
                        await self.room.local_participant.publish_data(status_done.encode('utf-8'))

                        # Push the full response as a single chunk
                        self._custom_queue.put_nowait(llm.ChatChunk(
                            request_id="odoo_xmlrpc",
                            choices=[llm.Choice(
                                delta=llm.ChoiceDelta(role="assistant", content=clean_text))]
                        ))

                        # Also send the AI text back to the frontend for the chat UI
                        ai_msg_json = json.dumps({"role": "ai", "text": clean_text})
                        await self.room.local_participant.publish_data(ai_msg_json.encode('utf-8'))
                    else:
                        raise Exception("Invalid response from Odoo XML-RPC")

                except Exception as e:
                    if not filler_task.done():
                        filler_task.cancel()
                    print(f"❌ [AGENT] Odoo XML-RPC Error: {e}")
                    self._custom_queue.put_nowait(llm.ChatChunk(
                        request_id="odoo_error",
                        choices=[llm.Choice(
                            delta=llm.ChoiceDelta(role="assistant", content="I encountered a server error."))]
                    ))
                finally:
                    self._custom_queue.put_nowait(None)

        except asyncio.CancelledError:
            print("💥 [AGENT] Request Cancelled via Kill Switch!")
        except Exception as e:
            print(f"❌ [AGENT] Stream Error: {e}")
        finally:
            self._custom_queue.put_nowait(None)

    async def _play_filler_after_delay(self):
        try:
            await asyncio.sleep(3.5)
            if not self._is_aborted:
                print("⏳ [AGENT] Odoo is slow, playing filler...")
                status_done = json.dumps({"role": "system", "status": "done"})
                asyncio.create_task(self.room.local_participant.publish_data(status_done.encode('utf-8')))
                
                if self.llm.agent:
                    await self.llm.agent.say("Hmm, let me check that for you...", allow_interruptions=True)
        except asyncio.CancelledError:
            pass

    async def __anext__(self):
        if self._is_aborted:
            raise StopAsyncIteration
        item = await self._custom_queue.get()
        if item is None or self._is_aborted:
            raise StopAsyncIteration
        return item

    def abort_stream(self):
        self._is_aborted = True
        if not self._task.done():
            self._task.cancel()
        while not self._custom_queue.empty():
            try:
                self._custom_queue.get_nowait()
            except asyncio.QueueEmpty:
                break

class OdooLLM(llm.LLM):
    def __init__(self, session_id, room, odoo_models, uid):
        super().__init__()
        self.session_id = session_id
        self.room = room
        self.odoo_models = odoo_models
        self.uid = uid
        self.active_stream = None
        self.agent = None
        self.request_lock = asyncio.Lock()

    def chat(self, chat_ctx: llm.ChatContext, *args, **kwargs) -> llm.LLMStream:
        user_msg = chat_ctx.messages[-1].content
        if not user_msg.strip():
            stream = OdooLLMStream(self, chat_ctx, self.session_id, "", self.room, self.odoo_models, self.uid)
            stream._custom_queue.put_nowait(None)
            return stream

        if self.active_stream and not self.active_stream._task.done():
            # If the user is speaking the EXACT same thing (VAD double trigger), ignore it
            if self.active_stream.text == user_msg:
                print("🛡️ [AGENT] Ignoring VAD duplicate trigger for same text.")
                return self.active_stream
                
            print("⚡ [AGENT] Aborting previous stream before starting new one.")
            self.active_stream.abort_stream()

        user_msg_json = json.dumps({"role": "user", "text": user_msg})
        asyncio.create_task(self.room.local_participant.publish_data(user_msg_json.encode('utf-8')))

        self.active_stream = OdooLLMStream(self, chat_ctx, self.session_id, user_msg, self.room, self.odoo_models, self.uid)
        return self.active_stream

async def entrypoint(ctx: JobContext):
    await ctx.connect(auto_subscribe=AutoSubscribe.AUDIO_ONLY)
    print(f"✅ Connected to LiveKit Room: {ctx.room.name}")

    try:
        session_id = int(ctx.room.name.split('_')[-1])
    except Exception:
        session_id = 1

    # Initialize Odoo Connection
    try:
        common = xmlrpc.client.ServerProxy(f'{ODOO_URL}/xmlrpc/2/common')
        uid = common.authenticate(ODOO_DB, ODOO_USER, ODOO_PASS, {})
        if not uid:
            raise Exception("Authentication failed")
        odoo_models = xmlrpc.client.ServerProxy(f'{ODOO_URL}/xmlrpc/2/object')
        print(f"✅ [AGENT] Authenticated with Odoo (User ID: {uid})")
    except Exception as e:
        print(f"❌ [AGENT] Failed to connect to Odoo: {e}")
        return

    custom_llm = OdooLLM(session_id, ctx.room, odoo_models, uid)
    
    agent = VoicePipelineAgent(
        vad=silero.VAD.load(),
        stt=openai.STT(),
        llm=custom_llm,
        tts=openai.TTS(voice="onyx"),
        allow_interruptions=True,
    )
    custom_llm.agent = agent

    @ctx.room.on("data_received")
    def on_data_received(data_bytes, participant, kind, topic):
        try:
            payload = json.loads(data_bytes.decode('utf-8'))
            if payload.get("action") == "stop_speaking":
                print("\n🛑 [AGENT] TRUE KILL SWITCH ACTIVATED!")
                if custom_llm.active_stream:
                    custom_llm.active_stream.abort_stream()
                if hasattr(agent, 'interrupt'):
                    agent.interrupt()
                elif hasattr(agent, 'stop_speaking'):
                    agent.stop_speaking()
        except Exception as e:
            print(f"❌ [AGENT] Error processing data message: {e}")

    # Fetch initial greeting
    try:
        greeting_text = await asyncio.to_thread(
            odoo_models.execute_kw, 
            ODOO_DB, uid, ODOO_PASS, 
            'ai.chat.session', 'action_get_and_save_greeting', [[session_id]]
        )
        if not greeting_text:
            greeting_text = "Hello! How can I assist you today?"
        print(f"👋 [AGENT] Initial Greeting: {greeting_text}")
    except Exception as e:
        print(f"❌ [AGENT] Failed to fetch greeting: {e}")
        greeting_text = "I encountered a connection error, but I am ready to help."

    agent.start(ctx.room)
    await agent.say(greeting_text, allow_interruptions=True)

if __name__ == "__main__":
    cli.run_app(WorkerOptions(entrypoint_fnc=entrypoint))
