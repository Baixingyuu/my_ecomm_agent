/**
 * 电商客服 Agent — 前端聊天逻辑
 * WebSocket 连接、消息渲染、会话管理（持久化）
 */

class ChatApp {
    constructor() {
        // DOM elements
        this.messagesContainer = document.getElementById('messagesContainer');
        this.messagesWrapper = document.getElementById('messagesWrapper');
        this.messageInput = document.getElementById('messageInput');
        this.sendBtn = document.getElementById('sendBtn');
        this.newChatBtn = document.getElementById('newChatBtn');
        this.sessionList = document.getElementById('sessionList');
        this.welcomeScreen = document.getElementById('welcomeScreen');
        this.headerStatus = document.getElementById('headerStatus');
        this.menuToggle = document.getElementById('menuToggle');
        this.sidebar = document.getElementById('sidebar');

        // State
        this.ws = null;
        this.sessionId = null;
        this.sessions = {};
        this.isProcessing = false;
        this.currentLiveEl = null;
        this.reconnectAttempts = 0;
        this.maxReconnects = 5;

        this.init();
    }

    init() {
        this.bindEvents();
        this.loadHistorySessions();
        this.connectWebSocket();
        this.autoResizeInput();
    }

    // ===== Load History Sessions =====
    async loadHistorySessions() {
        try {
            const res = await fetch('/api/sessions');
            const data = await res.json();
            if (data.sessions && data.sessions.length > 0) {
                // Clear session list
                this.sessionList.innerHTML = '';
                data.sessions.forEach(s => {
                    this.addSessionToList(s.id, s.title || '新对话', s.updated_at);
                });
            }
        } catch (e) {
            console.log('Failed to load history sessions:', e);
        }
    }

    // ===== WebSocket =====
    connectWebSocket() {
        const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        const wsUrl = `${protocol}//${window.location.host}/ws/chat`;

        this.ws = new WebSocket(wsUrl);

        this.ws.onopen = () => {
            console.log('✅ WebSocket connected');
            this.reconnectAttempts = 0;
            this.updateStatus('就绪', true);

            // Initialize or resume session
            this.ws.send(JSON.stringify({
                type: 'init',
                session_id: this.sessionId,
            }));
        };

        this.ws.onmessage = (event) => {
            const msg = JSON.parse(event.data);
            this.handleMessage(msg);
        };

        this.ws.onclose = () => {
            console.log('❌ WebSocket disconnected');
            this.updateStatus('断开连接', false);
            this.attemptReconnect();
        };

        this.ws.onerror = (err) => {
            console.error('WebSocket error:', err);
        };
    }

    attemptReconnect() {
        if (this.reconnectAttempts < this.maxReconnects) {
            this.reconnectAttempts++;
            const delay = Math.min(1000 * Math.pow(2, this.reconnectAttempts), 10000);
            console.log(`Reconnecting in ${delay}ms (attempt ${this.reconnectAttempts})...`);
            setTimeout(() => this.connectWebSocket(), delay);
        }
    }

    // ===== Message Handling =====
    handleMessage(msg) {
        switch (msg.type) {
            case 'session_init':
                this.sessionId = msg.session_id;
                this.addSessionToList(msg.session_id);
                if (msg.history && msg.history.length > 0) {
                    this.renderHistory(msg.history);
                }
                break;

            case 'sessions_list':
                // Render history sessions list
                if (msg.sessions) {
                    this.sessionList.innerHTML = '';
                    msg.sessions.forEach(s => {
                        this.addSessionToList(s.id, s.title || '新对话', s.updated_at);
                    });
                }
                break;

            case 'session_deleted':
                const delItem = this.sessionList.querySelector(`[data-session="${msg.session_id}"]`);
                if (delItem) delItem.remove();
                break;

            case 'thinking_start':
                this.showLiveThinking();
                break;

            case 'step_thought':
                this.addLiveStep('thought', '💭 思考', msg.content);
                break;

            case 'step_action':
                this.addLiveStep('action', '🔧 调用工具', msg.content);
                break;

            case 'step_observation':
                this.addLiveStep('observation', '📋 执行结果', msg.content);
                break;

            case 'step_answer':
                this.finishThinking(msg.answer || msg.content);
                break;

            case 'done':
                // Only signal completion, don't re-render message
                this.isProcessing = false;
                this.updateStatus('就绪', true);
                this.sendBtn.disabled = !this.messageInput.value.trim();
                // Refresh session list to reflect updated timestamps
                this.loadHistorySessions();
                break;

            case 'error':
                this.finishThinking(null);
                this.addMessage('assistant', `⚠️ ${msg.content}`, []);
                break;
        }
    }

    // ===== Event Binding =====
    bindEvents() {
        // Send message
        this.sendBtn.addEventListener('click', () => this.sendMessage());

        this.messageInput.addEventListener('keydown', (e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                this.sendMessage();
            }
        });

        // Enable/disable send button
        this.messageInput.addEventListener('input', () => {
            this.sendBtn.disabled = !this.messageInput.value.trim() || this.isProcessing;
        });

        // New chat
        this.newChatBtn.addEventListener('click', () => this.newChat());

        // Quick actions
        document.querySelectorAll('.quick-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                this.messageInput.value = btn.dataset.msg;
                this.sendMessage();
            });
        });

        // Mobile menu toggle
        this.menuToggle.addEventListener('click', () => {
            this.sidebar.classList.toggle('open');
        });

        // Close sidebar on outside click (mobile)
        document.addEventListener('click', (e) => {
            if (window.innerWidth <= 768 &&
                !this.sidebar.contains(e.target) &&
                !this.menuToggle.contains(e.target)) {
                this.sidebar.classList.remove('open');
            }
        });
    }

    // ===== Send Message =====
    sendMessage() {
        const text = this.messageInput.value.trim();
        if (!text || this.isProcessing) return;

        // Hide welcome screen
        if (this.welcomeScreen) {
            this.welcomeScreen.style.display = 'none';
        }

        // Add user message
        this.addMessage('user', text);

        // Clear input
        this.messageInput.value = '';
        this.sendBtn.disabled = true;
        this.autoResizeInput();

        // Send via WebSocket
        this.isProcessing = true;
        this.updateStatus('思考中...', true);

        this.ws.send(JSON.stringify({
            type: 'message',
            content: text,
            session_id: this.sessionId,
            user_id: 'U10001',
        }));

        // Update session preview
        this.updateSessionPreview(text);
    }

    // ===== Message Rendering =====
    addMessage(role, content, steps = null) {
        const msgEl = document.createElement('div');
        msgEl.className = `message ${role}`;

        const avatarText = role === 'user' ? 'U' : 'A';
        let stepsHtml = '';

        if (steps && steps.length > 0) {
            const stepsContent = steps.map(s => {
                const typeClass = `step-${s.type}`;
                const labels = {
                    thought: '💭 THOUGHT',
                    action: '🔧 ACTION',
                    observation: '📋 OBSERVATION',
                };
                const label = labels[s.type] || '';
                if (!label) return '';
                return `<div class="step-item ${typeClass}">
                    <div class="step-label">${label}</div>
                    <div class="step-text">${this.escapeHtml(s.content)}</div>
                </div>`;
            }).filter(Boolean).join('');

            if (stepsContent) {
                stepsHtml = `
                <div class="thinking-container">
                    <button class="thinking-toggle" onclick="this.classList.toggle('expanded'); this.nextElementSibling.classList.toggle('visible');">
                        <span class="arrow">▶</span> 查看推理过程 (${steps.filter(s => s.type !== 'answer').length} 步)
                    </button>
                    <div class="thinking-steps">${stepsContent}</div>
                </div>`;
            }
        }

        msgEl.innerHTML = `
            <div class="msg-avatar">${avatarText}</div>
            <div class="msg-content">
                ${stepsHtml}
                <div class="msg-bubble">${this.formatText(content)}</div>
            </div>
        `;

        this.messagesWrapper.appendChild(msgEl);
        this.scrollToBottom();
    }

    // ===== Live Thinking =====
    showLiveThinking() {
        // Remove any existing live thinking
        this.removeLiveThinking();

        const el = document.createElement('div');
        el.className = 'message assistant';
        el.id = 'liveThinking';

        el.innerHTML = `
            <div class="msg-avatar">A</div>
            <div class="msg-content">
                <div class="live-thinking" id="liveSteps">
                    <div class="typing-dots-inline" style="display:flex;gap:4px;padding:4px 0;">
                        <span style="width:5px;height:5px;border-radius:50%;background:var(--accent-secondary);animation:bounce 1.4s infinite both;"></span>
                        <span style="width:5px;height:5px;border-radius:50%;background:var(--accent-secondary);animation:bounce 1.4s infinite both;animation-delay:0.16s;"></span>
                        <span style="width:5px;height:5px;border-radius:50%;background:var(--accent-secondary);animation:bounce 1.4s infinite both;animation-delay:0.32s;"></span>
                    </div>
                </div>
            </div>
        `;

        this.currentLiveEl = el;
        this.currentSteps = [];
        this.messagesWrapper.appendChild(el);
        this.scrollToBottom();
    }

    addLiveStep(type, label, content) {
        if (!this.currentLiveEl) return;

        this.currentSteps.push({ type, content });

        const stepsContainer = this.currentLiveEl.querySelector('#liveSteps');
        // Remove typing dots
        const dots = stepsContainer.querySelector('.typing-dots-inline');
        if (dots) dots.remove();

        const stepEl = document.createElement('div');
        stepEl.className = `live-step ${type}`;
        stepEl.innerHTML = `
            <div class="step-label">${label}</div>
            <div class="step-text">${this.escapeHtml(content)}</div>
        `;
        stepsContainer.appendChild(stepEl);
        this.scrollToBottom();
    }

    finishThinking(answer) {
        this.removeLiveThinking();
        this.isProcessing = false;
        this.sendBtn.disabled = !this.messageInput.value.trim();
        this.updateStatus('就绪', true);

        if (answer) {
            this.addMessage('assistant', answer, this.currentSteps || []);
        }
        this.currentSteps = [];
    }

    removeLiveThinking() {
        const el = document.getElementById('liveThinking');
        if (el) el.remove();
        this.currentLiveEl = null;
    }

    // ===== Session Management =====
    newChat() {
        if (this.ws && this.ws.readyState === WebSocket.OPEN) {
            this.ws.send(JSON.stringify({ type: 'new_session' }));
        }

        // Clear messages
        this.messagesWrapper.innerHTML = '';
        if (this.welcomeScreen) {
            this.messagesWrapper.appendChild(this.welcomeScreen);
            this.welcomeScreen.style.display = 'flex';
        }
        this.currentSteps = [];
        this.sidebar.classList.remove('open');
    }

    addSessionToList(id, title = '新对话', updatedAt = null) {
        // Check if already exists
        const exists = this.sessionList.querySelector(`[data-session="${id}"]`);
        if (exists) {
            // Activate it
            this.sessionList.querySelectorAll('.session-item').forEach(el => el.classList.remove('active'));
            exists.classList.add('active');
            // Update title if provided
            if (title) {
                const titleEl = exists.querySelector('.session-title');
                if (titleEl) titleEl.textContent = title;
            }
            return;
        }

        // Deactivate all
        this.sessionList.querySelectorAll('.session-item').forEach(el => el.classList.remove('active'));

        const item = document.createElement('div');
        item.className = 'session-item active';
        item.dataset.session = id;

        // Format time
        let timeStr = '刚刚';
        if (updatedAt) {
            const d = new Date(updatedAt);
            const now = new Date();
            const diffMs = now - d;
            const diffMin = Math.floor(diffMs / 60000);
            const diffHr = Math.floor(diffMs / 3600000);
            const diffDay = Math.floor(diffMs / 86400000);

            if (diffMin < 1) timeStr = '刚刚';
            else if (diffMin < 60) timeStr = `${diffMin}分钟前`;
            else if (diffHr < 24) timeStr = `${diffHr}小时前`;
            else if (diffDay < 7) timeStr = `${diffDay}天前`;
            else timeStr = d.toLocaleDateString('zh-CN');
        }

        item.innerHTML = `
            <span class="session-icon">💬</span>
            <div class="session-text">
                <div class="session-title">${this.escapeHtml(title)}</div>
                <div class="session-preview">${timeStr}</div>
            </div>
            <button class="session-delete" title="删除" onclick="event.stopPropagation(); chatApp.deleteSession('${id}');">
                ✕
            </button>
        `;

        item.addEventListener('click', () => this.switchSession(id));
        this.sessionList.prepend(item);
    }

    updateSessionPreview(text) {
        if (!this.sessionId) return;
        const item = this.sessionList.querySelector(`[data-session="${this.sessionId}"]`);
        if (item) {
            const title = item.querySelector('.session-title');
            const preview = item.querySelector('.session-preview');
            title.textContent = text.substring(0, 20) + (text.length > 20 ? '...' : '');
            preview.textContent = '刚刚';
        }
    }

    switchSession(id) {
        this.sessionId = id;
        this.sessionList.querySelectorAll('.session-item').forEach(el => el.classList.remove('active'));
        const item = this.sessionList.querySelector(`[data-session="${id}"]`);
        if (item) item.classList.add('active');

        // Request session data via WebSocket
        if (this.ws && this.ws.readyState === WebSocket.OPEN) {
            this.ws.send(JSON.stringify({
                type: 'load_session',
                target_session_id: id,
                session_id: id,
            }));
        }

        // Clear and re-render (will be filled by session_init response)
        this.messagesWrapper.innerHTML = '';
        if (this.welcomeScreen) {
            this.welcomeScreen.style.display = 'none';
        }
        this.sidebar.classList.remove('open');
    }

    deleteSession(id) {
        // Delete via WebSocket
        if (this.ws && this.ws.readyState === WebSocket.OPEN) {
            this.ws.send(JSON.stringify({
                type: 'delete_session',
                target_session_id: id,
            }));
        }

        // Also remove from DOM
        const item = this.sessionList.querySelector(`[data-session="${id}"]`);
        if (item) {
            item.remove();
        }

        // Delete from server REST API too
        fetch(`/api/sessions/${id}`, { method: 'DELETE' });

        // If deleting current session, create new
        if (id === this.sessionId) {
            this.newChat();
        }
    }

    renderHistory(messages) {
        this.messagesWrapper.innerHTML = '';
        if (this.welcomeScreen) {
            this.welcomeScreen.style.display = 'none';
        }

        messages.forEach(msg => {
            this.addMessage(msg.role, msg.content, msg.steps || null);
        });
    }

    // ===== Utilities =====
    scrollToBottom() {
        requestAnimationFrame(() => {
            this.messagesContainer.scrollTop = this.messagesContainer.scrollHeight;
        });
    }

    autoResizeInput() {
        this.messageInput.style.height = 'auto';
        this.messageInput.style.height = Math.min(this.messageInput.scrollHeight, 120) + 'px';

        this.messageInput.addEventListener('input', () => {
            this.messageInput.style.height = 'auto';
            this.messageInput.style.height = Math.min(this.messageInput.scrollHeight, 120) + 'px';
        });
    }

    updateStatus(text, online) {
        this.headerStatus.innerHTML = `
            <span class="status-dot" style="background: ${online ? '#4ade80' : '#f87171'}"></span>
            ${text}
        `;
    }

    escapeHtml(text) {
        const div = document.createElement('div');
        div.textContent = text;
        return div.innerHTML;
    }

    formatText(text) {
        // Simple markdown-like formatting
        return this.escapeHtml(text)
            .replace(/\n/g, '<br>')
            .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
            .replace(/`(.*?)`/g, '<code style="background:var(--bg-hover);padding:1px 5px;border-radius:3px;font-family:var(--font-mono);font-size:12px;">$1</code>');
    }
}

// Initialize
let chatApp;
document.addEventListener('DOMContentLoaded', () => {
    chatApp = new ChatApp();
});
