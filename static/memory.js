const memoryDialog = document.getElementById('memoryDialog');
const memoryForm = document.getElementById('memoryForm');
const memoryError = document.getElementById('memoryError');
const memoryFields = memoryForm.elements;

async function openMemoryEditor(note = '') {
    if (memoryDialog.open) return;
    try {
        const response = await fetch('/api/memory', {cache: 'no-store'});
        if (!response.ok) throw new Error();
        const profile = await response.json();
        memoryError.textContent = '';
        memoryFields.enabled.checked = profile.enabled;
        memoryFields.recall.checked = profile.recall;
        for (const key of ['name', 'preferences', 'goals', 'notes', 'learning_level', 'programming_language', 'answer_length']) {
            memoryFields.namedItem(key).value = profile[key];
        }
        if (note) {
            memoryFields.notes.value = [profile.notes, note].filter(Boolean).join('\n');
            memoryFields.enabled.checked = true;
        }
        memoryDialog.showModal();
        if (note) {
            memoryFields.notes.focus();
            if (memoryFields.notes.value.length > 1200) memoryError.textContent = 'Shorten your notes to 1,200 characters before saving.';
        }
    } catch {
        showToast('Could not load memory. Please try again.', 'error');
    }
}

async function updateMemory(clear) {
    const data = Object.fromEntries(new FormData(memoryForm));
    data.enabled = memoryFields.enabled.checked;
    data.recall = memoryFields.recall.checked;
    if (!clear && data.notes.length > 1200) {
        memoryError.textContent = 'Shorten your notes to 1,200 characters before saving.';
        return;
    }
    const buttons = memoryForm.querySelectorAll('footer button');
    buttons.forEach(button => button.disabled = true);
    try {
        const response = await fetch('/api/memory', clear ? {method: 'DELETE'} : {
            method: 'PUT', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data)
        });
        if (!response.ok) throw new Error();
        memoryDialog.close();
        memoryForm.reset();
        showToast(clear ? 'Memory cleared' : data.enabled ? 'Memory saved' : 'Saved with personalization paused', 'success');
    } catch {
        memoryError.textContent = 'Could not update memory. Please try again.';
    } finally {
        buttons.forEach(button => button.disabled = false);
    }
}

document.getElementById('openMemory').onclick = () => openMemoryEditor();
memoryForm.onsubmit = event => {
    event.preventDefault();
    updateMemory(false);
};
document.getElementById('clearMemory').onclick = () => {
    if (confirm('Delete all saved profile details? Existing chat messages will remain.')) updateMemory(true);
};
