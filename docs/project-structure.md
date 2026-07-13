# Project Structure: CSL AI Onboarding & Sales Training Mentor (Aiden)

This document maps out the file layout and structure of the `odoo_openai_chat` module.

---

## 1. Directory Tree
```text
odoo_openai_chat/
├── __init__.py                  # Registers controllers and models folders
├── __manifest__.py              # Odoo manifest defining metadata and assets
├── requirements.txt             # Main dependencies list
├── lib.txt                      # Detailed environment freeze packages list
├── README.md                    # Main user documentation
├── PRODUCTION_HANDOFF.md        # Deployment security recommendations
│
├── controllers/
│   ├── __init__.py
│   └── main.py                  # Defines the /api/ai/stream HTTP stream route
│
├── models/
│   ├── __init__.py
│   ├── ai_chat.py               # Core logic for sessions, messages, and API tokens
│   ├── ai_user_journey.py       # Tracks the employee HR onboarding progress
│   ├── ai_learning_journey.py   # Universal track progress tracker (Sales LMS)
│   └── res_config_settings.py   # Config settings for API Key parameter
│
├── views/
│   ├── ai_chat_menus.xml        # Registers the menu hierarchy for Aiden
│   └── res_config_settings_views.xml  # Setting panel fields injection XML
│
├── security/
│   ├── ir.model.access.csv      # Access Control List (ACL) table
│   └── ai_chat_security.xml     # Record rules and security category group
│
├── static/
│   ├── description/
│   │   ├── icon.png             # Module app store icon
│   │   └── aiden.png            # Visual avatar representing Aiden
│   └── src/
│       └── components/
│           ├── ai_chat.css      # Core styles, glowing states, and layout flexes
│           ├── ai_chat_view.js  # OWL Javascript client action and WebRTC controllers
│           └── ai_chat_view.xml # OWL HTML template layout
│
├── mentor_brain/
│   ├── __init__.py
│   ├── .env                     # Hidden local API key variables
│   ├── state.py                 # Defines the TypedDict state keys for LangGraph
│   ├── graph.py                 # Stateful nodes, lesson plans, and router compile
│   ├── ingest.py                # Populates ChromaDB vector store for HR
│   ├── ingest_sales.py          # Populates ChromaDB vector store for Sales (tags)
│   ├── CSL_Project_History.md   # Architectural history and guidelines context
│   ├── chroma_db/               # Chroma binary databases folder for HR
│   ├── chroma_db_sales/         # Chroma binary databases folder for Sales
│   ├── knowledge_base/          # Source HR handbooks (PDF, TXT, DOCX)
│   └── sales_data/              # Source Sales syllabus files (PDF, CSV, DOCX)
│       ├── general/
│       ├── odoo/
│       ├── salesforce/
│       └── roleplay/
│
└── csl_aiden_voice/
    ├── .env                     # Local API keys for the voice worker
    ├── requirements.txt         # Voice agent specific pip dependencies
    ├── agent.py                 # LiveKit python pipeline voice worker agent
    └── venv/                    # Virtual environment for local voice worker execution
```

---

## 2. Component Design Subdivisions
The code is designed with separation of concerns:
1. **Odoo Layer:** Standard Odoo pattern (`models`, `views`, `controllers`, `security`). It exposes Odoo backend logic and OWL components.
2. **OWL Frontend Layer (`static/src/components`):** A frontend SPA (Single Page Application) that communicates with Odoo models and connects to LiveKit WebRTC sessions.
3. **LangGraph Processing Layer (`mentor_brain`):** Runs the core state graph and queries local document vector stores.
4. **LiveKit Audio Pipeline Layer (`csl_aiden_voice`):** Runs the pipeline, handling audio processing and Whisper transcription.
