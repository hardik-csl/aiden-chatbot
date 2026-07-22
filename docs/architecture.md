# Architecture: CSL AI Onboarding & Sales Training Mentor (Aiden)

This document describes the architectural layout, core systems, and communication channels of the Aiden onboarding system.

---

## 1. System Topology
Aiden is built using a **hybrid client-server-agent architecture**. The workflow is split across four distinct layers:

```mermaid
graph TD
    %% Frontend Group
    subgraph Frontend [Odoo OWL Web App]
        UI[OWL Component: AIChatView]
        LK_JS[LiveKit Client JS]
        Marked[Marked.js Library]
    end

    %% Odoo ERP Group
    subgraph Odoo [Odoo 17 ERP Server]
        Controller[HTTP Stream Controller]
        Models[Odoo Models: Sessions, Messages, Journeys]
        RPC[XML-RPC API Gateway]
    end

    %% LiveKit Group
    subgraph LiveKitService [LiveKit Media Services]
        LK_Room[LiveKit RTC Room]
    end

    %% AI Agent Group
    subgraph AgentSystem [LiveKit Voice Agent & LangGraph]
        LK_Agent[LiveKit Python Voice Agent]
        LG_Brain[LangGraph State Machine]
        VDB_HR[ChromaDB: HR Brain]
        VDB_Sales[ChromaDB: Sales Brain]
        LLM[Gemini Primary / Groq Fallback]
    end

    %% Media Connections
    UI -- WebRTC Audio & Video --> LK_Room
    LK_Room -- WebRTC Audio --> LK_Agent

    %% Control & Data Connections
    UI -- ORM Methods (Text Chat) --> Models
    UI -- fetch token --> Models
    LK_Agent -- XML-RPC Queries --> RPC
    RPC -- Read/Write State --> Models
    LK_Agent -- runs graph --> LG_Brain
    LG_Brain -- query context --> VDB_HR
    LG_Brain -- query context --> VDB_Sales
    LG_Brain -- structured prompts --> LLM
    LK_Agent -- publish state updates --> LK_Room
    LK_Room -- Data events (typing, thinking) --> UI
```

---

## 2. The Four Pillars of the System

### A. Odoo 17 Backend Module (`odoo_openai_chat`)
Acts as the central coordinator, relational database, configuration panel, and access manager:
- **State Storage:** Stores session headers, conversation logs, and user learning tracks using models:
  - `ai.chat.session`: Tracks individual conversation channels.
  - `ai.chat.message`: Stores message history for audit and history injection.
  - `ai.user.journey`: Tracks current step, portal signup, and policy acceptance for HR onboarding.
  - `ai.learning.journey`: Tracks modules, phases, active track (Odoo vs Salesforce), quiz scores, and graduation status.
- **XML-RPC Endpoint:** Provides direct API hooks for the external voice agent to query and update the database context.
- **HTTP Controller:** Exposes the `/api/ai/stream` route for word-by-word text streaming (currently reserved/unused in active workflows).
- **Security:** Limits chat visibility to the owning user and controls system parameter settings.

### B. LangGraph Stateful AI Brain (`mentor_brain`)
A stateful AI routing engine built using **LangGraph** and **LangChain**:
- **State Definition (`OnboardingState`):** Uses a `TypedDict` to pass variables (conversation history, current step, department track, phase, module, current teaching part, user intent, etc.) between nodes.
- **Intent Classifier (`route_intent_node`):** Before processing a message, Aiden passes it through a structured classifier (`gpt-4o-mini` with structured output) to extract the user's core intent (`continue_module`, `ask_question`, `skip_quiz`, or `start_roleplay`).
- **Conditional Routing:** An edge router (`route_based_on_intent`) dynamically switches control between HR onboarding, Q&A retrieval, Sales teaching, MCQ quizzes, and Roleplay.
- **ChromaDB Vector Retrieval:** Connects to two vector stores via HuggingFace Embeddings (`all-MiniLM-L6-v2`):
  - **HR ChromaDB:** Queries general policy manuals.
  - **Sales ChromaDB:** Queries sales outreach playbooks, competitive battlecards, and simulations.
  - **Smart Pool Retriever:** Uses a multi-DB search pattern that queries both the HR and dynamic Department databases, merges, deduplicates, and returns the top 3 relevant text chunks.
- **LLM Provider Abstraction (`services/llm_service.py`):** A pluggable provider layer that routes requests to the primary provider (Gemini) and falls back to secondary providers (Groq) on transient errors. Each provider implements a shared `BaseLLMProvider` interface, making it easy to add new providers in the future without changing calling code.

### C. LiveKit Voice Agent (`csl_aiden_voice`)
An asynchronous service running a custom **LiveKit VoicePipelineAgent**:
- **Media Pipeline:** Combines Silero VAD (Voice Activity Detection), OpenAI Whisper STT (Speech-to-Text), and OpenAI TTS (Text-to-Speech) using the Onyx voice.
- **Custom LLM Wrapper (`OdooLLM`):** Overrides standard LLM classes. Instead of invoking OpenAI directly, it redirects user transcripts to the Odoo ERP via XML-RPC.
- **State Synchronization:** Triggers Odoo backend methods to run the LangGraph pipeline and receives the AI's verbal response text, then publishes JSON events to the LiveKit room to update the frontend.
- **Liveness Fillers:** If Odoo takes longer than 3.5 seconds to process (due to database latency or LLM generation), the agent plays a filler line (e.g. *"Hmm, let me check that for you..."*) to prevent uncomfortable silence.

### D. OWL Frontend Web App (`static/src/components`)
An Odoo 17 client action component written in OWL (Odoo Web Library):
- **WebRTC Rooms:** Uses the `livekit-client` JS SDK to hook the user's browser directly to the LiveKit Media Server.
- **Double-Tile Layout:** Integrates local camera media streams (Google Meet-style) alongside Aiden's avatar tile.
- **Agent State Visualizer:** Animates the avatar card and buttons dynamically based on whether Aiden is `idle`, `listening`, `thinking` (spinning bubble), or `speaking`.
- **Modality Gate:** Remembers if the last message was text-based or voice-based. If text, it disables automatic mic activation to prevent background noise from overriding manual keyboard entries.

---

## 3. Concurrency and Safety Guards
To survive real-world connection hiccups and high-latency cycles, the system implements two key security layers:
1. **Per-User Processing Lock (`_USER_LOCKS`):**
   In voice calls, VAD (Voice Activity Detection) can sometimes trigger twice in rapid succession. This sends two parallel HTTP/RPC requests with the same transcript to Odoo. Since Odoo transactions are concurrent, both queries pass checks (like checking if a session exists) and run the LangGraph brain in parallel.
   To prevent duplicate AI responses, a Python `threading.Lock` keyed by `(db_name, user_id)` forces subsequent requests to block until the first one completes and saves its state.
2. **Database Savepoints:**
   During lock checks and onboarding record initializations, database savepoints (`with self.env.cr.savepoint()`) wrap creation calls. If a duplicate thread tries to create an onboarding record that was already created by the primary thread, it rolls back gracefully and retrieves the existing record.
