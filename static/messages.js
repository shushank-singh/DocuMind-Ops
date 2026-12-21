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

function exportChatMarkdown() {
    const msgs = [...document.querySelectorAll('#messageFeed > .card-msg')];
    if (!msgs.length) return showToast('No messages to export yet.', 'warning');
    const title = document.querySelector('.topbar-title h2')?.textContent.trim() || 'DocuMind Chat';
    const lines = ['# ' + title, ''];
    for (const msg of msgs) {
        const who = msg.classList.contains('user') ? 'You' : 'DocuMind';
        const body = msg.querySelector('.markdown-body');
        const text = (body?.innerText || body?.textContent || '').trim();
        lines.push('## ' + who, '', text, '');
    }
    const slug = title.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 48) || 'documind-chat';
    const blob = new Blob([lines.join('\n')], { type: 'text/markdown;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = slug + '.md';
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    showToast('Conversation exported as Markdown', 'success');
}
window.documindExport = {
    markdown: exportChatMarkdown,
    print: () => window.print(),
};
document.getElementById('exportMarkdown')?.addEventListener('click', () => {
    document.getElementById('chatOptions').hidden = true;
    document.getElementById('moreChat')?.setAttribute('aria-expanded', 'false');
    exportChatMarkdown();
});
document.getElementById('printChat')?.addEventListener('click', () => {
    document.getElementById('chatOptions').hidden = true;
    document.getElementById('moreChat')?.setAttribute('aria-expanded', 'false');
    window.print();
});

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
        if (button.hasAttribute('data-tooltip')) button.setAttribute('data-tooltip', 'Copied');
        button.setAttribute('aria-label', 'Copied');
        button.copyTimeout = setTimeout(() => {
            button.classList.remove('copied');
            if (button.hasAttribute('data-tooltip')) button.setAttribute('data-tooltip', label);
            button.setAttribute('aria-label', label);
        }, 1600);
    } catch {
        showToast('Clipboard unavailable. Select the text to copy it.', 'error');
    }
}

const LANG_LABELS = {
    py: 'Python', python: 'Python', js: 'JavaScript', javascript: 'JavaScript',
    ts: 'TypeScript', typescript: 'TypeScript', jsx: 'JSX', tsx: 'TSX',
    json: 'JSON', css: 'CSS', html: 'HTML', xml: 'XML', svg: 'SVG',
    sh: 'Shell', bash: 'Bash', zsh: 'Shell', ps1: 'PowerShell', powershell: 'PowerShell',
    sql: 'SQL', md: 'Markdown', markdown: 'Markdown', yml: 'YAML', yaml: 'YAML',
    cpp: 'C++', c: 'C', java: 'Java', go: 'Go', rs: 'Rust', rust: 'Rust',
};

const KEYWORDS = new Set([
    'def', 'class', 'return', 'import', 'from', 'as', 'if', 'elif', 'else', 'for', 'while', 'in',
    'not', 'and', 'or', 'is', 'None', 'True', 'False', 'try', 'except', 'finally', 'raise', 'with',
    'yield', 'lambda', 'async', 'await', 'const', 'let', 'var', 'function', 'new', 'this', 'typeof',
    'instanceof', 'export', 'default', 'extends', 'implements', 'interface', 'type', 'enum', 'null',
    'undefined', 'true', 'false', 'break', 'continue', 'switch', 'case', 'do', 'throw', 'catch',
    'SELECT', 'FROM', 'WHERE', 'JOIN', 'LEFT', 'RIGHT', 'INNER', 'OUTER', 'ON', 'GROUP', 'BY',
    'ORDER', 'LIMIT', 'INSERT', 'INTO', 'VALUES', 'UPDATE', 'SET', 'DELETE', 'CREATE', 'TABLE',
    'ALTER', 'DROP', 'AS', 'AND', 'OR', 'NOT', 'NULL', 'public', 'private', 'protected', 'static',
    'void', 'int', 'float', 'double', 'boolean', 'bool', 'string', 'fn', 'pub', 'struct',
    'impl', 'match', 'package', 'func',
]);
const HASH_COMMENT_LANGS = new Set(['py', 'python', 'sh', 'bash', 'zsh', 'ps1', 'powershell', 'yml', 'yaml', 'rb', 'ruby', 'r', 'toml']);
const TOKEN_SLASH = /(\/\/[^\n]*|\/\*[\s\S]*?\*\/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`|\b\d+(?:\.\d+)?(?:[eE][+-]?\d+)?\b|\b[A-Za-z_][A-Za-z0-9_]*\b(?=\s*\()|\b[A-Za-z_][A-Za-z0-9_]*\b)/g;
const TOKEN_HASH = /(#[^\n]*|\/\/[^\n]*|\/\*[\s\S]*?\*\/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`|\b\d+(?:\.\d+)?(?:[eE][+-]?\d+)?\b|\b[A-Za-z_][A-Za-z0-9_]*\b(?=\s*\()|\b[A-Za-z_][A-Za-z0-9_]*\b)/g;

function highlightCode(codeEl, rawLang) {
    const lang = (rawLang || '').toLowerCase();
    if (!codeEl || ['text', 'txt', 'plain', 'plaintext', 'output', 'md', 'markdown'].includes(lang)) return;
    const text = codeEl.textContent || '';
    if (!text || text.length > 24000) return;
    const re = HASH_COMMENT_LANGS.has(lang) ? TOKEN_HASH : TOKEN_SLASH;
    const frag = document.createDocumentFragment();
    let last = 0;
    re.lastIndex = 0;
    let m;
    while ((m = re.exec(text)) !== null) {
        const tok = m[0];
        let cls = '';
        if (tok.startsWith('//') || tok.startsWith('/*') || tok.startsWith('#')) cls = 'tok-com';
        else if (tok[0] === '`') {
            if (tok.includes('${') && ['js', 'javascript', 'ts', 'typescript', 'jsx', 'tsx'].includes(lang)) {
                if (m.index > last) frag.append(text.slice(last, m.index));
                const tplParts = tok.split(/(\$\{[^}]+\})/);
                for (const part of tplParts) {
                    if (!part) continue;
                    const s = document.createElement('span');
                    s.className = part.startsWith('${') ? 'tok-kw' : 'tok-str';
                    s.textContent = part;
                    frag.append(s);
                }
                last = m.index + tok.length;
                continue;
            }
            cls = 'tok-str';
        }
        else if (tok[0] === '"' || tok[0] === "'") cls = 'tok-str';
        else if (/^\d/.test(tok)) cls = 'tok-num';
        else if (KEYWORDS.has(tok)) cls = 'tok-kw';
        else if (/^[A-Z]/.test(tok) && /[a-z]/.test(tok)) cls = 'tok-type';
        else if (text.slice(re.lastIndex).match(/^\s*\(/)) cls = 'tok-fn';
        if (!cls) continue;
        if (m.index > last) frag.append(text.slice(last, m.index));
        const span = document.createElement('span');
        span.className = cls;
        span.textContent = tok;
        frag.append(span);
        last = m.index + tok.length;
    }
    if (last < text.length) frag.append(text.slice(last));
    codeEl.replaceChildren(frag);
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
        const rawLang = code.className.match(/language-([\w+#.-]+)/)?.[1] || '';
        const rawText = code.textContent || '';
        bar.querySelector('span').textContent = LANG_LABELS[rawLang.toLowerCase()] || rawLang || 'Code';
        const button = bar.querySelector('button');
        button.onclick = () => copyContent(button, rawText);
        const lineCount = rawText.trimEnd().split('\n').length;
        if (lineCount >= 18) {
            const group = document.createElement('div');
            group.className = 'code-tools-actions';
            const toggle = document.createElement('button');
            toggle.type = 'button';
            toggle.className = 'message-action code-toggle';
            toggle.textContent = 'Expand (' + lineCount + ' lines)';
            toggle.setAttribute('aria-expanded', 'false');
            pre.classList.add('is-collapsed');
            toggle.onclick = () => {
                const collapsed = pre.classList.toggle('is-collapsed');
                toggle.textContent = collapsed ? 'Expand (' + lineCount + ' lines)' : 'Collapse';
                toggle.setAttribute('aria-expanded', String(!collapsed));
            };
            button.replaceWith(group);
            group.append(toggle, button);
        }
        highlightCode(code, rawLang);
        const wrap = document.createElement('div');
        wrap.className = 'code-block';
        pre.before(wrap);
        wrap.append(bar, pre);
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
    actions.querySelectorAll('.message-action[title]').forEach(btn => {
        if (!btn.hasAttribute('data-tooltip')) btn.setAttribute('data-tooltip', btn.title);
    });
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
