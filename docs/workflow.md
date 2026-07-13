# Workflows: CSL AI Onboarding & Sales Training Mentor (Aiden)

This document describes the step-by-step conversational workflows, progression paths, and exception handling for both the HR Onboarding and Sales LMS modules.

---

## 1. HR Onboarding Workflow (Orientation Phase)
The first phase of any new employee's journey is general HR orientation. The system steps through a strict progression stored in the Odoo model `ai.user.journey`.

```mermaid
stateDiagram-v2
    [*] --> Greet
    Greet --> Company_Info : user says 'ready'
    Company_Info --> Policies : user says 'ready'
    Policies --> Portal_Setup : user says 'ready'
    Portal_Setup --> Daily_Tasks : user says 'ready'
    Daily_Tasks --> End_Onboarding : user says 'ready'
    End_Onboarding --> Sales_Syllabus : 'Start Training' (Sales Track)
    End_Onboarding --> Post_Onboarding_Assistant : (Non-Sales Track)
```

### Onboarding Steps:
1. **Greet (`greet`):** Welcomes the new hire and explains Aiden's role.
2. **Company Info (`company`):** Delivers a high-level overview of CSL (values, client sectors, leadership, location hubs).
3. **Policies (`policies`):** Fetches the employee handbook rules from the HR ChromaDB and summarizes:
   - Leave & Maternity Policy
   - Anti-Discrimination & POSH (Internal Complaints Committee)
   - Attendance (office timings)
   - Code of Conduct (professionalism)
   - Assets & Equipment protection
4. **Portal Setup (`portal`):** Walks the employee through logging into `https://cslforce.com/`, accessing their hub, and completing their personal profile details.
5. **Daily Tasks (`tasks`):** Explains administrative routines:
   - Check-in/Check-out tiles on Odoo.
   - Adding time lines on the timesheets dashboard.
   - Logging daily progress and next-day plans.
   - Standard 30-minute break guidelines.
6. **End (`end`):** Triggers graduation from HR onboarding. If the employee is in the Sales track, it prompts them to say *"Start Training"* to enter the LMS.

---

## 2. Q&A Interceptions (The Pause Pattern)
During any onboarding step, the employee might ask a custom question (e.g. *"What is the leave policy for maternity?"* or *"Who is the CEO?"*). 

- **Detection:** The structured `route_intent_node` flags the message as an `ask_question`.
- **Handling:** It routes the query to the `qa_node`. This node queries the HR ChromaDB using the `get_smart_pool_context` retriever.
- **Return:** Aiden answers the question conversationally but **does not advance the onboarding step**. The onboarding state remains paused at its current checkpoint.
- **Resumption:** When the user replies with a confirmation of readiness (e.g. *"Okay, ready"* or *"Yes"*), the router flags it as `continue_module` and routes them back to the active onboarding card.

---

## 3. Sales LMS Syllabus Workflow
When a Sales track user finishes onboarding and requests to start training, they enter the state-guided Sales Curriculum:

```mermaid
stateDiagram-v2
    [*] --> Track_Selection : Module 1.1
    Track_Selection --> Module_1_2 : select track (Odoo/Salesforce)
    Module_1_2 --> Quiz_1_2 : lesson parts complete
    Quiz_1_2 --> Module_1_3 : Score = 100%
    Quiz_1_2 --> Quiz_1_2 : Score < 100% (Retake)
    Module_1_3 --> Quiz_1_3
    Quiz_1_3 --> Module_1_4 : Score = 100%
    Module_1_4 --> Quiz_1_4
    Quiz_1_4 --> Module_1_5 : Score = 100%
    Module_1_5 --> Quiz_1_5
    Quiz_1_5 --> Phase_2_3_Modules
    Phase_2_3_Modules --> Module_4_1_Roleplay : completed Phase 3
    Module_4_1_Roleplay --> Graduation : '/endcall' + passing score
    Graduation --> Practice_Mode : '/practice'
```

### A. Track Selection (Module 1.1)
If the user's Odoo employee department is unassigned, Aiden asks whether they are on the **Odoo track** or the **Salesforce track**. Once confirmed, Aiden saves this track to the `department_track` field in Odoo.

### B. Lesson Teaching Engine (Modules 1.2 to 3.3)
Each module contains a series of lessons defined in the `LESSON_PLANS` dictionary in `mentor_brain/graph.py`.
- **Progression:** The lessons are loaded step-by-step using the `sales_part` integer.
- **Delivery:** Each step fetches curriculum documents from the Sales ChromaDB and writes a detailed lesson on the topic.
- **Interceptions:** If the user asks a question, the lesson is paused, the sales knowledge base is queried, and Aiden replies without incrementing `sales_part`. Once the user says "ready", the next lesson chunk is served.

### C. MCQ Quizzing & Grading
Once all parts of a module are taught, the user must take a 5-question multiple choice test.
1. **Objection Interception:** If the user tries to skip the test (e.g. *"I'm a senior rep, can I skip?"*), Aiden recognizes their experience but explains the internal workflow check is mandatory.
2. **Question Generation:** Aiden reviews the chat log of the current session to find exactly what details were taught. He dynamically creates 5 unique questions with choices A, B, C, and D, and omits the correct answers.
3. **Grading:** The user submits answers (e.g. `1A, 2B, 3C, 4D, 5A`). Aiden grades them strictly against the taught text.
   - **Score = 100% (5/5):** Aiden outputs `"PASSED. Moving to next module."` and updates Odoo to advance the user's `sales_module`.
   - **Score < 100%:** Aiden details which questions were incorrect (with explanations) and outputs `"FAILED. Type 'retake' to try again."`. The user remains locked in the module until they pass.

---

## 4. Phase 4: Live Roleplay Simulator
The capstone module (`4.1`) is a live sales simulation.

1. **Briefing:** Aiden presents the scenario:
   - **Odoo Track:** Prospect is Rahul Pandey (CTO of Altus Tech, Dubai). ALTUS uses disjointed software for POS, accounting, and inventory.
   - **Salesforce Track:** Prospect is Sarah Jenkins (VP of Sales at FinServe NY). FinServe uses HubSpot but complains about lacking enterprise reporting.
2. **Real-time Call:** Once the user says "ready", the LiveKit connection activates. Aiden roleplays as the prospect. He speaks brief, guarded responses and throws standard sales objections (e.g. *"We don't have the budget"* or *"I'm too busy to migrate"*).
3. **The `/endcall` Command:** When the user feels they have gathered enough details and pushed for a meeting, they type `/endcall`.
4. **Evaluation:** Aiden drops the prospect persona, becomes the Sales Manager, and evaluates the call transcript against BANT principles:
   - *Strengths:* Highlighted questions, tone, and positioning.
   - *Weaknesses:* Objection handling failures or missed qualification queries.
5. **Graduation:** Aiden graduates the user, changing their module state in Odoo to `graduated`. They can loop back to warm up before real calls by typing `/practice`.
