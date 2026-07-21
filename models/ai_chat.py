import os
import base64
import tempfile
import logging
import threading
from datetime import datetime, timedelta
from types import SimpleNamespace

import httpx

_logger = logging.getLogger(__name__)

from odoo import models, fields, api, _
from langchain_core.messages import HumanMessage, AIMessage

try:
    from openai import OpenAI
except Exception:  # pragma: no cover - optional dependency surface
    OpenAI = None

try:
    from livekit.api import AccessToken, VideoGrants
except Exception:  # pragma: no cover - optional dependency surface
    AccessToken = None
    VideoGrants = None

try:
    from ..config import get_livekit_settings, get_openai_settings, load_project_env, resolve_openai_api_key
    from ..mentor_brain.graph import app_graph
    from ..services.llm_service import (
        LLMConfigurationError,
        LLMProviderError,
        set_llm_settings,
    )
except ImportError:  # pragma: no cover - allows direct top-level imports in tests/scripts
    from config import load_project_env
    from config import get_livekit_settings, get_openai_settings, resolve_openai_api_key
    from mentor_brain.graph import app_graph
    from services.llm_service import (
        LLMConfigurationError,
        LLMProviderError,
        set_llm_settings,
    )

load_project_env()


class _HttpxOpenAITranscriptions:
    def __init__(self, api_key: str):
        self.api_key = api_key

    def create(self, model: str, file):
        file_name = getattr(file, "name", "audio.webm")
        file_bytes = file.read()
        response = httpx.post(
            "https://api.openai.com/v1/audio/transcriptions",
            headers={"Authorization": f"Bearer {self.api_key}"},
            files={"file": (os.path.basename(file_name), file_bytes, "application/octet-stream")},
            data={"model": model},
            timeout=120.0,
        )
        response.raise_for_status()
        payload = response.json()
        return SimpleNamespace(text=payload.get("text", ""))


class _HttpxOpenAISpeech:
    def __init__(self, api_key: str):
        self.api_key = api_key

    def create(self, model: str, voice: str, input: str):
        response = httpx.post(
            "https://api.openai.com/v1/audio/speech",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={"model": model, "voice": voice, "input": input},
            timeout=120.0,
        )
        response.raise_for_status()
        return SimpleNamespace(content=response.content)


class _HttpxOpenAIAudio:
    def __init__(self, api_key: str):
        self.transcriptions = _HttpxOpenAITranscriptions(api_key)
        self.speech = _HttpxOpenAISpeech(api_key)


class _HttpxOpenAIClient:
    def __init__(self, api_key: str):
        self.audio = _HttpxOpenAIAudio(api_key)


def _build_openai_client(api_key: str):
    if OpenAI is not None:
        return OpenAI(api_key=api_key)
    return _HttpxOpenAIClient(api_key)

# ============================================================
# PER-USER PROCESSING LOCKS (Backend Double-Fire Prevention)
# ============================================================
# When the LiveKit VAD misfires twice in rapid succession, two HTTP requests
# arrive at Odoo almost simultaneously with the identical transcript. Without
# this lock, both requests pass the DB search-or-create guard (because the
# first transaction hasn't committed yet) and both invoke LangGraph, producing
# two identical AI messages. A threading.Lock keyed by (db_name, user_id)
# ensures only one request per user is processed at a time.
_USER_LOCKS: dict = {}
_USER_LOCK_MUTEX = threading.Lock()


def _get_user_lock(db_name: str, user_id: int) -> threading.Lock:
    """Get-or-create a per-user lock. Thread-safe."""
    key = (db_name, user_id)
    with _USER_LOCK_MUTEX:
        if key not in _USER_LOCKS:
            _USER_LOCKS[key] = threading.Lock()
        return _USER_LOCKS[key]


class AIChatSession(models.Model):
    _name = 'ai.chat.session'
    _description = 'AI Chat Session'
    _order = 'id desc'

    name = fields.Char(string="Title", default="New Conversation", required=True)
    user_id = fields.Many2one('res.users', string='Owner', default=lambda self: self.env.user)
    message_ids = fields.One2many('ai.chat.message', 'session_id', string="Messages")
    project_id = fields.Many2one('project.project', string="Related Project")

    def _sync_llm_settings_from_config(self):
        """Load configured provider credentials into the shared provider service."""
        params = self.env['ir.config_parameter'].sudo()
        set_llm_settings(
            openai_api_key=resolve_openai_api_key(params.get_param('odoo_openai.api_key') or None),
            gemini_api_key=params.get_param('odoo_openai.gemini_api_key') or None,
            gemini_model=params.get_param('odoo_openai.gemini_model') or None,
        )

    def _friendly_generation_error(self):
        return _("I’m having trouble generating a response right now. Please try again in a moment.")

    @api.model
    def search_read(self, domain=None, fields=None, offset=0, limit=None, order=None):
        """ Auto-cleanup: Deletes empty sessions older than 1 hour. """
        self.search([
            ('message_ids', '=', False),
            ('create_date', '<', datetime.now() - timedelta(hours=1))
        ]).sudo().unlink()
        return super().search_read(domain, fields, offset, limit, order)

    @api.model
    def action_get_dynamic_greeting(self, session_id):
        # Use sudo() to ensure accessibility via XML-RPC
        session = self.sudo().browse(session_id)
        user = session.user_id
        name = user.name or "there"
        
        # Robust Onboarding Check: If journey is missing or not completed, prioritize onboarding message
        hr_journey = self.env['ai.user.journey'].sudo().search([('user_id', '=', user.id)], limit=1)
        if not hr_journey or not hr_journey.is_onboarding_completed:
            return f"Hello {name}! Are you ready to continue your onboarding?"
            
        # Sales Training Check
        learning_journey = self.env['ai.learning.journey'].sudo().search([('user_id', '=', user.id)], limit=1)
        
        # Production-Ready Department Mapping
        DEPARTMENT_MAPPING = {
            "Sales Odoo": "sales_odoo",
            "Sales Salesforce": "sales_sfdc",
            "Information Technology": "it_support",
            "Sales": "unassigned"  # Default general sales
        }
        
        department_track = "sales_odoo"  # Local Dev Fallback
        try:
            employee = user.employee_id
            if employee and employee.department_id:
                department_track = DEPARTMENT_MAPPING.get(employee.department_id.name, "unassigned")
        except AttributeError:
            # HR module not installed, use fallback
            pass
        
        if learning_journey and learning_journey.current_module != 'graduated' and department_track == "sales_odoo":
            track_name = "Odoo" if "odoo" in (learning_journey.department_track or "") else "Salesforce"
            return f"Hello {name}! Ready to continue your {track_name} Sales Training?"
            
        return "Hello! How can I assist you today?"

    @api.model
    def action_get_and_save_greeting(self, session_id=None):
        """ Fetch or create the initial greeting. 
            Handles both Model calls (session_id passed) and Record calls (self is session).
        """
        if not self and session_id:
            if isinstance(session_id, list):
                session_id = session_id[0]
            self = self.sudo().browse(session_id)
        else:
            self = self.sudo()

        self.ensure_one()
        if not self.message_ids:
            greeting = self.action_get_dynamic_greeting(self.id)
            self.env['ai.chat.message'].sudo().create({
                'session_id': self.id,
                'content': greeting,
                'role': 'ai'
            })
            return greeting
        # If messages already exist, return the first one (the greeting)
        return self.message_ids.sorted(key=lambda m: m.id)[0].content

    @api.model
    def action_initialize_session(self, session_id=None):
        """ Alias for backward compatibility with cached frontend assets """
        return self.action_get_and_save_greeting(session_id)

    @api.model
    def action_get_livekit_token(self, session_id):
        if isinstance(session_id, list):
            session_id = session_id[0]

        session = self.browse(session_id)
        if AccessToken is None or VideoGrants is None:
            return {"error": "LiveKit support is not installed."}
        room_name = f"csl_room_{session.id}"
        participant_name = self.env.user.name

        try:
            grant = VideoGrants(room_join=True, room=room_name)
            access_token = AccessToken(
                get_livekit_settings()["api_key"],
                get_livekit_settings()["api_secret"]
            )
            access_token.with_identity(participant_name)
            access_token.with_grants(grant)

            return {
                "token": access_token.to_jwt(),
                "room_name": room_name,
                "url": get_livekit_settings()["url"]
            }

        except Exception as e:
            _logger.error("Failed to generate LiveKit Token: %s", str(e))
            return {"error": str(e)}

    @api.model
    def action_get_ai_response_voice(self, session_id, text_prompt=False, audio_base64=False, is_livekit=False):
        if isinstance(session_id, list):
            session_id = session_id[0]

        session = self.sudo().browse(session_id)
        user_message_str = text_prompt
        openai_client = _build_openai_client(get_openai_settings()["api_key"])

        # ==========================================
        # 1. STT (Speech-to-Text) using Whisper
        # ==========================================
        if audio_base64:
            audio_data = base64.b64decode(audio_base64)
            with tempfile.NamedTemporaryFile(delete=False, suffix=".webm") as temp_audio:
                temp_audio.write(audio_data)
                temp_audio_path = temp_audio.name

            try:
                with open(temp_audio_path, "rb") as audio_file:
                    transcription = openai_client.audio.transcriptions.create(
                        model="whisper-1",
                        file=audio_file
                    )
                user_message_str = transcription.text
            except Exception as e:
                _logger.error("STT Error: %s", str(e))
                user_message_str = "[Inaudible Audio]"
            finally:
                os.unlink(temp_audio_path)

        if not user_message_str:
            return {"user_text": False, "ai_text": "I didn't catch that. Could you please repeat?",
                    "audio_base64": False}

        # ==========================================
        # DEV CHEAT CODES: Reset Progress
        # ==========================================
        if user_message_str.strip().lower() == "/reset":
            self.env['ai.user.journey'].sudo().search([('user_id', '=', self.env.user.id)]).unlink()
            session.sudo().message_ids.unlink()
            return {"user_text": user_message_str, "ai_text": "DEV MODE: Your HR Onboarding progress has been wiped.",
                    "audio_base64": False}

        if user_message_str.strip().lower() == "/reset_sales":
            self.env['ai.learning.journey'].sudo().search([('user_id', '=', self.env.user.id)]).unlink()
            session.sudo().message_ids.unlink()
            return {"user_text": user_message_str, "ai_text": "DEV MODE: Your Sales Training progress has been wiped.",
                    "audio_base64": False}

        # 2. Save User Message
        self.env['ai.chat.message'].sudo().create({
            'session_id': session.id,
            'content': user_message_str,
            'role': 'user'
        })

        # Keep the shared provider service aligned with configured credentials.
        self._sync_llm_settings_from_config()

        # FIX: Acquire a per-user lock before any processing begins.
        # This is the primary backend guard against the double-fire bug.
        # If a second identical voice request arrives while we're still inside
        # LangGraph, it will block here until the first request completes.
        user_lock = _get_user_lock(self.env.cr.dbname, self.env.user.id)
        # Increase timeout to 120s so secondary requests wait for primary to finish
        acquired = user_lock.acquire(blocking=True, timeout=120)
        if not acquired:
            _logger.warning(
                "[AI Voice] Could not acquire lock for user %s \u2014 dropping duplicate request.",
                self.env.user.id
            )
            return {
                "user_text": user_message_str,
                "ai_text": "I'm overloaded right now. Please wait a moment.",
                "audio_base64": False
            }

        try:
            # 3. Read Chat History
            lg_messages = []
            # FIX: Sort by id before slicing to guarantee chronological order.
            # ORM recordset slicing without ordering is non-deterministic.
            recent_messages = session.message_ids.sorted(key=lambda m: m.id)[-20:]

            for msg in recent_messages:
                if msg.role in ['ai', 'bot']:
                    lg_messages.append(AIMessage(content=msg.content))
                else:
                    lg_messages.append(HumanMessage(content=msg.content))

            # =========================================================================
            # FIX: The code below was accidentally indented inside the 'for' loop above!
            # It is now correctly aligned outside the loop.
            # =========================================================================

            # 4. Autonomous Database Tracking (Bulletproof Get-or-Create)
            hr_journey = self.env['ai.user.journey'].sudo().search([('user_id', '=', self.env.user.id)], limit=1)
            if not hr_journey:
                try:
                    with self.env.cr.savepoint():
                        hr_journey = self.env['ai.user.journey'].sudo().create({
                            'user_id': self.env.user.id,
                            'current_onboarding_step': 'greet'
                        })
                except Exception:
                    # If it crashed, it means another simultaneous request already created it!
                    hr_journey = self.env['ai.user.journey'].sudo().search([('user_id', '=', self.env.user.id)], limit=1)

            # Resolve Department Track (Production-Ready Fallback Logic)
            DEPARTMENT_MAPPING = {
                "Sales Odoo": "sales_odoo",
                "Sales Salesforce": "sales_sfdc",
                "Information Technology": "it_support",
                "Sales": "unassigned"  # Default general sales
            }
            
            department_track = "sales_odoo"  # Local Dev Fallback
            try:
                employee = self.env.user.sudo().employee_id
                if employee and employee.department_id:
                    department_track = DEPARTMENT_MAPPING.get(employee.department_id.name, "unassigned")
            except Exception:
                # HR module not installed, use fallback
                pass

            learning_journey = self.env['ai.learning.journey'].sudo().search([('user_id', '=', self.env.user.id)], limit=1)
            if not learning_journey:
                try:
                    with self.env.cr.savepoint():
                        learning_journey = self.env['ai.learning.journey'].sudo().create({
                            'user_id': self.env.user.id,
                            'department_track': department_track,
                            'is_general_onboarding_done': (hr_journey.current_onboarding_step == 'end')
                        })
                except Exception:
                    learning_journey = self.env['ai.learning.journey'].sudo().search([('user_id', '=', self.env.user.id)], limit=1)

            # Inject ALL data into the LangGraph State (with Boolean Safety Nets)
            initial_state = {
                "messages": lg_messages,
                "current_step": hr_journey.current_onboarding_step or "greet",
                "employee_name": self.env.user.name or "there",
                "department_track": department_track,
                "sales_phase": learning_journey.current_phase or 1,
                "sales_module": learning_journey.current_module or "1.1",
                "sales_part": learning_journey.current_part or 0,
                "learning_journey_id": learning_journey.id
            }

            # 5. Invoke LangGraph Brain
            try:
                result = app_graph.invoke(initial_state)
            except LLMConfigurationError as exc:
                _logger.error("LLM configuration error: %s", str(exc))
                return {"user_text": user_message_str, "ai_text": self._friendly_generation_error(), "audio_base64": False}
            except LLMProviderError as exc:
                _logger.warning("LLM providers unavailable: %s", str(exc))
                return {"user_text": user_message_str, "ai_text": self._friendly_generation_error(), "audio_base64": False}

            ai_response = result["messages"][-1].content

            # ==========================================
            # 6. BULLETPROOF DATABASE UPDATE LOGIC
            # ==========================================

            # Update HR Onboarding Database
            if initial_state["current_step"] != "end":
                new_hr_step = result.get("current_step", "greet")
                update_vals = {'current_onboarding_step': new_hr_step}
                if new_hr_step == 'policies':
                    update_vals['has_accepted_policies'] = True
                elif new_hr_step == 'portal':
                    update_vals['has_setup_portal'] = True
                elif new_hr_step == 'end':
                    update_vals['is_onboarding_completed'] = True
                hr_journey.sudo().write(update_vals)

            # FORCIBLY Update Sales Learning Database with whatever LangGraph outputted!
            learning_journey.sudo().write({
                'department_track': result.get("department_track", learning_journey.department_track),
                'current_phase': result.get("sales_phase", learning_journey.current_phase),
                'current_module': result.get("sales_module", learning_journey.current_module),
                'current_part': result.get("sales_part", learning_journey.current_part)
            })

            # 7. Save AI Message
            self.env['ai.chat.message'].sudo().create({
                'session_id': session.id,
                'content': ai_response,
                'role': 'ai'
            })

            if session.name == "New Conversation":
                if initial_state["current_step"] == "end":
                    session.sudo().name = "CSL Sales Training"
                else:
                    session.sudo().name = "CSL Onboarding"

            # 8. TTS (Text-to-Speech)
            response_audio_b64 = False
            if not is_livekit:
                try:
                    tts_response = openai_client.audio.speech.create(
                        model="tts-1",
                        voice="onyx",
                        input=ai_response
                    )
                    response_audio_b64 = base64.b64encode(tts_response.content).decode('utf-8')
                except Exception as e:
                    _logger.error("TTS Error: %s", str(e))

            return {
                "user_text": user_message_str,
                "ai_text": ai_response,
                "audio_base64": response_audio_b64
            }

        except Exception as e:
            _logger.error("AI Error encountered: %s", str(e))
            return {"user_text": user_message_str, "ai_text": self._friendly_generation_error(), "audio_base64": False}
        finally:
            # Always release the lock, even on exception, so the user isn't locked out.
            if acquired:
                user_lock.release()


class AIChatMessage(models.Model):
    _name = 'ai.chat.message'
    _description = 'AI Chat Message'
    _order = 'create_date asc'

    session_id = fields.Many2one('ai.chat.session', ondelete='cascade')
    content = fields.Text(required=True)
    role = fields.Selection([('user', 'User'), ('ai', 'AI')], required=True)
