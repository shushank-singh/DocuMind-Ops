const rail = document.getElementById('sidebarRail');
const compactScreen = matchMedia('(max-width: 960px)');
const collapse = document.getElementById('collapseRail');
const search = document.getElementById('chatSearch');
const list = document.getElementById('sessionList');
const actions = document.getElementById('chatActions');
const chatDialog = document.getElementById('chatDialog');
const renameInput = document.getElementById('renameInput');
const dialogError = document.getElementById('chatDialogError');
const confirmAction = document.getElementById('confirmAction');
const libraryItems = document.getElementById('libraryItems');
let selectedRow;
let dialogRow;
let collapsed = false;
try { collapsed = localStorage.getItem('documind.sidebar.v2') === 'collapsed'; } catch {}

function toggleSidebar(open) {
    closeActions();
    const mobile = compactScreen.matches;
    const wasOpen = rail.classList.contains('open');
    document.querySelector('.btn-menu')?.setAttribute('aria-expanded', String(mobile && open));
    rail.classList.toggle('open', mobile && open);
    rail.classList.toggle('collapsed', !mobile && collapsed);
    rail.inert = mobile && !open;
    document.querySelector('.workspace').inert = mobile && open;
    document.getElementById('railBackdrop').classList.toggle('open', mobile && open);
    const label = collapsed ? 'Expand sidebar' : 'Collapse sidebar';
    collapse.title = label;
    collapse.setAttribute('aria-label', label);
    collapse.setAttribute('aria-expanded', String(!collapsed));
    if (mobile && (open || wasOpen)) {
        document.querySelector(open ? '.btn-close-rail' : '.btn-menu')?.focus({preventScroll:true});
    }
}

function setCollapsed(value) {
    collapsed = value;
    try { localStorage.setItem('documind.sidebar.v2', value ? 'collapsed' : 'expanded'); } catch {}
    toggleSidebar(false);
}

function focusSearch() {
    if (compactScreen.matches) toggleSidebar(true);
    else setCollapsed(false);
    search.focus();
    search.select();
}

collapse.onclick = () => setCollapsed(!collapsed);
document.getElementById('openSearch').onclick = focusSearch;
compactScreen.addEventListener('change', () => toggleSidebar(false));
if (/Mac|iPhone|iPad/.test(navigator.platform)) rail.querySelector('kbd').textContent = '⌘ K';

// Compare local calendar days, including days crossing a daylight saving boundary.
function calendarDay(date) {
    return Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()) / 86400000;
}

function groupChats() {
    const today = calendarDay(new Date());
    const groups = new Map(['Pinned', 'Today', 'Yesterday', 'Previous 7 days', 'Older'].map(label => [label, []]));
    const rows = Array.from(list.querySelectorAll('.session-row'));
    rows.sort((a, b) => Date.parse(b.dataset.activity) - Date.parse(a.dataset.activity));
    for (const row of rows) {
        const age = today - calendarDay(new Date(row.dataset.activity));
        const label = row.dataset.pinned === 'true' ? 'Pinned' : age <= 0 ? 'Today'
            : age === 1 ? 'Yesterday' : age <= 7 ? 'Previous 7 days' : 'Older';
        groups.get(label).push(row);
    }
    list.replaceChildren();
    for (const [label, members] of groups) {
        if (!members.length) continue;
        const section = document.createElement('section');
        const heading = document.createElement('h2');
        heading.textContent = label;
        section.append(heading, ...members);
        list.append(section);
    }
    const empty = document.createElement('p');
    empty.className = 'empty-hint';
    empty.textContent = 'No matching chats';
    list.append(empty);
    filterChats();
}

function filterChats() {
    const query = search.value.trim().toLocaleLowerCase();
    let found = false;
    for (const section of list.querySelectorAll('section')) {
        for (const row of section.querySelectorAll('.session-row')) {
            row.hidden = !row.querySelector('.session-link').title.toLocaleLowerCase().includes(query);
        }
        section.hidden = !section.querySelector('.session-row:not([hidden])');
        if (!section.hidden) found = true;
    }
    list.querySelector('.empty-hint').hidden = found;
}
search.addEventListener('input', filterChats);

function setTitle(row, title) {
    const link = row.querySelector('.session-link');
    link.title = title;
    link.querySelector('span').textContent = title;
    row.querySelector('button').setAttribute('aria-label', 'Options for ' + title);
    if (row.classList.contains('active')) document.querySelector('.topbar-title h2').textContent = title;
}

function updateActiveChat(id, title) {
    const row = list.querySelector('.active');
    if (!row || String(id) !== row.dataset.id) {
        location.assign('/?chat_id=' + id);
        return;
    }
    if (title) setTitle(row, title);
    closeActions();
    row.dataset.activity = new Date().toISOString();
    groupChats();
}

function closeActions() {
    actions.hidden = true;
    selectedRow?.querySelector('button').setAttribute('aria-expanded', 'false');
    selectedRow = null;
}

list.addEventListener('click', event => {
    const button = event.target.closest('.chat-menu-button');
    if (!button) return;
    const row = button.closest('.session-row');
    const alreadyOpen = row === selectedRow;
    closeActions();
    if (alreadyOpen) return;
    selectedRow = row;
    const pinned = row.dataset.pinned === 'true';
    actions.querySelector('[data-action="pin"]').hidden = pinned;
    actions.querySelector('[data-action="unpin"]').hidden = !pinned;
    button.setAttribute('aria-expanded', 'true');
    actions.hidden = false;
    const box = button.getBoundingClientRect();
    const parent = rail.getBoundingClientRect();
    actions.style.left = Math.max(6, box.right - parent.left - actions.offsetWidth) + 'px';
    const top = box.bottom + actions.offsetHeight + 8 < parent.bottom
        ? box.bottom + 4 : box.top - actions.offsetHeight - 4;
    actions.style.top = Math.max(4, top - parent.top) + rail.scrollTop + 'px';
    actions.querySelector('button:not([hidden])').focus({preventScroll:true});
});
list.addEventListener('scroll', closeActions);
window.addEventListener('resize', closeActions);
document.addEventListener('click', event => {
    if (!event.target.closest('.chat-menu-button, #chatActions')) closeActions();
});

async function changeChat(row, action, title = '') {
    const path = '/chats/' + row.dataset.id + (action === 'delete' ? '/delete' : '/manage');
    const response = await fetch(path, {
        method: 'POST', headers: {Accept: 'application/json'},
        body: new URLSearchParams({action, title})
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || 'Could not update chat.');
    if (action === 'delete') {
        if (row.classList.contains('active')) {
            location.assign('/');
            return;
        }
        row.remove();
    } else {
        row.dataset.pinned = String(data.pinned);
        setTitle(row, data.title);
    }
    groupChats();
    showToast({rename:'Chat renamed', pin:'Chat pinned', unpin:'Chat unpinned', delete:'Chat deleted'}[action], 'success');
}

function openDialog(title, action) {
    dialogError.textContent = '';
    document.getElementById('chatDialogTitle').textContent = title;
    chatDialog.dataset.action = action;
    libraryItems.hidden = action !== 'library';
    chatDialog.querySelector('footer').hidden = action === 'library';
    renameInput.hidden = action !== 'rename';
    renameInput.required = !renameInput.hidden;
    chatDialog.showModal();
}

function editChat(row, action) {
    dialogRow = row;
    const deleting = action === 'delete';
    const title = row.querySelector('.session-link').title;
    document.getElementById('chatDialogText').textContent = deleting
        ? 'Delete “' + title + '” and all its messages, documents and images? This cannot be undone.' : '';
    renameInput.value = title;
    confirmAction.textContent = deleting ? 'Delete chat' : 'Save changes';
    openDialog(deleting ? 'Delete chat?' : 'Rename chat', action);
    if (deleting) chatDialog.querySelector('footer button').focus();
    else { renameInput.focus(); renameInput.select(); }
}

actions.addEventListener('click', async event => {
    const action = event.target.closest('button')?.dataset.action;
    if (!action || !selectedRow) return;
    const row = selectedRow;
    closeActions();
    row.querySelector('button').focus({preventScroll:true});
    if (['rename', 'delete'].includes(action)) editChat(row, action);
    else {
        try { await changeChat(row, action); }
        catch (error) { showToast(error.message, 'error'); }
    }
});
document.getElementById('deleteActive').onclick = () => editChat(list.querySelector('.active'), 'delete');
document.getElementById('chatDialogForm').onsubmit = async event => {
    event.preventDefault();
    if (chatDialog.dataset.action === 'library' || confirmAction.disabled) return;
    confirmAction.disabled = true;
    try {
        await changeChat(dialogRow, chatDialog.dataset.action, renameInput.value);
        chatDialog.close();
    } catch (error) { dialogError.textContent = error.message; }
    finally { confirmAction.disabled = false; }
};

for (const button of rail.querySelectorAll('[data-library]')) {
    button.onclick = async () => {
        const type = button.dataset.library;
        const description = document.getElementById('chatDialogText');
        description.textContent = 'Loading…';
        libraryItems.replaceChildren();
        libraryItems.className = type;
        openDialog(button.title, 'library');
        try {
            const response = await fetch('/library');
            if (!response.ok) throw new Error();
            const items = (await response.json())[type];
            if (!chatDialog.open || libraryItems.className !== type) return;
            description.textContent = items.length ? 'Open an uploaded file’s chat or download a created file.' :
                type === 'images' ? 'Images you create will appear here.' : 'Documents you upload will appear here.';
            for (const item of items) {
                const link = document.createElement('a');
                link.href = '/?chat_id=' + item.chat + (item.message ? '#message-' + item.message : '');
                if (item.url) {
                    const img = new Image();
                    img.src = item.url;
                    img.loading = 'lazy';
                    img.alt = '';
                    link.append(img);
                } else {
                    const filename = document.createElement('strong');
                    filename.textContent = item.name;
                    link.append(filename);
                }
                if (item.download) {
                    link.href = '/files/' + item.download;
                    link.download = item.name;
                }
                link.append(document.createTextNode(item.download ? 'Download · ' + item.title : item.title));
                link.onclick = () => { chatDialog.close(); toggleSidebar(false); };
                libraryItems.append(link);
            }
        } catch { description.textContent = 'Unable to load the library. Please try again.'; }
    };
}

document.addEventListener('keydown', event => {
    if (document.querySelector('dialog[open]')) return;
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        focusSearch();
    } else if (event.key === 'Escape') {
        if (selectedRow) {
            selectedRow.querySelector('button').focus();
            closeActions();
        } else if (search.value) {
            search.value = '';
            filterChats();
        } else {
            if (compactScreen.matches) toggleSidebar(false);
            toggleParams(false);
        }
    }
});
groupChats();
toggleSidebar(false);
