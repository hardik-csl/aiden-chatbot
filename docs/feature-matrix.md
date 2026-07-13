# Feature Matrix: CSL AI Onboarding & Sales Training Mentor (Aiden)

This table maps out the implementation status, components, and references for all documented and functional requirements.

| Feature | Component | Audience | Status | Implementation Details | Code References |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Full-Screen Chat UI** | OWL Frontend | All New Hires | **Complete** | Fullscreen Owl layout with responsive custom styling. | [ai_chat_view.xml](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/static/src/components/ai_chat_view.xml) |
| **Google Meet Split Screen** | OWL Frontend | All New Hires | **Complete** | Two-tile layout showcasing video feed and robot avatar state. | [ai_chat_view.xml](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/static/src/components/ai_chat_view.xml#L46-L87) |
| **Local Camera Stream** | OWL Frontend | All New Hires | **Complete** | Accesses browser camera API and streams locally in UI. | [ai_chat_view.js](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/static/src/components/ai_chat_view.js#L61-L85) |
| **Session Cleanup** | Odoo Model | System | **Complete** | Overrides `search_read` to delete empty chats > 1 hour old. | [ai_chat.py](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/models/ai_chat.py#L58-L64) |
| **WebRTC Voice Token** | Odoo Model | Voice Users | **Complete** | Generates LiveKit VideoGrants Access Tokens in backend. | [ai_chat.py](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/models/ai_chat.py#L134-L159) |
| **Stateful HR Onboarding** | LangGraph | All New Hires | **Complete** | Core state progression through orientation modules. | [graph.py](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/mentor_brain/graph.py#L163-L254) |
| **Q&A Intercepts** | LangGraph | All New Hires | **Complete** | Pauses orientation/syllabus to fetch answers via RAG. | [graph.py](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/mentor_brain/graph.py#L257-L278) |
| **Sales LMS Teacher** | LangGraph | Sales Hires | **Complete** | Feeds sales curriculum chunk-by-chunk using part counters. | [graph.py](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/mentor_brain/graph.py#L374-L499) |
| **Dynamic MCQ Quiz** | LangGraph | Sales Hires | **Complete** | Creates 5 MCQs from chat logs and grades user answers. | [graph.py](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/mentor_brain/graph.py#L501-L652) |
| **Objection Interceptors** | LangGraph | All Hires | **Complete** | Prevents training skips by justifying module requirements. | [graph.py](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/mentor_brain/graph.py#L562-L583) |
| **Live Roleplay Simulator** | LiveKit Agent | Sales Hires | **Complete** | Two-way voice roleplay; grades transcript on `/endcall`. | [agent.py](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/csl_aiden_voice/agent.py), [graph.py](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/mentor_brain/graph.py#L655-L759) |
| **VAD Double-Fire Lock** | Odoo Model | Voice Users | **Complete** | Python `threading.Lock` stops concurrent request runs. | [ai_chat.py](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/models/ai_chat.py#L218-L235) |
| **Developer Cheat Codes** | LangGraph / Odoo | Developers | **Complete** | Shortcuts to reset progress, pass quizzes, or skip modules. | [ai_chat.py](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/models/ai_chat.py#L197-L210) |
| **OpenAI settings Panel** | Odoo Model | Admin | **Bypassed** | UI setting exists but backend relies on `.env` file instead. | [res_config_settings.py](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/models/res_config_settings.py) |
| **Dynamic Session Titles** | Odoo Model | All Hires | **Missing** | Stated in readme; code actually hardcodes titles. | [ai_chat.py](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/models/ai_chat.py#L343-L347) |
| **Non-Admin Chat Quotas** | Odoo Model | Non-Admins | **Missing** | Stated in readme; no checks exist in model creations. | [ai_chat.py](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/models/ai_chat.py) |
| **IT & HR Syllabus Tracks** | LangGraph | IT/HR Hires | **Missing** | Selection fields exist; graph nodes return fallback messages. | [ai_learning_journey.py](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/models/ai_learning_journey.py#L16-L22) |
