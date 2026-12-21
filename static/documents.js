window.chatFiles = (() => {
    const byId = id => document.getElementById(id);
    const form = byId('sendForm');
    if (!form) return;
    const chatId = () => new URL(form.action).pathname.split('/')[2];
    const queue = [];
    let ready = JSON.parse(byId('initialDocuments').textContent);
    let busy = false;
    const status = byId('fileStatus');
    const progress = byId('fileProgress');
    const dialog = byId('documentDialog');
    const prompts = byId('filePrompts');
    const pendingList = byId('fileQueue').querySelector('ul');

    function row(name, description, remove) {
        const item = byId('fileRow').content.firstElementChild.cloneNode(true);
        item.querySelector('b').textContent = name.split('.').pop().toUpperCase().slice(0, 3);
        item.querySelector('strong').textContent = name;
        item.title = name;
        item.querySelector('small').textContent = description;
        const button = item.querySelector('button');
        button.title = 'Remove ' + name;
        button.setAttribute('aria-label', button.title);
        button.disabled = busy;
        button.onclick = remove;
        return item;
    }
    function render() {
        const mode = form.elements.mode.value;
        const total = queue.length + ready.length;
        byId('fileShelf').hidden = mode !== 'rag' && !(mode === 'agent' && (total || status.textContent));
        byId('fileDrop').hidden = !!total;
        byId('readyFiles').hidden = !ready.length;
        byId('manageFiles').querySelector('span').textContent = ready.length === 1
            ? ready[0].name + ' · Ready' : ready.length + ' files ready';
        if (mode === 'chat' && toolSelection === 'auto' && total) byId('fileShelf').hidden = false;
        prompts.hidden = !total || busy || !(mode === 'rag' || toolSelection === 'auto');
        prompts.lastElementChild.hidden = total < 2;
        byId('fileQueue').hidden = !queue.length;
        byId('uploadFiles').disabled = busy;
        byId('uploadFiles').setAttribute('aria-busy', String(busy && queue.length > 0));
        byId('manageFiles').disabled = busy;
        pendingList.replaceChildren(...queue.map((file, index) => {
            const size = file.size < 1048576 ? Math.ceil(file.size / 1024) + ' KB' : (file.size / 1048576).toFixed(1) + ' MB';
            return row(file.name, size, () => {
                queue.splice(index, 1);
                status.textContent = '';
                render();
            });
        }));
    }
    function add(files, mode) {
        if (busy) return showToast('Wait for the current upload to finish.');
        if (!files.length) return;
        if (mode !== 'agent' && toolSelection !== 'rag') selectTool('auto', false);
        const errors = [];
        for (const file of files) {
            if (!/\.(pdf|txt|md)$/i.test(file.name) || !file.size || file.size > 10485760) {
                errors.push(file.name + ' needs to be a nonempty PDF, TXT or MD up to 10 MB.');
            } else if (queue.some(other => other.name === file.name)) {
                errors.push(file.name + ' is already queued.');
            } else queue.push(file);
        }
        status.textContent = errors.join(' ');
        if (errors.length && !queue.length) showToast(errors[0], 'error');
        render();
    }
    function transfer(data) {
        return new Promise((resolve, reject) => {
            const xhr = new XMLHttpRequest();
            xhr.open('POST', '/documents/upload');
            xhr.setRequestHeader('Accept', 'application/json');
            xhr.responseType = 'json';
            xhr.upload.onprogress = event => {
                if (!event.lengthComputable) return;
                progress.value = Math.floor(100 * event.loaded / event.total);
                status.textContent = 'Uploading ' + progress.value + '%';
            };
            xhr.upload.onload = () => {
                progress.removeAttribute('value');
                status.textContent = 'Reading and indexing files…';
            };
            xhr.onerror = () => reject(new Error('Connection lost. Retry your upload.'));
            xhr.onload = () => {
                if (xhr.status === 200 && Array.isArray(xhr.response?.documents)) resolve(xhr.response);
                else reject(new Error(xhr.response?.detail || 'Unable to upload. Check your files and retry.'));
            };
            xhr.send(data);
        });
    }
    async function upload() {
        if (busy || !queue.length) return false;
        busy = true;
        render();
        const data = new FormData();
        data.append('chat_id', chatId());
        queue.forEach(file => data.append('file', file));
        progress.hidden = false;
        progress.value = 0;
        status.textContent = 'Uploading…';
        try {
            const result = await transfer(data);
            ready = result.documents;
            queue.length = 0;
            status.textContent = '';
            showToast(result.duplicates.length ? 'Duplicate content skipped' : 'Documents ready', 'success');
            return true;
        } catch (error) {
            status.textContent = error.message;
            return false;
        } finally {
            busy = false;
            progress.hidden = true;
            render();
        }
    }
    function listReady() {
        dialog.querySelector('ul').replaceChildren(...ready.map(doc =>
            row(doc.name, 'Ready · ' + doc.passages + (doc.passages === 1 ? ' passage' : ' passages'), async () => {
                if (busy || !confirm('Remove ' + doc.name + ' from this chat?')) return;
                busy = true;
                try {
                    const response = await fetch('/chats/' + chatId() + '/documents/' + doc.id, {method: 'DELETE'});
                    if (!response.ok) throw new Error();
                    ready = (await response.json()).documents;
                    dialog.querySelector('[role=alert]').textContent = '';
                    if (!ready.length) dialog.close();
                } catch {
                    dialog.querySelector('[role=alert]').textContent = 'Could not remove the file. Refresh and try again.';
                } finally {
                    busy = false;
                    render();
                    listReady();
                }
            })
        ));
    }
    byId('manageFiles').onclick = () => { listReady(); dialog.showModal(); };
    byId('fileDrop').onclick = byId('addMore').onclick = () => byId('fileInput').click();
    byId('uploadFiles').onclick = upload;
    for (const button of prompts.children) {
        button.onclick = () => {
            if (input.value.trim() && !confirm('Replace your current draft?')) return;
            setDraft(button.dataset.question);
        };
    }
    render();
    return {render, add, upload, get busy() { return busy; }, get pending() { return queue.length; },
            get count() { return ready.length; }};
})();
