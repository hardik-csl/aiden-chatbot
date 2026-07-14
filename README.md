# OpenAI Chat - ChatGPT Style (Odoo 17)

An Odoo 17 backend module that provides a full-screen AI chat interface with conversation history, project-aware context, and OpenAI integration.

## Module Metadata

- Name: `OpenAI Chat - ChatGPT Style`
- Technical Name: `csl_llm_module`
- Version: `17.0.1.0.0`
- Category: `Productivity`
- License: `LGPL-3`
- Author: `Mohd Sohail`
- Dependencies: `base`, `web`, `project`
- Python Dependency: `openai`

## Features

- Full-screen chat UI (ChatGPT-style) in Odoo backend.
- Per-user chat sessions and messages.
- Admin and employee role separation via Odoo security groups.
- Admins can upload multiple knowledge base documents through a dedicated wizard, track upload progress, store metadata, trigger automatic ingestion, and delete documents with embeddings removed from the knowledge base.
- Employees can chat and view only their own sessions.
- Auto-generated 3-word conversation title for new chats.
- Markdown rendering for assistant responses.
- Project context selector per chat session.
- AI responses enriched with:
  - Project name and goal/description.
  - Shared recent team messages from other sessions in the same project.
- Session cleanup for empty chats older than 1 hour.
- Non-admin chat creation limit (max 3 active chats).
- Delete conversation support from sidebar.

## Installation

1. Install Python dependency:
```bash
pip install openai
```
2. Place this module in your Odoo custom addons path.
3. Restart Odoo server.
4. Update apps list.
5. Install app: `OpenAI Chat - ChatGPT Style`.

## Configuration

1. Go to `Settings`.
2. Open `OpenAI Chat` section.
3. Set `OpenAI API Key`.
   - Stored in system parameter: `odoo_openai.api_key`
4. For local voice and XML-RPC integrations, configure the environment variables used by the shared config helper in [config.py](config.py):
   - `ODOO_URL`, `ODOO_DB`, `ODOO_USER`, `ODOO_PASS`
   - `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`, `LIVEKIT_URL`
   - `OPENAI_API_KEY`

## Refactor Notes

Recent cleanup work focused on preserving behavior while reducing duplication:
- shared configuration helpers now centralize environment-driven defaults;
- repeated department/journey resolution logic in the chat model was consolidated into small helper methods;
- the voice agent now consumes the same Odoo defaults as the backend module.

## Usage

1. Open menu: `OpenAI` -> `Chat`.
2. Employees can create a new chat and continue conversations tied to their own sessions.
3. Admins can also open `Knowledge Base` to upload multiple documents, review metadata, re-ingest content, and remove uploaded files safely.
4. Optionally select a project from `Select Project Context`.
5. Send prompts and continue the conversation.
6. Use sidebar to switch or delete conversations.

## Security and Access

- Employees access the chat experience through the `Employee` Odoo group and only see their own chat sessions and messages.
- Admins access the same chat experience plus the `Knowledge Base` menu through the `Admin` Odoo group.
- Knowledge document access is enforced through Odoo model access rules and record rules rather than hardcoded role checks.
- Team context enrichment intentionally reads limited project-linked messages via `sudo()` in backend logic.

## Technical Notes

- OpenAI models currently used:
  - `gpt-4o-mini` (title generation)
  - `gpt-4o` (main response)
- Frontend assets are loaded under `web.assets_backend`.
- Main models:
  - `ai.chat.session`
  - `ai.chat.message`

## Included Data Files

- `security/ir.model.access.csv`
- `security/ai_chat_security.xml`
- `views/res_config_settings_views.xml`
- `views/ai_chat_menus.xml`
