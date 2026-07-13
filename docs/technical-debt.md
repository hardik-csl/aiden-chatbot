# Technical Debt & Vulnerabilities: CSL AI Onboarding & Sales Training Mentor (Aiden)

This document catalogs technical debt, architectural discrepancies, and security vulnerabilities identified in the codebase.

---

## 1. High-Risk Security Concerns

### A. Hardcoded Odoo Connection Credentials
- **Location:** [csl_aiden_voice/agent.py (Lines 13-18)](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/csl_aiden_voice/agent.py#L13-L18)
- **Debt:** The voice agent worker script hardcodes the Odoo URL, database name, and username/password credentials of a system user directly into the source code:
  ```python
  ODOO_URL = 'https://cslforce.com/'
  ODOO_DB = 'cslforce_live'
  ODOO_USER = 'ram@cloudsciencelabs.com'
  ODOO_PASS = 'Secure@089'
  ```
- **Risk:** High. Committed credentials in source control present a major leak threat. If these credentials change, the voice agent service will crash immediately.

### B. Excessive Sudo Database Access
- **Location:** [models/ai_chat.py](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/models/ai_chat.py) and [controllers/main.py](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/controllers/main.py)
- **Debt:** Sudo bypasses (`.sudo()`) are utilized to retrieve or update onboarding tracks and write message logs. 
- **Risk:** Medium. While convenient during local sandbox testing, using `sudo()` in production bypasses Odoo's built-in row-level security and ACL checks, opening paths for privilege escalation.

---

## 2. Configuration & Parameter Misalignments

### A. Bypassed Settings Panel (OpenAI API Key)
- **Location:** [models/ai_chat.py (Line 168)](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/models/ai_chat.py#L168)
- **Debt:** Odoo configuration setting parameter `odoo_openai.api_key` is registered in `res.config.settings` for administrative credential configuration. However, the system completely ignores the database parameter and reads the key directly from system environment variables:
  ```python
  openai_client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))
  ```
- **Impact:** Changing the API Key in Odoo settings has no effect on model connections.

---

## 3. Unused & Redundant Code

### A. Unused HTTP Stream Route
- **Location:** [controllers/main.py](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/controllers/main.py)
- **Debt:** The controller exposes the `/api/ai/stream` HTTP POST endpoint, which streams words over plain text connections. However, both the voice agent (`agent.py` uses XML-RPC) and the OWL frontend client (`ai_chat_view.js` calls ORM methods via JSON-RPC) completely bypass this HTTP route.
- **Impact:** Redundant endpoint that increases the attack surface of the Odoo server.

---

## 4. Documentation & Feature Discrepancies

### A. LLM Model Discrepancy
- **Location:** [mentor_brain/graph.py (Lines 35-54)](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/mentor_brain/graph.py#L35-L54)
- **Debt:** [CSL_Project_History.md](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/mentor_brain/CSL_Project_History.md) states that Aiden has transitioned to Google AI Studio (Gemini 1.5 Flash). However, in the actual graph compiler, ChatGroq and ChatGoogleGenerativeAI imports are commented out, and ChatOpenAI (`gpt-4o-mini`) is hardcoded for both general interactions and roleplay.
- **Impact:** Misalignment between architecture docs and actual codebase implementations.

### B. Title Generation Discrepancy
- **Location:** [models/ai_chat.py (Lines 343-347)](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/models/ai_chat.py#L343-L347)
- **Debt:** The README lists auto-generated 3-word titles as a module feature. However, the python code actually hardcodes the session titles to `"CSL Onboarding"` or `"CSL Sales Training"`.

---

## 5. Maintenance Debt

### A. Missing Test Coverage
- **Debt:** The custom addon folder contains no unit tests (`tests/` subdirectory is missing). There are no Python test classes to validate LangGraph compilation, routing logic, or Odoo message logging.
- **Impact:** Regression testing is impossible, increasing the risk of bugs during upgrades.
