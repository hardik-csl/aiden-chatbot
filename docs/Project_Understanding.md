# Project Understanding

This module is an Odoo 17 backend application that provides a ChatGPT-style AI assistant for CSL onboarding and sales training, with a separate admin knowledge-base ingestion workflow.

## One-Line Summary

Users chat with an AI mentor inside Odoo. The backend stores sessions, tracks onboarding/training progress, and routes prompts through a LangGraph-based agent brain that uses retrieval-augmented context from a local Chroma vector store. Admins can upload and manage knowledge documents that are ingested into the vector database.

## What the Project Is

- Odoo addon name: `odoo_openai_chat`
- Manifest name: `OpenAI Chat - ChatGPT Style`
- Target platform: Odoo 17
- Main purpose: AI onboarding mentor + sales training coach + knowledge base manager

The module is not just a chat UI. It is a full workflow system for:

- employee onboarding
- sales learning journeys
- document upload and ingestion
- AI-assisted contextual responses
- voice chat support through LiveKit

## Main User Experience

The frontend is a full-screen OWL client action that looks like a chat app.

It has:

- a left sidebar with chat sessions
- a main conversation area
- a camera/video panel
- a microphone action button
- markdown rendering for assistant responses

The UI loads sessions, auto-creates a first conversation if needed, opens a LiveKit room for voice mode, and sends messages to Odoo model methods.

## Backend Architecture

### Odoo Models

Core models:

- `ai.chat.session`
- `ai.chat.message`
- `ai.user.journey`
- `ai.learning.journey`
- `ai.knowledge.document`
- `ai.knowledge.upload.wizard`

Config model:

- `res.config.settings` extended with OpenAI API key storage

### Request Flow

1. The OWL client loads chat sessions from Odoo.
2. Selecting a session fetches messages and, if needed, creates a greeting.
3. Sending text or voice input calls `ai.chat.session.action_get_ai_response_voice`.
4. The backend:
   - saves the user message
   - builds conversation history
   - loads onboarding and training state
   - invokes `mentor_brain.graph.app_graph`
   - stores the AI response
   - optionally returns TTS audio

### Voice Flow

- LiveKit is used for real-time voice sessions.
- The backend can issue LiveKit room tokens.
- Audio can be transcribed with OpenAI Whisper.
- Assistant responses can be synthesized with OpenAI TTS.

## AI Brain

The agent logic lives in `mentor_brain/graph.py`.

Important points:

- LangGraph is used as the orchestration layer.
- The graph works with an onboarding state object from `mentor_brain/state.py`.
- Retrieval comes from Chroma vector stores:
  - `mentor_brain/chroma_db` for HR / general onboarding
  - `mentor_brain/chroma_db_sales` for sales material
- The graph uses OpenRouter-hosted chat models for the main reasoning flow in the current implementation.

This means the project uses a hybrid AI stack:

- OpenRouter models for the primary graph reasoning
- OpenAI for transcription, speech synthesis, and some chat-related API operations
- Chroma for retrieval
- LangGraph for stateful routing

## Training Tracks

The backend maps employee departments into training tracks:

- `Sales Odoo` -> `sales_odoo`
- `Sales Salesforce` -> `sales_sfdc`
- `Information Technology` -> `it_support`
- fallback sales track -> `unassigned`

Two journey records track progress:

- `ai.user.journey` for HR onboarding
- `ai.learning.journey` for sales / broader training

The chat model updates these records after each assistant response.

## Knowledge Base Workflow

Admins can upload documents through a wizard.

Supported file types:

- `.pdf`
- `.txt`
- `.docx`
- `.csv`

Document handling flow:

1. Upload file through the wizard.
2. Metadata is validated and stored.
3. The file is materialized into `mentor_brain/knowledge_base/`.
4. Ingestion is triggered by running `mentor_brain/ingest.py`.
5. The vector database is rebuilt.
6. Deletion removes the file and rebuilds embeddings.

The knowledge document model tracks:

- original file name
- stored file name
- MIME type
- file size
- upload date
- uploader
- ingestion state
- ingestion errors
- active flag

## Security Model

There are two groups:

- `Employee`
- `Admin`

Admin implies Employee.

Record rules enforce:

- employees only see their own sessions and messages
- admins can see all sessions and messages
- admins can manage knowledge documents

ACLs also control create/write/delete permissions per model.

## Important UI/Functional Features

- full-screen chat interface
- sidebar session switching
- delete conversation support
- auto-generated greeting per session
- auto-generated 3-word title behavior
- markdown assistant rendering
- project context selector on sessions
- cleanup of empty sessions older than 1 hour
- non-admin chat creation limit in the business logic
- camera feed panel for a meeting-style layout
- LiveKit voice room integration

## Configuration

OpenAI key is stored in Odoo system parameters through `res.config.settings`:

- parameter key: `odoo_openai.api_key`

Environment-based helper settings live in `config.py`:

- `ODOO_URL`
- `ODOO_DB`
- `ODOO_USER`
- `ODOO_PASS`
- `LIVEKIT_API_KEY`
- `LIVEKIT_API_SECRET`
- `LIVEKIT_URL`
- `OPENAI_API_KEY`
- `OPENROUTER_API_KEY`

`config.py` also loads `mentor_brain/.env` if present.

## Project Layout

Key paths:

- `__manifest__.py` - addon metadata and asset registration
- `models/` - all Odoo business objects
- `views/` - settings, menus, and knowledge-base views
- `security/` - groups, ACLs, and record rules
- `static/src/components/` - OWL chat frontend
- `mentor_brain/` - LangGraph agent, ingestion code, and vector data
- `knowledge_upload.py` - shared file validation and metadata helpers
- `tests/` - basic regression tests for config, security, and upload helpers

## Test Coverage Present

Existing tests validate:

- environment override behavior in `config.py`
- group declarations and manifest references
- upload validation helpers and file deletion helpers

These are lightweight tests. The current suite does not deeply cover the chat graph, Odoo ORM flows, or LiveKit/OpenAI integrations.

## Behavioral Notes and Caveats

- The chat model uses a per-user threading lock to prevent duplicate voice-processing requests from double-firing.
- Empty sessions older than one hour are auto-cleaned during `search_read`.
- Knowledge document deletion rebuilds the vector DB and attempts rollback if deletion fails.
- The repo contains demo/sales/knowledge corpora under `mentor_brain/`.
- The README and historical docs describe the assistant as “Aiden” and “CSL” focused.

## Current Mental Model

If you need to modify this project, think in this order:

1. UI event happens in the OWL client.
2. Odoo session/message models persist the conversation.
3. Journey records track user progress.
4. LangGraph generates the next response.
5. Retrieval comes from Chroma knowledge stores.
6. Optional voice response uses OpenAI TTS and LiveKit.

That is the core system boundary.

