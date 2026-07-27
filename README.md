# CSL AI Onboarding System — Developer Setup Guide

> **Module:** `odoo_openai_chat` (Odoo 17)
> **Version:** 17.0.1.0.0
> **License:** LGPL-3
> **Author:** Mohd Sohail

This Odoo 17 addon provides an AI-powered onboarding and sales-training assistant ("Aiden") with both text chat and live-voice capabilities. It uses a multi-provider LLM pipeline (Gemini primary, Groq fallback), a local Retrieval-Augmented Generation (RAG) knowledge base, and LangGraph state-machine-driven conversational flows.

---

## 1. Project Overview

### What It Is
A production-grade Odoo module that gives new hires and sales reps a persistent AI mentor inside their ERP. The assistant walks users through HR onboarding, portal setup, daily tasks, and department-specific sales training—all through a conversational interface built with OWL (Odoo Web Library).

### Key Features
- **Full-screen AI Chat** with conversation history, markdown rendering, and sidebar session management.
- **HR Onboarding Flow** — guided progression through company info, policies, portal setup, and daily tasks.
- **Sales Training LMS** — module-based syllabus (1.1 through 3.3) with teaching, 5-question MCQs, and a Phase 4 live voice roleplay simulator.
- **RAG Knowledge Base** — local dual-vector-store architecture (HR brain + Sales brain) for context-aware answers.
- **Live Voice Pipeline** — LiveKit-based real-time voice calls with Speech-to-Text (STT), LLM reasoning, and Text-to-Speech (TTS).
- **Multi-Provider LLM** — Gemini primary with automatic Groq fallback on quota exhaustion or transient errors.
- **Role-Based Access** — Employee and Admin security groups with menu, ACL, and record-rule enforcement.

### High-Level Architecture
```
User
 ↓
OWL Frontend (AIChatView)
 ↓
Odoo ORM / XML-RPC
 ↓
LangGraph Workflow (State Machine)
 ↓
┌─────────────┬──────────────┐
│  RAG / HR   │  RAG / Sales │
│  Vector DB  │  Vector DB   │
└─────────────┴──────────────┘
 ↓
Provider Manager (Gemini → Groq fallback)
 ↓
Response → TTS → LiveKit / Chat UI
```

### Tech Stack
| Layer | Technology |
|-------|-----------|
| Backend | Odoo 17 (Python 3.10+) |
| Frontend | OWL (Odoo Web Library), Marked.js, LiveKit Client JS |
| AI Orchestration | LangChain, LangGraph |
| Primary LLM | Google Gemini (`google-genai`, `langchain-google-genai`) |
| Fallback LLM | Groq (`langchain-groq`, `groq`) |
| Vector Stores | Custom `LocalVectorStore` (JSON), HuggingFace `sentence-transformers`, ChromaDB |
| Voice | LiveKit, Silero VAD, OpenAI STT/TTS |
| Database | PostgreSQL |
| Auth | Odoo native sessions + XML-RPC service account |

---

## 2. Prerequisites

### Supported Environment
- **OS:** Ubuntu 22.04 LTS or 24.04 LTS
- **Python:** 3.10 - 3.11 (Odoo 17 requirement)
- **PostgreSQL:** 14+ (15 recommended)
- **Git:** 2.30+
- **Node.js:** Not required for backend work. Frontend assets are served by Odoo's asset pipeline.
- **Odoo 17:** Community or Enterprise source

### Required System Packages
```bash
sudo apt update
sudo apt install -y \
    python3.10 python3.10-venv python3.10-dev \
    postgresql postgresql-contrib \
    libpq-dev \
    libxml2-dev libxslt1-dev \
    libldap2-dev libsasl2-dev \
    libjpeg-dev libfreetype6-dev \
    build-essential \
    ffmpeg \
    git curl wget \
    node-less  # optional, for Odoo less compilation
```

**Why each package matters:**
- `python3.10-venv`: Creates isolated virtual environments.
- `libpq-dev`: Required to compile `psycopg2`.
- `libxml2-dev` / `libsaslt2-dev`: Required by `lxml` and `python-ldap` on Ubuntu.
- `ffmpeg`: Audio processing for the LiveKit voice pipeline.
- `node-less`: Enables OWL/Less asset compilation if you modify CSS.

---

## 3. Complete Setup From Scratch

### 3.1 Install Odoo 17
Clone the Odoo 17 repository and install dependencies:

```bash
# Clone Odoo Community
git clone https://github.com/odoo/odoo.git --depth 1 --branch 17.0 /opt/odoo17
cd /opt/odoo17

# Create virtual environment
python3.10 -m venv .venv
source .venv/bin/activate

# Install Odoo dependencies
pip install -r requirements.txt
pip install -e .
```

### 3.2 Create Workspace
```bash
# Project root
PROJECT_ROOT=/opt/csl-odoo
mkdir -p "$PROJECT_ROOT"
cd "$PROJECT_ROOT"

# Clone the custom addon module
git clone <repository-url> odoo/custom_addons/odoo_openai_chat
```

### 3.3 Python Virtual Environment
```bash
cd /opt/csl-odoo/odoo
python3.10 -m venv .venv
source .venv/bin/activate

# Install module dependencies
pip install -r custom_addons/odoo_openai_chat/requirements.txt
```

**Note:** The `requirements.txt` includes heavy ML dependencies (`torch`, `sentence-transformers`, `transformers`). If you only need text chat (no voice), you can create a lighter virtual environment by installing only the packages listed in `__manifest__.py` under `external_dependencies.python`, plus `livekit` and `livekit-agents`.

### 3.4 Frontend Dependencies
The OWL frontend uses standard Odoo asset bundling. **No separate `npm install` is required.** Odoo's web client compiles Less/CSS and bundles JS automatically at startup. Just ensure `node-less` is installed (see Prerequisites).

---

## 4. PostgreSQL Setup

### 4.1 Install and Start PostgreSQL
```bash
sudo systemctl enable --now postgresql
```

### 4.2 Create Database User
```bash
sudo -u postgres psql
```
```sql
CREATE USER odoo WITH PASSWORD 'odoo_password';
ALTER ROLE odoo SET client_encoding TO 'utf8';
ALTER ROLE odoo SET default_transaction_isolation TO 'read committed';
ALTER ROLE odoo SET timezone TO 'UTC';
GRANT ALL PRIVILEGES ON DATABASE odoo TO odoo;
\q
```

### 4.3 Create Project Database
```bash
sudo -u postgres createdb -O odoo cslforce_dev
```

### 4.4 Verify Connection
```bash
psql -h localhost -U odoo -d cslforce_dev -c "SELECT 1;"
```

---

## 5. Odoo Configuration

### 5.1 Create `odoo.conf`
Create `/opt/csl-odoo/odoo.conf`:

```ini
[options]
admin_passpass = admin
db_host = False
db_port = False
db_user = odoo
db_password = odoo_password
addons_path = /opt/csl-odoo/odoo/addons,/opt/csl-odoo/odoo/custom_addons
csv_technical_filename = /opt/csl-odoo/odoo/custom_addons/odoo_openai_chat
logfile = /var/log/odoo/odoo.log
log_level = info
xmlrpc_port = 8069
longpolling_port = 8072
workers = 2
max_cron_threads = 1
```

**Key fields explained:**
- `addons_path`: Must include the `custom_addons` directory so Odoo discovers the `odoo_openai_chat` module.
- `workers > 1`: Required for production performance. Set to `1` during development to simplify debugging.
- `xmlrpc_port`: The port Odoo listens on for web, API, and XML-RPC traffic.
- `longpolling_port`: Required for Asterisk bus if threaded; leave default.

### 5.2 Create Log Directory
```bash
sudo mkdir -p /var/log/odoo
sudo chown $(whoami):$(whoami) /var/log/odoo
```

### 5.3 Start Odoo
```bash
cd /opt/csl-odoo/odoo
source .venv/bin/activate

# Install base module (first run only)
python odoo-bin -c ../odoo.conf -d cslforce_dev -i base --stop-after-init

# Start Odoo in development mode (auto-reload)
python odoo-bin -c ../odoo.conf -d cslforce_dev --log-level=debug --dev=all
```

Open `http://localhost:8069` and log in with your PostgreSQL superuser.

---

## 6. AI Configuration

### 6.1 Environment Variables
The module loads `.env` files automatically via `config.py:load_project_env()`.
**Priority order:** system environment > first loaded `.env` > fallback defaults.

Create the following files:

#### `mentor_brain/.env`
```bash
# LLM Providers
GEMINI_API_KEY=AIzaSy...
GROQ_API_KEY=gsk_...
GEMINI_MODEL=gemini-3.5-flash
GROQ_MODEL=llama-3.3-70b-versatile

# Optional: LangSmith tracing
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=lsv2_pt_...
LANGSMITH_PROJECT=aiden

# Optional: OpenRouter (if future-proofing)
OPENROUTER_API_KEY=sk-or-...
```

#### `csl_aiden_voice/.env`
```bash
# LiveKit
LIVEKIT_URL=wss://your-org.livekit.cloud
LIVEKIT_API_KEY=APId...
LIVEKIT_API_SECRET=pKR8...

# Odoo XML-RPC (used by the LiveKit agent only)
ODOO_URL=http://localhost:8069
ODOO_DB=cslforce_dev
ODOO_USER=admin
ODOO_PASS=admin
```

### 6.2 Gemini API Setup
1. Go to [Google AI Studio](https://aistudio.google.com/app/apikey).
2. Create an API key.
3. Set `GEMINI_API_KEY` in `mentor_brain/.env`.
4. Set `GEMINI_MODEL` (default: `gemini-3.5-flash`).

**Quota management:**
- Free-tier Gemini has per-minute and per-day limits.
- When exhausted, the `ProviderManager` automatically falls back to Groq **if** the exception is detected as transient.
- You can verify fallback behavior by checking Odoo server logs (see Troubleshooting).

### 6.3 Groq API Setup (Fallback)
1. Go to [console.groq.com/keys](https://console.groq.com/keys).
2. Create an API key.
3. Set `GROQ_API_KEY` in `mentor_brain/.env`.
4. Default model is `llama-3.3-70b-versatile`.

### 6.4 LiveKit Configuration
1. Create a LiveKit project at [livekit.io](https://livekit.io).
2. Copy `LIVEKIT_API_KEY` and `LIVEKIT_API_SECRET`.
3. Set `LIVEKIT_URL` (use `wss://` prefix for secure WebSocket).
4. The LiveKit agent (`csl_aiden_voice/agent.py`) connects to Odoo via XML-RPC using the credentials in `csl_aiden_voice/.env`.

### 6.5 ChromaDB
No external ChromaDB server is required. The module uses file-based vector stores:
- `mentor_brain/chroma_db/` — HR knowledge base
- `mentor_brain/chroma_db_sales/` — Sales knowledge base

### 6.6 LangSmith
Optional. Set `LANGSMITH_TRACING=true` and `LANGSMITH_API_KEY` to trace LangGraph executions.

---

## 7. Running the Project

### 7.1 Start PostgreSQL
```bash
sudo systemctl enable --now postgresql
```

### 7.2 Start Odoo
```bash
cd /opt/csl-odoo/odoo
source .venv/bin/activate

# Development mode (auto-reload, debug logging)
python odoo-bin -c ../odoo.conf -d cslforce_dev --log-level=debug --dev=all
```

### 7.3 Install / Upgrade the Module
In Odoo:
1. Log in as Administrator.
2. Go to **Apps → Update Apps List**.
3. Search for `CSL AI Chat` / `odoo_openai_chat`.
4. Click **Install** (or **Upgrade** if already installed).

Alternatively, from CLI:
```bash
python odoo-bin -c ../odoo.conf -d cslforce_dev -u odoo_openai_chat
```

### 7.4 Start the LiveKit Voice Agent
The voice agent is a **separate Python process** from Odoo.

```bash
cd /opt/csl-odoo/odoo/custom_addons/odoo_openai_chat/csl_aiden_voice
source ../../.venv/bin/activate
python agent.py
```

**Why a separate process?** LiveKit uses long-lived WebSocket connections and audio streaming. A dedicated asyncio worker process keeps the Odoo HTTP request cycle isolated from real-time media.

### 7.5 Verify Everything Works
1. Open `http://localhost:8069` in a browser.
2. Log in as a user assigned to `Employee` or `Admin` group.
3. Navigate to **Aiden → Chat**.
4. Send a text message. You should receive an AI response.
5. For voice, click the microphone button. The LiveKit agent should connect and process audio.

---

## 8. Knowledge Base

### 8.1 Document Storage

Knowledge base files are stored on disk at:

```
mentor_brain/
├── knowledge_base/              # HR / company documents (recursive)
│   ├── company/
│   ├── hr/
│   ├── onboarding/
│   ├── sales/
│   └── technical/
├── chroma_db/                   # HR vector embeddings (JSON)
├── sales_data/                  # Sales documents (recursive)
│   ├── general/
│   ├── odoo/
│   ├── salesforce/
│   └── roleplay/
└── chroma_db_sales/             # Sales vector embeddings (SQLite)
```

### 8.2 Folder Categories

| Category | Purpose |
|----------|---------|
| `company` | Corporate identity, contact, locations |
| `hr` | Policies, code of conduct, attendance, leaves |
| `onboarding` | Portal setup, platform guides |
| `sales` | Industry info, service catalog |
| `technical` | Case studies, success stories |

### 8.3 How Ingestion Works
1. Admin uploads a document through **Aiden → Knowledge Base** (or places it in a subfolder).
2. File is saved to `mentor_brain/knowledge_base/` (or `sales_data/`).
3. A subprocess runs `mentor_brain/ingest.py` (or `ingest_sales.py`).
4. Script recursively scans all subfolders, extracts text, chunks, embeds, and stores in the local vector store.
5. Every chunk stores: `source`, `relative_path`, `category`, `page_number` (if PDF), and `chunk_index`.

### 8.4 Rebuilding the Vector Database

```bash
# HR Brain
cd /opt/csl-odoo/odoo/custom_addons/odoo_openai_chat/mentor_brain
python ingest.py

# Sales Brain
python ingest_sales.py
```

### 8.5 Updating Training Documents
- Add/remove files in `knowledge_base/` or `sales_data/` subfolders.
- Re-run the appropriate ingestion script.
- In Odoo, go to **Knowledge Base** and click **Re-ingest** on any document to refresh its embeddings.

### 8.6 Supported Formats

| Format | HR Pipeline | Sales Pipeline |
|--------|-------------|----------------|
| PDF | Yes (pypdf) | Yes |
| TXT | Yes | Yes |
| DOCX | Yes (docx2txt) | Yes |
| CSV | No | Yes |

> **Note:** `docx2txt` is optional for the HR pipeline. If missing, `.docx` files are skipped with a warning.

---

## 9. Project Structure

```
odoo_openai_chat/
├── __manifest__.py           # Module manifest, dependencies, data files
├── config.py                 # Environment loader, API settings, model normalization
├── knowledge_upload.py       # File validation utilities
├── lib.txt                   # Pinned dependency snapshot
├── requirements.txt          # Python dependencies
├── README.md                 # This file
│
├── controllers/              # Odoo HTTP controllers
│   ├── main.py               # /api/ai/stream (LiveKit voice webhook)
│   └── kb_management.py      # /kb/api/* (Knowledge Base CRUD)
│
├── models/                   # Odoo ORM models
│   ├── ai_chat.py            # Core: sessions, messages, LiveKit token, LangGraph invoke
│   ├── ai_user_journey.py    # HR onboarding progress tracker
│   ├── ai_learning_journey.py# Sales training progress tracker
│   ├── ai_knowledge_document.py # KB document model + ingestion wizards
│   └── res_config_settings.py  # Settings fields for API keys
│
├── services/                 # Shared business logic
│   └── llm_service.py        # Provider abstraction: Gemini / Groq fallback engine
│
├── mentor_brain/             # LangGraph + RAG pure-Python layer
│   ├── graph.py              # State machine: onboarding agents, sales LMS, intent router
│   ├── state.py              # TypedDict: OnboardingState
│   ├── embeddings.py         # Deterministic MD5-based embeddings (zero-dependency)
│   ├── vector_store.py       # Custom JSON-backed local vector store
│   ├── ingest.py             # HR knowledge base builder (recursive scan)
│   ├── ingest_sales.py       # Sales knowledge base builder (recursive scan)
│   ├── knowledge_base/       # HR documents (.pdf, .txt, .docx)
│   │   ├── company/
│   │   ├── hr/
│   │   ├── onboarding/
│   │   ├── sales/
│   │   └── technical/
│   ├── sales_data/           # Sales documents (recursive)
│   │   ├── general/
│   │   ├── odoo/
│   │   ├── salesforce/
│   │   └── roleplay/
│   ├── chroma_db/            # HR embeddings
│   └── chroma_db_sales/      # Sales embeddings
│
├── csl_aiden_voice/          # LiveKit voice agent (separate asyncio process)
│   ├── agent.py              # Entry point: XML-RPC → Odoo → LangGraph → TTS streaming
│   ├── .env                  # Voice-specific credentials
│   ├── requirements.txt      # Voice agent dependencies
│   └── venv/                 # Dedicated venv (optional)
│
├── static/                   # OWL frontend
│   └── src/components/
│       ├── ai_chat_view.js   # Main chat UI component
│       ├── ai_chat_view.xml  # OWL template
│       ├── ai_chat.css       # Chat styles
│       ├── kb_management_view.js
│       ├── kb_management_view.xml
│       └── kb_management_view.css
│
├── views/                    # Odoo XML views
│   ├── ai_chat_menus.xml                  # Menu: Aiden → Chat
│   ├── knowledge_document_views.xml       # KB document tree/form/wizard views
│   ├── knowledge_management_views.xml     # Menu: Aiden → Knowledge Base (admin)
│   └── res_config_settings_views.xml      # Settings page fields
│
├── security/                 # Access control
│   ├── security_groups.xml   # Employee / Admin groups
│   ├── ir.model.access.csv   # ACLs per model
│   └── ai_chat_security.xml  # Record rules (session ownership)
│
└── tests/                    # Unit tests
    ├── test_llm_service.py   # Provider manager, fallback, Gemini routing
    ├── test_embeddings.py    # Embedding vector size/sanity
    ├── test_config.py        # Env loading and defaults
    └── test_knowledge_upload.py # File validation
```

---

## 10. Architecture

### 10.1 Complete Request Flow (Text Chat)
```
User types message in OWL frontend
    ↓
AIChatView.sendMessage() [ai_chat_view.js:270]
    ↓
this.orm.call("ai.chat.session", "action_get_ai_response_voice", ...)
    ↓
AIChatSession.action_get_ai_response_voice() [models/ai_chat.py:301]
    ├── Decode session, save user message
    ├── _sync_llm_settings_from_config()
    ├── Build LangGraph initial_state
    │   ├── employee_name = env.user.name
    │   ├── department_track ← mapped from employee.department_id.name
    │   ├── current_step, sales_phase, sales_module, sales_part
    │   └── learning_journey_id
    └── app_graph.invoke(initial_state)
            ↓
        route_intent_node() [graph.py:740]
            ├── Classifies intent: continue_module | ask_question | skip_quiz | start_roleplay
            └── Returns state["intent"]
                ↓
        Conditional edge → agent node (e.g., assistant_agent, sales_teacher_agent)
            ├── get_smart_pool_context() / get_sales_context()
            │   └── LocalVectorStore.similarity_search() [chroma_db or chroma_db_sales]
            ├── Build system prompt with RAG context
            ├── trim_history(messages)
            └── generate_response([system_prompt] + history) [services/llm_service.py:427]
                    ├── _build_provider_manager(settings)
                    │   ├── GeminiProvider (if API key present)
                    │   └── GroqProvider (if API key present)
                    └── ProviderManager.generate()
                            ├── Try GeminiProvider.generate()
                            ├── If transient failure → continue to next provider
                            └── Return first successful AIMessage
                ↓
        Agent returns updated state
                ↓
        LangGraph returns final state
                ↓
AIChatSession saves AI message, updates HR/Sales journeys
    ↓
Response returned to frontend
    ↓
AIChatView renders markdown response
```

### 10.2 Session Management
- **Odoo web sessions:** Standard `session_id` cookie for authenticated routes.
- **Chat sessions:** `ai.chat.session` records with `user_id` owner and `message_ids` one2many.
- **Record rules** (`security/ai_chat_security.xml`) enforce session ownership: users only see their own sessions.

### 10.3 Authentication & Authorization
| Layer | Mechanism |
|-------|-----------|
| Frontend → Odoo | Odoo session cookie (`user` service) |
| `/api/ai/stream` | `auth='public'`, but validates `session_id` and re-scopes via `with_user(session.user_id)` |
| LiveKit token | Generated server-side with `participant_name = env.user.name` |
| LiveKit Agent → Odoo | XML-RPC `common.authenticate()` with service account |
| Menus | `groups="odoo_openai_chat.group_open_ai_employee,odoo_openai_chat.group_open_ai_admin"` |
| KB Admin features | Explicit `has_group("odoo_openai_chat.group_open_ai_admin")` checks in controllers |

### 10.4 Security Groups
- `group_open_ai_employee`: Base access to chat menus.
- `group_open_ai_admin`: Implies Employee. Gains KB upload/delete, re-ingest, and admin views.

---

## 11. Voice Architecture

```
User speaks
    ↓
LiveKit Client JS → LiveKit Room
    ↓
Silero VAD (Voice Activity Detection)
    ↓
OpenAI STT → text transcript
    ↓
LiveKit Agent (agent.py)
    ├── Extracts session_id from room name (csl_room_{id})
    ├── XML-RPC authenticate to Odoo (service account)
    └── execute_kw: ai.chat.session.action_get_ai_response_voice(...)
            ↓
        Odoo → LangGraph → LLM → AI text
            ↓
        Returns plaintext stream via /api/ai/stream
            ↓
        LiveKit Agent receives text
            ↓
        OpenAI TTS (voice="onyx") → audio chunks
            ↓
        Played to user over LiveKit
```

**Streaming details:**
- The LiveKit agent calls `/api/ai/stream` (auth='public') with `session_id` and `text`.
- The controller uses `session.with_user(session.user_id)` to execute as the session owner.
- Response is `text/plain` streamed word-by-word.
- The agent packages the full text into a single `ChatChunk` for LiveKit's TTS pipeline.

---

## 12. Development Workflow

### Git Strategy
- **Main branch:** `main`
- **Feature branches:** `feat/<short-description>`
- **Bugfix branches:** `fix/<short-description>`
- **Hotfix branches:** `hotfix/<short-description>`

### Commit Conventions
```
feat: add voice kill-switch for LiveKit agent
fix: prevent double-fire in HR onboarding lock
docs: update README with Groq fallback troubleshooting
refactor: extract provider fallback logic into ProviderManager
```

### Safe Development
1. Work in a feature branch.
2. After Python changes: restart Odoo (`Ctrl+C`, then restart).
3. After XML/JS/CSS changes: clear browser cache or hard-reload (`Shift+F5`).
4. After security XML changes: upgrade the module OR use Settings → Technical → Database Structure → Update Module List.
5. Never commit `.env` files.

### Module Upgrade After Code Changes
```bash
# From Odoo root
python odoo-bin -c ../odoo.conf -d cslforce_dev -u odoo_openai_chat --stop-after-init
```

Or use the web UI: **Apps → Update Apps List** → find module → **Upgrade**.

---

## 13. Testing Guide

### Manual Testing Checklist

#### Text Chat
1. Log in as Employee.
2. Open **Aiden → Chat**.
3. Send: `hello`
   - Expected: "Hello [name]! Welcome to CSL..."
4. Send: `ready`
   - Expected: Company info, then policies, portal, tasks, then end message.
5. Ask: `How many leaves do I get?`
   - Expected: Answer from RAG HR knowledge base.
6. Ask an out-of-context question: `Who won the 1998 World Cup?`
   - Expected: "That's a great question! I don't have that specific detail in my notes yet, so it's best to check with HR directly."

#### Sales Training
1. Complete general onboarding (or use `/sim` cheat code from a non-admin user if restricted).
2. Send: `ready`
3. Expected: Odoo-track or Salesforce-track intro based on department.
4. Go through modules, answer quiz correctly, advance to next module.

#### Voice
1. Start LiveKit agent in a second terminal.
2. In the chat UI, click the microphone button.
3. Speak: `Hello Aiden`
4. Expected: Aiden responds with audio.

#### Admin / Knowledge Base
1. Log in as Admin.
2. Open **Aiden → Knowledge Base**.
3. Upload a `.pdf` or `.txt` document.
4. Expected: Status changes to `done` and embedding is generated.
5. Ask a question related to the uploaded document in chat.
6. Expected: Answer references the new document content.

#### Provider Fallback
1. Temporarily use an invalid `GEMINI_API_KEY`.
2. Restart Odoo (or wait for next request cycle).
3. Send a chat message.
4. Expected: Response comes from Groq. No crash.

### Automated Tests
```bash
cd /opt/csl-odoo/odoo/custom_addons/odoo_openai_chat
source /opt/csl-odoo/odoo/.venv/bin/activate
python -m unittest tests.test_llm_service tests.test_embeddings tests.test_config tests.test_knowledge_upload
```

### Cheat Codes (Dev Only)
| Command | Effect |
|---------|--------|
| `/reset` | Wipes HR onboarding progress |
| `/reset_sales` | Wipes Sales training progress |
| `/skip` | Skips to next sales module (admin recommended) |
| `/sim` | Teleports to Phase 4 roleplay (admin recommended) |

---

## 14. Troubleshooting

### Odoo Startup Errors
- **`psycopg2` compile failure:** Install `libpq-dev`.
- **`lxml` compile failure:** Install `libxml2-dev libxslt1-dev`.
- **`Module odoo_openai_chat has been tried to be uninstalled but is not installed`:** The module was never loaded. This is harmless.
- **Port 8069 already in use:** `sudo lsof -i :8069` and kill the old process, or set `xmlrpc_port = 8070` in `odoo.conf`.

### PostgreSQL Issues
- **`could not connect to server`:** Ensure `sudo systemctl start postgresql`.
- **`password authentication failed`:** Double-check `db_user` and `db_password` in `odoo.conf`.
- **`database does not exist`:** Create with `sudo -u postgres createdb -O odoo cslforce_dev`.

### Missing Python Packages
- **`ImportError: cannot import name 'genai'`:** Ensure `google-genai` is installed.
- **`ImportError: cannot import name 'AccessToken'`:** Install `livekit-api` and `livekit-protocol`.
- **`No module named 'chromadb'`:** Install `chromadb` and `sentence-transformers`.

### Module Installation / Upgrade Issues
- **App not visible in list:** Check `addons_path` in `odoo.conf` includes the module folder. Restart Odoo.
- **XML validation errors:** Validate views with `odoo-bin -c ... -d ... -u odoo_openai_chat --log-level=debug`.
- **Security errors on install:** Ensure `security/ir.model.access.csv` and `security/*.xml` are listed in `__manifest__.py` `data` array.

### ChromaDB Issues
- **Empty knowledge base:** Run `python mentor_brain/ingest.py` and check `chroma_db/index.json` is created.
- **Stale embeddings after document update:** Click **Re-ingest** in the document form, or re-run the ingestion script.

### LiveKit Issues
- **Agent fails to connect to Odoo:** Verify `ODOO_URL` in `csl_aiden_voice/.env` matches the Odoo host and that the Odoo port is reachable from the agent.
- **Microphone not starting:** Check browser permissions. In the UI, click the mic toggle manually if auto-start fails.
- **Agent disconnects after silence:** This is normal LiveKit behavior. Re-send a message to reconnect.

### Gemini Quota Exceeded
- **Symptom:** Slow responses, then generic fallback answers.
- **Root cause:** Gemini free-tier 429 or 503.
- **Expected behavior:** ProviderManager should fall back to Groq automatically.
- **If fallback fails:** Check `GROQ_API_KEY` is set and `langchain-groq` is installed. See "Groq Fallback Not Working" below.

### Groq Fallback Not Working
1. Verify `GROQ_API_KEY` is set in `mentor_brain/.env`.
2. Verify `langchain-groq` is installed: `pip show langchain-groq`.
3. Check Odoo logs for `Provider Gemini transient error:` messages.
4. If no fallback log appears, verify `_is_transient_error()` in `services/llm_service.py` is matching the Gemini exception class.

### XML-RPC Failures
- **`Authentication failed` from agent:** Verify credentials in `csl_aiden_voice/.env`. The user must have access to `ai.chat.session`.
- **`Session not found`:** The `session_id` in the LiveKit room name must match an existing `ai.chat.session` record.

### Authentication Issues
- **`AccessError: Only Knowledge Base Admins`:** Assign the user to `odoo_openai_chat.group_open_ai_admin`.
- **`/api/ai/stream` returns 500:** Check server logs. Most likely an unhandled exception from `app_graph.invoke()`.

---

## 15. FAQ

**Q: Do I need a GPU?**
No. All CPU-only modes are supported. You can install CPU-only PyTorch if your environment doesn't have CUDA.

**Q: Why two `.env` files?**
`mentor_brain/.env` is loaded by the Odoo backend process. `csl_aiden_voice/.env` is loaded by the separate LiveKit voice agent. They have different concerns (Odoo XML-RPC vs LiveKit credentials).

**Q: Can I use Ollama locally instead of Gemini/Groq?**
Not out of the box. The `ProviderManager` in `services/llm_service.py` would need a new provider class. The architecture is designed for easy extension (see Contributing).

**Q: Is there an OpenAI fallback?**
No. The current providers are Gemini and Groq. Past README references to OpenAI are outdated.

**Q: How do I reset a user's progress?**
Use the `/reset` or `/reset_sales` cheat codes in chat. In code, these delete the `ai.user.journey` or `ai.learning.journey` records.

**Q: Where are embeddings stored?**
In JSON files under `mentor_brain/chroma_db/` and `mentor_brain/chroma_db_sales/`. There is no external vector database server.

---

## 16. Contributing Guidelines

### Before You Start
1. Read the Architecture section.
2. Set up the project from scratch using this guide.
3. Run the full test suite: `python -m unittest discover tests`.

### Code Style
- **Python:** PEP 8, 4-space indentation, docstrings for public functions.
- **JavaScript:** Standard JS, avoid unnecessary comments.
- **XML:** 4-space indentation for Odoo views.

### Pull Request Checklist
- [ ] `python -m unittest tests/` passes.
- [ ] No `.env` files or hardcoded secrets in diffs.
- [ ] `__manifest__.py` updated if new data/security views are added.
- [ ] README updated if configuration or workflow changed.
- [ ] No removal of existing functionality without explicit approval.

---

## 17. Future Roadmap

| Milestone | Description |
|-----------|-------------|
| **Q3 2026** | Configurable provider priority via Odoo System Parameters (no code redeploy). |
| **Q4 2026** | Admin dashboard for provider health, fallback counts, and latency metrics. |
| **Q4 2026** | SSE / WebSocket streaming for real-time chat tokens (eliminate polling). |
| **Q1 2027** | Pluggable provider interface for local LLMs (Ollama, vLLM). |
| **Q1 2027** | Multi-language support (i18n) for onboarding prompts and knowledge base. |

---

*Generated from codebase audit on 2026-07-23. For security concerns, see `PRODUCTION_HANDOFF.md` in the module root.*
