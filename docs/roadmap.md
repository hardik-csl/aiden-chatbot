# Project Roadmap: CSL AI Onboarding & Sales Training Mentor (Aiden)

This document details the prioritized roadmap of features and security patches required to move Aiden from development to production.

---

## Phase 1: Security Hardening & Settings Alignment (Immediate Priorities)
The focus of this phase is remediating severe security risks and aligning configuration settings with Odoo standards:
1. **API Key Settings Integration:**
   - Modify `models/ai_chat.py` and `mentor_brain/graph.py` to retrieve the OpenAI API Key from Odoo's database configuration (`odoo_openai.api_key` system parameter) using `self.env['ir.config_parameter'].sudo().get_param('odoo_openai.api_key')` with a fallback to the `.env` file.
2. **Secure LiveKit Agent Credentials:**
   - Remove hardcoded Odoo connection credentials (`ODOO_URL`, `ODOO_DB`, `ODOO_USER`, `ODOO_PASS`) from `csl_aiden_voice/agent.py`.
   - Update the script to load them via system environment variables (`.env`) or fetch them securely from an Odoo endpoint.
3. **ACL Group Remediation:**
   - Define a dedicated security group `group_ai_chat_user` in `security/ai_chat_security.xml`.
   - Replace standard base user access permissions in `security/ir.model.access.csv` with this specific group.
   - Clean up `.sudo()` queries in `models/ai_chat.py` and `controllers/main.py`, replacing them with proper record actions run under the user's active session.

---

## Phase 2: Dynamic Core Features (Short-Term Improvements)
This phase addresses feature gaps listed in the functional specifications:
1. **Dynamic Session Titles:**
   - Implement a post-greeting process inside `models/ai_chat.py` that passes the user's first prompt to a lightweight LLM task to generate a 3-word summary (e.g. *"Leave policy queries"* or *"Odoo Sales Intro"*) and saves it as the session title.
2. **Non-Admin Creation Quotas:**
   - Add a check inside `ai.chat.session`'s `create` method to count the user's active, non-empty sessions.
   - Restrict non-admin users to a maximum of 3 active chats, prompting them to delete older conversations if the quota is exceeded.
3. **Department Detection Polish:**
   - Polish the dynamic employee department lookup in `action_get_dynamic_greeting` and `action_get_ai_response_voice`.
   - Ensure the training track transitions seamlessly from "unassigned" to Odoo/Salesforce tracks when matching Odoo HR Employee records.

---

## Phase 3: Track Expansion & LMS Scope (Long-Term Goals)
Expanding the onboarding application to cover all departments within CSL:
1. **IT Support & HR General Tracks:**
   - Build lesson plan templates and folder directories under `sales_data/` for IT support technicians and HR generalists.
   - Author files containing system maintenance scripts, troubleshooting logs, and HR payroll routines.
2. **Ingester Upgrades:**
   - Modify `ingest_sales.py` to support multi-department ingests, dynamically tag documents for IT Support or HR Generalist tracks, and build the respective index files.
3. **Advanced Simulations:**
   - Introduce new roleplay simulation scenarios for IT support tickets (e.g. handling a server crash) and HR policy questions.
