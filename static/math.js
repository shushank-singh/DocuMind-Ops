// Plain-text fallback for saved equations and copied answers.
const equationPattern = /(?:\$\$([\s\S]+?)\$\$|\\\[([\s\S]+?)\\\]|\\\((.+?)\\\)|\$(?!\s)([^$\n]+?)(?<!\s)\$(?!\d))/;
const equationAtStart = new RegExp('^' + equationPattern.source);

function readableEquation(raw) {
    const width = raw.startsWith('$$') || raw.startsWith('\\') ? 2 : 1;
    const symbols = {times:'×', cdot:'×', div:'÷', pm:'±', pi:'π', theta:'θ',
        alpha:'α', beta:'β', Delta:'Δ', delta:'δ', lambda:'λ', approx:'≈',
        leq:'≤', geq:'≥', neq:'≠', infty:'∞', sum:'Σ', int:'∫'};
    let text = raw.slice(width, -width).trim()
        .replace(/\\(?:left|right)\b/g, '')
        .replace(/\\(?:text|mathrm|mathbf|operatorname)\{([^{}]*)\}/g, '$1')
        .replace(/\\([a-zA-Z]+)/g, (full, name) => Object.hasOwn(symbols, name) ? symbols[name] : full)
        .replace(/\\[,;: ]/g, ' ')
        .replace(/\^(?:\{2\}|2(?!\d))/g, '²').replace(/\^(?:\{3\}|3(?!\d))/g, '³');
    for (let i = 0; i < 6 && text.includes('\\'); i++) {
        text = text.replace(/\\sqrt\{([^{}]*)\}/g, '√($1)')
            .replace(/\\[dt]?frac\{([^{}]*)\}\{([^{}]*)\}/g, '(($1) ÷ ($2))');
    }
    return text;
}

function readableMessage(raw) {
    const matches = new RegExp('```[\\s\\S]*?```|`[^`\\n]*`|' + equationPattern.source, 'g');
    return raw.replace(matches, match => match.startsWith('`') ? match : readableEquation(match));
}

// Tokenize equations before Markdown can interpret underscores or backslashes.
// Inline code and fenced code are handled by Marked's own code tokenizers.
if (window.marked) {
    marked.use({extensions: [{
        name: 'equation',
        level: 'inline',
        start(src) {
            return src.search(/\$\$|\$[^$\s]|\\[([]/);
        },
        tokenizer(src) {
            const match = equationAtStart.exec(src);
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
        element.textContent = readableMessage(raw);
        return;
    }
    element.innerHTML = DOMPurify.sanitize(marked.parse(raw), {USE_PROFILES: {html: true}});
    for (const span of element.querySelectorAll('.math-source')) {
        const source = span.textContent;
        const width = source.startsWith('$$') || source.startsWith('\\') ? 2 : 1;
        if (!window.katex) {
            span.textContent = readableEquation(source);
            continue;
        }
        try {
            katex.render(source.slice(width, -width), span, {
                displayMode: span.dataset.display === 'true',
                trust: false, maxSize: 20, maxExpand: 500, throwOnError: true
            });
        } catch {
            span.textContent = readableEquation(source);
        }
    }
}
