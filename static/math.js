// Tokenize equations before Markdown can interpret underscores or backslashes.
// Inline code and fenced code are handled by Marked's own code tokenizers.
if (window.marked) {
    marked.use({extensions: [{
        name: 'equation',
        level: 'inline',
        start(src) {
            return src.search(/\$\$?[^$\s]|\\[([]/);
        },
        tokenizer(src) {
            const match = /^(?:\$\$([\s\S]+?)\$\$|\\\[([\s\S]+?)\\\]|\\\((.+?)\\\)|\$(?!\s)([^$\n]+?)(?<!\s)\$(?!\d))/.exec(src);
            if (match) {
                const display = Boolean(match[1] || match[2]);
                return {type: 'equation', raw: match[0], display};
            }
        },
        renderer(token) {
            const text = token.raw.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;');
            return '<span class="math-source" data-display="' + token.display + '">' + text + '</span>';
        }
    }]});
}

function renderMessage(element, raw) {
    if (!window.marked || !window.DOMPurify) {
        element.textContent = raw;
        return;
    }
    element.innerHTML = DOMPurify.sanitize(marked.parse(raw), {USE_PROFILES: {html: true}});
    if (!window.katex) return;
    for (const span of element.querySelectorAll('.math-source')) {
        const source = span.textContent;
        const width = source.startsWith('$$') || source.startsWith('\\') ? 2 : 1;
        try {
            katex.render(source.slice(width, -width), span, {
                displayMode: span.dataset.display === 'true',
                trust: false, maxSize: 20, maxExpand: 500, throwOnError: true
            });
        } catch {
            span.textContent = source;
        }
    }
}
