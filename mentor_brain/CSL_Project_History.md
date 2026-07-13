# CSL AI Mentor: Complete Project Context & History

## 1. Project Overview
**Application:** Cloud Science Labs (CSL) AI Onboarding & Sales Training Mentor.
**Platform:** Odoo 17 Custom Module (`odoo_openai_chat`).
**AI Framework:** LangGraph (Stateful AI Routing), LangChain, ChromaDB (RAG), LiveKit (Voice).
**Core Models:** Transitioned from Groq (Llama 3.1 8B / Mixtral) to Google AI Studio (Gemini 1.0 Pro / 1.5 Flash).

## 2. The Four Pillars of the Architecture
1. **HR Onboarding Agent:**
   - Routes new hires through Company Profile, Policies, Portal Setup, and Daily Tasks.
   - Includes a Q&A Interceptor to pause onboarding and answer specific questions using the HR ChromaDB.
   - Includes an Objection Handler for senior hires trying to skip training.
2. **Sales LMS (Learning Management System):**
   - Teaches 4 phases of CSL Sales (Foundations, Ecosystem, Consultative Selling, AI Certification).
   - Feeds curriculum chunk-by-chunk based on the `LESSON_PLANS` dictionary.
3. **The MCQ Examiner:**
   - Dynamically reads the chat history of the current module.
   - Generates 5 strict Multiple Choice Questions based *only* on the text taught.
   - Grades the user's responses automatically (requires 100% to pass to the next module).
4. **The Live Roleplay Simulator (Phase 4):**
   - Integrates with LiveKit for an "Always-On" two-way voice call.
   - Aiden plays a guarded prospect (Odoo or Salesforce track).
   - Once the user types `/endcall`, Aiden drops character, becomes the Sales Manager, grades the call transcript, and Graduates the user.

## 3. Core Files & State Management
* **`mentor_brain/graph.py`**: The LangGraph matrix. Contains all AI agents (`greet_agent`, `sales_teacher_agent`, `sales_quiz_agent`, `roleplay_agent`) and the `step_router`. Loads `.env` explicitly.
* **`models/ai_chat.py`**: The Odoo backend controller. Manages session persistence, LiveKit token generation, Whisper STT, TTS, and database savepoints to prevent race conditions.
* **`static/src/js/ai_chat_view.js`**: The OWL frontend component. Manages the LiveKit room, microphone toggling, and UI rendering.

## 4. Current State & Recent Fixes
* **Phantom Code Fix:** Implemented cache clearing (`__pycache__`) and server restarting protocols to ensure Odoo reads updated Python scripts.
* **Token Optimization:** Maintained at ~2,000 tokens per request by limiting LangGraph memory to the last 6 messages. Integrated LangSmith for live tracing.
* **Q&A Interceptors:** Implemented word-splitting `split()` logic in the router to prevent sub-string false positives (e.g., "look" triggering "ok").

## 5. Development Cheat Codes Built-In
* `/reset`: Wipes HR progress and Odoo database state.
* `/reset_sales`: Wipes Sales LMS progress.
* `/skip`: Jumps to the next sales module.
* `/sim`: Teleports the user directly to the Phase 4 Live Roleplay.
* `/pass`: Instantly scores 100% on the current MCQ quiz.
* `/practice`: Allows graduated reps to loop back into the simulator.
