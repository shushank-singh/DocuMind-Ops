(() => {
    const get = id => document.getElementById(id);
    const dialog = get('settingsDialog');
    const form = get('preferences');
    const usage = get('usagePanel');
    const nav = dialog.querySelectorAll('button[aria-controls]');
    const storageKey = 'documind.preferences.v1';
    const root = document.documentElement;
    const defaults = {
        theme: 'cosmic',
        bgIntensity: '100',
        fontSize: '16',
        readingWidth: 'comfortable',
        spacing: 'normal',
        accent: 'violet',
        motion: 'system',
        ...Object.fromEntries(new FormData(form))
    };
    const VALID_THEMES = new Set(['cosmic', 'aurora', 'midnight', 'nebula']);
    const VALID_WIDTHS = new Set(['compact', 'comfortable', 'wide']);
    let saved = {...defaults};
    try {
        const stored = JSON.parse(localStorage.getItem(storageKey));
        for (const key of Object.keys(defaults)) {
            const val = stored?.[key];
            if (val === undefined || val === null) continue;
            if (key === 'theme' && VALID_THEMES.has(val)) saved[key] = val;
            else if (key === 'readingWidth' && VALID_WIDTHS.has(val)) saved[key] = val;
            else if (key === 'bgIntensity') { const n = Math.min(100, Math.max(0, Number(val))); if (!Number.isNaN(n)) saved[key] = String(n); }
            else if (key === 'fontSize') { const n = Math.min(22, Math.max(14, Number(val))); if (!Number.isNaN(n)) saved[key] = String(n); }
            else if (form.elements.namedItem(key)?.options && [...form.elements.namedItem(key).options].some(o => o.value === val)) saved[key] = val;
        }
    } catch { /* Browser storage may be unavailable. */ }

    function applyAppearance(values) {
        const theme = VALID_THEMES.has(values.theme) ? values.theme : 'cosmic';
        const width = VALID_WIDTHS.has(values.readingWidth) ? values.readingWidth : 'comfortable';
        const bgInt = Math.min(100, Math.max(0, Number(values.bgIntensity ?? 100)));
        const fSize = Math.min(22, Math.max(14, Number(values.fontSize ?? 16)));
        root.dataset.theme = theme;
        root.dataset.readingWidth = width;
        root.dataset.spacing = values.spacing || 'normal';
        root.dataset.accent = values.accent || 'violet';
        root.dataset.motion = values.motion || 'system';
        delete root.dataset.size;
        root.style.setProperty('--bg-intensity', String(bgInt / 100));
        root.style.setProperty('--assistant-font-size', fSize + 'px');
        if (get('bgIntensityOut')) get('bgIntensityOut').textContent = bgInt + '%';
        if (get('fontSizeOut')) get('fontSizeOut').textContent = fSize + 'px';
    }
    window.documindAppearance = {
        getSaved: () => ({...saved}),
        setTheme(theme) {
            if (!VALID_THEMES.has(theme)) return;
            saved.theme = theme;
            applyAppearance(saved);
            try { localStorage.setItem(storageKey, JSON.stringify(saved)); } catch {}
            showToast('Theme set to ' + theme.charAt(0).toUpperCase() + theme.slice(1), 'success');
        },
        open(section = 'preferences') {
            for (const [key, value] of Object.entries(saved)) {
                const el = form.elements.namedItem(key);
                if (el) el.value = value;
            }
            applyAppearance(saved);
            showSection(section === 'usage' ? usage.id : form.id);
            dialog.showModal();
            dialog.scrollTop = 0;
        }
    };
    function applyDefaults(values) {
        input.dataset.enter = values.enter;
        get('sendBtn').setAttribute('aria-keyshortcuts', values.enter === 'send' ? 'Enter' : 'Control+Enter Meta+Enter');
        preferredStyle = values.style;
        if (get('chatModel')) get('chatModel').value = values.model;
        selectTool('auto', false);
    }
    applyAppearance(saved);
    applyDefaults(saved);
    if (!location.hash && jumpLatest.hidden) scrollToLatest();

    form.oninput = form.onchange = () => applyAppearance(Object.fromEntries(new FormData(form)));
    form.onreset = () => setTimeout(() => applyAppearance(defaults), 0);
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
    get('openSettings').onclick = () => window.documindAppearance.open('preferences');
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
        const modes = {chat:'Chat', rag:'Files', agent:'Tasks', web:'Web', image:'Image', export:'Downloads'};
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
