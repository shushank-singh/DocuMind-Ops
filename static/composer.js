(() => {
    const form = document.getElementById('sendForm');
    if (!form) return;
    const send = document.getElementById('sendBtn');
    const stop = document.getElementById('stopBtn');
    const web = document.getElementById('webToggle');
    const files = document.getElementById('fileInput');
    const mic = document.getElementById('voiceBtn');
    const model = document.getElementById('chatModel');
    const mode = () => form.elements.mode.value;
    let previousStyle = 'auto';
    let panelButton;
    let uploadMode;
    let recognition;

    input.addEventListener('input', () => {
        send.disabled = feed.classList.contains('sending') || !input.value.trim();
    });
    input.dispatchEvent(new Event('input'));

    function closePanel() {
        if (!panelButton) return;
        document.getElementById(panelButton.getAttribute('aria-controls')).hidden = true;
        panelButton.setAttribute('aria-expanded', 'false');
        panelButton = null;
    }
    for (const button of form.querySelectorAll('button[aria-controls]')) {
        const panel = document.getElementById(button.getAttribute('aria-controls'));
        button.onclick = () => {
            const opening = panel.hidden;
            closePanel();
            if (!opening) return;
            panelButton = button;
            panel.hidden = false;
            button.setAttribute('aria-expanded', 'true');
            panel.querySelector('button,select').focus();
        };
    }
    function outside(event) {
        if (panelButton && !event.target.closest('.composer-panel, .composer-tools button[aria-controls]')) closePanel();
    }
    document.addEventListener('pointerdown', outside);
    document.addEventListener('focusin', outside);
    form.addEventListener('change', event => {
        if (event.target.name === 'mode') closePanel();
    });
    if (model) model.onchange = () => {
        updatePlaceholder(mode());
        input.focus();
    };
    web.onclick = () => {
        if (responseMode.value === 'web') responseMode.value = previousStyle;
        else {
            previousStyle = responseMode.value;
            responseMode.value = 'web';
        }
        updatePlaceholder('chat');
        input.focus();
    };

    for (const button of form.querySelectorAll('[data-upload]')) {
        button.onclick = () => {
            uploadMode = button.dataset.upload;
            closePanel();
            files.click();
        };
    }
    const defaultUpload = () => mode() === 'agent' ? 'agent' : 'rag';
    files.oncancel = () => uploadMode = null;
    files.onchange = () => {
        const target = uploadMode || defaultUpload();
        uploadMode = null;
        if ([...files.files].some(file => !/\.(pdf|txt|md)$/i.test(file.name) || file.size > 10 * 1024 * 1024)) {
            clearAttachedFile();
            showToast('Choose PDF, TXT or MD files up to 10 MB each.');
            return;
        }
        onAttachFile(files, target);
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
        if (mode() === 'image') return showToast('Switch to Chat or Agent to attach documents.');
        files.files = event.dataTransfer.files;
        files.onchange();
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
        } else if (event.altKey && event.code === 'KeyW' && !web.hidden && !event.ctrlKey) {
            event.preventDefault();
            web.click();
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
