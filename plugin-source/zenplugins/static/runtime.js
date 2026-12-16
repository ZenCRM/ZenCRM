/* The only browser credential is an ephemeral token for this plugin runtime. */
(function(){
    'use strict';
    const config=window.ZenRuntimeConfig;
    const sdk=window.ZenPlugin({hostOrigin:config.host_origin});
    function observeSize(){
        const content=document.querySelector('main');
        let scheduled=0, previous=0;
        const observer=new ResizeObserver(()=>{
            if(scheduled)return;
            scheduled=requestAnimationFrame(()=>{
                scheduled=0;
                // Measure content, not the iframe viewport that the host resizes.
                const bounds=content.getBoundingClientRect();
                const height=Math.ceil(bounds.top+window.scrollY+Math.max(bounds.height,content.scrollHeight))+1;
                if(height===previous || height<1)return;
                previous=height;sdk.resize(height).catch(()=>{});
            });
        });
        observer.observe(content);
        window.addEventListener('pagehide',()=>{observer.disconnect();if(scheduled)cancelAnimationFrame(scheduled);},{once:true});
    }
    if(config.local){
        const originalFetch=window.fetch.bind(window);
        window.fetch=async (path,options={})=>{
            if(typeof path!=='string' || !path.startsWith('/api/'))return originalFetch(typeof path==='string' && path.startsWith('/static/') ? config.base+path : path,options);
            const params={path,method:options.method || 'GET'};
            if(options.body instanceof FormData){
                const file=options.body.get('file');
                if(!(file instanceof File) || file.size>10*1024*1024)throw Error('Plik może mieć maksymalnie 10 MB.');
                params.upload={name:file.name,data:await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result.split(',')[1]);reader.onerror=reject;reader.readAsDataURL(file);})};
            }else if(options.body)params.body=JSON.parse(options.body);
            const result=await sdk.http(params);
            const bytes=Uint8Array.from(atob(result.data),c=>c.charCodeAt(0));
            return new Response([204,205,304].includes(result.status)?null:bytes,{status:result.status,headers:{'Content-Type':result.content_type}});
        };
    }
    window.ZenI18n={dictionary:{},t(value){return Object.hasOwn(this.dictionary,value)?this.dictionary[value]:value;},locale:'pl'};
    window.ZenPluginNavigation={hasView:id=>/^plugin\/zencrm-[a-z-]+\/main$/.test(id)};
    const request=async(path,options={})=>{
        const response=await fetch(path,{...options,headers:{'Content-Type':'application/json',...options.headers}});
        const value=await response.json();
        if(!response.ok)throw Error(value.error || 'Nie udało się wykonać operacji.');
        return value;
    };
    window.runtimeApp=()=>({
        token:'',error:'',user:{},currentView:'plugins',slot:'app.page',detailView:{open:false,data:null},
        workspaceApp:config.app_id,hubTab:'manage',selected:{id:config.app_id},googleSettingsOpen:false,
        entry:{app:{id:config.app_id,bundled:true}},
        active(){return !!this.token;},
        logout(){this.token='';this.error='Sesja pluginu zakończona. Otwórz aplikację ponownie w CRM.';},
        selectView(view){sdk.navigate(view).catch(error=>{this.error=error.message;});},
        async init(){
            document.body.classList.add('runtime-booted');
            try{
                const context=await sdk.ready();
                if(context.app_id!==config.app_id || context.host_origin!==config.host_origin)throw Error('Nieprawidłowy kontekst aplikacji.');
                if(context.locale==='en'){window.ZenI18n.dictionary=await request('/static/en.json');window.ZenI18n.locale='en';document.documentElement.lang='en';}
                this.slot=context.slot; this.detailView.data=context.entity_id?{id:context.entity_id}:null;
                document.documentElement.classList.toggle('dark',context.theme==='dark');
                if(config.local){
                    const identity=await sdk.call('session.describe');
                    this.user={role:identity.role};this.token='local-session';
                    observeSize();
                    return;
                }
                const start=await request('/launch/start',{method:'POST',body:JSON.stringify({origin:config.host_origin,app_id:config.app_id})});
                const {nonce,...params}=start;
                const code=await sdk.authorize(params);
                if(code.state!==nonce || code.redirect_uri!==params.redirect_uri)throw Error('Nieprawidłowa odpowiedź autoryzacji.');
                const result=await request('/launch/complete',{method:'POST',body:JSON.stringify({nonce,code:code.code,state:code.state})});
                this.user=result.user; this.token=result.session;
                observeSize();
            }catch(error){this.error=error.message;}
        },
        api(path,options={}){
            return request('/api'+path,{...options,headers:{Authorization:'Bearer '+this.token}});
        }
    });
    window.runtimeList=()=>({
        items:[],summary:null,listError:'',search:'',page:1,total:0,busy:false,
        init(){this.load(1);},
        async load(page){
            this.busy=true;this.listError='';this.items=[];
            try{
                const operation=config.app_id==='zencrm-work-summary'?'reports.summary':config.app_id==='zencrm-client-directory'?'clients.list':'tasks.list';
                const value=await this.api('/plugins/apps/'+config.app_id+'/invoke',{method:'POST',body:JSON.stringify({operation,params:operation==='reports.summary'?{}:{page,limit:25,search:this.search}})});
                if(operation==='reports.summary')this.summary=value;
                else{this.items=value.items;this.page=value.page;this.total=value.total;}
            }catch(error){this.listError=error.message;}
            finally{this.busy=false;}
        }
    });
})();
