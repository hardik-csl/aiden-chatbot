# Missing & Incomplete Features: CSL AI Onboarding & Sales Training Mentor (Aiden)

This document lists features that are documented in project readmes, planned in architecture outlines, or partially stubbed in code, but are currently missing or incomplete in the codebase.

---

## 1. OpenAI API Settings Integration (Bypassed settings)
- **Status:** Incomplete / Bypassed.
- **Description:** A Settings field `openai_api_key_csl` is defined in `models/res_config_settings.py` and exposed in the Odoo admin settings interface under parameter `odoo_openai.api_key`. However, the main backend connector in `models/ai_chat.py` does not query the Odoo config parameters. Instead, it directly uses `os.environ.get("OPENAI_API_KEY")` loaded from the local `.env` file.
- **Impact:** The settings panel in Odoo is non-functional; changing the API key there does not affect the AI model.

---

## 2. Dynamic 3-Word Title Generation
- **Status:** Missing.
- **Description:** The `README.md` states that the module features *"Auto-generated 3-word conversation title for new chats"* using `gpt-4o-mini`. However, in `models/ai_chat.py` (lines 343-347), the session name is hardcoded based on the onboarding step:
  ```python
  if session.name == "New Conversation":
      if initial_state["current_step"] == "end":
          session.sudo().name = "CSL Sales Training"
      else:
          session.sudo().name = "CSL Onboarding"
  ```
- **Impact:** All chats for all users end up named either "CSL Onboarding" or "CSL Sales Training", making session history difficult to distinguish.

---

## 3. Non-Admin Chat Creation Limits
- **Status:** Missing.
- **Description:** The `README.md` outlines a security/quota rule: *"Non-admin chat creation limit (max 3 active chats)"*. There is currently no check inside `models/ai_chat.py` or `static/src/components/ai_chat_view.js` to restrict the number of active sessions a non-admin user can create.
- **Impact:** Users can create an infinite number of chat sessions, consuming server resources and database storage.

---

## 4. Alternate Training Tracks (IT Support & HR General)
- **Status:** Stubbed but Incomplete.
- **Description:** The model `ai.learning.journey` contains Selection options for `it_support` (IT - Support Tech) and `hr_general` (HR - General Onboarding). However, if a user belongs to these departments, the `assistant_agent` in `mentor_brain/graph.py` responds with:
  ```python
  "You are in Q&A mode. The specific training module for your department is currently under development."
  ```
  The lesson plan contents, ingestion pipelines, and vector databases for these tracks have not been built.
- **Impact:** Aiden only supports training for Sales department reps; other departments are locked out of training.

---

## 5. Security & Access Control Hardening
- **Status:** Incomplete.
- **Description:** During development, `.sudo()` was added across database queries to bypass access restrictions (documented in `PRODUCTION_HANDOFF.md` section 3). Additionally, the LiveKit voice agent (`csl_aiden_voice/agent.py`) has Odoo login credentials and a database name hardcoded directly in the python script.
- **Impact:** High security vulnerability. Exposing Odoo credentials in git commits violates production deployment standards. Running database reads via `sudo()` can bypass Odoo security boundaries.
