let toolSelection = 'auto';
let choosingTask = false;
let preferredStyle = 'auto';

function updateToolLabel() {
    const selected = document.querySelector('[data-tool="' + toolSelection + '"]');
    if (!selected) return;
    const labelEl = selected.querySelector('strong') || selected.querySelector('span');
    const label = labelEl.textContent;
    document.getElementById('styleLabel').textContent = toolSelection === 'auto' ? 'Tools' : label;
    document.getElementById('responsePicker').title = 'Tools · ' + label;
    document.getElementById('fileFormat').hidden = toolSelection !== 'export';
    for (const button of document.querySelectorAll('[data-tool]')) {
        const active = button === selected;
        button.setAttribute('aria-pressed', String(active));
        button.setAttribute('aria-checked', String(active));
    }
}

function selectTool(value, focus = true) {
    if (window.chatFiles?.pending && !['rag', 'auto', 'agent'].includes(value)) {
        showToast('Upload or remove queued files first.');
        return;
    }
    toolSelection = value;
    const mode = ['rag', 'image', 'agent', 'export'].includes(value) ? value : 'chat';
    document.getElementById('sendForm').elements.mode.value = mode;
    responseMode.value = mode === 'chat' ? value : 'auto';
    updatePlaceholder(mode);
    if (mode === 'export') input.placeholder = 'Describe the file you need...';
    if (focus) input.focus();
}

function friendlyMessage(message) {
    const text = String(message);
    if (/limit|quota|429/i.test(text)) return 'You’ve reached a temporary limit. Try again later.';
    if (/context length|too many tokens/i.test(text)) return 'Try a shorter question or start a new chat.';
    if (/image|pollinations/i.test(text)) return 'I couldn’t create that image. Please try again later.';
    if (/file|document|PDF/i.test(text)) return 'Check your file and try again.';
    return 'I couldn’t complete that request. Please try again.';
}

async function chooseTask(data, form) {
    const selection = toolSelection;
    const text = data.get('content').trim();
    const send = document.getElementById('sendBtn');
    choosingTask = true;
    send.disabled = true;
    send.setAttribute('aria-busy', 'true');
    try {
        let task = selection;
        if (selection === 'auto') {
            const response = await fetch(form.action.replace(/\/send$/, '/task'), {
                method: 'POST', body: new URLSearchParams({content: text, attached: String(!!chatFiles.pending)})
            });
            if (!response.ok) throw new Error();
            const suggestion = await response.json();
            task = suggestion.task;
            if (suggestion.format) data.set('file_format', suggestion.format);
            if (task === 'general' && preferredStyle !== 'auto') task = preferredStyle;
            data.set('automatic', 'true');
        }
        if (input.value.trim() !== text || selection !== toolSelection) return false;
        if (task === 'web' && !confirm('Search the web? Tavily will receive only this question. Check it for private details before continuing.\n\n' + text)) return false;
        if (task === 'agent' && /^\/ticket\b/.test(text) && !confirm('Send this support ticket?\n\n' + text.slice(7))) return false;
        if (['image','variation'].includes(task) && /@|\b(?:password|api key|phone number|my address)\b|\d{9}/i.test(text)
            && !confirm('This description may include personal details. Send it to the image service?')) return false;
        data.set('selection', selection);
        const mode = ['image','variation','agent','rag','export'].includes(task) ? task : 'chat';
        data.set('mode', mode);
        if (mode === 'export' && chatFiles.pending) data.set('source_files', 'true');
        if (mode === 'chat') data.set('response_mode', task);
        if (mode !== 'export') data.delete('file_format');
        return true;
    } catch {
        showToast('I couldn’t start this request. Please refresh and try again.', 'error');
        return false;
    } finally {
        choosingTask = false;
        send.removeAttribute('aria-busy');
        send.disabled = !input.value.trim();
    }
}

const moreChat = document.getElementById('moreChat');
const chatOptions = document.getElementById('chatOptions');
function showChatOptions(open) {
    chatOptions.hidden = !open;
    moreChat.setAttribute('aria-expanded', String(open));
}
moreChat.onclick = () => showChatOptions(chatOptions.hidden);
document.getElementById('paramsButton').onclick = () => {
    showChatOptions(false);
    toggleParams();
};
document.addEventListener('click', event => {
    if (!event.target.closest('.topbar-actions')) showChatOptions(false);
});
document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && !chatOptions.hidden) {
        showChatOptions(false);
        moreChat.focus();
    }
});
