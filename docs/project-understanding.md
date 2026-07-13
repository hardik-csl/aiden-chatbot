# Project Understanding: CSL AI Onboarding & Sales Training Mentor (Aiden)

This document provides a comprehensive overview of the Cloud Science Labs (CSL) AI Onboarding & Sales Training Mentor, code-named **Aiden**.

---

## 1. Executive Summary
**Aiden** is an AI-powered onboarding and sales training assistant integrated directly into **Odoo 17**. It acts as a digital mentor for new employees at CSL, guiding them through standard HR onboarding and training tracks for sales roles (such as Odoo or Salesforce sales tracks). Aiden operates through a web-based, full-screen chat interface in Odoo's backend, supporting both interactive text messaging and real-time, two-way voice call simulations using WebRTC and LiveKit.

---

## 2. Core Business Purposes
Aiden was built to automate and scale two key human resources and enablement workflows:
1. **General HR Onboarding:** Ensuring all new hires receive a consistent orientation. Aiden guides them through the company overview, core policies (e.g. Leave, POSH, Code of Conduct), portal registration guides, and daily administrative tasks (e.g. checking in, filling timesheets).
2. **Sales LMS (Learning Management System):** Delivering a structured, phase-based sales syllabus to new reps. Aiden acts as a sales coach, teaching the CSL sales workflow, pricing structure, outreach scripts, and case studies, followed by rigorous testing and live simulation.

---

## 3. Modality & User Experience
The system is built as a custom Odoo 17 backend app featuring:
- **Full-Screen Chat UI:** A modern, distraction-free conversational canvas where new hires interact with Aiden.
- **Google Meet-Style Video/Audio Panel:** A dual-tile visual layout that displays the user's camera feed alongside Aiden's animated status bubble (displaying idle, listening, thinking, or speaking states).
- **Dual Communication Modes:**
  - **Text Mode:** The user types queries in the input pill, and Aiden replies with formatted Markdown text.
  - **Voice Mode:** Powered by LiveKit, users can enable their microphone for a continuous, real-time voice call. Aiden processes spoken words dynamically, replies verbally (Text-to-Speech), and renders the transcribed text on the screen.

---

## 4. Key Systems & Integrations
Aiden is powered by a hybrid architecture combining Odoo's relational database with state-of-the-art AI frameworks:
- **Odoo 17 Backend:** Manages user sessions, stores transaction history, tracks employee progress states, and exposes API endpoints.
- **LangGraph State Machine (`mentor_brain`):** Orchestrates the conversation flow using a stateful directed graph. It handles branching paths, conversational checkpoints, and contextual RAG queries.
- **Chroma Vector Database:** Acts as the dual-brain vector store:
  - **HR DB:** Stores employee handbooks, policies, and company FAQs.
  - **Sales DB:** Stores sales guidelines, outreach cadences, and pitch case studies.
- **LiveKit Server:** Manages WebRTC media rooms, handles low-latency audio transmission, and hosts the LiveKit Python worker agent.
- **OpenAI Service:** Provides the foundation LLM (`gpt-4o-mini`), Speech-to-Text (`whisper-1` / Silero VAD), and Text-to-Speech (`tts-1` / Onyx voice).

---

## 5. Cheat Codes for Quick Development
To facilitate rapid testing across long training sequences, developer cheat codes are built directly into the conversation handler:
- `/reset`: Cleans up the Odoo database state for the user's HR onboarding journey, allowing them to test the onboarding from the beginning.
- `/reset_sales`: Deletes the user's sales training record, starting the LMS syllabus over.
- `/skip`: Skips the current sales module lessons, jumping directly to the next phase/module.
- `/pass`: Instantly passes the current MCQ quiz with a 100% score, moving the user to the next module.
- `/sim`: Immediately redirects the user to the Phase 4 Live Roleplay Simulation.
- `/practice`: Allows users who have already graduated to jump back into active roleplay simulations.
