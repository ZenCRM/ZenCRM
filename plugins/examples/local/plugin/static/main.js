(async function () {
    const status = document.getElementById('status');
    const list = document.getElementById('clients');
    const previous = document.getElementById('previous');
    const next = document.getElementById('next');
    const form = document.getElementById('filters');
    const submit = form.querySelector('button');
    const sdk = window.ZenPlugin({hostOrigin: window.pluginHostOrigin});
    let page = 1, search = '';

    async function load(target, term) {
        if (submit.disabled) return;
        submit.disabled = previous.disabled = next.disabled = true;
        status.textContent = 'Wczytywanie…';
        list.replaceChildren();
        try {
            await sdk.ready();
            const params = new URLSearchParams({page: target, search: term});
            const response = await sdk.http({path: '/api/clients?' + params, method: 'GET'});
            const bytes = Uint8Array.from(atob(response.data), c => c.charCodeAt(0));
            const result = JSON.parse(new TextDecoder().decode(bytes));
            if (response.status !== 200) throw Error(result.error || 'Brak dostępu.');
            page = result.page;
            search = term;
            for (const client of result.items) {
                const item = document.createElement('li');
                item.textContent = client.name;
                list.appendChild(item);
            }
            const offset = (page - 1) * 25;
            const end = offset + result.items.length;
            status.textContent = result.items.length
                ? 'Klienci ' + (offset + 1) + '–' + end + ' z ' + result.total
                : 'Brak klientów na tej stronie.';
            previous.disabled = page <= 1;
            next.disabled = end >= result.total;
        } catch (error) {
            status.textContent = error.message;
        } finally {
            submit.disabled = false;
            sdk.resize(document.documentElement.scrollHeight).catch(() => {});
        }
    }

    form.addEventListener('submit', event => {
        event.preventDefault();
        load(1, document.getElementById('search').value.trim());
    });
    previous.onclick = () => load(page - 1, search);
    next.onclick = () => load(page + 1, search);
    await load(1, '');
})();
