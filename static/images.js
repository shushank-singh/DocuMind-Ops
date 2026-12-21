function showGeneratedImage(container, image) {
    const preview = document.createElement('img');
    preview.alt = image.subject;
    const expand = document.createElement('button');
    expand.type = 'button';
    expand.className = 'expand-art';
    expand.title = 'Open full image';
    expand.onclick = () => viewArt([image], 0);
    expand.append(preview);
    preview.loading = 'lazy';
    const actions = document.createElement('div');
    actions.className = 'image-actions';
    const download = document.createElement('a');
    download.textContent = 'Download JPG';
    download.prepend(document.getElementById('downloadIcon').content.cloneNode(true));
    download.download = '';
    const regenerate = document.createElement('button');
    regenerate.type = 'button';
    regenerate.textContent = 'Regenerate';
    regenerate.prepend(document.getElementById('refreshIcon').content.cloneNode(true));
    const status = document.createElement('span');
    status.setAttribute('role', 'status');
    const details = document.createElement('details');
    const summary = document.createElement('summary');
    summary.textContent = 'Enhanced prompt';
    details.append(summary, document.createTextNode(image.prompt));
    function setImage(url) {
        image.url = url;
        expand.setAttribute('aria-busy', 'true');
        preview.src = url;
        download.href = url + '&download=true';
    }
    preview.onload = () => expand.removeAttribute('aria-busy');
    preview.onerror = () => {
        expand.removeAttribute('aria-busy');
        status.textContent = 'Preview unavailable. Try regenerating.';
    };
    regenerate.onclick = async () => {
        if (!confirm('Replace this image? To keep it, choose Reuse prompt instead.')) return;
        regenerate.disabled = true;
        regenerate.setAttribute('aria-busy', 'true');
        status.textContent = 'Creating a new version…';
        try {
            const response = await fetch('/images/' + image.id + '/regenerate', {method: 'POST'});
            const result = await response.json();
            if (!response.ok || !result.url) {
                status.textContent = result.detail || 'Could not regenerate. Try again.';
                return;
            }
            setImage(result.url);
            status.textContent = 'New version ready.';
        } catch {
            status.textContent = 'Connection failed. Try again.';
        } finally {
            regenerate.disabled = false;
            regenerate.removeAttribute('aria-busy');
        }
    };
    const reuse = document.createElement('button');
    reuse.type = 'button';
    reuse.textContent = 'Reuse prompt';
    reuse.onclick = () => draftArt(image);
    actions.append(download, reuse, regenerate, status);
    container.replaceChildren(expand, actions, details);
    setImage(image.url);
}

document.querySelectorAll('.generated-image[data-image]').forEach(container => {
    showGeneratedImage(container, JSON.parse(container.dataset.image));
});

const artElement = id => document.getElementById(id);
const gallery = artElement('artGallery');
const viewer = artElement('artViewer');
const searchArt = artElement('artSearch');
const filterStyle = artElement('artFilter');
const galleryNote = artElement('galleryStatus');
const previewNote = artElement('artStatus');
const grid = artElement('artGrid');
const startArt = artElement('startArt');
const prevArt = artElement('prevArt');
const nextArt = artElement('nextArt');
const fullArt = artElement('fullArt');
let galleryImages = [];
let galleryRequest;

function draftArt(image) {
    if (chatFiles.pending || chatFiles.busy) {
        const message = 'Upload or remove queued files first.';
        if (viewer.open) previewNote.textContent = message;
        else if (gallery.open) galleryNote.textContent = message;
        else showToast(message);
        return;
    }
    if (input.value.trim() && image && input.value !== image.subject && !confirm('Replace your draft?')) return;
    viewer.close();
    gallery.close();
    toggleSidebar(false);
    finishEditing(false);
    const fields = artElement('sendForm').elements;
    fields.mode.value = 'image';
    if (image) {
        fields.image_style.value = image.style;
        fields.image_ratio.value = image.ratio;
        setDraft(image.subject);
    }
    updatePlaceholder('image');
    const selected = document.querySelector('.art-styles input:checked');
    selected.closest('label').scrollIntoView({block: 'nearest', inline: 'center'});
    input.focus();
}

function viewArt(items, index) {
    const image = items[index];
    previewNote.textContent = '';
    fullArt.alt = image.subject;
    fullArt.parentElement.setAttribute('aria-busy', 'true');
    fullArt.src = image.url;
    artElement('artSubject').textContent = image.subject;
    artElement('artPosition').textContent = (index + 1) + ' / ' + items.length + ' · ' + image.style + ' · ' + image.ratio;
    prevArt.disabled = index === 0;
    nextArt.disabled = index === items.length - 1;
    prevArt.onclick = () => viewArt(items, index - 1);
    nextArt.onclick = () => viewArt(items, index + 1);
    artElement('saveArt').href = image.url + '&download=true';
    artElement('reuseArt').onclick = () => draftArt(image);
    artElement('copyArt').onclick = async () => {
        try {
            await navigator.clipboard.writeText(image.subject);
            previewNote.textContent = 'Prompt copied';
        } catch { previewNote.textContent = 'Select the prompt above to copy it manually.'; }
    };
    const visit = artElement('visitArt');
    visit.hidden = !image.chat;
    if (image.chat) visit.href = '/?chat_id=' + image.chat + '#message-' + image.id;
    visit.onclick = () => { viewer.close(); gallery.close(); toggleSidebar(false); };
    if (!viewer.open) viewer.showModal();
}
fullArt.onload = () => fullArt.parentElement.removeAttribute('aria-busy');
fullArt.onerror = () => {
    fullArt.parentElement.removeAttribute('aria-busy');
    previewNote.textContent = 'This image could not be loaded.';
};
viewer.onkeydown = event => {
    if (event.key === 'ArrowLeft') prevArt.click();
    if (event.key === 'ArrowRight') nextArt.click();
};
viewer.onclose = () => fullArt.removeAttribute('src');
document.querySelectorAll('.art-dialog [data-close]').forEach(button => {
    button.onclick = () => button.closest('dialog').close();
});

function filterArt() {
    const query = searchArt.value.trim().toLowerCase();
    const items = galleryImages.filter(item => (!filterStyle.value || item.style === filterStyle.value)
        && (item.subject + ' ' + item.title).toLowerCase().includes(query));
    galleryNote.textContent = !galleryImages.length ? 'Your generated images will appear here.'
        : !items.length ? 'No matching images. Try another search or style.'
        : items.length + (items.length === 1 ? ' image' : ' images') + ' · Newest first';
    startArt.hidden = !!galleryImages.length;
    grid.replaceChildren(...items.map((item, index) => {
        const tile = document.createElement('button');
        const thumb = new Image();
        thumb.loading = 'lazy';
        thumb.alt = '';
        thumb.className = 'loading-art';
        thumb.onload = () => thumb.classList.remove('loading-art');
        thumb.onerror = () => {
            thumb.classList.remove('loading-art');
            thumb.alt = 'Preview unavailable';
        };
        thumb.src = item.url + '&preview=true';
        const title = document.createElement('strong');
        title.textContent = item.subject;
        const meta = document.createElement('small');
        meta.textContent = item.style + ' · ' + item.ratio;
        tile.append(thumb, title, meta);
        tile.title = item.subject;
        tile.onclick = () => viewArt(items, index);
        return tile;
    }));
}
searchArt.oninput = filterStyle.onchange = filterArt;
startArt.onclick = () => draftArt();
gallery.onclose = () => {
    galleryRequest?.abort();
    galleryImages = [];
    grid.removeAttribute('aria-busy');
    grid.replaceChildren();
};
for (const button of document.querySelectorAll('[data-gallery]')) {
    button.onclick = async () => {
        const request = galleryRequest = new AbortController();
        searchArt.value = filterStyle.value = '';
        searchArt.disabled = filterStyle.disabled = startArt.hidden = true;
        galleryNote.textContent = 'Loading images…';
        grid.setAttribute('aria-busy', 'true');
        grid.replaceChildren(...Array.from({length: 4}, () => document.createElement('i')));
        gallery.showModal();
        try {
            const response = await fetch('/library', {signal: request.signal});
            if (!response.ok) throw new Error();
            const data = await response.json();
            if (request.signal.aborted) return;
            galleryImages = data.images;
            searchArt.disabled = filterStyle.disabled = false;
            filterArt();
        } catch {
            if (!request.signal.aborted) {
                grid.replaceChildren();
                galleryNote.textContent = 'Unable to load images. Reopen the gallery to retry.';
            }
        } finally {
            if (!request.signal.aborted) grid.removeAttribute('aria-busy');
        }
    };
}

const artIdeas = [
    'A glass observatory above a sea of clouds, warm sunrise and tiny distant balloons',
    'A rain-soaked bookshop in Kyoto at dusk, glowing paper lanterns reflected in puddles',
    'A miniature city inside a terrarium, winding canals and moss-covered stone bridges',
    'A red sailboat on a quiet alpine lake, morning mist and soft pastel reflections'
];
let ideaIndex = 0;
artElement('artIdea').onclick = () => {
    if (input.value.trim() && !artIdeas.includes(input.value) && !confirm('Replace your draft with an example?')) return;
    setDraft(artIdeas[ideaIndex++ % artIdeas.length]);
};
input.addEventListener('input', () => {
    const count = Array.from(input.value.trim()).length;
    const label = artElement('artCount');
    label.textContent = count + ' / 1200';
    label.classList.toggle('over', count > 1200);
});
