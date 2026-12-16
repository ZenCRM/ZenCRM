/* Reviewed adapters run on the server. No credentials are saved in browser storage. */
(function () {
    'use strict';
    const t = key => window.ZenI18n.t(key);
    const labels={tasks:'Zadania',clients:'Klienci',leads:'Leady',projects:'Projekty',tickets:'Zgłoszenia',documents:'Dokumenty',offers:'Oferty',services:'Usługi',meetings:'Spotkania',status:'Status',priority:'Priorytet',month:'Miesiąc',source:'Źródło',country:'Kraj',category:'Kategoria',type:'Typ',billing_type:'Typ rozliczenia',billing_cycle:'Cykl rozliczeniowy',created_at:'Data utworzenia',updated_at:'Data aktualizacji',due_date:'Termin zadania',expected_close_date:'Planowane zamknięcie',start_date:'Data rozpoczęcia',end_date:'Data zakończenia',valid_until:'Ważność oferty',resolved_at:'Data rozwiązania',closed_at:'Data zamknięcia',start_time:'Początek spotkania',end_time:'Koniec spotkania'};
    const providers = {
        slack:{fields:{webhook:'Webhook Slack'},action:'send'},
        n8n:{fields:{webhook:'Webhook n8n',header_token:'Token nagłówka (opcjonalny)'},action:'send'},
        fakturownia:{fields:{origin:'Adres konta Fakturownia',api_token:'Klucz API'},action:'invoices'},
        brevo:{fields:{api_token:'Klucz API'},action:'sync'},
        woocommerce:{fields:{origin:'Adres sklepu WooCommerce',consumer_key:'Consumer key',consumer_secret:'Consumer secret'},action:'orders'},
        baselinker:{fields:{api_token:'Klucz API'},action:'orders'},
        sheets:{fields:{},action:'export'}
    };
    const providerOf = id => Object.keys(providers).find(key => id === 'zencrm-' + key);
    function sheetURL(value) {
        try { const url=new URL(value);return url.origin==='https://docs.google.com' && !url.username && !url.password && !url.search && !url.hash && /^\/spreadsheets\/d\/[A-Za-z0-9_-]{1,200}\/edit$/.test(url.pathname) ? url.href : ''; } catch (_) { return ''; }
    }
    window.ZenBusiness={has:id=>!!providerOf(id),sheetURL};
    window.pluginBusiness = entry => ({
        ...window.ZenInvoiceView(),
        provider:providerOf(entry.app.id),connection:null,fields:{},events:[],clients:[],clientId:'',selectedClients:[],settingsOpen:false,
        items:[],lists:[],inventories:[],listId:'',inventoryId:'',search:'',clientSearch:'',busy:false,error:'',message:'',serial:0,
        page:1,after:0,history:[0],hasMore:false,nextAfter:0,resultURL:'',mode:'orders',
        source:'report',title:'Raport ZenCRM',entity:'tasks',group:'status',dateField:'created_at',dateFrom:'',dateTo:'',statusFilter:'',
        get definition() { return providers[this.provider]; },
        get fieldItems() { return Object.entries(this.definition.fields).map(([id,label])=>({id,label,type:id==='origin'?'url':'password'})); },
        get reportSources() { return Object.keys(this.connection?.report_sources || {}); },
        get reportGroups() { return this.connection?.report_sources?.[this.entity]?.groups || ['status']; },
        get reportDates() { return this.connection?.report_sources?.[this.entity]?.dates || ['created_at']; },
        reportLabel(item) { return t(Object.hasOwn(labels,item)?labels[item]:item); },
        get needsClient() { return this.provider!=='sheets' && this.mode!=='products'; },
        get detailClient() { return this.slot==='client.detail.tab' ? this.detailView.data?.id : null; },
        context() { return JSON.stringify([this.token,this.currentView,this.detailClient,this.slot==='app.page'?this.workspaceApp:null,this.slot,this.clientId,this.provider==='fakturownia'?this.invoiceContext():null]); },
        alive(token,key,serial) { return this.token===token && this.context()===key && this.serial===serial && this.active(); },
        reset() { if(this.provider==='fakturownia'){this.resetInvoiceView();this.invoiceScope='client';}this.serial++;this.connection=null;this.settingsOpen=false;this.fields={};this.events=[];this.clients=[];this.selectedClients=[];this.items=[];this.lists=[];this.inventories=[];this.error='';this.message='';this.resultURL='';this.busy=false; },
        init() {
            const update=()=>{this.reset();if(this.active())this.refresh();};
            this.$watch('token',update);this.$watch('currentView',update);this.$watch('detailView.open',update);
            this.$watch(()=>this.detailView.data?.id,update);
            if(this.slot==='app.page')this.$watch('workspaceApp',update);
            this.$watch('clientId',()=>{if(this.provider==='fakturownia')this.invalidateInvoices();this.busy=false;this.items=[];this.page=1;this.after=0;this.history=[0];this.hasMore=false;});
            update();
        },
        destroy() { this.reset(); },
        async perform(job) {
            if(this.busy || !this.active())return;
            const token=this.token,key=this.context(),serial=++this.serial;
            const alive=()=>this.alive(token,key,serial);
            this.busy=true;this.error='';this.message='';
            try { const value=await job(alive);return alive()?value:undefined; }
            catch(error) {if(alive())this.error=error.message;}
            finally {if(alive())this.busy=false;}
        },
        assignConnection(value) { this.connection=value;this.fields={...value.fields};this.events=[...value.events]; },
        async refresh() {
            this.clientId=this.detailClient?String(this.detailClient):'';
            if(this.provider==='fakturownia'){
                const key=this.context();await this.$nextTick();if(!this.active() || this.context()!==key)return;
            }
            await this.perform(async alive=>{const value=await this.api('/plugins/business/'+this.provider+'/connection');if(!alive())return;
                this.assignConnection(value);});
            if(this.active() && this.connection && !this.detailClient && !(this.provider==='fakturownia' && this.connection.can_view_all_invoices))await this.loadClients();
            if(this.active() && this.provider==='fakturownia' && this.connection?.connected){
                this.invoiceScope=!this.detailClient && this.connection.can_view_all_invoices?'all':'client';
                await this.loadInvoices();
            }
        },
        async loadClients() {
            await this.perform(async alive=>{const value=await this.api('/plugins/apps/'+entry.app.id+'/invoke',{method:'POST',body:JSON.stringify({operation:'clients.list',params:{page:1,limit:25,search:this.clientSearch}})});
                if(alive())this.clients=value.items;});
        },
        async save() {
            if(!this.connection)return;
            const fields=Object.fromEntries(this.fieldItems.map(item=>[item.id,this.fields[item.id]||'']));
            const body=JSON.stringify({fields,events:this.events,revision:this.connection.revision});
            for(const item of this.fieldItems)if(item.type==='password')this.fields[item.id]='';
            const saved=await this.perform(async alive=>{const value=await this.api('/plugins/business/'+this.provider+'/connection',{method:'PUT',body});if(alive()){this.assignConnection(value);this.message=t('Połączenie zapisane.');}return value;});
            if(saved && this.provider==='fakturownia' && this.active() && this.connection?.connected){
                this.settingsOpen=false;this.invoiceScope=!this.detailClient && this.connection.can_view_all_invoices?'all':'client';await this.loadInvoices();
            }
        },
        async disconnect() {
            await this.perform(async alive=>{const value=await this.api('/plugins/business/'+this.provider+'/connection',{method:'DELETE'});if(alive()){this.assignConnection(value);if(this.provider==='fakturownia')this.resetInvoiceView();this.items=[];this.message=t('Połączenie usunięte.');}});
        },
        action(operation,params={}) { return this.api('/plugins/business/'+this.provider+'/actions',{method:'POST',body:JSON.stringify({operation,params})}); },
        async test() { await this.perform(async alive=>{
            let value;
            try { value=await this.action('test'); }
            catch(error) { if(alive() && this.provider==='fakturownia')this.connection.connected=false;throw error; }
            if(this.provider==='fakturownia'){
                const connection=await this.api('/plugins/business/fakturownia/connection');
                if(alive())this.assignConnection(connection);
            }
            if(alive())this.message=t(value.message);
        }); },
        async loadLists() { await this.perform(async alive=>{const value=await this.action('lists');if(alive()){this.lists=value.items;this.listId='';}}); },
        async loadInventories() { await this.perform(async alive=>{const value=await this.action('inventories');if(alive()){this.inventories=value.items;this.inventoryId='';}}); },
        changeSource() { this.group=this.reportGroups[0];this.dateField=this.reportDates[0]; },
        async execute(next=false) {
            let operation=this.definition.action,params={client_id:Number(this.clientId)};
            if(this.provider==='brevo')params.list_id=Number(this.listId);
            if(this.provider==='fakturownia'||this.provider==='woocommerce')params.page=next?this.page+1:1;
            if(this.provider==='baselinker') {
                operation=this.mode;params=this.mode==='products'?{inventory_id:Number(this.inventoryId),page:next?this.page+1:1,search:this.search}:{client_id:Number(this.clientId),after:next?this.nextAfter:0};
            }
            if(this.provider==='sheets')params={source:this.source,title:this.title,...(this.source==='clients'?{client_ids:this.selectedClients.map(Number)}:{report:{entity:this.entity,group_by:this.group,date_field:this.dateField,date_from:this.dateFrom,date_to:this.dateTo,status:this.statusFilter}})};
            await this.perform(async alive=>{const value=await this.action(operation,params);if(!alive())return;
                this.items=value.items || [];this.hasMore=!!value.has_more;this.page=value.page || 1;this.nextAfter=value.next_after || 0;
                this.message=t(value.message || (value.ok?'Operacja zakończona.':''));this.resultURL=sheetURL(value.url);});
        },
        async stock(item) { await this.perform(async alive=>{const value=await this.action('stock',{inventory_id:Number(this.inventoryId),product_ids:[Number(item.id)]});if(alive()){const current=this.items.find(row=>row.id===item.id);if(current)current.stock=value.items[0]?.stock || {};}}); },
        stockText(item) { return Object.entries(item.stock || {}).map(([key,value])=>key+': '+String(value)).join(' · '); },
        dateText(value) { return typeof value==='string' && /^\d{10}$/.test(value)?new Date(Number(value)*1000).toLocaleString():value; },
        async pdf(item) {
            await this.perform(async alive=>{
                const token=this.token;
                const response=await fetch('/api/plugins/business/fakturownia/actions',{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json','Accept-Language':window.ZenI18n.locale},body:JSON.stringify({operation:'pdf',params:{...this.invoiceAccess(),invoice_id:Number(item.id)}})});
                if(!alive())return;
                if(response.status===401){this.logout();return;}
                if(!response.ok){const value=await response.json();throw Error(value.error || t('Błąd API'));}
                if(!response.headers.get('Content-Type')?.includes('application/pdf'))throw Error(t('Błąd API'));
                const blob=await response.blob();if(!alive())return;
                const url=URL.createObjectURL(blob),link=document.createElement('a');link.href=url;link.download='faktura-'+Number(item.id)+'.pdf';link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
            });
        },
        openDrive() { const id='plugin/zencrm-google-drive/main';this.selectView(window.ZenPluginNavigation.hasView(id)?id:'plugins'); }
    });
})();
