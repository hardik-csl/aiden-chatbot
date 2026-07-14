# Agent Handover: CSL AI Onboarding & Sales Training Mentor (Aiden)

This document serves as a guide for the next developer or AI agent taking over development of the Aiden system.

---

## 1. Project Status Overview
The core functionality of Aiden is fully implemented and operational:
- **HR Onboarding** walks users through general orientation.
- **Sales LMS** teaches the syllabus module-by-module.
- **MCQ quizzes** generate and grade questions dynamically.
- **WebRTC Voice Roleplays** execute interactive phone simulation calls.
- **Security Hardening and configuration cleanups** are outstanding (listed in [technical-debt.md](file:///home/abc/odoo-dev/odoo/custom_addons/odoo_openai_chat/docs/technical-debt.md)).

You are currently working on branch **`docs/project-discovery`** inside the `custom_addons/odoo_openai_chat` repository.

---

## 2. Setting Up the Environment

### A. Python Environment & System Packages
Ensure `ffmpeg` is installed on your operating system (needed for LiveKit audio conversions) and install Python dependencies:
```bash
sudo apt-get install ffmpeg
pip install -r requirements.txt
```

### B. Building the Knowledge Bases
Before running the AI, you must populate the vector databases. Admins can now use the Knowledge Base upload wizard in Odoo to upload supported files, which stores metadata, validates the file type, and triggers ingestion automatically. The upload wizard accepts multiple files at once and reports progress and errors. Uploaded documents can also be deleted from the list view or form, which removes the stored file, rebuilds the Chroma index from the remaining documents, and deletes the metadata record.

For manual ingestion, run the scripts from the `mentor_brain` directory:
```bash
cd custom_addons/odoo_openai_chat/mentor_brain
python3 ingest.py
python3 ingest_sales.py
```
This generates the binary files in `mentor_brain/chroma_db` and `mentor_brain/chroma_db_sales`.

### C. Running Odoo 17
Start the Odoo server. Make sure your Odoo configuration points to the custom addons directory containing `odoo_openai_chat` and the dependencies are loaded:
```bash
python3 odoo-bin -c odoo.conf -d cslforce_live
```

### D. Starting the LiveKit Agent
Navigate to the voice agent directory, configure environment variables in `csl_aiden_voice/.env`, activate the virtual environment, and run:
```bash
cd custom_addons/odoo_openai_chat/csl_aiden_voice
source venv/bin/activate
python3 agent.py dev
```

---

## 3. Testing Shortcuts (Cheat Codes)
When conversing with Aiden in either text or voice mode, use these commands to bypass sequence progression:
- **/reset:** Wipes your HR onboarding record, starting orientation over.
- **/reset_sales:** Wipes your sales LMS record, starting the syllabus over.
- **/skip:** Skips lessons in the active module and jumps to the next one.
- **/pass:** Instantly scores 100% on the active MCQ quiz and advances your module.
- **/sim:** Bypasses all lessons and quizzes, teleporting you directly to the Live Roleplay scenario.
- **/practice:** Restarts the Live Roleplay simulation after you have graduated.
- **/endcall:** Types in the chat to end the live voice call and receive your Sales Manager grading report.

---

## 4. Key Areas to Debug & Maintain
- **VAD Concurrency Locks:** Managed in `models/ai_chat.py` via `_USER_LOCKS`. If voice calls generate duplicate responses, inspect the lock acquisition timer and checkout timeout limits.
- **Intent Router Classification:** Located in `mentor_brain/graph.py` under `route_intent_node` and structured schema `IntentRouter`. If chats route incorrectly (e.g. proceeding with a lesson instead of answering a question), adjust the intent description fields.
- **MCQ Quiz Grading Boundaries:** Located in `mentor_brain/graph.py` under `sales_quiz_agent`. If grading fails or behaves non-deterministically, inspect the message history traversal loop, which reads backwards to find the taught lessons.
- **XML-RPC Agent Calls:** Located in `csl_aiden_voice/agent.py`. Used for communications between the LiveKit agent and Odoo.
