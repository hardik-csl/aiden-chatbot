# Data Flow: CSL AI Onboarding & Sales Training Mentor (Aiden)

This document details the flow of messages, audio data, state updates, and WebRTC tokens across Odoo, LangGraph, and LiveKit.

---

## 1. Text-Based Interaction Data Flow
When a user interacts with Aiden via manual text chat in Odoo, the data routes directly through standard Odoo channels:

```mermaid
sequenceDiagram
    autonumber
    actor User as User (Browser)
    participant OWL as OWL (AIChatView JS)
    participant Odoo as Odoo Server (Python)
    participant Graph as LangGraph Brain (graph.py)
    participant LLM as OpenAI (gpt-4o-mini)
    
    User->>OWL: Types text & presses Enter
    Note over OWL: Mutes LiveKit mic to prevent feedback
    OWL->>Odoo: JSON-RPC call: session.action_get_ai_response_voice(session_id, text, is_livekit=True)
    Note over Odoo: Creates 'ai.chat.message' (user role)
    Note over Odoo: Acquires threading.Lock (user_id)
    Odoo->>Graph: Invokes Graph.invoke(initial_state)
    Graph->>LLM: Runs Intent Classifier & Node logic
    LLM-->>Graph: Returns assistant text
    Note over Graph: Updates journey state (module, step, part)
    Graph-->>Odoo: Returns final State dict
    Note over Odoo: Updates 'ai.user.journey' or 'ai.learning.journey'
    Note over Odoo: Creates 'ai.chat.message' (ai role)
    Note over Odoo: Releases threading.Lock (user_id)
    Odoo-->>OWL: Returns JSON: {user_text, ai_text, audio_base64=False}
    OWL->>User: Appends AI response & scrolls chat
```

---

## 2. Voice-Based Interaction Data Flow (XML-RPC)
When voice mode is activated, WebRTC handles streaming audio, and the external Python voice agent communicates with Odoo using XML-RPC:

```mermaid
sequenceDiagram
    autonumber
    actor User as User (Mic)
    participant OWL as OWL Browser UI
    participant LK_Room as LiveKit Media Server
    participant Agent as Voice Agent Worker (agent.py)
    participant Odoo as Odoo Server (Python)
    participant Graph as LangGraph Brain (graph.py)
    
    User->>OWL: Speaks into Microphone
    OWL->>LK_Room: WebRTC Audio Stream
    LK_Room->>Agent: Audio packets delivered (VAD triggered)
    Note over Agent: Transcribes audio using OpenAI Whisper
    Note over Agent: Publishes 'thinking' state in LiveKit Room
    LK_Room->>OWL: Receives 'thinking' signal
    Note over OWL: Renders thinking bubble in chat
    Agent->>Odoo: XML-RPC call: execute_kw('ai.chat.session', 'action_get_ai_response_voice', [session_id], {text_prompt})
    Note over Odoo: Creates message record, locks, runs graph
    Odoo->>Graph: Invokes Graph
    Graph-->>Odoo: Updates DB & returns AI text
    Odoo-->>Agent: Returns AI text response
    Note over Agent: Publishes 'done' state in LiveKit Room
    Agent->>LK_Room: Streams TTS Audio (OpenAI Onyx)
    Agent->>LK_Room: Publishes 'ai' message data
    LK_Room->>OWL: Data Event: {"role": "ai", "text": "..."}
    OWL->>OWL: Appends AI text message to Chat UI
    LK_Room-->>OWL: Plays WebRTC Audio Stream
    OWL->>User: Audio plays in speakers
```

---

## 3. WebRTC Room Token Generation Flow
To connect the OWL frontend and the Voice Agent to the same LiveKit room safely, the system utilizes short-lived JWT credentials:

```mermaid
sequenceDiagram
    autonumber
    actor User as User (Browser)
    participant OWL as OWL Component
    participant Odoo as Odoo Server
    participant OS as System Environment
    
    User->>OWL: Selects/Creates Chat Session
    OWL->>Odoo: JSON-RPC call: session.action_get_livekit_token(session_id)
    Odoo->>OS: Read LIVEKIT_API_KEY & LIVEKIT_API_SECRET
    Note over Odoo: Generates VideoGrants for room: csl_room_{session_id}
    Note over Odoo: Signs AccessToken JWT
    Odoo-->>OWL: Returns token details: {token, room_name, url}
    OWL->>OWL: Connects to LiveKit Room using JWT
```
