import logging
import os

try:
    from ..config import load_project_env
except ImportError:  # pragma: no cover - allows direct top-level imports in tests/scripts
    from config import load_project_env

# 1. Load repo env files BEFORE importing LangChain/LangGraph settings
load_project_env()

from typing import Annotated, Any, TypedDict
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage, BaseMessage
from langgraph.graph import StateGraph, END
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .state import OnboardingState
from .embeddings import get_embeddings
from .vector_store import LocalVectorStore
try:
    from ..services.llm_service import generate_response
except ImportError:  # pragma: no cover - allows direct top-level imports in tests/scripts
    from services.llm_service import generate_response

_logger = logging.getLogger(__name__)


# ==========================================
# 1. CONNECT TO CHROMADB (DUAL BRAIN)
# ==========================================
current_dir = os.path.dirname(os.path.abspath(__file__))
embeddings = get_embeddings()

# HR Brain
db_path = os.path.join(current_dir, "chroma_db")
vector_db = LocalVectorStore(persist_directory=db_path, embedding_function=embeddings)

# Sales Brain
sales_db_path = os.path.join(current_dir, "chroma_db_sales")
vector_db_sales = LocalVectorStore(persist_directory=sales_db_path, embedding_function=embeddings)
 
# NEW: Dynamic Department DB Mapping (Extensible)
DEPT_DB_MAP = {
    "sales_odoo": vector_db_sales,
    "sales_sfdc": vector_db_sales,
    # "it_support": it_db, # Easily add more here
}


def get_smart_pool_context(query: str, state: OnboardingState) -> str:
    """
    Smart Pool Multi-DB Retriever:
    1. Queries HR DB (Base)
    2. Queries Department DB (Dynamic)
    3. Merges & Sorts by similarity score (Chroma distance)
    4. Deduplicates and returns Top 3 overall chunks
    """
    track = state.get("department_track", "unassigned")
    dept_db = DEPT_DB_MAP.get(track)
    
    # Pool to store (Document, score) tuples
    pool = []
    
    # 1. Search HR DB (Base)
    hr_results = vector_db.similarity_search_with_score(query, k=3)
    pool.extend(hr_results)
    
    # 2. Search Dept DB (if exists)
    if dept_db:
        search_kwargs = {"k": 3}
        # Apply track filter if using the shared Sales DB to prevent cross-track noise
        if dept_db == vector_db_sales:
            track_clean = track.replace("sales_", "")
            search_kwargs["filter"] = {"track": {"$in": [track_clean, "general"]}}
        
        dept_results = dept_db.similarity_search_with_score(query, **search_kwargs)
        pool.extend(dept_results)
        
    # 3. Merge & Sort (Lower distance = more relevant in Chroma)
    pool.sort(key=lambda x: x[1])
    
    # 4. Deduplicate and Final Cut (Top 3)
    seen_content = set()
    final_docs = []
    for doc, score in pool:
        # Simple deduplication by content
        if doc.page_content not in seen_content:
            final_docs.append(doc)
            seen_content.add(doc.page_content)
        if len(final_docs) >= 3:
            break
            
    return "\n\n".join([doc.page_content for doc in final_docs])



def get_rag_context(query: str) -> str:
    docs = vector_db.similarity_search(query, k=4)
    return "\n".join([doc.page_content for doc in docs])


def get_sales_context(query: str, track: str, doc_type: str = "teaching") -> str:
    track_clean = track.replace("sales_", "")
    # Robust ChromaDB Syntax
    filter_dict = {
        "$and": [
            {"track": {"$in": [track_clean, "general"]}},
            {"type": {"$eq": doc_type}}
        ]
    }
    docs = vector_db_sales.similarity_search(query, k=10, filter=filter_dict)
    return "\n".join([doc.page_content for doc in docs])


# ==========================================
# 2.5 UTILITY: SLIDING WINDOW (TOKEN PROTECTION)
# ==========================================

def trim_history(messages: list[BaseMessage], limit: int = 10) -> list[BaseMessage]:
    """
    Slices the last 'limit' messages to prevent context window crashes.
    Ensures that ONLY Human/AI messages are sliced, but System messages 
    are handled separately by the nodes themselves.
    """
    # Filter to get only the recent Human and AI messages
    # We ignore SystemMessages in the history because each node 
    # provides its own fresh, high-priority SystemMessage.
    clean_history = [m for m in messages if isinstance(m, (HumanMessage, AIMessage))]
    return clean_history[-limit:]


# ==========================================
# 3. THE ORIGINAL AI AGENTS (100% UNTOUCHED)
# ==========================================

def greet_agent(state: OnboardingState):
    emp_name = state.get("employee_name", "there")
    response_text = f"Hello {emp_name}! [VERSION 5.0] Welcome to CSL. I am your AI Onboarding Mentor, and I am absolutely thrilled to guide you through your first steps with us.\n\nAre you ready to learn a little bit about our company?"
    return {"messages": [AIMessage(content=response_text)], "current_step": "greet"}

def company_agent(state: OnboardingState):
    response_text = """**Welcome to Cloud Science Labs (CSL).** You have joined an extraordinary organization.

Here is a glimpse into who we are and the impact we make:

- **Our Identity:** We are a premier, globally recognized technology and consulting firm. Our core mission is to bridge the gap between complex enterprise challenges and elegant, innovative solutions.
- **Our Expertise:** We specialize in delivering cutting-edge IT services, robust Cloud computing architectures, and end-to-end digital transformation strategies that turn traditional businesses into agile, future-ready enterprises.
- **Industries We Elevate:** We proudly partner with a highly diverse and prestigious clientele, delivering high-impact solutions across major global sectors, particularly in Technology, Healthcare, and Finance.
- **Our Leadership:** Our culture of continuous learning, relentless innovation, and uncompromising client success is driven by the visionary leadership of our CEO, Badan Singh Pundeer.
- **Our Global Footprint:** While our impact is felt worldwide, our dynamic, state-of-the-art innovation hubs are strategically located in Nagpur, Noida, and other key global regions.

You are stepping into a culture of excellence. Shall we move on to the company policies?"""
    return {"messages": [AIMessage(content=response_text)], "current_step": "company"}


def policy_agent(state: OnboardingState):
    context = get_rag_context("Employee HR Policies Leave Attendance POSH Code of Conduct Assets")
    system_prompt = SystemMessage(content=f"""
    Extract ONLY specific, detailed facts from this CONTEXT: {context}

    CRITICAL RULES:
    - DO NOT acknowledge the user's previous message.
    - DO NOT summarize everything or talk about core values. 
    - ONLY extract the requested facts.
    - Keep the bullet points highly professional.

    FORMAT EXACTLY LIKE THIS:
    **1. Leave Policy**
    - [Extract 2-3 specific rules about Earned Leaves or Maternity]

    **2. Anti-Discrimination & POSH**
    - [Extract 2-3 specific rules about harassment or the ICC committee]

    **3. Attendance**
    - [Extract 2-3 specific rules about office timings and marking attendance]

    **4. Code of Conduct**
    - [Extract 2-3 specific rules about ethics and professionalism]

    **5. Assets & Equipment**
    - [Extract 2-3 specific rules about taking care of company property and reporting damage]
    """)
    history = trim_history(state.get("messages", []))
    response = generate_response([system_prompt] + history)
    final_text = response.content + "\n\nShall we move on to setting up your portal?"
    return {"messages": [AIMessage(content=final_text)], "current_step": "policies"}


def portal_agent(state: OnboardingState):
    response_text = """Now it is time to get you securely integrated into our internal systems. The CSLForce portal is your central operational hub for everything from HR tasks to project management.

Please follow these exact steps to complete your profile setup:
1. **Access the Portal:** Navigate to our official employee portal at **https://cslforce.com/**
2. **Secure Login:** Use your official CSL company email ID and the initial password provided to you by the IT department.
3. **Navigate to Your Hub:** Once logged in, locate and click on the **Employee** section on your main dashboard.
4. **Complete Your Profile:** Carefully fill out all of your **Personal Information** (including emergency contacts and basic details), review it for absolute accuracy, and click **Save**.

*Note: It is vital that your profile is 100% complete during your first week.*

Shall we move on to your daily tasks?"""
    return {"messages": [AIMessage(content=response_text)], "current_step": "portal"}


def tasks_agent(state: OnboardingState):
    response_text = """Let's cover your daily operational routine. It is critical that you follow these steps every day to ensure smooth operations:

**1. Daily Login & Logout (Crucial)**
- The moment you arrive at the office, you MUST log into the CSLforce website.
- Click the "check in" tile on the dashboard to register your attendance. A green dot on the top taskbar indicates you are successfully logged in.
- You must always remember to log out when leaving the office.

**2. Daily Entries Update/Status Update**
- Navigate to the dashboard and click the "My Task" tile.
- Select your assigned task, click on the "Timesheet" field, and click "add line".
- Accurately fill in the date, task description, and exact hours worked. This is mandatory for tracking project progress.

**3. Filling Your Timesheets**
- Navigate to the dashboard and click the " Update Entries" tile.
- **For First-Time Users:** Click the "new" button at the top of the page, then fill out today's progress and tomorrow's plan.
- **For Existing Users:** Click on your name, then enter today's progress and tomorrow's plan.
- Save Your Entry: Once you've filled in the information, click "save daily updates" to record your entry.

**4. Break Timings**
- You are entitled to a **30-minute break**.

Congratulations on completing your basic orientation! You are officially set up. **Do you have any specific questions about timesheets, portals, or anything else we discussed?**"""
    return {"messages": [AIMessage(content=response_text)], "current_step": "tasks"}


def qa_agent(state: OnboardingState):
    user_msg = state["messages"][-1].content
    emp_name = state.get("employee_name", "there")
    # PAUSE BUTTON: Save where the user was in onboarding so we can resume later
    saved_step = state.get("current_step", "greet")
    context = get_smart_pool_context(user_msg, state)
    system_prompt = SystemMessage(content=f"""
    You are Aiden, the CSL AI Onboarding Mentor. Speak like a supportive peer to the user.
    The user's name is {emp_name}. Use their name if available.
    USER QUESTION: "{user_msg}"
    CONTEXT: {context}
    CRITICAL RULES:
    - NEVER say "Based on the context provided."
    - If the answer is in the context, give a friendly, 2-3 sentence answer.
    - If the answer is NOT in the context, say: "That's a great question! I don't have that specific detail in my notes yet, so it's best to check with HR directly."
    - ONLY answer the specific question asked. DO NOT summarize the context, talk about core values, or hallucinate extra information.
    """)
    history = trim_history(state.get("messages", []))
    response = generate_response([system_prompt] + history)
    # Passive node: Return only the message, do not update current_step
    return {"messages": [AIMessage(content=response.content)]}


def end_agent(state: OnboardingState):
    raw_dept = state.get("department_track", "unassigned")
    # Clean up name (e.g., 'sales_odoo' -> 'Sales Odoo')
    dept_name = raw_dept.replace("_", " ").title()
    
    if raw_dept == "unassigned":
        response_text = "Fantastic! You are all set. Welcome once again to the Cloud Science Labs family, and I hope you have a wonderful first day!"
    else:
        response_text = f"Fantastic! You are all set with general onboarding. Welcome once again to the Cloud Science Labs family!\n\n*(Since you are in the **{dept_name}** track, simply say 'Start Training' when you are ready to begin your department-specific syllabus!)*"
        
    return {"messages": [AIMessage(content=response_text)], "current_step": "end"}


def assistant_agent(state: OnboardingState):
    """Step 8: POST-ONBOARDING DAILY ASSISTANT"""
    user_msg = state["messages"][-1].content.lower()
    department = state.get("department_track", "unassigned")
    module = state.get("sales_module", "1.1")
    emp_name = state.get("employee_name", "there")

    # DEV CHEAT: Launch Practice Mode
    if "/practice" in user_msg and module == "graduated":
        return {"messages": [AIMessage(content="Booting up the Simulator...")], "current_step": "end",
                "sales_module": "4.1", "sales_part": 0}

    # SANITIZED FALLBACK: If not Sales, stay in Q&A mode only
    if "sales" not in department.lower():
        return {"messages": [AIMessage(content="You are in Q&A mode. The specific training module for your department is currently under development. How else can I assist you today?")]}

    if user_msg.strip() in ["hi", "hello", "hey"]:
        response_text = f"Hey {emp_name}! 👋 How can I help you today?"
        return {"messages": [AIMessage(content=response_text)]}

    context = get_smart_pool_context(user_msg, state)
    system_prompt = SystemMessage(content=f"""
    You are Aiden, the CSL AI Onboarding Mentor. Speak like a supportive peer to the user.
    The user's name is {emp_name}. Use their name if available.
    CONTEXT: {context}
    NEVER say "Based on the context provided." If the answer is in the context, give a friendly, 2-3 sentence answer using bold headers. If the answer is NOT in the context, say: "That's a great question! I don't have that specific detail in my notes yet, so it's best to check with HR directly."
    End your response by asking if they have any other questions.
    """)

    history = trim_history(state.get("messages", []))
    response = generate_response([system_prompt] + history)

    if "sales" in department and module != "graduated":
        final_text = response.content + "\n\n*(Now, let me know when you're ready to jump back into your Sales Training!)*"
        return {"messages": [AIMessage(content=final_text)]}

    return {"messages": [response]}

# ==========================================
# 4. NEW: THE SALES LMS NODES (LESSON ENGINE)
# ==========================================

LESSON_PLANS = {
    "1.2": [
        "Teach CSL's mission, values, and company numbers (100+ customers, 4.9 CSAT).",
        "Teach the 90-Day Roadmap to Success and the daily/weekly/monthly KPIs."
    ],
    "1.3": [
        "Teach Stage 1 (Sourcing leads) and Stage 2 (Prospecting with the 21-Day sequence).",
        "Teach Stage 3 (BANT Qualification) and what exactly makes an 'Opportunity'.",
        "Teach Stage 4 (Demo & Scoping) and Stage 5 (Validation & Close handoff)."
    ],
    "1.4": [
        "Teach the baseline targets (80 cold calls, 50 emails) and the Golden Rule: 'If it's not logged in CSL Force, it doesn't exist.'"
    ],
    "1.5": [
        "Teach the Competitive Intelligence: Positioning vs SAP/Zoho or Salesforce vs Dynamics.",
        "Teach how to out-pitch competitors like Deloitte and Accenture using CSL's best value."
    ],
    "2.1": [
        "Teach the deep architecture of the product (Odoo's modular nature OR Salesforce's Clouds depending on their track).",
        "Teach the baseline implementation pricing and engagement types (New, Migrate, Custom, AMC/MSP)."
    ],
    "2.2": [
        "Teach the multi-channel Outreach Playbook (Cold calling scripts, Email cadences, LinkedIn strategies)."
    ],
    "2.3": [
        "Teach the specific Real-World Case Studies so they have Proof of Concept to pitch to prospects."
    ],
    "3.1": [
        "Teach Pipeline Segmentation (Hot vs Warm vs Cold) and how to run deep pain-point discovery."
    ],
    "3.2": [
        "Teach the Advanced Objection Handling Matrix (Handling 'Already use competitor', 'No Budget', 'No challenges')."
    ],
    "3.3": [
        "Teach Closing Mechanics, avoiding the 'Silent Proposal', and the Killer Closing Question (Scale of 1-10)."
    ]
}


def sales_teacher_agent(state: OnboardingState):
    """The Master Professor"""
    user_msg = state["messages"][-1].content.lower()
    module = state.get("sales_module", "1.1")
    track = state.get("department_track", "unassigned")
    current_part_index = state.get("sales_part", 0)

    if "/sim" in user_msg.lower():
        state["sales_module"] = "4.1"
        state["sales_part"] = 0
        return {"messages": [AIMessage(content="DEV BYPASS: Booting up the Live Roleplay Simulator...")],
                "sales_module": "4.1", "sales_part": 0, "current_step": "end", "roleplay_mode": True}

    # DEV CHEAT: Module Skipping
    if "/skip" in user_msg.lower():
        next_modules = {"1.1": "1.2", "1.2": "1.3", "1.3": "1.4", "1.4": "1.5", "1.5": "2.1", "2.1": "2.2",
                        "2.2": "2.3", "2.3": "3.1", "3.1": "3.2", "3.2": "3.3", "3.3": "4.1"}
        new_mod = next_modules.get(module, "4.1")
        state["sales_module"] = new_mod
        state["sales_part"] = 0
        return {"messages": [AIMessage(content=f"DEV SKIP: Jumped to Module {new_mod}. What would you like to learn?")],
                "sales_module": new_mod, "sales_part": 0, "current_step": "end"}

    # ==========================================
    # THE FIX: Q&A INTERCEPTION BLOCK
    # ==========================================
    # If the user asks a specific question (instead of just saying 'ready'), pause the lesson and answer it!
    question_triggers = ["?", "what", "how", "why", "explain", "tell me", "can you", "difference", "again"]
    is_question = any(q in user_msg for q in question_triggers) and len(user_msg.split()) > 2

    if is_question and module != "1.1":
        context = get_sales_context(user_msg, track)
        system_prompt = SystemMessage(content=f"""
        You are the CSL Sales Trainer. The user paused the lesson to ask a specific question.

        USER QUESTION: "{state["messages"][-1].content}"
        CONTEXT: {context}

        RULES:
        1. Answer their question clearly and professionally using ONLY the CONTEXT.
        2. DO NOT teach the next lesson yet. 
        """)
        history = trim_history(state.get("messages", []))
        response = generate_response([system_prompt] + history)

        # We return the response WITHOUT incrementing `sales_part`.
        # This acts as a pause button on the syllabus!
        return {"messages": [response], "current_step": "end"}

    # --- MODULE 1.1: TRACK SELECTION & SYLLABUS INTRO ---
    if module == "1.1":
        # REDUNDANCY REMOVAL: Check if track is already set from Odoo department
        if track and "sales" in track:
            selected_track = track
            track_name = "Odoo" if "odoo" in track else "Salesforce"
            
            intro_msg = f"""Excellent. You are enrolled in the **{track_name} Track**. 

Here is a high-level view of your AI-Powered Sales Acceleration Syllabus:
**Phase 1: The Foundation** - CSL Culture, End-to-End Sales Workflow, KPIs, and Battlecards.
**Phase 2: Ecosystem Mastery** - {track_name} Architecture, Pricing, Outreach Playbooks, and Case Studies.
**Phase 3: Consultative Selling** - Pipeline Discovery, Objection Handling, and Closing Mechanics.
**Phase 4: AI Certification** - Live Voice Roleplay Simulator.

**How it works:** We will go module by module. I will teach you the concepts in depth. After each module, you must pass a 5-question MCQ test to move forward.

Let's begin right now with **Module 1.2: CSL Culture & The Revenue Trajectory**. 
*(Type 'ready' to start the first lesson).*"""
            return {"messages": [AIMessage(content=intro_msg)], "current_step": "end",
                    "department_track": selected_track, "sales_module": "1.2", "sales_part": 0}

        # Fallback if unassigned or ambiguous
        if "odoo" in user_msg or "salesforce" in user_msg:
            selected_track = "sales_odoo" if "odoo" in user_msg else "sales_sfdc"
            track_name = "Odoo" if "odoo" in user_msg else "Salesforce"

            intro_msg = f"""Excellent. You are enrolled in the **{track_name} Track**. 

Here is a high-level view of your AI-Powered Sales Acceleration Syllabus:
**Phase 1: The Foundation** - CSL Culture, End-to-End Sales Workflow, KPIs, and Battlecards.
**Phase 2: Ecosystem Mastery** - {track_name} Architecture, Pricing, Outreach Playbooks, and Case Studies.
**Phase 3: Consultative Selling** - Pipeline Discovery, Objection Handling, and Closing Mechanics.
**Phase 4: AI Certification** - Live Voice Roleplay Simulator.

**How it works:** We will go module by module. I will teach you the concepts in depth. After each module, you must pass a 5-question MCQ test to move forward.

Let's begin right now with **Module 1.2: CSL Culture & The Revenue Trajectory**. 
*(Type 'ready' to start the first lesson).*"""
            return {"messages": [AIMessage(content=intro_msg)], "current_step": "end",
                    "department_track": selected_track, "sales_module": "1.2", "sales_part": 0}
        else:
            return {"messages": [AIMessage(
                content="Congratulations on finishing onboarding! Now we will move on to your Sales Training. To personalize your journey, please tell me: **Are you on the Odoo track or the Salesforce track?**")],
                    "current_step": "end"}

    # --- TEACHING THE LESSON PLANS ---
    plan = LESSON_PLANS.get(module, ["Teach the core concepts of this module."])

    if current_part_index >= len(plan):
        return {"messages": [AIMessage(
            content=f"We have covered all the material for Module {module}. Are you ready to take your 5-question MCQ test?")]}

    current_instruction = plan[current_part_index]
    context = get_sales_context(current_instruction, track)

    system_prompt = SystemMessage(content=f"""
    You are the Senior CSL Sales Trainer teaching Module {module}.

    YOUR CURRENT TASK: {current_instruction}

    RULES:
    1. Act like an expert professor. Teach this specific topic DEEPLY and professionally using the CONTEXT.
    2. Write a comprehensive, easy-to-read explanation (use bullet points and bold text where appropriate).
    3. DO NOT ASK ANY FOLLOW-UP QUESTIONS OR QUIZZES. Give them the information to absorb.
    4. End your message exactly with: *"Take your time to review this. Type 'ready' when you want to continue."*

    CONTEXT:
    {context}
    """)
    history = trim_history(state.get("messages", []))
    response = generate_response([system_prompt] + history)

    # Increment the part so the next time they type "ready", the tape recorder plays the next chunk.
    next_part = current_part_index + 1

    return {"messages": [response], "current_step": "end", "sales_part": next_part}

def sales_quiz_agent(state: OnboardingState):
    """The Examiner: Generates and Grades 5-Question MCQs based explicitly on recent chat history"""
    user_msg = state["messages"][-1].content.lower()
    module = state.get("sales_module", "1.1")
    track = state.get("department_track", "sales_odoo")

    # ROBUST FIX: Walk backwards to find the true last AI message.
    # Using [-2] is fragile — if the UI double-posts, [-2] is a user message
    # and the generation condition silently fails, jumping straight to grading.
    last_ai_msg = ""
    if len(state["messages"]) > 1:
        for msg in reversed(state["messages"][:-1]):
            if getattr(msg, 'role', '') in ['ai', 'bot'] or isinstance(msg, AIMessage):
                last_ai_msg = msg.content.lower()
                break

    # ==========================================
    # DEV CHEAT CODE: INSTANTLY PASS THE QUIZ
    # ==========================================
    if "/pass" in user_msg and (
        "are you ready to take your 5-question mcq test" in last_ai_msg or
        "reply with your 5 answers" in last_ai_msg
    ):
        next_modules = {"1.1": "1.2", "1.2": "1.3", "1.3": "1.4", "1.4": "1.5", "1.5": "2.1", "2.1": "2.2",
                        "2.2": "2.3", "2.3": "3.1", "3.1": "3.2", "3.2": "3.3", "3.3": "4.1"}
        new_mod = next_modules.get(module, "4.1")
        bypass_text = f"\n\n**100% Correct! [DEV BYPASS ACTIVATED]** Great job. You have officially passed Module {module}.\n\nLet's begin **Module {new_mod}**. *(Type 'ready' to start)*"
        return {"messages": [AIMessage(content=bypass_text)], "current_step": "end", "sales_module": new_mod,
                "sales_part": 0}

    # ==========================================
    # THE SMART BOUNDARY FILTER
    # ==========================================
    current_module_lessons = []

    # Read the chat history backwards
    for msg in reversed(state["messages"]):
        content = msg.content

        # 1. Stop looking if we hit the beginning of the current module
        if "Let's begin" in content and str(module) in content:
            break

        # 2. Only grab messages that are actual AI teaching lectures
        if getattr(msg, 'role', '') in ['ai', 'bot'] or isinstance(msg, AIMessage):
            if "Take your time to review this" in content:
                # Strip out the "Type ready" part so the AI doesn't get confused
                clean_lesson = content.replace("Take your time to review this. Type 'ready' when you want to continue.",
                                               "").strip()
                current_module_lessons.append(clean_lesson)

    # Flip it back to chronological order
    current_module_lessons.reverse()
    exact_teaching_text = "\n\n".join(current_module_lessons)

    # Safety fallback: If history was wiped, use ChromaDB
    if not exact_teaching_text.strip():
        lesson_topics = "\n".join(LESSON_PLANS.get(module, [f"Module {module}"]))
        exact_teaching_text = get_sales_context(lesson_topics, track)

    # --- STATE 1: GENERATE THE QUIZ ---
    if "are you ready to take your 5-question mcq test" in last_ai_msg or "retake" in user_msg:

        # ==========================================
        # NEW: OBJECTION & PROTEST INTERCEPTOR
        # ==========================================
        positive_words = ["yes", "sure", "ok", "okay", "ready", "yep", "yeah", "bring it", "start", "go",
                              "let's do it"]
        user_agreed = any(word in user_msg for word in positive_words) or "retake" in user_msg

        if not user_agreed:
            # The user is protesting, asking a question, or trying to skip!
            system_prompt = SystemMessage(content=f"""
                You are the strict but professional CSL Examiner. 
                You asked the user if they are ready for their Module {module} test.
                Instead of saying yes, they said: "{state['messages'][-1].content}"

                RULES:
                1. Validate their statement (e.g., if they have 10 years of experience, acknowledge that it's fantastic).
                2. Politely but firmly explain that while their external experience is great, CSL's internal KPIs, culture, and custom workflows are unique and mandatory to learn. No skipping allowed.
                3. Do NOT generate any quiz questions yet.
                4. You MUST end your message with EXACTLY this sentence so the system doesn't break: *"Are you ready to take your 5-question MCQ test?"*
                """)
            history = trim_history(state.get("messages", []))
            response = generate_response([system_prompt] + history)
            return {"messages": [response], "current_step": "end"}

        # ==========================================
        # IF THEY AGREED: GENERATE THE QUIZ
        # ==========================================
        system_prompt = SystemMessage(content=f"""
        You are the strict CSL Examiner. 
        The user just finished Module {module}. 

        Here is EXACTLY what they were taught in this module:
        {exact_teaching_text}

        CRITICAL RULES:
        1. Create exactly 5 Multiple Choice Questions (A, B, C, D) based STRICTLY AND ONLY on the specific details in the text above.
       2. DO NOT ask generic questions. DO NOT repeat questions from previous modules.
     3. YOU MUST NOT INCLUDE THE CORRECT ANSWERS. 
            4. Make the question text **bold**.

            FORMAT EXACTLY LIKE THIS:
            **1. [Insert Question Here]**
            A) [Option]
            B) [Option]
            C) [Option]
            D) [Option]
            """)
        history = trim_history(state.get("messages", []))
        response = generate_response([system_prompt] + history)

        final_text = response.content + "\n\n**Please reply with your 5 answers (for example: 1A, 2B, 3C, 4D, 5A).**"
        return {"messages": [AIMessage(content=final_text)], "current_step": "end"}


    # --- STATE 2: GRADE THE QUIZ ---
    else:
        system_prompt = SystemMessage(content=f"""
        You are the ruthless CSL Examiner. Grade the user's 5 answers against this CONTEXT: 
        {exact_teaching_text}

        CRITICAL RULES:
        1. DO NOT output your internal thought process. DO NOT write "Let's evaluate".
        2. Be extremely accurate. If their letter does not match the fact in the context, mark it Incorrect.
        3. Only explain the answer IF it is Incorrect.

        FORMAT EXACTLY LIKE THIS:
        **Q1:** Correct
        **Q2:** Incorrect. The correct answer is [Letter] because [Brief explanation].
        **Q3:** Correct
        **Q4:** Correct
        **Q5:** Incorrect. The correct answer is [Letter] because [Brief explanation].

        FINAL DECISION:
        - If they got ALL 5 Correct, write EXACTLY: "PASSED. Moving to next module." at the very bottom.
        - If they got ANY wrong, write EXACTLY: "FAILED. Type 'retake' to try again." at the very bottom.
        """)

        history = trim_history(state.get("messages", []))
        response = generate_response([system_prompt] + history)
        text = response.content

        # Progression Logic
        if "PASSED. Moving to next module." in text:
            next_modules = {"1.1": "1.2", "1.2": "1.3", "1.3": "1.4", "1.4": "1.5", "1.5": "2.1", "2.1": "2.2",
                            "2.2": "2.3", "2.3": "3.1", "3.1": "3.2", "3.2": "3.3", "3.3": "4.1"}
            new_mod = next_modules.get(module, "4.1")
            clean_text = text.replace("PASSED. Moving to next module.",
                                      f"\n\n**100% Correct!** Great job. You have officially passed Module {module}.\n\nLet's begin **Module {new_mod}**. *(Type 'ready' to start)*")
            return {"messages": [AIMessage(content=clean_text)], "current_step": "end", "sales_module": new_mod,
                    "sales_part": 0}

        return {"messages": [response], "current_step": "end"}


class ScenarioData(BaseModel):
    model_config = ConfigDict(extra="ignore")

    customer_persona: Any = None
    company_background: Any = None
    business_problem: Any = None
    prospect_objections: Any = None
    trainee_objectives: Any = None
    success_criteria: Any = None


def _format_value(value: Any, indent: int = 0) -> str:
    prefix = "  " * indent
    if isinstance(value, str):
        return value if value else "N/A"
    if isinstance(value, dict):
        lines = []
        for key, val in value.items():
            lines.append(f"{prefix}- **{key.replace('_', ' ').title()}:** {_format_value(val, indent + 1)}")
        return "\n".join(lines) if lines else "N/A"
    if isinstance(value, list):
        lines = []
        for item in value:
            lines.append(f"{prefix}- {_format_value(item, indent + 1)}")
        return "\n".join(lines) if lines else "N/A"
    return str(value) if value is not None else "N/A"


def format_scenario(data: dict[str, Any]) -> str:
    order = [
        "customer_persona",
        "company_background",
        "business_problem",
        "prospect_objections",
        "trainee_objectives",
        "success_criteria",
    ]
    lines = []
    for key in order:
        if key not in data:
            continue
        value = data[key]
        if value in (None, "", []):
            continue
        lines.append(f"**{key.replace('_', ' ').title()}:**")
        lines.append(_format_value(value))
        lines.append("")
    return "\n".join(lines).strip()


def generate_scenario(state: OnboardingState) -> dict:
    """Dynamically generate a realistic sales roleplay scenario using the LLM."""
    employee_name = state.get("employee_name", "trainee")
    track = state.get("department_track", "sales_odoo")
    track_name = "Odoo" if "odoo" in track else "Salesforce"
    module = state.get("sales_module", "1.1")
    messages = state.get("messages", [])

    history_context = ""
    if messages:
        recent_sales_msgs = []
        for msg in reversed(messages):
            if getattr(msg, 'role', '') in ['ai', 'bot'] or isinstance(msg, AIMessage):
                if "Take your time to review" in msg.content or "Type 'ready'" in msg.content:
                    recent_sales_msgs.append(msg.content)
                    if len(recent_sales_msgs) >= 3:
                        break
        if recent_sales_msgs:
            history_context = "\n".join(reversed(recent_sales_msgs))

    prompt = f"""
    You are a sales training scenario designer for CSL (Cloud Science Labs).

    TRAINEE: {employee_name}
    TRACK: {track_name}
    CURRENT MODULE: {module}

    {history_context}

    Generate a completely unique, realistic B2B sales roleplay scenario.

    REQUIREMENTS:
    - Customer persona must include a realistic full name and job title appropriate for a {track_name} enterprise sale.
    - Company background must be a plausible mid-market or enterprise company.
    - Business problem must relate to real-world challenges relevant to {track_name} deployments.
    - Prospect objections must be specific, not generic ("We don't have budget" is too generic; make it specific to their situation).
    - Trainee objectives must include at least 3 concrete actions (e.g., uncover pain, demo value, schedule follow-up).
    - Success criteria must be measurable (e.g., identified 2 pain points, booked next meeting, addressed all objections).

    DO NOT reuse the same names, companies, or industries from previous examples.
    """

    try:
        result = generate_response([
            SystemMessage(content=prompt),
            HumanMessage(content=f"Generate a sales roleplay scenario for module {module} on the {track_name} track.")
        ], output_schema=ScenarioData)
    except ValidationError:
        result = ScenarioData()

    payload = result.model_dump()
    scenario_text = format_scenario(payload)

    if not scenario_text.strip():
        scenario_text = (
            f"**Customer Persona:** A decision-maker at a {track_name} company facing operational inefficiencies.\n"
            f"**Company Background:** A mid-market enterprise seeking to modernize its tech stack.\n"
            f"**Business Problem:** Legacy systems are creating friction and missed opportunities.\n"
            f"**Prospect Objections:** Budget constraints, change resistance, and timing concerns.\n"
            f"**Trainee Objectives:** Uncover pain, demo value, and secure a follow-up meeting.\n"
            f"**Success Criteria:** Identify at least 2 pain points and book a next step."
        )

    persona_raw = payload.get("customer_persona")
    if isinstance(persona_raw, dict):
        persona_name = persona_raw.get("name") or persona_raw.get("full_name") or "Prospect"
    elif isinstance(persona_raw, str):
        persona_name = persona_raw.split("\n")[0].strip() or "Prospect"
    else:
        persona_name = "Prospect"

    return {"scenario": scenario_text, "roleplay_persona": persona_name}


def _get_roleplay_state(state: OnboardingState) -> str:
    """Derive the explicit roleplay state from persisted fields."""
    module = state.get("sales_module", "")
    part = state.get("sales_part", 0)
    roleplay_mode = state.get("roleplay_mode", False)

    if not roleplay_mode or module != "4.1":
        return "idle"
    if part == 0:
        return "briefing"
    if part == 1:
        return "waiting_ready"
    if part == 2:
        return "active"
    return "idle"


def roleplay_agent(state: OnboardingState):
    """Phase 4: The Live Roleplay Simulator & Debrief Engine"""
    user_msg = state["messages"][-1].content.lower()
    roleplay_state = _get_roleplay_state(state)
    track = state.get("department_track", "sales_odoo")

    _logger.info("roleplay transition: state=%s user_msg=%s", roleplay_state, user_msg[:50])

    scenario = state.get("scenario", "")
    roleplay_persona = state.get("roleplay_persona", "Prospect")

    # /endcall always ends the simulation from any non-idle state
    if "/endcall" in user_msg and roleplay_state != "idle":
        _logger.info("roleplay transition: %s -> completed (/endcall)", roleplay_state)
        if roleplay_state == "active":
            transcript = []
            for msg in reversed(state["messages"]):
                role_label = "Prospect" if (
                    getattr(msg, 'role', '') in ['ai', 'bot'] or isinstance(msg, AIMessage)) else "Sales Rep"
                transcript.append(f"{role_label}: {msg.content}")
                if "Ring ring..." in msg.content:
                    break
            transcript.reverse()
            call_history = "\n".join(transcript)

            system_prompt = SystemMessage(content=f"""
            You are the Senior CSL Sales Manager. The user just finished a roleplay simulation.

            HERE IS THE CALL TRANSCRIPT:
            {call_history}

            YOUR TASK:
            Provide constructive, encouraging feedback on their performance. 
            Format exactly like this:
            **1. What you did well:** [Highlight strengths, tone, or good questions]
            **2. Where to improve:** [Highlight missed opportunities, BANT elements missed, or weak objection handling]

            End your message with exactly this text:
            "**Congratulations! You have officially completed the CSL Sales Training Certification!** You are now ready for the floor. (If you ever want to warm up before a real call, just type `/practice` to run another simulation).
            """)
            history = trim_history(state.get("messages", []))
            feedback = generate_response([system_prompt] + history)

            _logger.info("roleplay transition: active -> completed (feedback generated)")
            return {"messages": [feedback], "current_step": "end", "sales_module": "graduated", "sales_part": 0, "roleplay_mode": False}
        else:
            _logger.info("roleplay transition: %s -> idle (silent cancel)", roleplay_state)
            return {"messages": [AIMessage(content="Simulation cancelled. Type `/sim` whenever you're ready to practice again.")], "current_step": "end", "sales_module": "graduated", "sales_part": 0, "roleplay_mode": False}

    if roleplay_state == "briefing":
        if "/sim" in user_msg:
            _logger.info("roleplay transition: briefing -> briefing (restart)")
            generated = generate_scenario(state)
            scenario = generated["scenario"]
            roleplay_persona = generated["roleplay_persona"]
            briefing = f"""**PHASE 4: LIVE SIMULATION**
Welcome to your final test. We are going to simulate a live sales call. There is no pass or fail here?just practice and improvement.

**Your Target Prospect:**
- **Name:** {roleplay_persona}
- **Context:** {scenario}

**Instructions:**
1. I will play the role of {roleplay_persona}. I might give you objections based on their unique situation.
2. Handle the objections, try to use BANT, and push for a follow-up meeting.
3. When you feel the call is over, simply type **`/endcall`** to hang up and get your feedback.

*(Type 'ready' to dial the number).*"""
            return {"messages": [AIMessage(content=briefing)], "current_step": "end", "sales_part": 1, "sales_module": "4.1", "roleplay_mode": True, "scenario": scenario, "roleplay_persona": roleplay_persona}
        if "ready" in user_msg:
            _logger.info("roleplay transition: briefing -> waiting_ready")
            start_msg = f"*(Ring ring...)*\n\nHello, this is {roleplay_persona}. I'm stepping into a meeting soon, how can I help you?"
            return {"messages": [AIMessage(content=start_msg)], "current_step": "end", "sales_part": 2, "sales_module": "4.1", "roleplay_mode": True, "scenario": scenario, "roleplay_persona": roleplay_persona}
        _logger.info("roleplay transition: briefing -> briefing (no-op)")
        return {"messages": [AIMessage(content="Type `ready` when you want to start the call, or `/sim` to restart with a new scenario.")], "current_step": "end", "sales_part": 1, "sales_module": "4.1", "roleplay_mode": True, "scenario": scenario, "roleplay_persona": roleplay_persona}

    if roleplay_state == "waiting_ready":
        if "ready" in user_msg:
            _logger.info("roleplay transition: waiting_ready -> active")
            start_msg = f"*(Ring ring...)*\n\nHello, this is {roleplay_persona}. I'm stepping into a meeting soon, how can I help you?"
            return {"messages": [AIMessage(content=start_msg)], "current_step": "end", "sales_part": 2, "sales_module": "4.1", "roleplay_mode": True, "scenario": scenario, "roleplay_persona": roleplay_persona}
        _logger.info("roleplay transition: waiting_ready -> waiting_ready (reminder)")
        return {"messages": [AIMessage(content="The prospect is waiting. Type `ready` to begin the call, or `/endcall` to cancel.")], "current_step": "end", "sales_part": 1, "sales_module": "4.1", "roleplay_mode": True, "scenario": scenario, "roleplay_persona": roleplay_persona}

    if roleplay_state == "active":
        context = get_sales_context("Simulations Cold Call Objections", track, doc_type="simulation")
        system_prompt = SystemMessage(content=f"""
        You are {roleplay_persona}. You are currently on a cold call with a CSL sales rep.

        YOUR CONTEXT:
        {scenario}

        TRAINING CONTEXT: {context}

        RULES:
         1. Act like a real, slightly guarded prospect. Keep your answers brief and conversational (1-3 sentences max).
         2. Push back. Give objections regarding time, budget, or current software.
         3. DO NOT break character. DO NOT offer advice. You are the prospect.
        """)
        history = trim_history(state.get("messages", []), limit=10)
        response = generate_response([system_prompt] + history, temperature=0.7)
        _logger.info("roleplay transition: active -> active (prospect response)")
        return {"messages": [response], "current_step": "end", "sales_part": 2, "sales_module": "4.1", "roleplay_mode": True, "scenario": scenario, "roleplay_persona": roleplay_persona}

    if roleplay_state == "completed":
        if "/sim" in user_msg:
            _logger.info("roleplay transition: completed -> briefing")
            generated = generate_scenario(state)
            scenario = generated["scenario"]
            roleplay_persona = generated["roleplay_persona"]
            briefing = f"""**PHASE 4: LIVE SIMULATION**
Welcome to your final test. We are going to simulate a live sales call. There is no pass or fail here?just practice and improvement.

**Your Target Prospect:**
- **Name:** {roleplay_persona}
- **Context:** {scenario}

**Instructions:**
1. I will play the role of {roleplay_persona}. I might give you objections based on their unique situation.
2. Handle the objections, try to use BANT, and push for a follow-up meeting.
3. When you feel the call is over, simply type **`/endcall`** to hang up and get your feedback.

*(Type 'ready' to dial the number).*"""
            return {"messages": [AIMessage(content=briefing)], "current_step": "end", "sales_part": 1, "sales_module": "4.1", "roleplay_mode": True, "scenario": scenario, "roleplay_persona": roleplay_persona}
        _logger.info("roleplay transition: completed -> completed (no-op)")
        return {"messages": [AIMessage(content="You have already completed the simulation. Type `/sim` to start a new one.")], "current_step": "end", "sales_module": "graduated", "sales_part": 0, "roleplay_mode": False}

    # idle or unknown
    if "/sim" in user_msg:
        _logger.info("roleplay transition: idle -> briefing")
        generated = generate_scenario(state)
        scenario = generated["scenario"]
        roleplay_persona = generated["roleplay_persona"]
        briefing = f"""**PHASE 4: LIVE SIMULATION**
Welcome to your final test. We are going to simulate a live sales call. There is no pass or fail here?just practice and improvement.

**Your Target Prospect:**
- **Name:** {roleplay_persona}
- **Context:** {scenario}

**Instructions:**
1. I will play the role of {roleplay_persona}. I might give you objections based on their unique situation.
2. Handle the objections, try to use BANT, and push for a follow-up meeting.
3. When you feel the call is over, simply type **`/endcall`** to hang up and get your feedback.

*(Type 'ready' to dial the number).*"""
        return {"messages": [AIMessage(content=briefing)], "current_step": "end", "sales_part": 1, "sales_module": "4.1", "roleplay_mode": True, "scenario": scenario, "roleplay_persona": roleplay_persona}

    _logger.info("roleplay transition: idle -> idle (no-op)")
    return {"messages": [AIMessage(content="Type `/sim` to start a sales simulation when you're ready.")], "current_step": "end", "sales_module": state.get("sales_module", "4.1"), "sales_part": state.get("sales_part", 0), "roleplay_mode": False}


# ==========================================
# 5. THE NEW SMART ROUTER (INTENT CLASSIFIER)
# ==========================================
class IntentRouter(BaseModel):
    """Determine the user's core intent to route them to the correct node."""
    intent: str = Field(
        description="The user's intent. Must be exactly one of: 'continue_module', 'ask_question', 'skip_quiz', 'start_roleplay'."
    )

def route_intent_node(state: OnboardingState):
    """The first node in the graph. Classifies intent WITH robust context."""
    messages = state.get("messages", [])
    roleplay_state = _get_roleplay_state(state)

    # /sim only starts roleplay when no active simulation exists
    user_msg = ""
    for msg in reversed(messages):
        if getattr(msg, 'type', '') == 'human':
            user_msg = msg.content.lower()
            break
    if "/sim" in user_msg and roleplay_state in ("idle", "completed"):
        _logger.info("router: /sim detected in %s -> start_roleplay", roleplay_state)
        return {"intent": "start_roleplay", "roleplay_mode": True}

    # Roleplay mode shortcut only applies inside active simulation states
    if roleplay_state in ("briefing", "waiting_ready", "active"):
        _logger.info("router: roleplay_state=%s -> start_roleplay", roleplay_state)
        return {"intent": "start_roleplay", "roleplay_mode": True}

    # Normal LLM classification
    ai_msg = ""
    user_msg = ""
    for msg in reversed(messages):
        if getattr(msg, 'type', '') == 'human' and not user_msg:
            user_msg = msg.content
        elif getattr(msg, 'type', '') == 'ai' and not ai_msg:
            ai_msg = msg.content
        if ai_msg and user_msg:
            break

    if ai_msg and user_msg:
        context_text = f"AI asked: '{ai_msg}'\nUser replied: '{user_msg}'"
    else:
        context_text = f"User said: '{user_msg or (messages[-1].content if messages else '')}'"

    system_prompt = """
    You are a highly precise intent classification router for an AI Onboarding Mentor.
    Look at what the AI just asked, and how the user replied.

    Determine the user's intent exactly:
    - "continue_module": The user wants to move forward, proceed, says they are ready, or confirms understanding. CRITICAL RULE: Any positive response (yes, yeah, excited, sure, okay, let's go) MUST be classified as continue_module. Even if they mention a topic by name, if the core meaning is to PROCEED or AGREE, choose continue_module.
    - "ask_question": The user is explicitly asking a GENUINE, NEW question that requires an answer BEFORE moving on. CRITICAL RULE: Do NOT choose this unless there is a clear, specific question being asked.
    - "skip_quiz": The user explicitly refuses to take a mandatory assessment.
    - "start_roleplay": The user wants to practice a mock call.

    Output ONLY the exact intent string.
    """

    result = generate_response([
        SystemMessage(content=system_prompt),
        HumanMessage(content=context_text)
    ], output_schema=IntentRouter)

    _logger.info("router decision: intent=%s roleplay_state=%s", result.intent, roleplay_state)
    return {"intent": result.intent, "roleplay_mode": state.get("roleplay_mode", False)}

def route_based_on_intent(state: OnboardingState) -> str:
    """Routing edge based on the intent extracted by the router node."""
    intent = state.get("intent", "continue_module")
    current_step = state.get("current_step", "greet")
    department = state.get("department_track", "unassigned")
    module = state.get("sales_module", "1.1")

    if intent == "ask_question":
        _logger.info("router edge: ask_question -> qa_node")
        return "qa_node"

    elif intent == "skip_quiz":
        if current_step == "end":
            messages = state.get("messages", [])
            last_ai_msg = ""
            if len(messages) > 1:
                for msg in reversed(messages[:-1]):
                    if getattr(msg, 'role', '') in ['ai', 'bot'] or isinstance(msg, AIMessage):
                        last_ai_msg = msg.content.lower()
                        break
            if "are you ready to take your 5-question mcq test" in last_ai_msg or \
               "reply with your 5 answers" in last_ai_msg:
                _logger.info("router edge: skip_quiz -> sales_quiz_node")
                return "sales_quiz_node"
        _logger.info("router edge: skip_quiz -> greet_node")
        return "greet_node"

    elif intent == "start_roleplay":
        _logger.info("router edge: start_roleplay -> roleplay_node")
        return "roleplay_node"
    else: # continue_module
        if current_step == "end":
            # Route based on Department
            dept = state.get("department_track", "unassigned").lower()
            if "sales" in dept:
                if module == "graduated":
                    _logger.info("router edge: continue_module -> assistant_node")
                    return "assistant_node"
                if module == "4.1":
                    _logger.info("router edge: continue_module -> roleplay_node")
                    return "roleplay_node"

                # Check history to see if they were taking a quiz
                last_ai_msg = ""
                messages = state.get("messages", [])
                if len(messages) > 1:
                    for msg in reversed(messages[:-1]):
                        if getattr(msg, 'role', '') in ['ai', 'bot'] or isinstance(msg, AIMessage):
                            last_ai_msg = msg.content.lower()
                            break
                if "are you ready to take your 5-question mcq test" in last_ai_msg: 
                    _logger.info("router edge: continue_module -> sales_quiz_node")
                    return "sales_quiz_node"
                if "reply with your 5 answers" in last_ai_msg: 
                    _logger.info("router edge: continue_module -> sales_quiz_node")
                    return "sales_quiz_node"

                _logger.info("router edge: continue_module -> sales_teacher_node")
                return "sales_teacher_node"
            else:
                # If not Sales (IT, HR, etc.), route to general assistant/Q&A
                _logger.info("router edge: continue_module -> assistant_node")
                return "assistant_node"

        # Hardcoded Strict Onboarding Progression
        next_step_map = {
            "greet": "company_node",
            "company": "policy_node",
            "policies": "portal_node",
            "portal": "tasks_node",
            "tasks": "end_node"
        }
        target = next_step_map.get(current_step, "greet_node")
        _logger.info("router edge: continue_module -> %s", target)
        return target


# ==========================================
# 6. COMPILING THE GRAPH
# ==========================================
workflow = StateGraph(OnboardingState)

# Add the new intent router node
workflow.add_node("route_intent_node", route_intent_node)

workflow.add_node("greet_node", greet_agent)
workflow.add_node("company_node", company_agent)
workflow.add_node("policy_node", policy_agent)
workflow.add_node("portal_node", portal_agent)
workflow.add_node("tasks_node", tasks_agent)
workflow.add_node("qa_node", qa_agent)
workflow.add_node("end_node", end_agent)
workflow.add_node("assistant_node", assistant_agent)

workflow.add_node("sales_teacher_node", sales_teacher_agent)
workflow.add_node("sales_quiz_node", sales_quiz_agent)
workflow.add_node("roleplay_node", roleplay_agent)

# Start the graph at the intent router
workflow.set_entry_point("route_intent_node")

# Route from the intent router to the appropriate nodes
workflow.add_conditional_edges(
    "route_intent_node",
    route_based_on_intent,
    {
        "greet_node": "greet_node", 
        "company_node": "company_node",
        "policy_node": "policy_node", 
        "portal_node": "portal_node",
        "tasks_node": "tasks_node", 
        "qa_node": "qa_node", 
        "end_node": "end_node",
        "assistant_node": "assistant_node", 
        "sales_teacher_node": "sales_teacher_node",
        "sales_quiz_node": "sales_quiz_node", 
        "roleplay_node": "roleplay_node"
    }
)

for node in ["greet_node", "company_node", "policy_node", "portal_node", "tasks_node", "qa_node", "end_node",
             "assistant_node", "sales_teacher_node", "sales_quiz_node", "roleplay_node"]:
    workflow.add_edge(node, END)

app_graph = workflow.compile()
