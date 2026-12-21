(() => {
    const dialog = document.getElementById('commandPalette');
    const query = document.getElementById('paletteInput');
    const listEl = document.getElementById('paletteList');
    const trigger = document.getElementById('openPalette');
    if (!dialog || !query || !listEl) return;

    let activeIndex = 0;
    let visibleItems = [];
    let lastFocus = null;

    function buildCommands() {
        const cmds = [
            { group: 'Actions', label: 'New chat', hint: 'Action', run: () => document.querySelector('form[action="/chats/new"]')?.requestSubmit() },
            { group: 'Actions', label: 'Search conversations', hint: 'Ctrl+K', run: () => typeof focusSearch === 'function' ? focusSearch() : document.getElementById('chatSearch')?.focus() },
            { group: 'Actions', label: 'Open Images gallery', hint: 'Library', run: () => document.querySelector('[data-gallery]')?.click() },
            { group: 'Actions', label: 'Open My files library', hint: 'Library', run: () => document.querySelector('[data-library="documents"]')?.click() },
            { group: 'Actions', label: 'Open Appearance settings', hint: 'Settings', run: () => window.documindAppearance?.open('preferences') },
            { group: 'Actions', label: 'Open Usage & activity', hint: 'Settings', run: () => window.documindAppearance?.open('usage') },
            { group: 'Actions', label: 'Open Personalization', hint: 'Memory', run: () => document.getElementById('openMemory')?.click() },
            { group: 'Actions', label: 'Export conversation (Markdown)', hint: 'Export', run: () => window.documindExport?.markdown() },
            { group: 'Actions', label: 'Print / Save as PDF', hint: 'Export', run: () => window.documindExport?.print() },
            { group: 'Actions', label: 'Toggle sidebar', hint: 'Layout', run: () => { if (typeof setCollapsed === 'function') setCollapsed(!document.getElementById('sidebarRail')?.classList.contains('collapsed')); } },
            { group: 'Themes', label: 'Theme: Cosmic (Original)', hint: 'Theme', run: () => window.documindAppearance?.setTheme('cosmic') },
            { group: 'Themes', label: 'Theme: Aurora (Teal & Violet)', hint: 'Theme', run: () => window.documindAppearance?.setTheme('aurora') },
            { group: 'Themes', label: 'Theme: Midnight (Minimal Dark)', hint: 'Theme', run: () => window.documindAppearance?.setTheme('midnight') },
            { group: 'Themes', label: 'Theme: Nebula (Deep Purple)', hint: 'Theme', run: () => window.documindAppearance?.setTheme('nebula') },
        ];
        for (const row of document.querySelectorAll('#sessionList .session-row')) {
            const link = row.querySelector('.session-link');
            if (!link) continue;
            cmds.push({
                group: 'Conversations',
                label: link.title || link.textContent.trim(),
                hint: row.dataset.pinned === 'true' ? 'Pinned' : 'Chat',
                run: () => { location.assign(link.href); }
            });
        }
        return cmds;
    }

    function render() {
        const q = query.value.trim().toLowerCase();
        const all = buildCommands();
        visibleItems = all.filter(c => !q || (c.label + ' ' + c.group + ' ' + c.hint).toLowerCase().includes(q));
        activeIndex = 0;
        listEl.replaceChildren();
        if (!visibleItems.length) {
            const empty = document.createElement('li');
            empty.className = 'palette-empty';
            empty.textContent = 'No matching commands or chats';
            listEl.append(empty);
            return;
        }
        let lastGroup = '';
        visibleItems.forEach((item, idx) => {
            if (item.group !== lastGroup) {
                lastGroup = item.group;
                const heading = document.createElement('li');
                heading.className = 'palette-section';
                heading.setAttribute('aria-hidden', 'true');
                heading.textContent = lastGroup;
                listEl.append(heading);
            }
            const li = document.createElement('li');
            const btn = document.createElement('button');
            btn.type = 'button';
            btn.setAttribute('role', 'option');
            btn.setAttribute('aria-selected', String(idx === activeIndex));
            const label = document.createElement('span');
            label.className = 'palette-label';
            label.textContent = item.label;
            const hint = document.createElement('span');
            hint.className = 'palette-hint';
            hint.textContent = item.hint;
            btn.append(label, hint);
            btn.onclick = () => runItem(idx);
            btn.onpointerenter = () => setActive(idx);
            li.append(btn);
            listEl.append(li);
        });
    }

    function setActive(idx) {
        const btns = listEl.querySelectorAll('button[role="option"]');
        if (!btns.length) return;
        activeIndex = (idx + btns.length) % btns.length;
        btns.forEach((b, i) => b.setAttribute('aria-selected', String(i === activeIndex)));
        btns[activeIndex]?.scrollIntoView({ block: 'nearest' });
    }

    function runItem(idx) {
        const item = visibleItems[idx];
        if (!item) return;
        dialog.close();
        item.run();
    }

    function openPalette() {
        if (dialog.open) return;
        lastFocus = document.activeElement;
        query.value = '';
        render();
        dialog.showModal();
        query.focus();
    }

    trigger?.addEventListener('click', openPalette);
    query.addEventListener('input', render);
    dialog.addEventListener('click', e => { if (e.target === dialog) dialog.close(); });
    dialog.addEventListener('close', () => { lastFocus?.focus?.({ preventScroll: true }); });
    dialog.addEventListener('keydown', e => {
        if (e.key === 'ArrowDown') { e.preventDefault(); setActive(activeIndex + 1); }
        else if (e.key === 'ArrowUp') { e.preventDefault(); setActive(activeIndex - 1); }
        else if (e.key === 'Enter') { e.preventDefault(); runItem(activeIndex); }
    });
    document.addEventListener('keydown', e => {
        if (e.isComposing || (document.querySelector('dialog[open]') && !dialog.open)) return;
        if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key.toLowerCase() === 'k') {
            e.preventDefault();
            if (dialog.open) dialog.close();
            else openPalette();
        }
    });
    window.documindPalette = { open: openPalette };
})();
