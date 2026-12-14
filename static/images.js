function showGeneratedImage(container, image) {
    const preview = document.createElement('img');
    preview.alt = image.prompt;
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
        preview.src = url;
        download.href = url + '&download=true';
    }
    preview.onerror = () => { status.textContent = 'Preview unavailable. Try regenerating.'; };
    regenerate.onclick = async () => {
        regenerate.disabled = true;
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
        }
    };
    actions.append(download, regenerate, status);
    container.replaceChildren(preview, actions, details);
    setImage(image.url);
}

document.querySelectorAll('.generated-image[data-id]').forEach(container => {
    showGeneratedImage(container, container.dataset);
});
