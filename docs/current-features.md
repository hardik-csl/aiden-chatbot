# Current Features: CSL AI Onboarding & Sales Training Mentor (Aiden)

This document catalogs all fully implemented and functional features currently operational in the Aiden onboarding and sales training application.

---

## 1. User Interface & User Experience
- **Full-Screen Chat UI:** A responsive, fullscreen dashboard featuring an aesthetic design, clean fonts, and customized chat bubbles.
- **Collapsible Sidebar:** A sidebar for listing, creating, and deleting chat sessions. Features active session highlighting with Odoo purple accents.
- **OWL Native Integration:** Built completely within Odoo 17's Web Client using the Owl Framework, registering the chat as an official `client_action`.
- **Google Meet-Style Split Layout:** Left side displays video feeds, and the right side displays the scrolling chat box.
- **Local Camera Stream:** Front-end accesses user camera device via `navigator.mediaDevices.getUserMedia` and projects the live stream inside a video feed block in real-time. Camera feed can be toggled on/off.
- **Agent State Visualizer:** Glow rings and pulsing icons indicate whether Aiden is `listening` (red glow), `thinking` (yellow glow, loading bubble), or `speaking` (green glow).
- **Markdown Rendering:** Utilizes `marked.js` loaded dynamically via CDN to compile headings, bold text, bullet points, tables, and code snippets in Aiden's responses.
- **Knowledge Base Upload Wizard:** Admins can upload multiple supported documents, see progress, store metadata, validate file types, trigger automatic ingestion, and delete uploaded documents with their embeddings removed from the knowledge base.

---

## 2. Conversation & Database Persistence
- **Auto Session Cleanup:** Periodically scans and unlinks empty chat sessions (no messages) older than 1 hour during `search_read` API calls to keep database tables clean.
- **Chronological Sorting:** Resolves non-deterministic ORM orderings by explicitly sorting session message history chronologically before LangGraph processing.
- **HR Onboarding Tracker (`ai.user.journey`):** Persistent tracker record mapping the employee's progress step-by-step through the orientation syllabus.
- **Sales Progress Tracker (`ai.learning.journey`):** Tracks selection of sales track (Odoo vs Salesforce), active training phase/module, current part, quiz scores, and final simulation certification.

---

## 3. Stateful AI Routing (LangGraph)
- **Structured Intent Router:** A gateway LLM node (`gpt-4o-mini` with structured output) that classifies the user's input before routing the state graph. Intent is classified into four categories:
  - `continue_module`: Standard conversational progression.
  - `ask_question`: Q&A intercept.
  - `skip_quiz`: Resistance/skipping assessments.
  - `start_roleplay`: Accessing active voice simulation.
- **HR Onboarding Agent Node:** Feeds the CSL profile overview, leaf/attendance/POSH rules, and timesheet registration commands step-by-step.
- **Q&A Interceptor Node:** Pauses lesson sequences or onboarding tracks to answer spontaneous questions from the user using RAG vector lookup, and resumes from the exact paused step once resolved.
- **Sales Teacher Node:** Pulls training materials from the Sales ChromaDB and teaches them chunk-by-chunk using a configured syllabus plan (`LESSON_PLANS`).
- **Dynamic MCQ Examiner Node:** Scans the session history, pulls the exact text taught during the current module, generates 5 multiple-choice questions without answers, and grades the user's submissions strictly. Requires 100% correct answers to advance the user.
- **Objection Handlers:** Built-in objection interceptors that handle attempts to skip quizzes or training modules by explaining why they are mandatory.

---

## 4. Audio & Real-time Call Features
- **LiveKit RTC Integration:** Establish real-time, WebRTC audio connections between Odoo browser clients and the LiveKit Media Server.
- **VideoGrants Token Engine:** Generates short-lived, secure JWT tokens for room entry (`csl_room_{session_id}`) directly inside Odoo using LiveKit's Python SDK.
- **Python worker Agent:** Runs a voice pipeline connecting VAD (Voice Activity Detection), Whisper STT, and OpenAI TTS Onyx voice.
- **Double-Fire Concurrency Lock:** Backend lock mechanism (`_USER_LOCKS`) that stops rapid, duplicate audio transcripts from invoking LangGraph concurrently, preventing duplicate AI replies.
- **Liveness Audio Filler:** Plays verbal fillers (*"Hmm, let me check that for you..."*) if Odoo database RPC processing times exceed 3.5 seconds.
- **True Kill Switch:** Supports a client data signal `stop_speaking` that immediately halts the agent's active speech and aborts pending LLM generation tasks.

---

## 5. Developer Cheat Codes
Allows bypass of training steps during testing via keyboard entries:
- `/reset`: Deletes the user's active HR onboarding tracking database record.
- `/reset_sales`: Deletes the user's sales training tracking database record.
- `/skip`: Advances the user's active training module to the next module.
- `/sim`: Teleports the user directly to the Phase 4 Live Roleplay scenario.
- `/pass`: Scores a 100% pass mark on the active MCQ quiz and advances the user.
- `/practice`: Restarts the Live Roleplay Simulation for reps who have graduated.
