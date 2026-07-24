/** @odoo-module **/
import { Component, useState, onWillStart, useRef, onWillUnmount, onMounted } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { markup } from "@odoo/owl";

export class AIChatView extends Component {
    static template = "odoo_openai_chat.AIChatView";

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.user = useService("user");

        this.state = useState({
            userName: "",
            sessions: [],
            activeSessionId: null,
            messages: [],
            userInput: "",
            agentState: 'idle', // 'idle', 'listening', 'thinking', 'speaking'
            isSidebarOpen: true,
            isSending: false,
            isCameraOn: false,
            isTyping: false,
            isVideoPanelVisible: false,
        });

        this.videoRef = useRef("videoRef");
        this.inputRef = useRef("inputRef");

        this.room = null;
        this.speakTimeout = null;
        // Tracks whether the user last interacted via 'voice' or 'text'.
        // All mic auto-resume logic is gated on this flag.
        this.lastInputMethod = 'text';

        onWillStart(async () => {
            await Promise.all([this._loadMarkedLibrary(), this._loadLiveKitLibrary()]);
            const userData = await this.orm.read("res.users", [this.user.userId], ["name"]);
            this.state.userName = userData[0].name;
            await this.loadSessions();
            if (this.state.sessions.length > 0) await this.selectSession(this.state.sessions[0].id);
            else await this.createNewChat();
        });

        onMounted(async () => {
            console.log("[CAMERA] onMounted, isCameraOn:", this.state.isCameraOn, "videoPanelVisible:", this.state.isVideoPanelVisible);
            this._focusInput();
        });

        onWillUnmount(() => {
            console.log("[CAMERA] onWillUnmount");
            this.stopCamera();
        });
    }

    async toggleCamera() {
        if (this.state.isCameraOn) {
            this.stopCamera();
            return;
        }
        try {
            console.log("[CAMERA] toggleCamera start, isCameraOn:", this.state.isCameraOn);
            const stream = await navigator.mediaDevices.getUserMedia({ video: true });
            console.log("[CAMERA] getUserMedia success, stream:", stream);
            if (!this.videoRef.el) {
                console.error("[CAMERA] videoRef.el is null — element not bound");
                return;
            }
            console.log("[CAMERA] videoRef.el found:", this.videoRef.el);
            this.videoRef.el.srcObject = stream;
            this.videoRef.el.onloadedmetadata = () => {
                console.log("[CAMERA] metadata loaded, dimensions:", this.videoRef.el.videoWidth, "x", this.videoRef.el.videoHeight);
                const playPromise = this.videoRef.el.play();
                if (playPromise) {
                    playPromise.then(() => {
                        console.log("[CAMERA] video.play() success");
                    }).catch((err) => {
                        console.error("[CAMERA] video.play() failed:", err);
                    });
                }
            };
            this.state.isCameraOn = true;
            console.log("[CAMERA] isCameraOn set to true");
            const playPromise = this.videoRef.el.play();
            if (playPromise) {
                playPromise.then(() => {
                    console.log("[CAMERA] immediate video.play() success");
                }).catch((err) => {
                    console.log("[CAMERA] immediate video.play() deferred, waiting for metadata");
                });
            }
        } catch (error) {
            console.error("[CAMERA] error:", error);
            this.notification.add("Could not access camera. Please check permissions.", { type: "danger" });
        }
    }

    stopCamera() {
        console.log("[CAMERA] stopCamera start, isCameraOn:", this.state.isCameraOn);
        if (this.videoRef.el && this.videoRef.el.srcObject) {
            const tracks = this.videoRef.el.srcObject.getTracks();
            console.log("[CAMERA] stopping tracks:", tracks.length);
            tracks.forEach(track => track.stop());
            this.videoRef.el.srcObject = null;
        }
        this.state.isCameraOn = false;
        console.log("[CAMERA] stopCamera end, isCameraOn:", this.state.isCameraOn);
    }

    toggleSidebar() { this.state.isSidebarOpen = !this.state.isSidebarOpen; }

    toggleVideoPanel() {
        console.log("[CAMERA] toggleVideoPanel, current visible:", this.state.isVideoPanelVisible);
        this.state.isVideoPanelVisible = !this.state.isVideoPanelVisible;
        if (!this.state.isVideoPanelVisible) {
            this.stopCamera();
        }
        console.log("[CAMERA] toggleVideoPanel end, new visible:", this.state.isVideoPanelVisible);
    }

    renderMarkdown(text) {
        const safeText = this._normalizeText(text);
        if (typeof marked === 'undefined') return safeText;
        try {
            return markup(marked.parse(safeText.replace(/\n/g, '  \n')));
        }
        catch (e) {
            return safeText;
        }
    }

    _normalizeText(value) {
        if (value === null || value === undefined) return "";
        return typeof value === "string" ? value : String(value);
    }

    _showTypingIndicator() {
        if (!this.state.messages.find(m => m.id === 'typing-indicator')) {
            this.state.messages.push({
                id: 'typing-indicator',
                role: 'ai',
                content: '',
            });
            this._scrollToBottom();
        }
        this.state.isTyping = true;
    }

    _hideTypingIndicator() {
        this.state.messages = this.state.messages.filter(m => m.id !== 'typing-indicator');
        this.state.isTyping = false;
    }

    _normalizeAssistantReply(value) {
        const text = this._normalizeText(value).trim();
        if (!text) return "I’m having trouble generating a response right now. Please try again in a moment.";

        const failureMarkers = [
            "Error code:",
            "System Error:",
            "Traceback (most recent call last)",
            "LLM configuration error",
            "LLM providers unavailable",
        ];
        if (failureMarkers.some(marker => text.includes(marker))) {
            return "I’m having trouble generating a response right now. Please try again in a moment.";
        }
        return text;
    }

    _loadMarkedLibrary() {
        return new Promise((resolve) => {
            if (typeof marked !== 'undefined') return resolve();
            const script = document.createElement('script');
            script.src = "https://cdn.jsdelivr.net/npm/marked/marked.min.js";
            script.onload = () => resolve();
            document.head.appendChild(script);
        });
    }

    _loadLiveKitLibrary() {
        return new Promise((resolve) => {
            if (window.LivekitClient) return resolve();
            const script = document.createElement('script');
            script.src = "https://cdn.jsdelivr.net/npm/livekit-client/dist/livekit-client.umd.js";
            script.onload = () => resolve();
            document.head.appendChild(script);
        });
    }

    async loadSessions() {
        this.state.sessions = await this.orm.searchRead("ai.chat.session", [], ["name"], { order: 'id desc' });
    }

    async selectSession(id) {
        if (!id) return;
        const sessionId = [parseInt(id)];
        this.state.activeSessionId = sessionId[0];
        try {
            const messages = await this.orm.searchRead("ai.chat.message", [['session_id', '=', sessionId[0]]], ["content", "role"]);
            
            if (messages.length === 0) {
                await this.orm.call("ai.chat.session", "action_get_and_save_greeting", [[sessionId[0]]]);
                const newMessages = await this.orm.searchRead("ai.chat.message", [['session_id', '=', sessionId[0]]], ["content", "role"]);
                this.state.messages = newMessages.map(m => ({ ...m, content: this._normalizeText(m.content) }));
            } else {
                this.state.messages = messages.map(m => ({ ...m, content: this._normalizeText(m.content) }));
            }
            
            this._scrollToBottom();
            this._focusInput();

            const livekitData = await this.orm.call("ai.chat.session", "action_get_livekit_token", [sessionId]);
            if (livekitData && livekitData.token) await this.connectToLiveKit(livekitData.url, livekitData.token);
        } catch (error) { console.error("Error loading session:", error); }
    }

    // MIC TOGGLE: True toggle with input-modality awareness
    async handleMainButtonClick() {
        if (!this.room) return;

        // Turn Mic ON
        if (this.state.agentState === 'idle') {
            try {
                this.lastInputMethod = 'voice'; // User explicitly chose voice
                await this.room.localParticipant.setMicrophoneEnabled(true);
                this.state.agentState = 'listening';
                this.notification.add("Microphone is LIVE.", { type: "success" });
            } catch (e) { this.notification.add("Microphone access denied.", { type: "danger" }); }
        }
        // Turn Mic OFF \u2014 override to 'text' so it does NOT auto-resume
        else {
            this.lastInputMethod = 'text'; // Explicitly muted \u2192 never auto-resume
            try { await this.room.localParticipant.setMicrophoneEnabled(false); } catch(e) {}

            if (this.state.agentState === 'speaking') {
                const dataStr = JSON.stringify({ action: "stop_speaking" });
                const encoder = new TextEncoder().encode(dataStr);
                await this.room.localParticipant.publishData(encoder, { reliable: true });
            }

            
            this.notification.add("Microphone muted.", { type: "warning" });
        }
    }

    async connectToLiveKit(url, token) {
        if (this.room) await this.room.disconnect();
        this.room = new window.LivekitClient.Room();

        this.room.on(window.LivekitClient.RoomEvent.TrackSubscribed, (track, publication, participant) => {
            if (track.kind === window.LivekitClient.Track.Kind.Audio) {
                const audioElement = track.attach();
                document.body.appendChild(audioElement);
            }
        });

        this.room.on(window.LivekitClient.RoomEvent.ActiveSpeakersChanged, async (speakers) => {
            const aidenSpeaking = speakers.some(s => s.identity !== this.state.userName);
            if (aidenSpeaking) {
                if (this.state.agentState !== 'idle') this.state.agentState = 'speaking';
                this._hideTypingIndicator();
            } else if (this.state.agentState === 'speaking') {
                this.speakTimeout = setTimeout(() => {
                    if (this.state.agentState === 'speaking') {
                        // Only auto-resume mic if user is in voice mode
                        this.state.agentState = this.lastInputMethod === 'voice' ? 'listening' : 'idle';
                        if (this.lastInputMethod !== 'voice') {
                            try { this.room.localParticipant.setMicrophoneEnabled(false); } catch(e) {}
                        }
                    }
                }, 1500);
            }
        });

        this.room.on(window.LivekitClient.RoomEvent.DataReceived, (payload, participant, kind, topic) => {
            const strData = new TextDecoder().decode(payload);
            try {
                const data = JSON.parse(strData);
                if (data.role === 'system' && data.status === 'thinking') {
                    this._showTypingIndicator();
                }
                else if (data.role === 'system' && data.status === 'done') {
                    this._hideTypingIndicator();
                    // Only resume mic if user is in voice mode
                    if (this.state.agentState === 'thinking') {
                        this.state.agentState = this.lastInputMethod === 'voice' ? 'listening' : 'idle';
                        if (this.lastInputMethod !== 'voice') {
                            try { this.room.localParticipant.setMicrophoneEnabled(false); } catch(e) {}
                        }
                    }
                }
                else if (data.role === 'ai') {
                    this._hideTypingIndicator();
                    this.state.messages.push({ id: Date.now() + Math.random(), role: 'ai', content: this._normalizeAssistantReply(data.text) });
                    this._scrollToBottom();
                    this._focusInput();
                }
                else if (data.role === 'user') {
                    this.state.messages.push({ id: Date.now() + Math.random(), role: 'user', content: this._normalizeText(data.text) });
                    this._scrollToBottom();
                    this._focusInput();
                }
            } catch (e) {}
        });
        await this.room.connect(url, token);
    }

    async sendMessage() {
        if (this.state.isSending || !this.state.userInput) return;
        const text = this.state.userInput;
        this.state.userInput = "";
        this._autoResizeInput();
        
        this.state.isSending = true;
        
        // CRITICAL: Mark this as a text interaction \u2014 mic must NOT auto-resume
        this.lastInputMethod = 'text';
        
        // UI LOCK & MUTE: Temporarily mute LiveKit so background noise doesn't trigger STT while waiting
        if (this.room && this.room.localParticipant) {
            try { await this.room.localParticipant.setMicrophoneEnabled(false); } catch(e) {}
        }
        
        this.state.messages.push({ id: Date.now(), role: 'user', content: text });
        this._scrollToBottom();
        this._showTypingIndicator();
        
        try {
            const response = await this.orm.call("ai.chat.session", "action_get_ai_response_voice", [this.state.activeSessionId, text, false, true]);
            // Text mode: always return to idle, never re-enable mic
            
            if (response && response.ai_text) {
                this.state.messages.push({ id: Date.now() + Math.random(), role: 'ai', content: this._normalizeAssistantReply(response.ai_text) });
                this._scrollToBottom();
                this._focusInput();
            }
        } catch (error) {
            // Text mode: on error, stay idle \u2014 do not re-enable mic
            
        } finally {
            this.state.isSending = false;
            this._hideTypingIndicator();
            this._autoResizeInput();
            this._focusInput();
        }
    }

    _scrollToBottom() {
        setTimeout(() => {
            const container = document.querySelector(".o_chat_messages");
            if (container) container.scrollTo({ top: container.scrollHeight, behavior: 'smooth' });
        }, 50);
    }

    _focusInput() {
        setTimeout(() => {
            if (this.inputRef.el) {
                this.inputRef.el.focus();
            }
        }, 100);
    }

    _autoResizeInput() {
        if (this.inputRef.el) {
            this.inputRef.el.style.height = 'auto';
            this.inputRef.el.style.height = Math.min(this.inputRef.el.scrollHeight, 120) + 'px';
        }
    }

    async createNewChat() {
        try {
            const id = await this.orm.create("ai.chat.session", [{ name: "New Conversation", user_id: this.user.userId }]);
            await this.loadSessions();
            await this.selectSession(id);
        } catch (error) {}
    }

    async deleteSession(sessionId) {
        const confirmed = confirm("Are you sure you want to delete this conversation?");
        if (!confirmed) return;
        try {
            await this.orm.unlink("ai.chat.session", [sessionId]);
            await this.loadSessions();
            if (this.state.activeSessionId === sessionId) {
                if (this.state.sessions.length > 0) await this.selectSession(this.state.sessions[0].id);
                else await this.createNewChat();
            }
        } catch (error) { console.error("Error deleting session:", error); }
    }
}
registry.category("actions").add("action_ai_chat_interface", AIChatView);
