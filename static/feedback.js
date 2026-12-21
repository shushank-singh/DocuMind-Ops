const toastBox = document.getElementById('toast');
let toastTimer;

function dismissToast() {
    clearTimeout(toastTimer);
    toastBox.classList.add('hidden');
}

function scheduleDismiss(delay) {
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
        if (!toastBox.matches(':focus-within, :hover')) dismissToast();
    }, delay);
}

function showToast(message, tone = 'info') {
    toastBox.dataset.tone = tone;
    toastBox.classList.remove('hidden');
    const textEl = document.getElementById('toastText');
    textEl.setAttribute('role', tone === 'error' || tone === 'warning' ? 'alert' : 'status');
    textEl.textContent = message;
    scheduleDismiss(tone === 'error' ? 8500 : tone === 'warning' ? 5200 : 3200);
}

toastBox.querySelector('button').onclick = dismissToast;
toastBox.addEventListener('mouseleave', () => scheduleDismiss(2500));
toastBox.addEventListener('focusout', () => scheduleDismiss(2500));

function beginReply(data) {
    const indicator = document.getElementById('thinkingIndicator');
    const announcement = document.getElementById('replyStatus');
    const elapsed = document.getElementById('taskTime');
    const button = document.getElementById('sendBtn');
    const modes = {
        chat: ['sparkles', 'Preparing a reply'],
        agent: ['bot', 'Working on your task'],
        rag: ['files', 'Checking your documents'],
        image: ['image', 'Creating your image'],
        web: ['globe', 'Searching the web'],
        coding: ['code-xml', 'Working on your code'],
        learning: ['brain', 'Preparing an explanation'],
        creative: ['pencil', 'Writing a draft'],
        interview: ['user-round', 'Preparing your interview'],
        math: ['sliders-horizontal', 'Solving the problem'],
        variation: ['image', 'Creating a new version'],
        export: ['download', 'Preparing your file']
    };
    const mode = data.get('mode') === 'chat' ? data.get('response_mode') : data.get('mode');
    const [icon, label] = modes[mode] || modes.chat;
    announcement.textContent = '';
    indicator.dataset.mode = mode;
    indicator.querySelector('use').setAttribute('href', '/static/icons.svg#' + icon);
    elapsed.textContent = '';
    indicator.classList.remove('hidden');
    document.getElementById('taskLabel').textContent = label;
    button.setAttribute('aria-busy', 'true');
    const start = performance.now();
    const timer = setInterval(() => {
        const seconds = Math.floor((performance.now() - start) / 1000);
        if (seconds >= 2) elapsed.textContent = seconds + 's';
    }, 1000);

    function hideWaiting() {
        clearInterval(timer);
        indicator.classList.add('hidden');
    }
    let completed = false;
    return {
        writing() {
            hideWaiting();
            announcement.textContent = 'Writing reply';
        },
        complete(image) {
            completed = true;
            hideWaiting();
            announcement.textContent = image ? 'Image ready' : 'Reply ready';
        },
        finish() {
            hideWaiting();
            button.removeAttribute('aria-busy');
            if (!completed) announcement.textContent = '';
        }
    };
}
