# Next Tasks: CSL AI Onboarding & Sales Training Mentor (Aiden)

This document outlines the step-by-step implementation tasks prioritized for the next developer or agent taking over development.

---

## Task 1: API Settings Parameter Integration
- **Objective:** Enable configuration of the OpenAI API Key from Odoo Settings rather than relying on local `.env` files.
- **Implementation Steps:**
  1. Open [models/ai_chat.py](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/models/ai_chat.py).
  2. Locate the OpenAI client instantiation at line 168.
  3. Modify the instantiation to query Odoo's system parameter database first:
     ```python
     api_key = self.env['ir.config_parameter'].sudo().get_param('odoo_openai.api_key')
     if not api_key:
         api_key = os.environ.get("OPENAI_API_KEY")
     openai_client = OpenAI(api_key=api_key)
     ```
  4. Ensure `api_key` is also passed or loaded dynamically in the LangGraph graph configuration in [mentor_brain/graph.py](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/mentor_brain/graph.py).

---

## Task 2: Remediate Hardcoded Credentials in Voice Agent
- **Objective:** Secure Odoo connection details for the LiveKit worker.
- **Implementation Steps:**
  1. Open [csl_aiden_voice/agent.py](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/csl_aiden_voice/agent.py).
  2. Locate hardcoded variables at lines 13-18.
  3. Replace them with environment variable readers:
     ```python
     ODOO_URL = os.environ.get('ODOO_URL', 'http://localhost:8069')
     ODOO_DB = os.environ.get('ODOO_DB', 'cslforce_live')
     ODOO_USER = os.environ.get('ODOO_USER', 'aiden@csl.com')
     ODOO_PASS = os.environ.get('ODOO_PASS', 'SecurePassword')
     ```
  4. Add corresponding environment variables inside `csl_aiden_voice/.env` (which is excluded from Git).

---

## Task 3: Implement Non-Admin Session Quotas
- **Objective:** Enforce the limit of 3 active chats per non-admin user.
- **Implementation Steps:**
  1. Open [models/ai_chat.py](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/models/ai_chat.py).
  2. Inherit/override the `create` method of class `AIChatSession`:
     ```python
     @api.model_create_multi
     def create(self, vals_list):
         # Check if active user is an admin
         if not self.env.user.has_group('base.group_system'):
             active_sessions = self.search([
                 ('user_id', '=', self.env.user.id),
                 ('message_ids', '!=', False) # sessions with messages
             ])
             if len(active_sessions) >= 3:
                 raise ValidationError(_("You have reached your limit of 3 active conversations. Please delete an old chat from the sidebar before creating a new one."))
         return super(AIChatSession, self).create(vals_list)
     ```
  3. Import Odoo ValidationError: `from odoo.exceptions import ValidationError`.

---

## Task 4: Implement Dynamic 3-Word Title Generation
- **Objective:** Replace hardcoded titles with AI-generated summaries.
- **Implementation Steps:**
  1. Inside `action_get_ai_response_voice` in [models/ai_chat.py](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/models/ai_chat.py), check if this is the first user interaction.
  2. If the session name is still `"New Conversation"`, invoke a quick completion call using the OpenAI client:
     ```python
     # Generate a 3-word title
     title_response = openai_client.chat.completions.create(
         model="gpt-4o-mini",
         messages=[
             {"role": "system", "content": "Summarize the user prompt into exactly 3 words. Do not use punctuation or quotes."},
             {"role": "user", "content": user_message_str}
         ],
         max_tokens=10
     )
     session.sudo().name = title_response.choices[0].message.content.strip()
     ```
