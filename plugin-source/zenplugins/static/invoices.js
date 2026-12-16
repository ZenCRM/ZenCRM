/* Fakturownia UI uses the host's private connection and customer-scoped adapter. */
(function () {
    'use strict';
    const t = key => window.ZenI18n.t(key);
    const statuses = {issued:'Wystawiona',sent:'Wysłana',paid:'Opłacona',partial:'Częściowo opłacona',rejected:'Odrzucona'};
    window.ZenInvoiceView = () => ({
        invoiceNumber:'',invoiceStatus:'',invoiceFrom:'',invoiceTo:'',invoiceScope:'client',invoicesLoaded:false,invoiceFiltersDirty:false,
        invoice:null,invoiceOpen:false,invoiceTrigger:null,
        get invoiceStatuses() { return Object.entries(statuses).map(([value,label])=>({value,label:t(label)})); },
        invoiceContext() { return [this.invoiceNumber,this.invoiceStatus,this.invoiceFrom,this.invoiceTo,this.invoiceScope]; },
        canLoadInvoices() { return !!this.connection?.connected && (this.invoiceScope==='all'?!!this.connection.can_view_all_invoices:!!this.clientId); },
        invoiceAccess() { return this.invoiceScope==='all'?{scope:'all'}:{client_id:Number(this.clientId)}; },
        async changeInvoiceScope() {
            this.invalidateInvoices();const key=this.context();
            if(this.invoiceScope==='client' && !this.detailClient && !this.clients.length)await this.loadClients();
            if(this.context()===key && this.active())await this.loadInvoices();
        },
        invoiceCount(status) { return status==='unpaid'?this.items.filter(item=>['issued','sent','partial'].includes(item.status)).length:this.items.filter(item=>item.status===status).length; },
        invalidateInvoices() {
            this.closeInvoice(false);this.serial++;this.busy=false;this.items=[];
            this.page=1;this.hasMore=false;this.invoicesLoaded=false;this.invoiceFiltersDirty=false;this.message='';this.error='';
        },
        editInvoiceFilters() { this.closeInvoice(false);this.serial++;this.busy=false;this.message='';this.error='';this.invoiceFiltersDirty=true; },
        resetInvoiceView() {
            this.invalidateInvoices();this.invoiceNumber='';this.invoiceStatus='';this.invoiceFrom='';this.invoiceTo='';
        },
        async loadInvoices(page=1) {
            if(!this.canLoadInvoices() || this.busy)return;
            if(!!this.invoiceFrom!==!!this.invoiceTo || (this.invoiceFrom && this.invoiceFrom>this.invoiceTo)) {
                this.error=t('Podaj obie daty w prawidłowej kolejności.');return;
            }
            await this.perform(async alive=>{
                const value=await this.action('invoices',{...this.invoiceAccess(),page,
                    number:this.invoiceNumber.trim(),status:this.invoiceStatus,date_from:this.invoiceFrom,date_to:this.invoiceTo});
                if(!alive())return;
                this.items=value.items || [];this.page=value.page;this.hasMore=!!value.has_more;
                this.invoicesLoaded=true;this.invoiceFiltersDirty=false;this.message=t(value.message || '');
            });
        },
        async clearInvoiceFilters() {
            this.resetInvoiceView();await this.loadInvoices();
        },
        invoiceStatusText(value) { return t(statuses[value] || 'Inny status'); },
        invoiceDate(value) {
            if(typeof value!=='string' || !/^\d{4}-\d{2}-\d{2}$/.test(value))return '—';
            const date=new Date(value+'T00:00:00Z');
            return Number.isFinite(date.getTime()) && date.toISOString().slice(0,10)===value?date.toLocaleDateString(window.ZenI18n.locale,{timeZone:'UTC'}):'—';
        },
        invoiceMoney(value,currency) {
            if(value===null || value===undefined || value==='')return '—';
            const text=String(value).replace(',','.');
            if(!/^-?\d+(\.\d+)?$/.test(text) || !/^[A-Z]{3}$/.test(currency || ''))return String(value)+(currency?' '+currency:'');
            const amount=Number(text);if(!Number.isFinite(amount))return '—';
            try {return new Intl.NumberFormat(window.ZenI18n.locale,{style:'currency',currency}).format(amount);}
            catch (_) {return String(value)+' '+currency;}
        },
        async showInvoice(item,trigger) {
            if(this.busy || !this.canLoadInvoices() || !this.active())return;
            this.invoice=null;this.invoiceOpen=true;this.invoiceTrigger=trigger;
            this.$refs.invoiceDialog.showModal();
            await this.perform(async alive=>{
                const value=await this.action('invoice',{...this.invoiceAccess(),invoice_id:Number(item.id)});
                if(alive() && this.invoiceOpen)this.invoice=value.invoice;
            });
        },
        closeInvoice(restoreFocus=true) {
            if(this.invoiceOpen){this.serial++;this.busy=false;}
            this.invoiceOpen=false;this.invoice=null;
            const dialog=this.$refs?.invoiceDialog;if(dialog?.open)dialog.close();
            const trigger=this.invoiceTrigger;this.invoiceTrigger=null;
            if(restoreFocus && trigger?.isConnected)trigger.focus();
        }
    });
})();
