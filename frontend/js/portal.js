/* Shared portal UI. Portal sessions never use CRM access tokens. */
(() => {
    const manager = document.body.dataset.admin === 'true';
    const isDark = new URLSearchParams(location.search).get('dark') === '1' || localStorage.getItem('darkMode') === 'true';
    if (isDark) { document.documentElement.classList.add('dark'); document.body.classList.add('dark'); }
    const root = document.querySelector('#app');
    const message = document.querySelector('#message');
    const customSettings = manager ? window.ZenSettings.fields() : null;
    const entityNames = customSettings?.customEntityLabels;
    const kinds = {document:window.ZenI18n.t('Dokumenty'), offer:window.ZenI18n.t('Oferty'), ticket:window.ZenI18n.t('Tickety'), service:window.ZenI18n.t('Informacje o usługach'), info:window.ZenI18n.t('Informacje')};
    let configuration = {address:'/portal.html', enabled:true, modules:Object.keys(kinds), logo:'', login_background:''};
    const embed = new URLSearchParams(location.search).get('embed') === '1';
    if (manager && embed) document.body.classList.add('embedded');
    function portalLink() {
        const url = new URL(configuration.address, location.origin);
        return configuration.crm_base_url ? new URL(url.pathname, configuration.crm_base_url).href : url.href;
    }
    function applyBranding() {
        let logo = document.querySelector('#portal-logo');
        if (!logo) { logo = el('img'); logo.id = 'portal-logo'; logo.alt = window.ZenI18n.t('Logo portalu'); document.querySelector('header').prepend(logo); }
        logo.hidden = !configuration.logo;
        if (configuration.logo) {
            logo.src = configuration.logo;
            logo.onerror = () => { logo.hidden = true; };
            logo.onload = () => { logo.hidden = false; };
        }
        document.body.style.backgroundImage = configuration.login_background ? 'url(' + JSON.stringify(configuration.login_background) + ')' : '';
        document.body.classList.add('portal-login');
    }
    let portalToken = sessionStorage.getItem('portalToken') || '';
    let spaceId = Number(sessionStorage.getItem('portalSpace') || 0);
    let isAdmin = false;
    function el(tag, text, parent) { const node = document.createElement(tag); if (text != null) node.textContent = text; if (parent) parent.append(node); return node; }
    function icon(kind, parent) {
        const paths = {document:'M6 3h8l4 4v14H6z M14 3v5h4 M9 12h6 M9 16h6',ticket:'M4 5h16v5a2 2 0 0 0 0 4v5H4v-5a2 2 0 0 0 0-4z M14 5v3 M14 11v2 M14 16v3',service:'M12 3v3 M12 18v3 M3 12h3 M18 12h3 M6 6l2 2 M16 16l2 2 M6 18l2-2 M16 8l2-2 M12 8a4 4 0 1 0 0 8a4 4 0 0 0 0-8',info:'M12 3a9 9 0 1 0 0 18a9 9 0 0 0 0-18 M12 11v6 M12 7v1'};
        const svg = document.createElementNS('http://www.w3.org/2000/svg','svg');
        svg.setAttribute('viewBox','0 0 24 24'); svg.setAttribute('fill','none'); svg.setAttribute('stroke','currentColor'); svg.setAttribute('stroke-width','1.7'); svg.setAttribute('aria-hidden','true');
        const path = document.createElementNS(svg.namespaceURI,'path'); path.setAttribute('d',paths[kind] || paths.document); path.setAttribute('stroke-linecap','round'); path.setAttribute('stroke-linejoin','round'); svg.append(path); parent.append(svg);
    }
    function error(e) {
        message.textContent = e.message || String(e);
        if (root.querySelector('.portal-loading')) {
            root.replaceChildren(); const empty=el('div',null,root); empty.className='empty-state';
            el('h3',window.ZenI18n.t('Nie udało się wczytać portalu.'),empty);
            button(empty,window.ZenI18n.t('Spróbuj ponownie'),route,'secondary');
        }
    }
    async function run(action, button) {
        if (button?.disabled) return;
        message.textContent = '';
        if (button) { button.disabled = true; button.setAttribute('aria-busy', 'true'); }
        try { await action(); } catch (e) { error(e); } finally { root.removeAttribute('aria-busy'); if (button) { button.disabled = false; button.removeAttribute('aria-busy'); } }
    }
    async function api(path, method = 'GET', data, raw = false) {
        const headers = manager ? {Authorization:'Bearer ' + (localStorage.getItem('token') || '')} : {'X-Portal-Token':portalToken};
        headers['Accept-Language'] = window.ZenI18n.locale;
        const options = {method, headers};
        if (data instanceof FormData) options.body = data;
        else if (data !== undefined) { headers['Content-Type'] = 'application/json'; options.body = JSON.stringify(data); }
        const response = await fetch('/api' + path, options);
        if (!response.ok) {
            const problem = await response.json().catch(() => ({}));
            if (!manager && response.status === 401 && path !== '/portal/login') { clearSession(); login(); }
            throw new Error(window.ZenI18n.t(problem.error) || (response.status === 401 ? window.ZenI18n.t('Zaloguj się ponownie.') : response.status === 403 ? window.ZenI18n.t('Brak uprawnień.') : window.ZenI18n.t('Nie udało się zapisać lub pobrać danych.')));
        }
        return raw ? response.blob() : response.json();
    }
    function button(parent, label, action, cls = '') { const b = el('button', label, parent); b.type = 'button'; b.className = cls; b.onclick = () => run(() => action(b), b); return b; }
    function input(parent, label, type = 'text', value = '', required = false) {
        const wrap = el('label', label, parent), control = el(type === 'textarea' ? 'textarea' : 'input', null, wrap);
        if (type !== 'textarea') control.type = type;
        control.value = value; control.required = required; return control;
    }
    function select(parent, label, choices, value = '') {
        const control = el('select', null, el('label', label, parent));
        for (const [id, name] of Object.entries(choices)) { const option = el('option', name, control); option.value = id; }
        if (value !== '' || Object.prototype.hasOwnProperty.call(choices, '')) control.value = value;
        return control;
    }
    function form(parent, label, action) {
        const f = el('form', null, parent), submit = el('button', label, f); submit.type = 'submit';
        f.onsubmit = event => { event.preventDefault(); if (!submit.disabled) run(() => action(), submit); };
        // Keep submit at the bottom as controls are added.
        const observer = new MutationObserver(() => { if (f.lastChild !== submit) f.append(submit); });
        observer.observe(f, {childList:true});
        return f;
    }
    const base = () => '/portal/spaces/' + spaceId;
    function clearSession() { portalToken = ''; sessionStorage.removeItem('portalToken'); sessionStorage.removeItem('portalSpace'); document.querySelector('#logout').hidden = true; }
    function login() {
        root.replaceChildren();
        applyBranding();
        const shell = el('div', null, root); shell.className = 'portal-login-shell';
        const welcome = el('div', null, shell); welcome.className = 'portal-welcome';
        el('span', window.ZenI18n.t('STREFA KLIENTA'), welcome).className = 'eyebrow';
        el('h2', window.ZenI18n.t('Wszystko, co ważne. W jednym miejscu.'), welcome);
        el('p', window.ZenI18n.t('Przeglądaj materiały, sprawdzaj zgłoszenia i kontaktuj się z zespołem.'), welcome).className = 'section-lead';
        const features = el('div', null, welcome); features.className = 'portal-welcome-features';
        for (const [kind, title] of [['document',window.ZenI18n.t('Dokumenty i oferty')],['ticket',window.ZenI18n.t('Zgłoszenia i odpowiedzi')],['service',window.ZenI18n.t('Informacje o usługach')]]) { const row = el('div',null,features); icon(kind,row); el('span',title,row); }
        const section = el('section', null, shell); section.className = 'login-card';
        el('span', window.ZenI18n.t('STREFA KLIENTA'), section).className = 'eyebrow';
        el('h2', window.ZenI18n.t('Zaloguj się do portalu'), section);
        el('p', window.ZenI18n.t('Dokumenty, oferty i kontakt z Twoim opiekunem w jednym miejscu.'), section).className = 'section-lead';
        if (!configuration.enabled) { el('p', window.ZenI18n.t('Portal użytkownika jest obecnie wyłączony.'), section); return; }
        const f = form(section, window.ZenI18n.t('Zaloguj'), async () => {
            const result = await api('/portal/login', 'POST', {email:email.value, password:password.value});
            portalToken = result.token; spaceId = result.space_id;
            sessionStorage.setItem('portalToken', portalToken); sessionStorage.setItem('portalSpace', spaceId);
            await showSpace();
        });
        const email = input(f, window.ZenI18n.t('Email'), 'email', '', true); email.autocomplete = 'username';
        const password = input(f, window.ZenI18n.t('Hasło'), 'password', '', true); password.autocomplete = 'current-password';
        password.parentElement.classList.add('portal-password-field');
        const toggle = button(password.parentElement, window.ZenI18n.t('Pokaż hasło'), () => {
            const visible = password.type === 'password'; password.type = visible ? 'text' : 'password';
            toggle.textContent = window.ZenI18n.t(visible ? 'Ukryj hasło' : 'Pokaż hasło'); toggle.setAttribute('aria-pressed',String(visible));
        }, 'portal-password-toggle'); toggle.setAttribute('aria-pressed','false');
    }
    async function showSpace() {
        const space = await api(base()); root.replaceChildren();
        if (!manager) { document.body.style.backgroundImage = ''; document.body.classList.remove('portal-login'); }
        if (!manager) document.querySelector('#logout').hidden = false;
        const section = el('section', null, root); section.className = 'portal-space';
        const hero = el('div', null, section); hero.className = 'portal-hero';
        const heroCopy = el('div', null, hero); el('span', window.ZenI18n.t('TWOJA PRZESTRZEŃ'), heroCopy).className = 'eyebrow';
        el('h2', space.name, heroCopy); el('p', space.description || window.ZenI18n.t('Witaj w portalu klienta.'), heroCopy).className = 'content section-lead';
        if (manager) {
            const heroActions = el('div', null, hero); heroActions.className = 'actions';
            button(heroActions, window.ZenI18n.t('Wróć do portali'), portalsPanel, 'secondary');
            const link = el('a', window.ZenI18n.t('Otwórz portal'), heroActions); link.className = 'button-link'; link.href = portalLink(); link.target = '_blank'; link.rel = 'noopener';
            const edit = el('details', null, section); el('summary', window.ZenI18n.t('Informacje powitalne portalu'), edit);
            const ef = form(edit, window.ZenI18n.t('Zapisz'), async () => {
                await api(base(), 'PUT', {description:desc.value, ...(!space.client_id ? {name:name.value} : {})});
                await showSpace();
            });
            if (space.client_id) el('p', window.ZenI18n.t('Nazwa portalu jest pobierana z klienta.'), ef).className = 'muted';
            const name = space.client_id ? null : input(ef, window.ZenI18n.t('Nazwa'), 'text', space.name, true);
            const desc = input(ef, window.ZenI18n.t('Opis powitalny'), 'textarea', space.description);
        }
        if (manager) el('p', window.ZenI18n.t('Dokumenty, oferty i usługi pojawiają się automatycznie z karty klienta. Tutaj dodasz ticket lub informację.'), section).className = 'section-lead portal-source-note';
        if (!manager) {
            const overview = el('div', null, section); overview.className = 'portal-overview';
            for (const [kind, label, count] of [['document',window.ZenI18n.t('Materiały'),space.items.filter(i=>i.kind !== 'ticket').length],['ticket',window.ZenI18n.t('Otwarte zgłoszenia'),space.items.filter(i=>i.kind === 'ticket' && i.status !== 'closed').length],['info',window.ZenI18n.t('Wszystkie elementy'),space.items.length]]) {
                const metric = el('div',null,overview), symbol = el('span',null,metric); symbol.className='portal-metric-icon'; icon(kind,symbol);
                const copy = el('div',null,metric); el('span',label,copy); el('strong',String(count),copy);
            }
        }
        function addItemForm(kind, summary, submit) {
            const add = el('details', null, section); add.className = 'action-panel'; el('summary', summary, add);
            const f = form(add, submit, async () => {
                await api(base() + '/items', 'POST', {kind, title:title.value, content:content.value});
                await showSpace();
            });
            const title = input(f, window.ZenI18n.t('Tytuł'), 'text', '', true), content = input(f, window.ZenI18n.t('Treść'), 'textarea');
            content.required = kind === 'ticket';
            if (kind === 'ticket' && !manager) {
                const actions = el('div',null,hero); actions.className='actions';
                button(actions,window.ZenI18n.t('Nowe zgłoszenie'),()=>{ add.open=true; add.scrollIntoView({behavior:'smooth',block:'center'}); title.focus({preventScroll:true}); });
            }
        }
        if (manager || configuration.modules.includes('ticket')) addItemForm('ticket', manager ? window.ZenI18n.t('Dodaj ticket') : window.ZenI18n.t('Zgłoś ticket'), manager ? window.ZenI18n.t('Dodaj ticket') : window.ZenI18n.t('Wyślij ticket'));
        if (manager) addItemForm('info', window.ZenI18n.t('Dodaj informację'), window.ZenI18n.t('Dodaj informację'));
        const tools = el('div',null,section); tools.className='portal-materials-toolbar';
        const filters = el('nav', null, tools); filters.className='filter-bar'; filters.setAttribute('aria-label',window.ZenI18n.t('Filtr materiałów'));
        const search = input(tools,window.ZenI18n.t('Szukaj w portalu'),'search'); search.placeholder=window.ZenI18n.t('Tytuł lub treść'); search.parentElement.className='portal-search';
        const count = el('p',null,section); count.className='portal-results-count'; count.setAttribute('role','status');
        const list = el('div', null, section); list.className='item-list'; let currentFilter=''; const filterButtons=[];
        const draw = filter => {
            currentFilter=filter; const term=search.value.trim().toLocaleLowerCase(window.ZenI18n.locale);
            const items=space.items.filter(i=>(!filter || i.kind===filter) && [i.title,i.content].join(' ').toLocaleLowerCase(window.ZenI18n.locale).includes(term));
            list.replaceChildren(); for (const item of items) itemCard(list,item);
            count.textContent=window.ZenI18n.t('Wyświetlono {count} z {total}',{count:items.length,total:space.items.length});
            for (const [key,control] of filterButtons) { control.classList.toggle('selected',key===filter); control.setAttribute('aria-pressed',String(key===filter)); }
            if (!items.length) { const empty=el('div',null,list); empty.className='empty-state'; icon('document',empty); el('h3',window.ZenI18n.t('Brak materiałów.'),empty); el('p',window.ZenI18n.t('Zmień filtr lub wpisane wyszukiwanie.'),empty); }
        };
        filterButtons.push(['',button(filters,window.ZenI18n.t('Wszystko'),()=>draw(''),'secondary')]);
        for (const [key,label] of Object.entries(kinds)) if (manager || configuration.modules.includes(key)) filterButtons.push([key,button(filters,label,()=>draw(key),'secondary')]);
        search.oninput=()=>draw(currentFilter); draw('');
    }

    function itemCard(parent, item) {
        const card = el('article', null, parent), path = base() + '/items/' + item.id;
        card.className = 'item-card'; card.dataset.kind = item.kind;
        const dateStr = item.created_at ? (' · ' + new Date(item.created_at + (item.created_at.endsWith('Z') ? '' : 'Z')).toLocaleString(window.ZenI18n.locale)) : '';
        const meta=el('div',null,card); meta.className='item-card-meta';
        el('span',kinds[item.kind] || item.kind,meta).className='badge';
        if (item.kind==='ticket') el('span',({open:window.ZenI18n.t('Otwarte'),in_progress:window.ZenI18n.t('W realizacji'),closed:window.ZenI18n.t('Zamknięte')}[item.status] || item.status),meta).className='status-pill '+item.status;
        const heading=el('div',null,card); heading.className='item-card-heading'; const symbol=el('span',null,heading); symbol.className='item-card-icon'; icon(item.kind,symbol); el('h3',item.title,heading);
        if (dateStr) { const date=el('time',dateStr.slice(3),card); date.className='item-card-date'; date.dateTime=item.created_at; }
        el('p',item.content,card).className='content item-card-content';
        if (item.filename) button(card, window.ZenI18n.t('Pobierz: ') + item.filename, async () => {
            const blob = await api(path + '/file', 'GET', undefined, true), url = URL.createObjectURL(blob), a = el('a');
            a.href = url; a.download = item.filename; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
        });
        if (manager && item.kind === 'info' && !item.is_client_record) {
            const edit = el('details', null, card); el('summary', window.ZenI18n.t('Edytuj informację'), edit);
            const f = form(edit, window.ZenI18n.t('Zapisz zmiany'), async () => { await api(path, 'PUT', {title:title.value, content:content.value}); await showSpace(); });
            const title = input(f, window.ZenI18n.t('Tytuł'), 'text', item.title, true), content = input(f, window.ZenI18n.t('Treść'), 'textarea', item.content);
            button(edit, window.ZenI18n.t('Usuń informację'), async () => { if (confirm(window.ZenI18n.t('Usunąć informację?'))) { await api(path, 'DELETE'); await showSpace(); } }, 'danger');
        }
        if (item.kind === 'ticket') {
            const thread = el('details', null, card); el('summary', window.ZenI18n.t('Odpowiedzi'), thread);
            const replies = el('div', null, thread);
            const load = async () => { const rows = await api(path + '/replies'); replies.replaceChildren(); if (!rows.length) el('p',window.ZenI18n.t('Brak odpowiedzi. Możesz rozpocząć rozmowę.'),replies).className='muted'; for (const r of rows) { const row = el('div', null, replies); row.className = 'reply'; el('p', r.author + ' · ' + new Date(r.created_at + (r.created_at.endsWith('Z') ? '' : 'Z')).toLocaleString(window.ZenI18n.locale), row).className = 'muted'; el('p', r.content, row).className = 'content'; } };
            thread.addEventListener('toggle', () => { if (thread.open) run(load); });
            if (item.status !== 'closed') {
                const f = form(thread, window.ZenI18n.t('Wyślij odpowiedź'), async () => { await api(path + '/replies', 'POST', {content:answer.value}); answer.value = ''; await load(); });
                const answer = input(f, window.ZenI18n.t('Odpowiedź'), 'textarea', '', true);
            } else {
                el('p', window.ZenI18n.t('Zgłoszenie zostało zamknięte. Dodawanie odpowiedzi jest zablokowane.'), thread).className = 'muted ticket-closed-note';
            }
        }
    }
    async function fieldsPanel() {
        const fields = await api('/custom-fields'); root.replaceChildren();
        const section = el('section', null, root); section.className = 'admin-page fields-page';
        el('span', window.ZenI18n.t('USTAWIENIA CRM'), section).className = 'eyebrow'; el('h2', window.ZenI18n.t('Pola własne'), section);
        el('p', window.ZenI18n.t('Dodaj własne informacje do klientów, leadów i pozostałych rekordów.'), section).className = 'section-lead';
        const f = form(section, window.ZenI18n.t('Dodaj pole'), async () => {
            const payload = customSettings.customDefinitionPayload({
                entity: entity.value, label: label.value, kind: kind.value,
                optionText: options.value, required: required.checked
            });
            await api('/custom-fields', 'POST', payload);
            await fieldsPanel();
        });
        f.className = 'form-card form-grid';
        const entity = select(f, window.ZenI18n.t('Element'), entityNames);
        const label = input(f, window.ZenI18n.t('Nazwa pola'), 'text', '', true);
        label.maxLength = 120;
        const kind = select(f, window.ZenI18n.t('Typ'), customSettings.customKindLabels);
        const options = input(f, window.ZenI18n.t('Opcje wyboru'), 'textarea');
        options.placeholder = window.ZenI18n.t('Jedna opcja w wierszu. Maksymalnie 100 opcji po 100 znaków.');
        const required = input(f, window.ZenI18n.t('Wymagane'), 'checkbox');
        kind.onchange = () => {
            options.required = ['multiselect', 'select', 'radio'].includes(kind.value);
            options.parentElement.hidden = !options.required;
        };
        kind.onchange();
        const list = el('div', null, section); list.className = 'definition-list';
        for (const field of fields) {
            const row = el('article', null, list); row.className = 'definition-row';
            const copy = el('div', null, row);
            el('strong', field.label, copy);
            el('p', entityNames[field.entity] + ' · ' + customSettings.customKindLabels[field.kind], copy).className = 'muted';
            button(row, window.ZenI18n.t('Usuń'), async () => { if (confirm(window.ZenI18n.t('Usunąć pole i wszystkie jego wartości?'))) { await api('/custom-fields/' + field.id, 'DELETE'); await fieldsPanel(); } }, 'danger ghost-danger');
        }
        if (!fields.length) el('p', window.ZenI18n.t('Nie utworzono jeszcze żadnych pól własnych.'), list).className = 'empty-state';
    }
    async function valuesPanel() {
        const fields = await api('/custom-fields'); root.replaceChildren();
        const section = el('section', null, root); section.className = 'admin-page fields-page';
        el('span', window.ZenI18n.t('USTAWIENIA CRM'), section).className = 'eyebrow'; el('h2', window.ZenI18n.t('Wartości pól własnych'), section);
        el('p', window.ZenI18n.t('Wybierz typ elementu i rekord, aby uzupełnić jego dodatkowe dane.'), section).className = 'section-lead';
        const entity = select(section, window.ZenI18n.t('Element'), {'':window.ZenI18n.t('Wybierz element'), ...entityNames});
        const records = el('div', null, section), values = el('div', null, section); let selection = 0;
        entity.onchange = () => run(async () => {
            const version = ++selection; records.replaceChildren(); values.replaceChildren(); if (!entity.value) return;
            const selectedEntity = entity.value;
            const response = await api('/' + selectedEntity.replace('service_catalog', 'service-catalog'));
            if (version !== selection) return;
            const rows = Array.isArray(response) ? response : (response.items || response.clients || []);
            if (selectedEntity === 'clients') {
                for (let page = 2; page <= (response.pages || 1); page++) {
                    const next = await api('/clients?page=' + page);
                    if (version !== selection) return;
                    rows.push(...next.clients);
                }
            }
            const options = {'':window.ZenI18n.t('Wybierz rekord')};
            for (const row of rows) options[row.id] = (row.name || row.title || row.email || row.first_name || window.ZenI18n.t('Rekord')) + ' (#' + row.id + ')';
            const record = select(records, window.ZenI18n.t('Rekord'), options);
            record.onchange = () => run(async () => {
                const version = ++selection; values.replaceChildren(); if (!record.value) return;
                const path = '/custom-fields/' + selectedEntity + '/' + record.value;
                const data = await api(path); if (version !== selection) return;
                const relevant = fields.filter(f => f.entity === selectedEntity);
                if (!relevant.length) { el('p', window.ZenI18n.t('Brak zdefiniowanych pól dla tego elementu.'), values); return; }
                const controls = {};
                const f = form(values, window.ZenI18n.t('Zapisz pola'), async () => {
                    const payload = Object.fromEntries(Object.entries(controls).map(([id, read]) => [id, read()]));
                    await api(path, 'PUT', payload);
                    message.textContent = window.ZenI18n.t('Pola zapisane.');
                });
                for (const field of relevant) {
                    const value = data[field.id] ?? '';
                    const kind = field.kind;
                    if (kind === 'multiselect' || kind === 'radio') {
                        const group = el('fieldset', null, f);
                        el('legend', field.label, group);
                        const multiple = kind === 'multiselect';
                        const choices = [...field.options];
                        if (!multiple && !field.required) choices.push('');
                        const buttons = choices.map(option => {
                            const button = input(group, option || window.ZenI18n.t('Brak wyboru'), multiple ? 'checkbox' : 'radio', option);
                            button.name = 'custom-' + field.id;
                            button.checked = multiple ? Array.isArray(value) && value.includes(option) : value === option;
                            button.required = !multiple && field.required;
                            return button;
                        });
                        controls[field.id] = () => {
                            const selected = buttons.filter(b => b.checked).map(b => b.value);
                            return multiple ? selected : selected[0] || '';
                        };
                        continue;
                    }
                    let control;
                    if (['boolean', 'rating', 'select'].includes(kind)) {
                        control = select(f, field.label, {'': '—'});
                        const options = kind === 'boolean' ? ['true', 'false'] : kind === 'rating' ? ['1','2','3','4','5'] : field.options;
                        for (const option of options) {
                            const title = kind === 'boolean' ? (option === 'true' ? window.ZenI18n.t('Tak') : window.ZenI18n.t('Nie')) : option;
                            el('option', title, control).value = option;
                        }
                        control.value = value;
                    } else {
                        const type = {phone:'tel', datetime:'datetime-local', integer:'number', currency:'number', percent:'number', color:'text'}[kind] || kind;
                        control = input(f, field.label, type, value);
                        if (type === 'number') control.step = kind === 'integer' ? '1' : kind === 'currency' ? '0.01' : 'any';
                        if (kind === 'percent') { control.min = 0; control.max = 100; }
                        if (kind === 'color') { control.pattern = '#[a-fA-F0-9]{6}'; control.placeholder = '#336699'; }
                    }
                    control.required = field.required;
                    controls[field.id] = () => control.value;
                }
            });
        });
    }
    async function allClients() {
        const first = await api('/clients');
        const rows = first.clients || [];
        for (let page = 2; page <= first.pages; page++) rows.push(...(await api('/clients?page=' + page)).clients);
        return rows;
    }
    function checkbox(parent, label, checked) {
        const control = input(parent, label, 'checkbox'); control.checked = checked;
        control.parentElement.className = 'checkbox-row'; return control;
    }
    const ticketStatuses = {open:window.ZenI18n.t('Otwarte'), in_progress:window.ZenI18n.t('W realizacji'), closed:window.ZenI18n.t('Zamknięte')};
    async function ticketsPanel() {
        const tickets = await api('/portal/tickets'); root.replaceChildren();
        const section = el('section', null, root); section.className = 'admin-page tickets-page';
        el('span', window.ZenI18n.t('PORTAL UŻYTKOWNIKA'), section).className = 'eyebrow'; el('h2', window.ZenI18n.t('Tickety'), section);
        el('p', window.ZenI18n.t('Wiadomości i zgłoszenia przesłane przez użytkowników portalu.'), section).className = 'section-lead';
        const toolbar = el('div', null, section); toolbar.className = 'ticket-toolbar';
        const statusFilter = select(toolbar, window.ZenI18n.t('Status'), {'':window.ZenI18n.t('Wszystkie'), ...ticketStatuses});
        const clientNames = [...new Set(tickets.map(ticket => ticket.client_name).filter(Boolean))].sort();
        const clientFilter = select(toolbar, window.ZenI18n.t('Klient'), {'':window.ZenI18n.t('Wszyscy klienci'), ...Object.fromEntries(clientNames.map(name => [name, name]))});
        const list = el('div', null, section); list.className = 'ticket-list';
        const draw = () => {
            list.replaceChildren();
            const visible = tickets.filter(ticket => (!statusFilter.value || ticket.status === statusFilter.value) && (!clientFilter.value || ticket.client_name === clientFilter.value));
            for (const ticket of visible) ticketAdminCard(list, ticket);
            if (!visible.length) el('p', window.ZenI18n.t('Brak ticketów dla wybranych filtrów.'), list).className = 'empty-state';
        };
        statusFilter.onchange = draw; clientFilter.onchange = draw; draw();
    }
    function ticketAdminCard(parent, ticket) {
        const card = el('article', null, parent); card.className = 'ticket-card';
        const top = el('div', null, card); top.className = 'ticket-card-top';
        const copy = el('div', null, top); el('span', ticket.client_name || ticket.space_name || window.ZenI18n.t('Portal klienta'), copy).className = 'eyebrow'; el('h3', ticket.title, copy);
        el('span', ticketStatuses[ticket.status] || ticket.status, top).className = 'status-pill ' + ticket.status;
        el('p', ticket.content || window.ZenI18n.t('Brak opisu.'), card).className = 'content';
        el('p', new Date(ticket.created_at + (ticket.created_at.endsWith('Z') ? '' : 'Z')).toLocaleString(window.ZenI18n.locale) + ' · ' + ticket.reply_count + window.ZenI18n.t(' odp.'), card).className = 'muted';
        const controls = el('div', null, card); controls.className = 'ticket-controls';
        const status = select(controls, window.ZenI18n.t('Status'), ticketStatuses, ticket.status);
        button(controls, window.ZenI18n.t('Zapisz status'), async () => {
            await api('/portal/spaces/' + ticket.space_id + '/items/' + ticket.id, 'PUT', {status:status.value});
            await ticketsPanel(); message.textContent = window.ZenI18n.t('Status ticketu został zapisany.');
        }, 'secondary');
        button(controls, window.ZenI18n.t('Usuń ticket'), async () => {
            if (confirm(window.ZenI18n.t('Czy na pewno chcesz usunąć ten ticket?'))) {
                await api('/portal/spaces/' + ticket.space_id + '/items/' + ticket.id, 'DELETE');
                await ticketsPanel();
                message.textContent = window.ZenI18n.t('Ticket został usunięty.');
            }
        }, 'danger ghost-danger');
        const thread = el('details', null, card); thread.className = 'ticket-thread'; el('summary', window.ZenI18n.t('Odpowiedzi (') + ticket.reply_count + ')', thread);
        const replies = el('div', null, thread);
        const path = '/portal/spaces/' + ticket.space_id + '/items/' + ticket.id + '/replies';
        const loadReplies = async () => {
            const rows = await api(path); replies.replaceChildren();
            for (const reply of rows) {
                const row = el('div', null, replies); row.className = 'reply';
                el('p', reply.author + ' · ' + new Date(reply.created_at + (reply.created_at.endsWith('Z') ? '' : 'Z')).toLocaleString(window.ZenI18n.locale), row).className = 'muted';
                el('p', reply.content, row).className = 'content';
            }
            if (!rows.length) el('p', window.ZenI18n.t('Brak odpowiedzi.'), replies).className = 'muted';
        };
        thread.addEventListener('toggle', () => { if (thread.open) run(loadReplies); });
        if (ticket.status !== 'closed') {
            const f = form(thread, window.ZenI18n.t('Wyślij odpowiedź'), async () => {
                await api(path, 'POST', {content:answer.value}); answer.value = ''; await loadReplies();
            });
            const answer = input(f, window.ZenI18n.t('Odpowiedź dla użytkownika'), 'textarea', '', true);
        }
    }
    async function portalsPanel() {
        const [spaces, clients] = await Promise.all([api('/portal/spaces'), allClients()]); root.replaceChildren();
        const section = el('section', null, root); section.className = 'admin-page portals-page';
        el('span', window.ZenI18n.t('PORTAL UŻYTKOWNIKA'), section).className = 'eyebrow'; el('h2', window.ZenI18n.t('Portale'), section);
        el('p', window.ZenI18n.t('Portale pobierają dokumenty, oferty i usługi z kart klientów. Ręcznie dodasz tylko tickety oraz informacje.'), section).className = 'section-lead';
        const assigned = new Set(spaces.map(space => space.client_id).filter(Boolean));
        const availableClients = clients.filter(client => !assigned.has(client.id));
        const clientChoices = {'':window.ZenI18n.t('Wybierz klienta'), ...Object.fromEntries(availableClients.map(client => [client.id, client.name]))};
        const create = el('details', null, section); create.className = 'create-user-card'; el('summary', window.ZenI18n.t('Utwórz portal dla klienta'), create);
        const createForm = form(create, window.ZenI18n.t('Utwórz portal'), async () => {
            await api('/portal/spaces', 'POST', {client_id:Number(client.value), description:description.value});
            await portalsPanel(); message.textContent = window.ZenI18n.t('Portal klienta został utworzony.');
        });
        createForm.className = 'form-grid';
        const client = select(createForm, window.ZenI18n.t('Klient'), clientChoices); client.required = true;
        const description = input(createForm, window.ZenI18n.t('Opis powitalny'), 'textarea');
        if (!availableClients.length) {
            client.disabled = true; createForm.querySelector('button[type="submit"]').disabled = true;
            el('p', window.ZenI18n.t('Każdy aktywny klient ma już przypisany portal.'), create).className = 'muted';
        }
        const clientsById = Object.fromEntries(clients.map(item => [item.id, item]));
        const grid = el('div', null, section); grid.className = 'portal-grid';
        for (const space of spaces) {
            const card = el('article', null, grid); card.className = 'portal-card';
            el('span', space.client_id ? (clientsById[space.client_id]?.name || window.ZenI18n.t('Klient')) : window.ZenI18n.t('Nieprzypisany'), card).className = 'eyebrow';
            el('h3', space.name, card); el('p', space.description || window.ZenI18n.t('Bez opisu powitalnego.'), card).className = 'muted';
            const actions = el('div', null, card); actions.className = 'actions';
            button(actions, window.ZenI18n.t('Zarządzaj zawartością'), async () => { spaceId = space.id; await showSpace(); });
            button(actions, window.ZenI18n.t('Usuń portal'), async () => {
                if (confirm(window.ZenI18n.t('Czy na pewno chcesz usunąć portal „{name}” wraz ze wszystkimi materiałami i odpowiedziami?', {name: space.name}))) {
                    await api('/portal/spaces/' + space.id, 'DELETE');
                    await portalsPanel();
                    message.textContent = window.ZenI18n.t('Portal został usunięty.');
                }
            }, 'danger ghost-danger');
            if (!space.client_id) {
                const assign = el('details', null, card); el('summary', window.ZenI18n.t('Przypisz do klienta'), assign);
                const assignForm = form(assign, window.ZenI18n.t('Przypisz'), async () => {
                    await api('/portal/spaces/' + space.id + '/client', 'PUT', {client_id:Number(target.value)}); await portalsPanel();
                });
                const target = select(assignForm, window.ZenI18n.t('Klient'), clientChoices); target.required = true;
            }
        }
        if (!spaces.length) el('p', window.ZenI18n.t('Nie utworzono jeszcze żadnego portalu.'), grid).className = 'empty-state';
    }
    async function settingsPanel() {
        configuration = await api('/portal/configuration'); root.replaceChildren();
        const section = el('section', null, root); section.className = 'admin-page settings-page';
        const heading = el('div', null, section); heading.className = 'page-heading';
        const headingCopy = el('div', null, heading); el('span', window.ZenI18n.t('PORTAL UŻYTKOWNIKA'), headingCopy).className = 'eyebrow'; el('h2', window.ZenI18n.t('Ustawienia portalu'), headingCopy);
        el('p', window.ZenI18n.t('Dopasuj wygląd, adres i zakres informacji dostępnych dla klientów.'), headingCopy).className = 'section-lead';
        const openLink = el('a', window.ZenI18n.t('Otwórz portal ↗'), heading); openLink.className = 'button-link secondary'; openLink.href = portalLink(); openLink.target = '_blank'; openLink.rel = 'noopener';
        const controls = {}, modules = {};
        const f = form(section, window.ZenI18n.t('Zapisz ustawienia portalu'), async () => {
            configuration = await api('/portal/configuration', 'PUT', {
                address:controls.address.value.trim(), logo:controls.logo.value.trim(), login_background:controls.login_background.value.trim(),
                enabled:controls.enabled.checked, modules:Object.entries(modules).filter(([, c]) => c.checked).map(([id]) => id)
            });
            await settingsPanel(); message.textContent = window.ZenI18n.t('Ustawienia portalu zapisane.');
        });
        f.className = 'settings-form';
        const basics = el('div', null, f); basics.className = 'form-card';
        el('h3', window.ZenI18n.t('Dostęp i adres'), basics); el('p', window.ZenI18n.t('Włącz portal i ustaw adres używany przez klientów.'), basics).className = 'muted';
        controls.enabled = checkbox(basics, window.ZenI18n.t('Portal włączony'), configuration.enabled);
        controls.address = input(basics, window.ZenI18n.t('Adres portalu'), 'text', configuration.address, true);
        el('p', window.ZenI18n.t('Np. /portal lub https://firma.pl/portal. Własna domena musi kierować na tę aplikację.'), basics).className = 'field-help';
        const mediaGrid = el('div', null, f); mediaGrid.className = 'media-grid';
        for (const [key, label] of [['logo', window.ZenI18n.t('Logo')], ['login_background', window.ZenI18n.t('Tło logowania')]]) {
            const box = el('div', null, mediaGrid); box.className = 'form-card media-card'; el('h3', label, box);
            el('p', key === 'logo' ? window.ZenI18n.t('Widoczne w nagłówku i na ekranie logowania.') : window.ZenI18n.t('Tło ekranu logowania do portalu.'), box).className = 'muted';
            const preview = el('div', null, box); preview.className = 'media-preview ' + (key === 'login_background' ? 'background-preview' : 'logo-preview');
            const image = el('img', null, preview); image.alt = window.ZenI18n.t('Podgląd: ') + label;
            const placeholder = el('span', key === 'logo' ? window.ZenI18n.t('Brak logo') : window.ZenI18n.t('Brak tła'), preview);
            const updatePreview = () => { const value = controls[key].value.trim(); image.hidden = !value; placeholder.hidden = !!value; if (value) image.src = value; };
            controls[key] = input(box, window.ZenI18n.t('Adres obrazu'), 'text', configuration[key]); controls[key].addEventListener('input', updatePreview);
            const file = input(box, window.ZenI18n.t('Lub wybierz obraz (PNG, JPG, GIF, WEBP; maks. 5 MB)'), 'file'); file.accept = 'image/png,image/jpeg,image/gif,image/webp';
            const actions = el('div', null, box); actions.className = 'actions';
            button(actions, window.ZenI18n.t('Wgraj obraz'), async () => {
                if (!file.files[0]) throw new Error(window.ZenI18n.t('Wybierz obraz.'));
                if (file.files[0].size > 5 * 1024 * 1024) throw new Error(window.ZenI18n.t('Maksymalny rozmiar obrazu to 5 MB.'));
                const fd = new FormData(); fd.append('file', file.files[0]);
                controls[key].value = (await api('/portal/branding', 'POST', fd)).url;
                updatePreview(); file.value = ''; message.textContent = window.ZenI18n.t('Obraz wgrany i widoczny w podglądzie. Zapisz ustawienia, aby go opublikować.');
            }, 'secondary');
            button(actions, window.ZenI18n.t('Usuń'), () => { controls[key].value = ''; updatePreview(); }, 'secondary');
            updatePreview();
        }
        const moduleCard = el('div', null, f); moduleCard.className = 'form-card'; el('h3', window.ZenI18n.t('Dostępne moduły'), moduleCard);
        el('p', window.ZenI18n.t('Wybierz rodzaje treści, które zobaczą użytkownicy portalu.'), moduleCard).className = 'muted';
        const moduleGrid = el('div', null, moduleCard); moduleGrid.className = 'module-grid';
        for (const [id, label] of Object.entries(kinds)) modules[id] = checkbox(moduleGrid, label, configuration.modules.includes(id));
    }
    async function usersPanel() {
        const [members, clients] = await Promise.all([api('/portal/members'), allClients()]);
        root.replaceChildren();
        const section = el('section', null, root); section.className = 'admin-page users-page';
        el('span', window.ZenI18n.t('PORTAL UŻYTKOWNIKA'), section).className = 'eyebrow'; el('h2', window.ZenI18n.t('Użytkownicy portalu'), section);
        el('p', window.ZenI18n.t('Zarządzaj dostępem klientów do ich materiałów, dokumentów i ticketów.'), section).className = 'section-lead';
        const clientChoices = {'':window.ZenI18n.t('Wybierz klienta')};
        for (const c of clients) clientChoices[c.id] = c.name;
        function editor(parent, member = null) {
            const f = form(parent, member ? window.ZenI18n.t('Zapisz użytkownika') : window.ZenI18n.t('Utwórz użytkownika'), async () => {
                const payload = {client_id:Number(client.value), email:email.value, active:active.checked};
                const pwd = password.value.trim();
                if (pwd) payload.password = pwd;
                await api('/portal/members' + (member ? '/' + member.id : ''), member ? 'PUT' : 'POST', payload);
                await usersPanel(); message.textContent = member ? window.ZenI18n.t('Użytkownik zapisany.') : window.ZenI18n.t('Użytkownik utworzony.');
            });
            f.className = 'form-grid';
            const client = select(f, window.ZenI18n.t('Klient'), clientChoices, member?.client_id || ''); client.required = true;
            const email = input(f, window.ZenI18n.t('Email / login'), 'email', member?.email || '', true);
            const password = input(f, member ? window.ZenI18n.t('Nowe hasło (puste = bez zmiany)') : window.ZenI18n.t('Hasło (min. 10 znaków)'), 'password', '', !member);
            password.autocomplete = 'new-password';
            if (!member) password.minLength = 10;
            const active = checkbox(f, window.ZenI18n.t('Konto aktywne'), member ? member.active : true);
        }
        const create = el('details', null, section); create.className = 'create-user-card'; create.open = !members.length; el('summary', window.ZenI18n.t('Dodaj użytkownika portalu'), create); editor(create);
        const filter = select(section, window.ZenI18n.t('Filtruj według klienta'), {'':window.ZenI18n.t('Wszyscy klienci'), ...Object.fromEntries(clients.map(c => [c.id, c.name]))});
        const list = el('div', null, section);
        const draw = () => {
            list.replaceChildren();
            for (const member of members.filter(m => !filter.value || String(m.client_id) === filter.value)) {
                const row = el('article', null, list); row.className = 'user-row';
                const identity = el('div', null, row); const avatar = el('span', (member.email[0] || '?').toUpperCase(), identity); avatar.className = 'user-avatar';
                const copy = el('div', null, identity); el('h3', member.email, copy); el('p', member.client_name || window.ZenI18n.t('Nie przypisano klienta'), copy).className = 'muted'; identity.className = 'user-identity';
                el('span', member.active ? window.ZenI18n.t('Aktywny') : window.ZenI18n.t('Wyłączony'), row).className = 'status-pill ' + (member.active ? 'active' : 'inactive');
                const actions = el('div', null, row); actions.className = 'actions';
                const link = el('a', window.ZenI18n.t('Link do logowania'), actions); link.href = portalLink(); link.target = '_blank'; link.rel = 'noopener';
                button(actions, window.ZenI18n.t('Materiały klienta'), async () => { spaceId = member.space_id; await showSpace(); }, 'secondary');
                const edit = el('details', null, row); edit.className = 'inline-editor'; el('summary', window.ZenI18n.t('Edytuj użytkownika'), edit); editor(edit, member);
                button(row, window.ZenI18n.t('Usuń użytkownika'), async () => {
                    if (!confirm(window.ZenI18n.t('Usunąć konto {email}? Materiały klienta pozostaną.', {email: member.email}))) return;
                    await api('/portal/members/' + member.id, 'DELETE'); await usersPanel();
                }, 'danger');
            }
            if (!list.children.length) el('p', window.ZenI18n.t('Brak użytkowników.'), list);
        };
        filter.onchange = draw; draw();
    }
    async function route() {
        message.textContent = ''; root.replaceChildren(); root.setAttribute('aria-busy','true');
        const loading=el('div',window.ZenI18n.t('Ładowanie portalu…'),root); loading.className='portal-loading'; loading.setAttribute('role','status');
        configuration = await api('/portal/configuration');
        if (!manager) {
            applyBranding();
            if (!configuration.enabled) { clearSession(); login(); }
            else if (portalToken && spaceId) await showSpace(); else login(); return;
        }
        const user = await api('/auth/me'); isAdmin = user.role === 'admin';
        if (location.hash === '#values') await valuesPanel();
        else if (!isAdmin) throw new Error(window.ZenI18n.t('Ta sekcja wymaga uprawnień administratora. Wartości pól są dostępne w sekcji „Wartości pól”.'));
        else if (location.hash === '#fields') await fieldsPanel();
        else if (location.hash === '#portal-settings') await settingsPanel();
        else if (location.hash === '#portal-tickets') await ticketsPanel();
        else if (location.hash === '#portal-spaces') await portalsPanel();
        else await usersPanel();
    }
    window.addEventListener('hashchange', () => run(route));
    if (!manager) document.querySelector('#logout').onclick = () => run(async () => { await api('/portal/logout', 'POST'); clearSession(); login(); });
    run(route);
})();
