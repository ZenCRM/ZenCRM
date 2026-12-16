'use strict';
// No CRM JWT and no Fakturownia API key in browser storage or bridge messages.
const $ = id => document.getElementById(id);
let csrf = '', revision = 0, page = 1, hasMore = false, busy = false, query = null, serial = 0;
// Register before iframe load, so the host's initial zen:init cannot be missed
// while the session HTTP request is in flight.
const bridge = window.parent !== window ? window.ZenPlugin(window.ZenPluginExample) : null;
async function api(path, options = {}) {
    const response = await fetch(path, {credentials:'same-origin', ...options,
        headers:{'Content-Type':'application/json', ...(csrf ? {'X-CSRF-Token':csrf} : {})}});
    const value = await response.json();
    if (!response.ok) throw new Error(value.error || 'Nie udało się wykonać operacji.');
    return value;
}
function clearResults() {
    serial++; query = null; $('invoices').replaceChildren(); $('details').close();
    $('positions').replaceChildren(); $('invoice-description').textContent = '';
    $('previous').disabled = true; $('next').disabled = true;
}
async function action(work) {
    if (busy) return;
    busy = true; $('feedback').textContent = 'Ładowanie…';
    document.querySelectorAll('button').forEach(button => { button.disabled = true; });
    try { $('feedback').textContent = (await work()) || ''; }
    catch (error) { clearResults(); $('feedback').textContent = error.message; }
    finally {
        busy = false; document.querySelectorAll('button').forEach(button => { button.disabled = false; });
        $('previous').disabled = !query || page <= 1; $('next').disabled = !query || !hasMore;
        bridge?.resize(document.documentElement.scrollHeight).catch(() => {});
    }
}
async function load(selectedPage, selectedQuery) {
    const requestSerial = ++serial;
    const value = await api('/api/invoices?' + new URLSearchParams({...selectedQuery, page:selectedPage}));
    if (requestSerial !== serial) return;
    query = selectedQuery; page = value.page; hasMore = value.has_more;
    $('page').textContent = 'Strona ' + page;
    $('invoices').replaceChildren();
    for (const item of value.items) {
        const row = document.createElement('tr');
        for (const value of [item.number, item.buyer, item.date, item.status, item.total + ' ' + item.currency]) {
            const cell = document.createElement('td'); cell.textContent = value; row.append(cell);
        }
        const cell = document.createElement('td'), button = document.createElement('button');
        button.type = 'button'; button.textContent = 'Szczegóły';
        button.addEventListener('click', () => action(async () => {
            const capturedSerial = serial;
            const scope = {scope:query.scope, ...(query.client_id ? {client_id:query.client_id} : {})};
            const value = await api('/api/invoices/' + encodeURIComponent(item.id) + '?' + new URLSearchParams(scope));
            if (capturedSerial !== serial) return;
            $('invoice-description').textContent = value.invoice.number + ' · ' + value.invoice.buyer;
            $('positions').replaceChildren();
            for (const position of value.invoice.positions) {
                const li = document.createElement('li'); li.textContent = `${position.name} · ${position.quantity} · ${position.total}`;
                $('positions').append(li);
            }
            $('details').showModal();
        }));
        cell.append(button); row.append(cell); $('invoices').append(row);
    }
    if (!value.items.length) return 'Brak faktur.';
}
$('toggle-settings').addEventListener('click', () => {
    $('settings').hidden = !$('settings').hidden;
    $('toggle-settings').setAttribute('aria-expanded', String(!$('settings').hidden));
});
$('settings').addEventListener('submit', event => {
    event.preventDefault();
    action(async () => {
        const payload = {account:$('account').value.trim(), api_token:$('api-token').value, revision};
        $('api-token').value = '';
        try {
            const value = await api('/api/connection', {method:'PUT', body:JSON.stringify(payload)});
            revision = value.revision; clearResults(); $('settings').hidden = true;
            $('toggle-settings').setAttribute('aria-expanded', 'false');
        } finally { payload.api_token = ''; }
    });
});
$('filters').addEventListener('input', clearResults);
$('scope').addEventListener('change', () => { $('client-field').hidden = $('scope').value === 'all'; clearResults(); });
$('filters').addEventListener('submit', event => {
    event.preventDefault();
    const selected = Object.fromEntries(new FormData($('filters')));
    selected.scope = $('scope').value;
    if (selected.scope === 'client') selected.client_id = $('client-id').value;
    action(() => load(1, selected));
});
$('previous').addEventListener('click', () => action(() => load(page - 1, query)));
$('next').addEventListener('click', () => action(() => load(page + 1, query)));
$('close-details').addEventListener('click', () => $('details').close());
action(async () => {
    const session = await api('/api/session'); csrf = session.csrf_token;
    const connection = await api('/api/connection'); revision = connection.revision;
    $('account').value = connection.account; $('settings').hidden = connection.connected;
    $('toggle-settings').setAttribute('aria-expanded', String(!$('settings').hidden));
    if (bridge) {
        const context = await bridge.ready();
        // Display context is a hint only; the backend rechecks the actual CRM client.
        if (context.slot === 'client.detail.tab') {
            $('scope').value = 'client'; $('scope').disabled = true;
            $('client-id').value = context.entity_id; $('client-id').readOnly = true;
        }
    }
});
