"""The scripts the browser runs inside a page to read what it shows."""

FIELDS = """root => {
    const KINDS = ['textbox', 'spinbutton', 'combobox', 'checkbox', 'radiogroup', 'switch', 'slider', 'listbox'];
    const shown = (el) => el.checkVisibility ? el.checkVisibility() : !!el.offsetParent;
    const text = (el) => (el.textContent || '').replace(/\\s+/g, ' ').trim();
    const named = (el) => {
        const by = el.getAttribute('aria-labelledby');
        if (by) return by.split(/\\s+/).map((id) => document.getElementById(id)).filter(Boolean).map(text).join(' ');
        if (el.getAttribute('aria-label')) return el.getAttribute('aria-label').trim();
        const set = el.closest('fieldset');
        const legend = set && set.querySelector('legend');
        if (el.getAttribute('role') === 'radiogroup' || el.type === 'radio') return legend ? text(legend) : '';
        if (el.labels && el.labels.length) return [...el.labels].map(text).join(' ');
        return (el.getAttribute('title') || el.getAttribute('placeholder') || '').trim();
    };
    const roleOf = (el) => {
        const given = (el.getAttribute('role') || '').split(/\\s+/)[0];
        if (given) return KINDS.includes(given) ? given : null;
        const tag = el.tagName;
        if (tag === 'TEXTAREA') return 'textbox';
        if (tag === 'SELECT') return el.multiple || el.size > 1 ? 'listbox' : 'combobox';
        if (tag !== 'INPUT') return null;
        const type = (el.getAttribute('type') || 'text').toLowerCase();
        if (type === 'number') return 'spinbutton';
        if (type === 'checkbox') return 'checkbox';
        if (type === 'range') return 'slider';
        if (type === 'radio') return el.closest('[role=radiogroup]') ? null : 'radiogroup';
        return ['hidden', 'button', 'submit', 'reset', 'image', 'file', 'color'].includes(type) ? null : 'textbox';
    };
    const out = [], taken = [], groups = new Set();
    for (const el of root.querySelectorAll('*')) {
        if (!shown(el) || taken.some((outer) => outer.contains(el))) continue;
        const role = roleOf(el);
        if (role === null) continue;
        if (el.type === 'radio') {
            if (groups.has(el.name)) continue;
            groups.add(el.name);
        } else {
            taken.push(el);
        }
        out.push([named(el), role]);
    }
    return out;
}"""

ON_SCREEN = """el => {
    const box = el.getBoundingClientRect();
    if (box.width === 0 || box.height === 0) return 'zero size';
    const x = box.left + box.width / 2, y = box.top + box.height / 2;
    if (x < 0 || y < 0 || x >= window.innerWidth || y >= window.innerHeight) return 'off screen';
    const root = el.getRootNode();
    const top = (root.elementFromPoint ? root : document).elementFromPoint(x, y);
    if (top && (top === el || el.contains(top))) return null;
    if (!top) return 'off screen';
    const control = el.closest('a, button, summary, label, [role=button], [role=tab], [role=link], [role=menuitem], [role=option]');
    if (control && control.contains(top)) return null;
    const label = top.closest('label');
    if (label && label.control === el) return null;
    const text = (top.innerText || '').trim().slice(0, 40);
    const named = top.tagName.toLowerCase() + (top.id ? '#' + top.id : '') + (text ? ' "' + text + '"' : '');
    return 'covered by ' + named;
}"""

SETTLED_ON_SCREEN = """async el => {
    const check = """ + ON_SCREEN + """;
    const end = performance.now() + 2000;
    let cause = check(el);
    while (cause !== null && performance.now() < end) {
        if (cause.startsWith('covered by')) el.scrollIntoView({block: 'center', inline: 'center'});
        await new Promise(r => setTimeout(r, 50));
        cause = check(el);
    }
    return cause;
}"""

ENTRIES = """el => [...el.querySelectorAll('[role=option]')].map(o => {
    const label = o.innerText.trim();
    const value = o.getAttribute('data-value');
    return [value === null ? label : value, label];
})"""

MARKED = """el => { const o = el.querySelector('[role=option][aria-selected=true]'); return o ? o.innerText.trim() : null; }"""

ACCESSIBLE_NAME = """el => {
    const byId = el.id && document.querySelector(`label[for="${el.id}"]`);
    if (byId) return byId.textContent;
    if (el.getAttribute('aria-label')) return el.getAttribute('aria-label');
    if (el.getAttribute('aria-labelledby')) return document.getElementById(el.getAttribute('aria-labelledby'))?.textContent || '';
    if (el.closest('label')) return el.closest('label').textContent;
    return el.textContent || '';
}"""
