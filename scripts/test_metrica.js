const assert = require('node:assert/strict');
const { readdirSync, readFileSync } = require('node:fs');
const path = require('node:path');
const { test } = require('node:test');
const { runInNewContext } = require('node:vm');

const site = path.resolve(__dirname, '../dist');
const origin = 'https://world-illustrated.com';
const base = (process.env.BASE_PATH || '/').replace(/\/$/, '');
const destination = `${base}/en/`;
const rootPage = readFileSync(path.join(site, 'index.html'), 'utf8');
const counterId = 116318392;
const tagURL = `https://mc.yandex.ru/metrika/tag.js?id=${counterId}`;

function scripts(html, id) {
    return [...html.matchAll(new RegExp(`<script id="${id}">([\\s\\S]*?)</script>`, 'g'))]
        .map(match => match[1]);
}

// Execute the actual generated code in a fresh document context. Only record
// the requested effects: the real Metrica library is never loaded.
function run(script, address, referrer = '') {
    const location = new URL(address);
    const redirects = [];
    location.replace = target => redirects.push(target);
    const window = {};
    const loads = [];
    const document = {
        referrer,
        createElement(tag) {
            assert.equal(tag, 'script');
            return {};
        },
        head: {
            appendChild(element) {
                loads.push({ src: element.src, async: element.async });
            },
        },
    };
    runInNewContext(script, { URL, location, window, document });
    const calls = window.ym?.a?.map(call => Array.from(call)) || [];
    return { redirects, loads, calls: JSON.parse(JSON.stringify(calls)) };
}

test('The root redirect preserves campaign tags and the original source', () => {
    const redirectScripts = scripts(rootPage, 'catalog-redirect');
    assert.equal(redirectScripts.length, 1);
    assert.equal(scripts(rootPage, 'yandex-metrica').length, 0);
    assert.ok(rootPage.includes('<meta name="referrer" content="no-referrer">'));
    assert.ok(rootPage.indexOf('name="referrer"') < rootPage.indexOf('id="catalog-redirect"'));
    assert.ok(rootPage.includes(`<meta http-equiv="refresh" content="0; url=${destination}">`));

    const rootURL = `${origin}${base}/`;
    const cases = [
        {
            address: rootURL,
            expected: `${origin}${destination}`,
        },
        {
            address: `${rootURL}?utm_source=mail&utm_medium=email&tag=a%2Bb&tag=c#intro`,
            expected: `${origin}${destination}?utm_source=mail&utm_medium=email&tag=a%2Bb&tag=c#intro`,
        },
        {
            address: `${rootURL}?utm_source=review&utm_medium=social#intro`,
            referrer: 'https://source.example/path?private=not-forwarded#secret',
            expected: `${origin}${destination}?utm_source=review&utm_medium=social&utm_referrer=https%3A%2F%2Fsource.example#intro`,
        },
        {
            address: rootURL,
            referrer: 'https://source.example/path?private=not-forwarded',
            expected: `${origin}${destination}?utm_referrer=https%3A%2F%2Fsource.example`,
        },
        {
            address: `${rootURL}?utm_referrer=explicit.example&utm_source=review`,
            referrer: 'https://source.example/',
            expected: `${origin}${destination}?utm_referrer=explicit.example&utm_source=review`,
        },
        {
            address: `${rootURL}index.html?yclid=123`,
            referrer: 'https://search.example/',
            expected: `${origin}${destination}?yclid=123&utm_referrer=https%3A%2F%2Fsearch.example`,
        },
        {
            address: rootURL,
            referrer: 'file:///local/private.html',
            expected: `${origin}${destination}`,
        },
        {
            address: `http://localhost:8000${base}/?utm_source=local`,
            expected: `http://localhost:8000${destination}?utm_source=local`,
        },
    ];
    for (const { address, referrer, expected } of cases) {
        const result = run(redirectScripts[0], address, referrer);
        assert.deepEqual(result, { redirects: [expected], loads: [], calls: [] }, address);
    }
});

test('Only the actual production origin and localized route initialize tracking', () => {
    const pages = readdirSync(site, { recursive: true })
        .filter(name => name.endsWith('/index.html'));
    assert.ok(pages.includes('en/index.html'));
    assert.ok(pages.includes('ru/index.html'));
    assert.ok(pages.some(name => name.split('/').length === 3));

    for (const name of pages) {
        const html = readFileSync(path.join(site, name), 'utf8');
        const metrica = scripts(html, 'yandex-metrica');
        assert.equal(scripts(html, 'catalog-redirect').length, 0, name);
        if (base) {
            assert.equal(metrica.length, 0, name);
            assert.ok(!html.includes('mc.yandex.ru'), name);
            continue;
        }
        assert.equal(metrica.length, 1, name);
        const route = `/${name.slice(0, -'index.html'.length)}`;
        for (const address of [
            `${origin}${route}`,
            `${origin}${route}index.html`,
            `${origin}${route}?utm_source=review#intro`,
        ]) {
            const { redirects, loads, calls } = run(metrica[0], address);
            assert.deepEqual(redirects, [], address);
            assert.deepEqual(loads, [{ src: tagURL, async: true }], address);
            assert.equal(calls.length, 2, address);
            const [settings, extension] = calls;
            assert.equal(settings[0], counterId, address);
            assert.equal(settings[1], 'init', address);
            assert.equal(settings[2].webvisor, false, address);
            assert.equal(settings[2].trackLinks, true, address);
            assert.ok(!settings[2].defer, address);
            assert.deepEqual(extension, [counterId, 'addFileExtension', 'svg'], address);
        }
        for (const address of [
            `http://localhost:8000${route}`,
            `http://127.0.0.1:8000${route}`,
            `http://world-illustrated.com${route}`,
            `https://www.world-illustrated.com${route}`,
            `https://preview.world-illustrated.com${route}`,
            `https://world-illustrated.com.example${route}`,
            `https://world-illustrated.com:8443${route}`,
            `${origin}/preview${route}`,
            `${origin}/other/`,
            `${origin}/`,
        ]) {
            assert.deepEqual(run(metrica[0], address), { redirects: [], loads: [], calls: [] }, address);
        }
    }
});
