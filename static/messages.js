const feed = document.getElementById('messageFeed');
const workspace = document.getElementById('workspace');
const input = document.getElementById('promptInput');
const jumpLatest = document.getElementById('jumpLatest');
const editNotice = document.getElementById('editNotice');
let savedDraft = null;

function syncConversationState() {
    if (!workspace) return;
    workspace.classList.toggle('has-conversation', Boolean(feed?.querySelector('.card-msg')));
}

function setDraft(text) {
    input.value = text;
    input.dispatchEvent(new Event('input'));
    input.focus();
}

function finishEditing(restore) {
    if (savedDraft === null) return;
    const draft = savedDraft;
    savedDraft = null;
    editNotice.hidden = true;
    if (restore) setDraft(draft);
}

async function copyContent(button, text) {
    try {
        await navigator.clipboard.writeText(text);
        button.classList.add('copied');
        clearTimeout(button.copyTimeout);
        const label = button.title;
        button.setAttribute('aria-label', 'Copied');
        button.copyTimeout = setTimeout(() => {
            button.classList.remove('copied');
            button.setAttribute('aria-label', label);
        }, 1600);
    } catch {
        showToast('Clipboard unavailable. Select the text to copy it.', 'error');
    }
}

function connectCitations(body, list) {
    const sources = new Map();
    for (const item of list.children) {
        const id = item.textContent.match(/^\[(\d+)\]/)?.[1];
        const codes = item.querySelectorAll('code');
        if (!id || codes.length !== 2) continue;
        const details = document.createElement('details');
        const summary = document.createElement('summary');
        const quote = document.createElement('blockquote');
        quote.textContent = codes[1].textContent;
        codes[1].remove();
        summary.textContent = item.textContent.replace(/\s*—\s*$/, '');
        details.append(summary, quote);
        item.replaceChildren(details);
        sources.set(id, details);
    }
    if (!sources.size) return;
    const walker = document.createTreeWalker(body, NodeFilter.SHOW_TEXT);
    const nodes = [];
    while (walker.nextNode()) {
        const node = walker.currentNode;
        if (!node.parentElement.closest('a,button,pre,code,.source-list,.katex') && /\[\d+\]/.test(node.data)) nodes.push(node);
    }
    for (const node of nodes) {
        const fragment = document.createDocumentFragment();
        for (const part of node.data.split(/(\[\d+\])/)) {
            const target = sources.get(part.slice(1, -1));
            if (!target || !/^\[\d+\]$/.test(part)) {
                fragment.append(part);
                continue;
            }
            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'citation-link';
            button.textContent = part;
            button.title = target.firstChild.textContent;
            button.onclick = () => {
                target.open = true;
                target.firstChild.focus({preventScroll: true});
                target.scrollIntoView({block: 'nearest'});
            };
            fragment.append(button);
        }
        node.replaceWith(fragment);
    }
}

function formatAnswer(body, text) {
    renderMessage(body, text);
    if (!window.marked || !window.DOMPurify) {
        body.classList.add('plain-text');
        return;
    }
    for (const pre of body.querySelectorAll('pre')) {
        const code = pre.querySelector('code') || pre;
        const bar = document.getElementById('codeTools').content.firstElementChild.cloneNode(true);
        const language = code.className.match(/language-([\w+#.-]+)/)?.[1];
        bar.querySelector('span').textContent = language || 'Code';
        const button = bar.querySelector('button');
        button.onclick = () => copyContent(button, code.textContent);
        pre.before(bar);
    }
    for (const p of body.querySelectorAll('p')) {
        if (p.textContent.trim() === 'Sources' && p.nextElementSibling?.tagName === 'UL') {
            p.classList.add('source-heading');
            p.nextElementSibling.classList.add('source-list');
            connectCitations(body, p.nextElementSibling);
        }
    }
}

function prepareMessage(article, text) {
    const body = article.querySelector('.markdown-body');
    const user = article.classList.contains('user');
    const actions = article.querySelector(':scope > .msg-actions');
    const copy = actions.querySelector('.copy-message');
    copy.onclick = () => copyContent(copy, user ? text : readableMessage(text || body.textContent));
    if (user) {
        body.textContent = text;
        actions.querySelector('.remember-message').onclick = () => openMemoryEditor(text);
        actions.querySelector('.edit-message').onclick = () => {
            if (savedDraft === null) savedDraft = input.value;
            editNotice.hidden = false;
            setDraft(text);
        };
    } else {
        formatAnswer(body, text);
    }
    return article;
}

function newMessage(role, text) {
    const template = document.getElementById(role + 'Message');
    const article = prepareMessage(template.content.firstElementChild.cloneNode(true), text);
    article.classList.add('arriving');
    return article;
}

function updateJumpButton() {
    jumpLatest.hidden = !feed.querySelector('.card-msg') ||
        feed.scrollHeight - feed.scrollTop - feed.clientHeight < 90;
}

function scrollToLatest() {
    feed.scrollTop = feed.scrollHeight;
    updateJumpButton();
}

async function readChatStream(response, onText) {
    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
    let pending = '';
    try {
        while (true) {
            const {value, done} = await reader.read();
            if (done) throw new Error('Connection interrupted. Please retry.');
            pending += value;
            const lines = pending.split('\n');
            pending = lines.pop();
            for (const line of lines) {
                if (!line.trim()) continue;
                const event = JSON.parse(line);
                if (event.error) throw new Error(event.error);
                if (event.done) return event.done;
                if (event.delta) onText(event.delta);
            }
        }
    } finally {
        reader.releaseLock();
    }
}

if (feed) {
    for (const article of feed.querySelectorAll(':scope > .card-msg')) {
        prepareMessage(article, article.querySelector('.markdown-body').textContent);
    }
    syncConversationState();
    const target = /^#message-\d+$/.test(location.hash) && document.getElementById(location.hash.slice(1));
    if (target) target.scrollIntoView({block:'center'});
    else if (!document.getElementById('welcomeStage')) scrollToLatest();
    jumpLatest.onclick = () => feed.scrollTo({
        top: feed.scrollHeight,
        behavior: document.documentElement.dataset.motion === 'reduce' ||
            matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth'
    });
    feed.addEventListener('scroll', updateJumpButton, {passive:true});
    feed.addEventListener('load', updateJumpButton, true);
    new ResizeObserver(updateJumpButton).observe(feed);
    editNotice.querySelector('button').onclick = () => finishEditing(true);
    input.addEventListener('keydown', event => {
        if (event.key === 'Escape' && savedDraft !== null) {
            event.stopPropagation();
            finishEditing(true);
        }
    });
}
