// Some mobile browsers resize only the visual viewport for the on-screen keyboard.
(() => {
    const root = document.documentElement;
    const viewport = window.visualViewport;
    const drawer = document.getElementById('paramsDrawer');
    const menu = document.querySelector('.btn-menu');
    let frame;
    function measure() {
        frame = null;
        // Do not resize or reposition the workspace during pinch zoom.
        if (viewport && Math.abs(viewport.scale - 1) > .01) return;
        const height = Math.round(viewport?.height || window.innerHeight);
        const top = Math.round(viewport?.offsetTop || 0);
        if (height < window.innerHeight - 1) root.style.setProperty('--app-height', height + 'px');
        else root.style.removeProperty('--app-height');
        root.style.setProperty('--app-top', top + 'px');
        root.classList.toggle('short-screen', height <= 520);
        root.classList.toggle('tiny-screen', height <= 360);
        root.classList.toggle('keyboard-tight', height <= 275 && document.activeElement === input);
    }
    function schedule() {
        if (!frame) frame = requestAnimationFrame(measure);
    }
    measure();
    viewport?.addEventListener('resize', schedule);
    viewport?.addEventListener('scroll', schedule);
    window.addEventListener('resize', schedule);
    input.addEventListener('focus', schedule);
    input.addEventListener('blur', schedule);
    new ResizeObserver(schedule).observe(document.body);

    // Reflow existing drafts when rotating the phone or collapsing the sidebar.
    let previousWidth = input.clientWidth;
    new ResizeObserver(() => {
        if (input.clientWidth !== previousWidth) {
            previousWidth = input.clientWidth;
            input.style.height = 'auto';
            input.style.height = input.scrollHeight + 'px';
        }
    }).observe(input);

    document.addEventListener('pointerdown', event => {
        if (!drawer.classList.contains('hidden') && !event.target.closest('#paramsButton, #paramsDrawer')) {
            if (compactScreen.matches || root.classList.contains('short-screen')) toggleParams(false);
        }
    });
    drawer.addEventListener('keydown', event => {
        if (event.key === 'Escape') {
            toggleParams(false);
            document.getElementById('paramsButton').focus();
            event.stopPropagation();
        }
    });
    compactScreen.addEventListener('change', () => {
        if (compactScreen.matches && rail.contains(document.activeElement)) menu.focus();
    });
})();
