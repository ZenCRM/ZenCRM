const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

function controls() {
    const nodes = new Map();
    function node(id) {
        if (!nodes.has(id)) nodes.set(id, {
            children: [], value: '', close() {}, setAttribute() {},
            querySelector: node,
            replaceChildren() { this.children = []; },
            appendChild(child) { this.children.push(child); },
            addEventListener(event, fn) { this['on' + event] = fn; },
        });
        return nodes.get(id);
    }
    const document = {getElementById: node, createElement: () => ({}), querySelectorAll: () => [],
        documentElement: {scrollHeight: 400}};
    return {node, document};
}

test('client example pages through results and resets the page on search', async () => {
    const {node, document} = controls();
    const urls = [];
    const sdk = {
        ready: async () => {}, resize: async () => {},
        async http({path}) {
            const params = new URL(path, 'https://crm.example.com').searchParams;
            urls.push(params);
            const page = Number(params.get('page'));
            const count = page === 1 ? 25 : 1;
            const body = {page, total: 26, items: Array.from({length: count}, () => ({name: 'Łódź'}))};
            return {status: 200, data: Buffer.from(JSON.stringify(body)).toString('base64')};
        },
    };
    await vm.runInNewContext(fs.readFileSync('plugins/examples/local/plugin/static/main.js', 'utf8'),
        {window: {ZenPlugin: () => sdk}, document, URLSearchParams, TextDecoder, atob});
    assert.equal(node('clients').children.length, 25);
    assert.equal(node('previous').disabled, true);
    await node('next').onclick();
    assert.equal(node('clients').children.length, 1);
    assert.equal(node('clients').children[0].textContent, 'Łódź');
    assert.equal(node('next').disabled, true);
    node('search').value = 'Firma & syn';
    node('filters').onsubmit({preventDefault() {}});
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(urls.at(-1).get('page'), '1');
    assert.equal(urls.at(-1).get('search'), 'Firma & syn');
});

test('standalone invoice example keeps the empty result message after loading', async () => {
    const {node, document} = controls();
    const window = {};
    window.parent = window;
    const fetch = async () => ({ok: true, json: async () => ({connected: true, items: [], page: 1})});
    const context = vm.createContext({window, document, fetch, URLSearchParams});
    await vm.runInContext(fs.readFileSync('examples/fakturownia-plugin/fakturownia_plugin/static/app.js', 'utf8'), context);
    await vm.runInContext("action(() => load(1, {scope: 'all'}))", context);
    assert.equal(node('feedback').textContent, 'Brak faktur.');
});
