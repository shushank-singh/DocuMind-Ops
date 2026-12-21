(() => {
    const form = document.getElementById('sendForm');
    if (!form) return;
    const send = document.getElementById('sendBtn');
    const stop = document.getElementById('stopBtn');
    const files = document.getElementById('fileInput');
    const mic = document.getElementById('voiceBtn');
    const mode = () => form.elements.mode.value;
    let panelButton;
    let recognition;

    input.addEventListener('input', () => {
        send.disabled = feed.classList.contains('sending') || !input.value.trim();
    });
    input.dispatchEvent(new Event('input'));

    function closePanel() {
        if (!panelButton) return;
        const p = document.getElementById(panelButton.getAttribute('aria-controls'));
        p.hidden = true;
        panelButton.setAttribute('aria-expanded', 'false');
        panelButton = null;
    }
    const toolSearch = document.getElementById('toolSearch');
    function filterTools() {
        if (!toolSearch) return;
        const q = toolSearch.value.trim().toLowerCase();
        let anyVisible = false;
        for (const group of form.querySelectorAll('.tools-group')) {
            let groupVisible = false;
            for (const btn of group.querySelectorAll('[data-tool]')) {
                const hay = (btn.textContent + ' ' + (btn.dataset.desc || '')).toLowerCase();
                btn.hidden = Boolean(q) && !hay.includes(q);
                if (!btn.hidden) groupVisible = true;
            }
            group.hidden = !groupVisible;
            if (groupVisible) anyVisible = true;
        }
        const empty = document.getElementById('toolsEmpty');
        if (empty) empty.hidden = anyVisible;
    }
    toolSearch?.addEventListener('input', filterTools);
    document.getElementById('chatPanel')?.addEventListener('keydown', event => {
        const buttons = [...event.currentTarget.querySelectorAll('[data-tool]:not([hidden])')];
        if (!buttons.length) return;
        const idx = buttons.indexOf(document.activeElement);
        if (event.key === 'ArrowDown') {
            event.preventDefault();
            buttons[(idx + 1) % buttons.length].focus();
        } else if (event.key === 'ArrowUp') {
            event.preventDefault();
            buttons[(idx - 1 + buttons.length) % buttons.length].focus();
        } else if (event.key === 'Home' && document.activeElement !== toolSearch) {
            event.preventDefault();
            buttons[0].focus();
        } else if (event.key === 'End' && document.activeElement !== toolSearch) {
            event.preventDefault();
            buttons[buttons.length - 1].focus();
        }
    });
    function fitPanelHeight(panel) {
        if (!panel || panel.hidden) return;
        const pill = form.querySelector('.composer-pill');
        const topbar = document.querySelector('.topbar');
        if (!pill) return;
        const topEdge = topbar ? Math.max(0, topbar.getBoundingClientRect().bottom) : 0;
        const available = pill.getBoundingClientRect().top - topEdge - 20;
        panel.style.maxHeight = Math.max(180, Math.min(540, Math.floor(available))) + 'px';
    }
    window.addEventListener('resize', () => {
        if (panelButton) fitPanelHeight(document.getElementById(panelButton.getAttribute('aria-controls')));
    });
    for (const button of form.querySelectorAll('button[aria-controls]')) {
        const panel = document.getElementById(button.getAttribute('aria-controls'));
        button.onclick = () => {
            const opening = panel.hidden;
            closePanel();
            if (!opening) return;
            panelButton = button;
            panel.hidden = false;
            button.setAttribute('aria-expanded', 'true');
            fitPanelHeight(panel);
            if (panel.id === 'chatPanel' && toolSearch) {
                toolSearch.value = '';
                filterTools();
                fitPanelHeight(panel);
                toolSearch.focus({ preventScroll: true });
            } else {
                panel.querySelector('button,select')?.focus({ preventScroll: true });
            }
        };
    }
    function outside(event) {
        if (panelButton && !event.target.closest('.composer-panel, .composer-tools button[aria-controls]')) closePanel();
    }
    document.addEventListener('pointerdown', outside);
    document.addEventListener('focusin', outside);
    for (const button of form.querySelectorAll('[data-tool]')) {
        button.onclick = () => {
            closePanel();
            selectTool(button.dataset.tool);
        };
    }
    form.querySelector('.btn-attach').onclick = () => files.click();
    const defaultUpload = () => mode() === 'agent' ? 'agent' : 'rag';
    files.onchange = () => {
        chatFiles.add([...files.files], defaultUpload());
        files.value = '';
        input.focus();
    };
    form.ondragover = event => {
        if (!event.dataTransfer.types.includes('Files')) return;
        event.preventDefault();
        form.classList.add('dragging');
    };
    form.ondragleave = event => {
        if (!form.contains(event.relatedTarget)) form.classList.remove('dragging');
    };
    form.ondrop = event => {
        form.classList.remove('dragging');
        if (!event.dataTransfer.files.length) return;
        event.preventDefault();
        if (mode() === 'image') return showToast('Choose Ask about files to add documents.');
        chatFiles.add([...event.dataTransfer.files], defaultUpload());
    };

    // The browser handles microphone permission and transcription. Never auto-send.
    const Speech = window.SpeechRecognition || window.webkitSpeechRecognition;
    mic.hidden = !Speech || !window.isSecureContext;
    function endVoice() {
        const active = recognition;
        recognition = null;
        mic.setAttribute('aria-pressed', 'false');
        mic.title = 'Dictate using browser speech recognition';
        mic.setAttribute('aria-label', 'Dictate message');
        active?.abort();
    }
    mic.onclick = () => {
        if (recognition) return endVoice();
        try {
            const session = recognition = new Speech();
            session.lang = navigator.language;
            session.onresult = event => {
                if (recognition !== session) return;
                const text = event.results[0][0].transcript.trim();
                if (text) setDraft([input.value.trimEnd(), text].filter(Boolean).join(' '));
            };
            session.onerror = event => {
                if (recognition !== session) return;
                showToast(event.error === 'not-allowed' ? 'Allow microphone access to dictate.' : 'Dictation unavailable. Try typing instead.');
                endVoice();
            };
            session.onend = () => { if (recognition === session) endVoice(); };
            session.start();
            mic.setAttribute('aria-pressed', 'true');
            mic.title = 'Listening · Click to cancel';
            mic.setAttribute('aria-label', 'Cancel dictation');
            showToast('Listening…');
        } catch {
            endVoice();
            showToast('Dictation is unavailable in this browser.');
        }
    };
    document.addEventListener('composer-send', () => { closePanel(); endVoice(); });
    document.addEventListener('keydown', event => {
        if (event.isComposing || event.repeat || document.querySelector('dialog[open]')) return;
        if ((event.ctrlKey || event.metaKey) && event.key === '/') {
            event.preventDefault();
            input.focus();
        } else if (event.altKey && event.code === 'KeyW' && !event.ctrlKey) {
            event.preventDefault();
            selectTool(toolSelection === 'web' ? 'auto' : 'web');
        } else if (event.key === 'Escape') {
            if (panelButton) {
                panelButton.focus();
                closePanel();
            } else if (recognition) endVoice();
            else if (!stop.hidden && editNotice.hidden) stop.click();
            else return;
            event.stopImmediatePropagation();
        }
    }, true);
})();
