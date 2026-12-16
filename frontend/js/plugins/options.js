/* Platform administration works even while the platform itself is disabled. */
window.pluginOptions = function () { return {
    optionEnabled: false, optionLocked: false, optionReady: false, optionBusy: false,
    optionError: '', optionSaved: '', optionSerial: 0,
    active() { return !!this.token && this.user?.role === 'admin' && this.currentView === 'settings' && this.settingsTab === 'plugins'; },
    init() {
        const update = () => {
            this.optionSerial++; this.optionReady = false; this.optionSaved = ''; this.optionError = '';
            if (this.active()) this.loadOptions();
        };
        this.$watch('token', update); this.$watch('currentView', update); this.$watch('settingsTab', update); update();
    },
    async loadOptions() {
        const session = this.token, serial = ++this.optionSerial;
        try {
            const result = await this.api('/plugins/settings');
            if (session !== this.token || serial !== this.optionSerial || !this.active()) return;
            this.optionEnabled = result.configured_enabled; this.optionLocked = result.server_locked; this.optionReady = true;
        } catch (error) { if (session === this.token && serial === this.optionSerial && this.active()) this.optionError = error.message; }
    },
    async saveOptions() {
        if (!this.optionReady || this.optionBusy || this.optionLocked || !this.active()) return;
        const session = this.token, serial = this.optionSerial;
        this.optionBusy = true; this.optionError = ''; this.optionSaved = '';
        try {
            const result = await this.api('/plugins/settings', {method:'PUT', body:JSON.stringify({enabled:this.optionEnabled})});
            if (session !== this.token || serial !== this.optionSerial || !this.active()) return;
            this.optionEnabled = result.configured_enabled; this.optionLocked = result.server_locked;
            this.optionSaved = window.ZenI18n.t('Ustawienia zapisane'); this.$dispatch('plugins-changed');
        } catch (error) { if (session === this.token && serial === this.optionSerial && this.active()) this.optionError = error.message; }
        finally { this.optionBusy = false; }
    }
}; };

window.pluginStoreOptions = () => ({
    storeURL:'', storeRevision:'', storeReady:false, storeBusy:false, storeError:'', storeSaved:'', storeSerial:0,
    storeActive() { return !!this.token && this.user?.role==='admin' && this.currentView==='settings' && this.settingsTab==='plugins'; },
    init() {
        const update=()=>{this.storeSerial++;this.storeURL='';this.storeRevision='';this.storeReady=false;this.storeError='';this.storeSaved='';if(this.storeActive())this.loadStore();};
        this.$watch('token',update);this.$watch('currentView',update);this.$watch('settingsTab',update);update();
    },
    async loadStore() {
        const token=this.token,serial=++this.storeSerial;this.storeBusy=true;
        const alive=()=>token===this.token&&serial===this.storeSerial&&this.storeActive();
        try {const value=await this.api('/plugins/store-settings');if(alive()){this.storeURL=value.url;this.storeRevision=value.revision;this.storeReady=true;}}
        catch(error){if(alive())this.storeError=error.message;}
        finally{if(alive())this.storeBusy=false;}
    },
    async saveStore() {
        if(!this.storeReady||this.storeBusy||!this.storeActive())return;
        const token=this.token,serial=this.storeSerial;
        const alive=()=>token===this.token&&serial===this.storeSerial&&this.storeActive();
        this.storeBusy=true;this.storeError='';this.storeSaved='';
        try{const value=await this.api('/plugins/store-settings',{method:'PUT',body:JSON.stringify({url:this.storeURL,revision:this.storeRevision})});
            if(alive()){this.storeURL=value.url;this.storeRevision=value.revision;this.storeSaved=window.ZenI18n.t('Adres sklepu zapisany. Katalog pobierzesz w sekcji Aplikacje.');}}
        catch(error){if(alive())this.storeError=error.message;}
        finally{if(alive())this.storeBusy=false;}
    }
});
