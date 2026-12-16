/* Trusted host. This component is deliberately separate from crmApp/ZenModules. */
(function () {
    'use strict';
    const t = key => window.ZenI18n.t(key);
    const icon = path => '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + path + '</svg>';
    const icons = {
        'Raporty': icon('<path d="M4 19h16M7 15V9m5 6V5m5 10v-4"/>'),
        'Sprzedaż': icon('<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2m20 0v-2a4 4 0 0 0-3-3.9M15 3a4 4 0 0 1 0 8"/><circle cx="9" cy="7" r="4"/>'),
        'Organizacja pracy': icon('<rect x="4" y="5" width="16" height="16" rx="3"/><path d="M9 3h6v4H9zM8 13l2 2 5-5"/>'),
        'Integracje': icon('<rect x="3" y="3" width="7" height="7" rx="2"/><rect x="14" y="3" width="7" height="7" rx="2"/><rect x="3" y="14" width="7" height="7" rx="2"/><path d="M17.5 14v7M14 17.5h7"/>')
    };
    // Only host-owned SVG is allowed in the store and navigation.
    const namedPaths = {"apps": "<rect x=\"3\" y=\"3\" width=\"7\" height=\"7\" rx=\"2\"/><rect x=\"14\" y=\"3\" width=\"7\" height=\"7\" rx=\"2\"/><rect x=\"3\" y=\"14\" width=\"7\" height=\"7\" rx=\"2\"/><rect x=\"14\" y=\"14\" width=\"7\" height=\"7\" rx=\"2\"/>", "chart": "<path d=\"M4 19h16M7 15V9m5 6V5m5 10v-4\"/>", "users": "<circle cx=\"9\" cy=\"7\" r=\"4\"/><path d=\"M2 21v-2a4 4 0 0 1 4-4h6a4 4 0 0 1 4 4v2M16 3a4 4 0 0 1 0 8M22 21v-2a4 4 0 0 0-3-4\"/>", "checklist": "<rect x=\"4\" y=\"4\" width=\"16\" height=\"17\" rx=\"2\"/><path d=\"M9 3h6v4H9zM8 14l2 2 6-6\"/>", "drive": "<path d=\"m9 3 6 0 7 12-3 6H5l-3-6L9 3zm0 0 7 12H2m13-12L8 15l-3 6m3-6h14\"/>", "message": "<path d=\"M21 11a8 8 0 0 1-8 8H7l-4 3V7a4 4 0 0 1 4-4h10a4 4 0 0 1 4 4zM7 8h10M7 12h7\"/>", "workflow": "<rect x=\"2\" y=\"9\" width=\"6\" height=\"6\" rx=\"2\"/><rect x=\"16\" y=\"2\" width=\"6\" height=\"6\" rx=\"2\"/><rect x=\"16\" y=\"16\" width=\"6\" height=\"6\" rx=\"2\"/><path d=\"M8 12h4V5h4m-4 7v7h4\"/>", "receipt": "<path d=\"M5 3h14v18l-3-2-4 2-4-2-3 2V3zm4 5h6m-6 4h6m-6 4h3\"/>", "mail": "<rect x=\"3\" y=\"5\" width=\"18\" height=\"14\" rx=\"2\"/><path d=\"m3 6 9 7 9-7\"/>", "cart": "<path d=\"M2 3h3l3 13h11l3-9H6\"/><circle cx=\"9\" cy=\"21\" r=\"1\"/><circle cx=\"18\" cy=\"21\" r=\"1\"/>", "warehouse": "<path d=\"M3 21V8l9-5 9 5v13M7 21V11h10v10M7 15h10M7 18h10\"/>", "spreadsheet": "<rect x=\"4\" y=\"3\" width=\"16\" height=\"18\" rx=\"2\"/><path d=\"M4 8h16M4 13h16M4 17h16M10 8v13M15 8v13\"/>", "folder": "<path d=\"M3 7V4h7l2 3h9v13H3V7z\"/>", "document": "<path d=\"M5 3h9l5 5v13H5V3zm9 0v5h5M8 12h8M8 16h6\"/>", "calendar": "<rect x=\"3\" y=\"5\" width=\"18\" height=\"16\" rx=\"2\"/><path d=\"M7 2v6m10-6v6M3 10h18M7 14h2m6 0h2\"/>", "settings": "<circle cx=\"12\" cy=\"12\" r=\"4\"/><path d=\"M12 2v3m0 14v3M2 12h3m14 0h3M5 5l2 2m10 10 2 2M19 5l-2 2M7 17l-2 2\"/>"};
    window.ZenPluginVisual = {names:Object.keys(namedPaths), named:name=>icon(Object.hasOwn(namedPaths,name)?namedPaths[name]:namedPaths.apps), icon: category => icons[category] || icons['Integracje']};

    function bridge(frame, origin, context, invoke, alive, controls = {}) {
        let channel = crypto.randomUUID();
        let closed = false, busy = 0;
        const seen = new Set();
        const send = value => { if (!closed && alive() && value.channel === channel) frame.contentWindow?.postMessage(value, origin === 'null' ? '*' : origin); };
        const listener = async event => {
            if (closed || !alive() || event.source !== frame.contentWindow || event.origin !== origin) return;
            const message = event.data;
            if (!message || message.type !== 'zen:request' || message.channel !== channel ||
                typeof message.id !== 'string' || message.id.length > 80 || seen.has(message.id)) return;
            try { if (JSON.stringify(message).length > (message.method === 'http' && controls.http ? 15 * 1024 * 1024 : 32768)) return; } catch (_) { return; }
            if (busy >= 8 || seen.size >= 1000) return;
            const requestChannel = channel;
            seen.add(message.id); busy++;
            try {
                let result;
                if (message.method === 'context') result = context;
                else if (message.method === 'resize' && Number.isFinite(message.params?.height)) {
                    const maxHeight = ['menu.view', 'app.page'].includes(context.slot) ? 16000 : 2400;
                    frame.style.height = Math.min(maxHeight, Math.max(160, Math.ceil(message.params.height))) + 'px';
                    result = {ok: true};
                } else if (message.method === 'call' && typeof message.operation === 'string') {
                    result = await invoke(message.operation, message.params || {});
                } else if (message.method === 'authorize' && controls.authorize) {
                    result = await controls.authorize(message.params || {});
                } else if (message.method === 'http' && controls.http) {
                    result = await controls.http(message.params || {});
                } else if (message.method === 'navigate' && typeof message.params?.view === 'string' && controls.navigate) {
                    result = await controls.navigate(message.params.view);
                } else throw new Error(t('Nieobsługiwana operacja aplikacji'));
                send({type: 'zen:response', channel: requestChannel, id: message.id, result});
            } catch (error) {
                send({type: 'zen:response', channel: requestChannel, id: message.id, error: error.message || t('Błąd aplikacji')});
            } finally { if (requestChannel === channel) busy--; }
        };
        window.addEventListener('message', listener);
        const ready = () => { channel = crypto.randomUUID(); seen.clear(); busy = 0; send({type: 'zen:init', channel, context}); };
        frame.addEventListener('load', ready);
        return {close() {
            closed = true;
            window.removeEventListener('message', listener);
            frame.removeEventListener('load', ready);
            frame.remove();
        }};
    }
    window.ZenPluginBridge = {create: bridge};

    window.pluginSlot = function (slot) { return {
        slot, apps: [], entries: [], slotError: '', requestSerial: 0, bridges: [],
        active() {
            if (!this.token) return false;
            if (this.slot === 'menu.view') return !!this.menuView() && !this.detailView.open && this.canAccessView(this.currentView);
            if (this.slot === 'dashboard.widget') return this.currentView === 'dashboard' && !this.detailView.open;
            if (this.slot === 'client.detail.tab') return this.detailView.open && this.detailView.type === 'client' && this.detailView.tab === 'plugins';
            return this.currentView === 'plugins' && this.hubTab === 'mine' && !!this.workspaceApp;
        },
        menuView() { return this.slot === 'menu.view' ? window.ZenPluginNavigation.getView(this.currentView) : null; },
        contextKey() { return this.slot === 'client.detail.tab' ? this.detailView.data?.id : null; },
        init() {
            const update = () => { this.closeFrames(); if (this.active()) this.loadSlots(); };
            this.$watch('token', update); this.$watch('currentView', update);
            this.$watch('detailView.open', update);
            this.$watch(() => this.detailView.data?.id, () => { if (this.slot === 'client.detail.tab') update(); });
            this.$watch('detailView.tab', () => { if (this.slot === 'client.detail.tab') update(); });
            if (this.slot === 'app.page') {
                this.$watch('hubTab', update); this.$watch('workspaceApp', update);
            }
            if (this.slot === 'menu.view') this.$watch(() => window.ZenPluginNavigation.version(), update);
            update();
        },
        destroy() { this.closeFrames(); },
        closeFrames() { this.requestSerial++; this.bridges.forEach(item => item.close()); this.bridges = []; this.entries = []; },
        async loadSlots() {
            this.closeFrames(); this.slotError = '';
            const session = this.token, serial = this.requestSerial, entityId = this.contextKey();
            try {
                const status = await this.api('/plugins/status');
                if (!status.enabled) return;
                const apps = await this.api('/plugins/apps');
                if (session !== this.token || serial !== this.requestSerial || !this.active()) return;
                const entries = [];
                for (const app of apps) {
                    if (!app.consented_scopes.length) continue;
                    if (this.slot === 'app.page' && app.id !== this.workspaceApp) continue;
                    const menuView = this.menuView();
                    if (this.slot === 'menu.view' && app.id !== menuView?.app_id) continue;
                    for (const placement of app.manifest.placements.filter(p => this.slot === 'menu.view' ? p.slot === 'app.page' && p.id === menuView.placement_id : p.slot === this.slot)) {
                        entries.push({key: app.id + ':' + placement.id, app, placement, result: null, error: '', page: 1, search: '', loading: false});
                    }
                }
                this.entries = entries;
                await this.$nextTick();
                for (const entry of entries) {
                    const alive = () => session === this.token && serial === this.requestSerial && this.active() && entityId === this.contextKey();
                    const invoke = (operation, params) => {
                        if (!alive()) throw new Error(t('Sesja aplikacji zakończona'));
                        return this.api('/plugins/apps/' + entry.app.id + '/invoke', {method: 'POST', body: JSON.stringify({operation, params})});
                    };
                    try {
                        if (entry.app.manifest.type === 'declarative') {
                            const result = await invoke(entry.placement.operation, {});
                            if (alive()) this.entries.find(e => e.key === entry.key).result = result;
                        } else {
                            const local = entry.app.manifest.type === 'local';
                            const url = local ? new URL('/plugins-local/' + entry.app.id + entry.placement.path, location.origin) : new URL(entry.placement.url);
                            if(local)url.searchParams.set('host_origin',location.origin);
                            if(entry.app.manifest.authentication === 'pkce')url.searchParams.set('host_origin',location.origin);
                            if (!local && (url.protocol !== 'https:' || url.origin === location.origin || url.username || url.password)) throw new Error(t('Aplikacja wymaga osobnej domeny HTTPS'));
                            if (!alive()) return;
                            const container = [...this.$el.querySelectorAll('[data-plugin-frame]')].find(el => el.dataset.pluginFrame === entry.key);
                            if (!container) continue;
                            const frame = document.createElement('iframe');
                            frame.title = entry.placement.label;
                            frame.setAttribute('sandbox', 'allow-scripts allow-forms ' + (local ? '' : 'allow-same-origin ') + 'allow-popups allow-popups-to-escape-sandbox allow-downloads');
                            frame.setAttribute('referrerpolicy', 'no-referrer');
                            frame.setAttribute('allow', "camera 'none'; microphone 'none'; geolocation 'none'; payment 'none'; clipboard-read 'none'; clipboard-write 'none'");
                            frame.style.cssText = 'display:block;width:100%;height:320px;border:0';
                            const port = bridge(frame, local ? 'null' : url.origin, {app_id: entry.app.id, host_origin:location.origin, locale:window.ZenCustomI18n?.languages?.[window.ZenI18n.locale]?.base || window.ZenI18n.locale, theme:document.documentElement.classList.contains('dark')?'dark':'light', slot: this.slot === 'menu.view' ? 'app.page' : this.slot, entity_id: entityId,
                                ...(this.menuView() ? {view_id: this.menuView().view_id, placement_id: entry.placement.id} : {})}, invoke, alive, {
                                ...(local ? {http: params => {
                                    if (!alive()) throw Error(t('Sesja aplikacji zakończona'));
                                    return this.api('/plugins/apps/'+entry.app.id+'/local/request', {method:'POST',body:JSON.stringify(params)});
                                }} : {}),
                                authorize: params => {
                                    if (!alive()) throw Error(t('Sesja aplikacji zakończona'));
                                    return this.api('/plugins/apps/'+entry.app.id+'/authorize',{method:'POST',body:JSON.stringify(params)});
                                },
                                navigate: async view => {
                                    const views=await this.api('/plugins/views');
                                    if(!alive() || !views.some(item=>item.id===view)) throw Error(t('Brak dostępu'));
                                    this.selectView(view);return {ok:true};
                                }
                            });
                            this.bridges.push(port); frame.src = url.href; container.appendChild(frame);
                        }
                    } catch (error) { if (alive()) this.entries.find(e => e.key === entry.key).error = error.message; }
                }
            } catch (error) { if (session === this.token && serial === this.requestSerial) this.slotError = error.message; }
        },
        async listPage(entry, page = 1) {
            if (entry.loading) return;
            const session = this.token, serial = this.requestSerial;
            entry.loading = true; entry.error = '';
            try {
                const result = await this.api('/plugins/apps/' + entry.app.id + '/invoke', {method: 'POST', body: JSON.stringify({operation: entry.placement.operation, params: {page, search: entry.search, limit: 25}})});
                if (session === this.token && serial === this.requestSerial && this.active()) { entry.result = result; entry.page = page; }
            } catch (error) { if (session === this.token && serial === this.requestSerial) entry.error = error.message; }
            finally { entry.loading = false; }
        }
    }; };

    window.pluginHub = function () { return {
        enabled: false, hubLoaded: false, hubBusy: false, hubError: '', hubApps: [], storeApps: [], catalog: null,
        hubTab: 'store', storeQuery: '', storeCategory: '', storeDetail: null, workspaceApp: '', loadSerial: 0,
        selected: null, selectedScopes: [], selectedUsers: [], allUsers: false, navigationMenu:'apps', navigationIcon:'apps', configurationText: '{}', manifestText: '', newAppOpen: false,
        oneTimeSecret: '', diagnostic: [], diagnosticKind: '', authorization: null, trustedPackage:false, packageFile:null, packageVersions:[], packageVersion:'',
        marketplaceApps:[],marketplaceIncompatible:[],marketplacePage:0,marketplaceMore:false,marketplaceBusy:false,marketplaceError:'',marketplaceSerial:0,
        ownedApps() { return this.hubApps.filter(app => app.consented_scopes.length); },
        filteredStore() {
            const q = this.storeQuery.trim().toLocaleLowerCase();
            return [...this.storeApps.filter(app=>!this.marketplaceApps.some(item=>item.existing && item.id===app.id)),...this.marketplaceApps.filter(app=>app.existing || !this.storeApps.some(local=>local.id===app.id))].filter(app => (!this.storeCategory || app.category === this.storeCategory) &&
                (!q || [this.appName(app), this.appDescription(app), t(app.category)].join(' ').toLocaleLowerCase().includes(q)));
        },
        categories() { return [...new Set([...this.storeApps,...this.marketplaceApps].map(app => app.category))]; },
        appName(app) { return app.bundled ? t(app.manifest.name) : app.manifest.name; },
        appDescription(app) { return app.bundled ? t(app.manifest.description) : app.manifest.description || ''; },
        appPublisher(app) { return app.marketplace ? app.publisher+' · '+t('Do przeglądu administratora') : app.bundled ? 'ZenCRM · '+t(app.manifest.scopes.every(scope=>scope.endsWith('.read'))?'Tylko odczyt':'Integracja') : t('Aplikacja zatwierdzona przez administratora'); },
        appStatus(app) { return app.enabled ? t('Włączona') : app.installed ? t('Wyłączona') : t('Odinstalowana'); },
        menuViews(app) { return app.bundled ? app.manifest.placements.filter(p => p.slot === 'app.page') : app.manifest.views || []; },
        async openApp(app) {
            this.closeDetails();
            await window.ZenPluginNavigation.load(this, true);
            if (!this.token || this.currentView !== 'plugins') return;
            const route = window.Alpine.store('pluginNavigation').entries.find(entry => entry.app_id === app.id);
            if (route && this.canAccessView(route.id)) this.selectView(route.id);
            else { this.workspaceApp = app.id; this.hubTab = 'mine'; }
        },
        async showDetails(app) {
            const session = this.token;
            this.storeDetail = app; this.oneTimeSecret = ''; this.trustedPackage=false;
            await this.$nextTick();
            if (session === this.token && this.currentView === 'plugins' && this.storeDetail?.id === app.id) {
                if (!this.$refs.pluginDetails.open) this.$refs.pluginDetails.showModal();
            }
        },
        closeDetails() { this.$refs?.pluginDetails?.close(); this.storeDetail = null; this.oneTimeSecret = ''; },
        dialogBackdrop(event) {
            if (event.target !== this.$refs.pluginDetails) return;
            const bounds = event.target.getBoundingClientRect();
            if (event.clientX < bounds.left || event.clientX > bounds.right || event.clientY < bounds.top || event.clientY > bounds.bottom) this.closeDetails();
        },
        trapDetailsFocus(event) {
            const controls = [...this.$refs.pluginDetails.querySelectorAll('button, input, textarea, select, summary, a[href], [tabindex]')]
                .filter(element => !element.disabled && element.tabIndex >= 0 && element.getClientRects().length);
            if (!controls.length) return;
            const first = controls[0], last = controls[controls.length - 1];
            if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
            else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
        },
        tab(value) { this.hubTab = value; this.closeDetails(); },
        init() {
            const load = () => {
                this.closeDetails();
                this.loadSerial++; this.oneTimeSecret = ''; this.hubApps = []; this.storeApps = []; this.catalog = null;
                this.selected = null; this.storeDetail = null; this.workspaceApp = ''; this.diagnostic = []; this.manifestText = '';
                this.newAppOpen = false; this.diagnosticKind = ''; this.hubLoaded = false; this.enabled = false; this.hubError = '';
                this.marketplaceSerial++;this.marketplaceApps=[];this.marketplaceIncompatible=[];this.marketplacePage=0;this.marketplaceMore=false;this.marketplaceError='';this.marketplaceBusy=false;
                if (this.user?.role !== 'admin' && this.hubTab === 'manage') this.hubTab = 'store';
                if (this.token && this.currentView === 'plugins') this.loadHub();
            };
            this.$watch('token', () => { load(); if (this.token && this.authorization) this.selectView('plugins'); });
            this.$watch('currentView', load); load();
            const query = new URLSearchParams(location.search);
            if (query.has('plugin_authorize')) {
                this.authorization = Object.fromEntries(['response_type','redirect_uri','code_challenge','code_challenge_method','state'].map(key => [key, query.get(key)]));
                this.authorization.app_id = query.get('plugin_authorize');
                if (this.token) this.selectView('plugins');
            }
        },
        async loadHub() {
            const session = this.token, serial = ++this.loadSerial;
            const alive = () => session === this.token && serial === this.loadSerial && this.currentView === 'plugins';
            this.hubError = '';
            try {
                const status = await this.api('/plugins/status');
                if (!alive()) return;
                this.enabled = status.enabled;
                if (!status.enabled) { this.hubLoaded = true; this.hubApps = []; this.storeApps = []; this.catalog = null; this.workspaceApp = ''; return; }
                const [apps, store, catalog] = await Promise.all([this.api('/plugins/apps'), this.api('/plugins/store'),
                    this.user?.role === 'admin' ? this.api('/plugins/catalog') : Promise.resolve(null)]);
                if (!alive()) return;
                this.hubApps = apps; this.storeApps = store; this.catalog = catalog; this.hubLoaded = true;
                if (this.authorization && !this.storeDetail) {
                    const app = store.find(app => app.id === this.authorization.app_id);
                    if (app) this.showDetails(app);
                }
                if (this.storeDetail) {
                    const app = store.find(app => app.id === this.storeDetail.id);
                    if (app) this.storeDetail = app; else this.closeDetails();
                }
                if (this.selected) { const selected = catalog?.apps.find(app => app.id === this.selected.id); if (selected) this.editApp(selected); }
                if (!this.ownedApps().some(app => app.id === this.workspaceApp)) this.workspaceApp = '';
            } catch (error) { if (alive()) { this.hubError = error.message; this.hubLoaded = true; } }
        },
        async hubAction(action) {
            if (this.hubBusy) return;
            const session = this.token; this.hubBusy = true; this.hubError = '';
            const alive = () => session === this.token && this.currentView === 'plugins';
            try { await action(alive); if (alive()) await this.loadHub(); }
            catch (error) { if (alive()) this.hubError = error.message; }
            finally { this.hubBusy = false; }
        },
        async loadMarketplace(more=false) {
            if(this.marketplaceBusy||!this.token||this.user?.role!=='admin'||this.currentView!=='plugins')return;
            const token=this.token,serial=++this.marketplaceSerial,page=more?this.marketplacePage+1:1;
            const alive=()=>token===this.token&&serial===this.marketplaceSerial&&this.currentView==='plugins'&&this.user?.role==='admin';
            this.marketplaceBusy=true;this.marketplaceError='';
            if(!more){this.marketplaceApps=[];this.marketplaceIncompatible=[];this.marketplacePage=0;}
            try{const result=await this.api('/plugins/marketplace?page='+page);
                if(!alive())return;
                const ids=new Set(this.marketplaceApps.map(app=>app.id));
                this.marketplaceApps=[...this.marketplaceApps,...result.apps.filter(app=>!ids.has(app.id))];
                this.marketplaceIncompatible=[...this.marketplaceIncompatible,...(result.incompatible || [])];
                this.marketplacePage=result.page;this.marketplaceMore=result.has_more;
            }catch(error){if(alive())this.marketplaceError=error.message;}
            finally{if(alive())this.marketplaceBusy=false;}
        },
        async importMarketplace(app) {
            if(this.user?.role!=='admin'||!app.marketplace)return;
            if(app.manifest.type==='local' && !this.trustedPackage)return;
            await this.hubAction(async alive=>{
                const result=await this.api('/plugins/marketplace/import',{method:'POST',body:JSON.stringify({id:app.id,version:app.manifest.version,sha256:app.sha256,store_revision:app.store_revision,...(app.manifest.type==='local'?{package_sha256:app.package.sha256,trusted_code:true,...(app.existing?{revision:app.registered_revision}:{})}:{})})});
                if(alive()){this.closeDetails();this.marketplaceApps=this.marketplaceApps.filter(item=>item.id!==app.id);this.editApp(result);this.hubTab='manage';}
            });
        },
        editApp(app) {
            this.trustedPackage=false;this.packageFile=null;this.packageVersions=[];this.packageVersion='';
            this.selected = app; this.selectedScopes = [...(app.approved_scopes.length ? app.approved_scopes : app.manifest.scopes)];
            this.allUsers = !!app.all_users;
            this.selectedUsers = [...(app.allowed_users?.length ? app.allowed_users.filter(id => Number.isInteger(id)) : [this.user.id])];
            this.configurationText = JSON.stringify(app.configuration || {}, null, 2);
            this.navigationMenu=app.configuration?.navigation_menu || app.manifest.views?.[0]?.menu || 'apps';
            this.navigationIcon=app.configuration?.navigation_icon || app.manifest.icon || 'apps';
            this.manifestText = JSON.stringify(app.manifest, null, 2); this.newAppOpen = false;
        },
        newApp() { this.selected = null; this.newAppOpen = true; this.manifestText = ''; this.diagnostic = []; this.diagnosticKind = ''; this.trustedPackage=false;this.packageFile=null; },
        async uploadPackage() {
            if(!this.packageFile || !this.trustedPackage || this.user?.role!=='admin')return;
            await this.hubAction(async alive=>{
                const body=new FormData();body.append('package',this.packageFile);body.append('trusted_code','true');
                if(this.selected)body.append('revision',String(this.selected.revision));
                const response=await fetch('/api/plugins/packages',{method:'POST',headers:{Authorization:'Bearer '+this.token},body});
                const value=await response.json();if(!response.ok)throw Error(value.error || 'Nie udało się zainstalować paczki.');
                if(alive())this.editApp(value);
            });
        },
        async loadPackageVersions(){
            if(this.hubBusy || !this.selected)return;
            const token=this.token,id=this.selected.id;this.hubBusy=true;this.hubError='';
            try{const result=await this.api('/plugins/apps/'+id+'/packages');if(token===this.token && id===this.selected?.id){this.packageVersions=result.versions;this.packageVersion=result.active;}}
            catch(error){if(token===this.token)this.hubError=error.message;}
            finally{this.hubBusy=false;}
        },
        async activatePackage(){
            if(!this.trustedPackage || !this.packageVersion)return;
            await this.hubAction(async alive=>{const result=await this.api('/plugins/apps/'+this.selected.id+'/packages/activate',{method:'POST',body:JSON.stringify({sha256:this.packageVersion,revision:this.selected.revision,trusted_code:true})});if(alive())this.editApp(result);});
        },
        async installApp() {
            await this.hubAction(async alive => {
                const id = this.selected.id;
                const app = await this.api('/plugins/apps/' + id + '/install', {method: 'POST', body: JSON.stringify({revision: this.selected.revision, scopes: this.selectedScopes, allowed_users: this.allUsers ? [] : this.selectedUsers, all_users: this.allUsers, configuration: {...JSON.parse(this.configurationText),navigation_menu:this.navigationMenu,navigation_icon:this.navigationIcon}})});
                if (alive() && this.selected?.id === id) this.editApp(app);
            });
        },
        async stateApp(action) {
            await this.hubAction(async alive => {
                const id = this.selected.id;
                const app = await this.api('/plugins/apps/' + id + '/' + action, {method: 'POST', body: JSON.stringify({revision: this.selected.revision})});
                if (alive() && this.selected?.id === id) this.editApp(app);
            });
            this.$dispatch('plugins-changed');
        },
        async registerApp(update = false) {
            await this.hubAction(async alive => {
                const app = await this.api(update ? '/plugins/apps/' + this.selected.id + '/manifest' : '/plugins/apps', {method: update ? 'PUT' : 'POST', body: JSON.stringify(JSON.parse(this.manifestText))});
                if (alive()) this.editApp(app);
            });
        },
        async consentApp(app, revoke = false) {
            await this.hubAction(() => this.api('/plugins/apps/' + app.id + '/consent', {method: revoke ? 'DELETE' : 'POST', ...(revoke ? {} : {body: JSON.stringify({revision: app.revision, scopes: app.approved_scopes})})}));
            this.$dispatch('plugins-changed');
        },
        async showSecret(app, credentials = false) {
            await this.hubAction(async alive => {
                const result = await this.api('/plugins/apps/' + app.id + '/' + (credentials ? 'credentials' : 'personal-token'), {method:'POST', body: JSON.stringify(credentials ? {} : {days: 1})});
                if (alive()) this.oneTimeSecret = JSON.stringify(result, null, 2);
            });
        },
        async revokeAppTokens(app) { await this.hubAction(() => this.api('/plugins/apps/' + app.id + '/tokens', {method:'DELETE'})); this.oneTimeSecret = ''; },
        async inspectApp(kind) {
            const id = this.selected.id;
            await this.hubAction(async alive => {
                const result = await this.api('/plugins/apps/' + id + '/' + kind);
                if (alive() && this.selected?.id === id) { this.diagnostic = result; this.diagnosticKind = kind; }
            });
        },
        diagnosticUser(id) { const person = this.catalog?.users.find(user => user.id === id); return person?.name || person?.email || (id ?? '—'); },
        diagnosticLabel(action) {
            const labels = {register: 'Rejestracja', install: 'Zatwierdzenie instalacji', enable: 'Włączenie', disable: 'Wyłączenie', uninstall: 'Odinstalowanie', consent: 'Zgoda użytkownika', revoke_consent: 'Cofnięcie zgody', personal_token: 'Utworzenie tokenu', revoke_tokens: 'Unieważnienie tokenów', update_manifest: 'Zmiana manifestu', rotate_credentials: 'Zmiana sekretów', pending: 'Oczekuje', sending: 'Wysyłanie', delivered: 'Dostarczono', cancelled: 'Anulowano', failed: 'Niepowodzenie'};
            return labels[action] ? t(labels[action]) : action;
        },
        async completeAuthorization(app) {
            await this.hubAction(async alive => {
                const {app_id, ...params} = this.authorization;
                const result = await this.api('/plugins/apps/' + app.id + '/authorize', {method:'POST', body:JSON.stringify(params)});
                if (!alive()) return;
                const redirect = new URL(result.redirect_uri);
                if (redirect.protocol !== 'https:' || !app.manifest.redirect_uris.includes(result.redirect_uri)) throw new Error(t('Błąd aplikacji'));
                redirect.searchParams.set('code', result.code); redirect.searchParams.set('state', result.state); location.assign(redirect.href);
            });
        }
    }; };
})();
