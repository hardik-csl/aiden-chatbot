# Important Files: CSL AI Onboarding & Sales Training Mentor (Aiden)

This document highlights the most critical files in the codebase, detailing their locations, purposes, and key code definitions.

---

## 1. Odoo Models: [ai_chat.py](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/models/ai_chat.py)
This is the core Python file for Odoo backend processing. It manages database persistence and orchestrates API calls.

* **Key Class:** `AIChatSession`
  - [search_read](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/models/ai_chat.py#L58-L64): Automatically deletes empty sessions older than 1 hour.
  - [action_get_dynamic_greeting](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/models/ai_chat.py#L67-L102): Dynamically detects if the user is in HR onboarding or has advanced to Odoo/Salesforce sales training.
  - [action_get_livekit_token](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/models/ai_chat.py#L134-L159): Generates JWT entrance tokens to the LiveKit rooms.
  - [action_get_ai_response_voice](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/models/ai_chat.py#L162-L370): Accepts manual text or transcribed voice messages. It:
    - Checks dev cheat codes.
    - Acquires the concurrency lock `_USER_LOCKS`.
    - Compiles conversation history.
    - Resolves/creates journey models (`ai.user.journey` and `ai.learning.journey`).
    - Invokes the LangGraph brain.
    - Saves response records and updates employee state.
* **Key Variable:** `_USER_LOCKS`
  - A thread safe directory of Python `threading.Lock` entries designed to prevent LiveKit VAD double-fires from processing in parallel.

---

## 2. Stateful AI Brain: [graph.py](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/mentor_brain/graph.py)
This file defines the state machine of the digital mentor using LangGraph.

* **Key Nodes:**
  - [route_intent_node](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/mentor_brain/graph.py#L774-L814): Uses a structured output parser to classify user message intent.
  - [greet_agent](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/mentor_brain/graph.py#L163-L166) to [tasks_agent](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/mentor_brain/graph.py#L231-L254): Deliver onboarding content.
  - [qa_agent](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/mentor_brain/graph.py#L257-L278): Retrieves general company details from vector stores.
  - [sales_teacher_agent](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/mentor_brain/graph.py#L374-L499): Handles sales lesson streaming. Pauses lessons if a user asks a question, answering via Sales ChromaDB.
  - [sales_quiz_agent](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/mentor_brain/graph.py#L501-L652): Dynamically generates and grades 5-question multiple choice quizzes based strictly on what was taught in the current module.
  - [roleplay_agent](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/mentor_brain/graph.py#L655-L759): Manages the capstone roleplay simulator, acting as prospect Rahul Pandey or Sarah Jenkins. On `/endcall`, it grades user performance and graduates them.
* **Key Router:**
  - [route_based_on_intent](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/mentor_brain/graph.py#L816-L869): Logic edge router that guides the graph path.

---

## 3. LiveKit Python Agent: [agent.py](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/csl_aiden_voice/agent.py)
The asynchronous Python script that manages the server-side LiveKit media session.

* **Key Classes:**
  - `OdooLLMStream`: Oversees the text/audio stream.
    - [_main_task](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/csl_aiden_voice/agent.py#L33-L89): Invokes Odoo backend methods via XML-RPC.
    - [_play_filler_after_delay](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/csl_aiden_voice/agent.py#L97-L108): Automatically injects filler speech if Odoo processing exceeds 3.5 seconds.
  - `OdooLLM`: Integrates with the LiveKit agent to route user transcripts.
* **Key Function:**
  - [entrypoint](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/csl_aiden_voice/agent.py#L161-L224): Registers the Silero VAD, OpenAI STT/TTS components, and connects the worker to the target room.

---

## 4. Frontend Controller: [ai_chat_view.js](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/static/src/components/ai_chat_view.js)
The Javascript controller defining Odoo OWL interface behaviors.

* **Key Methods:**
  - [selectSession](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/static/src/components/ai_chat_view.js#L119-L140): Fetches chat message records and initiates the LiveKit room connection.
  - [handleMainButtonClick](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/static/src/components/ai_chat_view.js#L143-L169): Toggles microphone states and publishes stop signals.
  - [connectToLiveKit](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/static/src/components/ai_chat_view.js#L171-L241): Subscribes to room audio tracks and registers data event listeners for system status payloads (e.g. `thinking` or `done`).
  - [sendMessage](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/static/src/components/ai_chat_view.js#L243-L278): Submits manual keyboard text entries to Odoo via ORM calls.

---

## 5. UI HTML Template: [ai_chat_view.xml](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/static/src/components/ai_chat_view.xml)
Defines the XML rendering structure of the full-screen OWL client action.

* **Key Sections:**
  - [Sidebar](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/static/src/components/ai_chat_view.xml#L5-L34): Handles chat selection and deletion actions.
  - [Avatar Panel](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/static/src/components/ai_chat_view.xml#L46-L87): Displays the Google Meet split screen. Consists of Aiden's robot avatar and the user's HTML5 camera video element.
  - [Chat Messages Scroll Box](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/static/src/components/ai_chat_view.xml#L89-L110): Loops through session messages, rendering them inside aligned markdown boxes.
  - [Chat Input Container](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/static/src/components/ai_chat_view.xml#L112-L131): Hosts the input textarea, the big colored microphone button, and the plane icon submit button.
