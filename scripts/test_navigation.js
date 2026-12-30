const assert = require('node:assert/strict');
const { readdirSync, readFileSync } = require('node:fs');
const path = require('node:path');
const { test } = require('node:test');
const { runInNewContext } = require('node:vm');

const site = path.resolve(__dirname, '../dist');

function menuScript(page) {
    const html = readFileSync(path.join(site, page), 'utf8');
    const scripts = [...html.matchAll(/<script id="section-menu-behavior">([\s\S]*?)<\/script>/g)];
    assert.equal(scripts.length, 1, page);
    return scripts[0][1];
}

test('Every generated page includes the shared section menu behavior', () => {
    const pages = readdirSync(site, { recursive: true })
        .filter(name => name === 'index.html' || name.endsWith('/index.html'));
    assert.ok(pages.includes('en/index.html'));
    assert.ok(pages.includes('ru/index.html'));
    assert.ok(pages.some(name => name.startsWith('en/sections/')));
    assert.ok(pages.some(name => name.startsWith('ru/sections/')));
    const shared = menuScript('index.html');
    for (const page of pages) {
        assert.equal(menuScript(page), shared, page);
    }
});

// Model the native disclosure's open state and event propagation points.
// Opening by pointer and keyboard is the browser's native details behavior.
function runMenuScript(script) {
    const summary = {
        focusCalls: 0,
        focus() { this.focusCalls += 1; },
    };
    const item = {};
    const outside = {};
    const documentEvents = new Map();
    const menuEvents = new Map();
    const menu = {
        open: false,
        querySelector(selector) {
            assert.equal(selector, 'summary');
            return summary;
        },
        contains(target) {
            return target === this || target === summary || target === item;
        },
        addEventListener(name, handler) {
            assert.ok(!menuEvents.has(name), name);
            menuEvents.set(name, handler);
        },
    };
    const document = {
        querySelector(selector) {
            assert.equal(selector, '.section-menu');
            return menu;
        },
        addEventListener(name, handler) {
            assert.ok(!documentEvents.has(name), name);
            documentEvents.set(name, handler);
        },
    };
    runInNewContext(script, { document });
    return { menu, summary, item, outside, documentEvents, menuEvents };
}

test('Clicking or focusing outside the disclosure dismisses it without stealing focus', () => {
    const { menu, summary, item, outside, documentEvents } = runMenuScript(menuScript('en/index.html'));
    for (const event of ['click', 'focusin']) {
        const handler = documentEvents.get(event);
        assert.equal(typeof handler, 'function', event);
        menu.open = true;
        for (const target of [summary, item, menu]) {
            handler({ target });
            assert.equal(menu.open, true, event);
        }
        handler({ target: outside });
        assert.equal(menu.open, false, event);
        assert.equal(summary.focusCalls, 0, event);
        handler({ target: outside });
        assert.equal(menu.open, false, event);
    }
});

test('Escape closes an open disclosure and restores focus to its summary', () => {
    const { menu, summary, menuEvents } = runMenuScript(menuScript('ru/index.html'));
    const handler = menuEvents.get('keydown');
    assert.equal(typeof handler, 'function');
    let prevented = 0;
    const keydown = key => handler({ key, preventDefault() { prevented += 1; } });

    menu.open = true;
    for (const key of ['Enter', ' ', 'Tab', 'ArrowDown']) {
        keydown(key);
        assert.equal(menu.open, true, key);
        assert.equal(prevented, 0, key);
        assert.equal(summary.focusCalls, 0, key);
    }
    keydown('Escape');
    assert.equal(menu.open, false);
    assert.equal(prevented, 1);
    assert.equal(summary.focusCalls, 1);
    keydown('Escape');
    assert.equal(prevented, 1);
    assert.equal(summary.focusCalls, 1);
});
