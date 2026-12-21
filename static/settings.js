(() => {
    const get = id => document.getElementById(id);
    const dialog = get('settingsDialog');
    const form = get('preferences');
    const usage = get('usagePanel');
    const nav = dialog.querySelectorAll('button[aria-controls]');
    const storageKey = 'documind.preferences.v1';
    const root = document.documentElement;
    const defaults = Object.fromEntries(new FormData(form));
    let saved = {...defaults};
    try {
        const stored = JSON.parse(localStorage.getItem(storageKey));
        for (const key of Object.keys(defaults)) {
            if ([...form.elements.namedItem(key).options].some(option => option.value === stored?.[key])) {
                saved[key] = stored[key];
            }
        }
    } catch { /* Browser storage may be unavailable. */ }

    function applyAppearance(values) {
        for (const key of ['size', 'spacing', 'accent', 'motion']) root.dataset[key] = values[key];
    }
    function applyDefaults(values) {
        input.dataset.enter = values.enter;
        get('sendBtn').setAttribute('aria-keyshortcuts', values.enter === 'send' ? 'Enter' : 'Control+Enter Meta+Enter');
        responseMode.value = values.style;
        if (get('chatModel')) get('chatModel').value = values.model;
        updatePlaceholder(get('sendForm').elements.mode.value);
    }
    applyAppearance(saved);
    applyDefaults(saved);
    if (!location.hash && jumpLatest.hidden) scrollToLatest();

    form.onchange = () => applyAppearance(Object.fromEntries(new FormData(form)));
    form.onreset = () => applyAppearance(defaults);
    form.onsubmit = event => {
        event.preventDefault();
        saved = Object.fromEntries(new FormData(form));
        applyDefaults(saved);
        dialog.close();
        try {
            localStorage.setItem(storageKey, JSON.stringify(saved));
            showToast('Preferences saved', 'success');
        } catch {
            showToast('Browser storage unavailable. Changes apply to this page only.', 'error');
        }
    };
    get('settingsMemory').onclick = () => openMemoryEditor();

    function showSection(panel) {
        for (const button of nav) button.setAttribute('aria-pressed', String(button.getAttribute('aria-controls') === panel));
        form.hidden = panel !== form.id;
        usage.hidden = panel !== usage.id;
        if (!usage.hidden) loadUsage();
    }
    for (const button of nav) button.onclick = () => showSection(button.getAttribute('aria-controls'));
    get('openSettings').onclick = () => {
        for (const [key, value] of Object.entries(saved)) form.elements.namedItem(key).value = value;
        showSection(form.id);
        dialog.showModal();
        dialog.scrollTop = 0;
    };
    dialog.onclose = () => {
        applyAppearance(saved);
        request?.abort();
    };

    const number = new Intl.NumberFormat();
    const dayLabel = date => new Date(date + 'T00:00:00Z').toLocaleDateString(undefined,
        {month: 'short', day: 'numeric', timeZone: 'UTC'});
    function drawUsage(data) {
        get('usageReplies').textContent = number.format(data.replies);
        get('usageIn').textContent = number.format(data.input_tokens);
        get('usageOut').textContent = number.format(data.output_tokens);
        get('usageTime').textContent = data.average_ms === null ? '—'
            : data.average_ms < 1000 ? data.average_ms + ' ms' : (data.average_ms / 1000).toFixed(1) + ' s';
        const days = Object.entries(data.daily);
        const peak = Math.max(1, ...Object.values(data.daily));
        get('firstDay').textContent = dayLabel(days[0][0]);
        get('usageDay').textContent = 'Today · ' + days.at(-1)[1];
        get('usageBars').replaceChildren(...days.map(([date, count]) => {
            const bar = document.createElement('button');
            bar.type = 'button';
            bar.title = dayLabel(date) + ' · ' + number.format(count);
            bar.setAttribute('aria-label', bar.title);
            bar.style.setProperty('--height', (count / peak * 100) + '%');
            if (!count) bar.classList.add('empty');
            bar.onclick = bar.onfocus = bar.onmouseenter = () => get('usageDay').textContent = bar.title;
            return bar;
        }));
        const modes = {chat:'Chat', rag:'RAG', agent:'Agent', web:'Web', image:'Image'};
        get('usageModes').replaceChildren(...Object.entries(modes).map(([key, label]) => {
            const badge = document.createElement('span');
            badge.textContent = label + ' · ' + number.format(data.modes[key] || 0);
            return badge;
        }));
        const {used, limit, seconds} = data.rate;
        get('rateBar').max = limit;
        get('rateBar').value = used;
        get('rateLabel').textContent = used + ' of ' + limit + ' used';
        get('rateNote').textContent = 'Last ' + seconds + ' seconds on this server process, shared by your IP. Refresh for a new reading.';
    }

    let request;
    async function loadUsage() {
        request?.abort();
        const controller = request = new AbortController();
        get('usageData').hidden = true;
        get('usageStatus').textContent = 'Loading activity…';
        get('refreshUsage').disabled = true;
        try {
            const response = await fetch('/api/usage?days=' + get('usageDays').value,
                {signal: controller.signal, cache: 'no-store'});
            if (!response.ok) throw new Error();
            const data = await response.json();
            if (controller.signal.aborted) return;
            drawUsage(data);
            get('usageStatus').textContent = data.replies ? '' : 'No saved replies in this period yet.';
            get('usageData').hidden = false;
        } catch {
            if (!controller.signal.aborted) get('usageStatus').textContent = 'Could not load usage. Press refresh to retry.';
        } finally {
            if (request === controller) get('refreshUsage').disabled = false;
        }
    }
    get('refreshUsage').onclick = get('usageDays').onchange = loadUsage;
})();
