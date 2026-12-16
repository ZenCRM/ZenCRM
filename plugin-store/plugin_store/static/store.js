'use strict';
const dialog=document.querySelector('#plugin-dialog');
let dialogSerial=0,previousFocus=null;
if(dialog) {
    const content=dialog.querySelector('#dialog-content');
    const close=()=>{dialogSerial++;dialog.close();previousFocus?.focus();};
    dialog.querySelector('[data-close]').addEventListener('click',close);
    dialog.addEventListener('cancel',event=>{event.preventDefault();close();});
    dialog.addEventListener('click',event=>{const r=dialog.getBoundingClientRect();if(event.target===dialog&&(event.clientX<r.left||event.clientX>r.right||event.clientY<r.top||event.clientY>r.bottom))close();});
    const node=(tag,text,cls)=>{const e=document.createElement(tag);if(text)e.textContent=text;if(cls)e.className=cls;return e;};
    document.querySelectorAll('[data-plugin]').forEach(link=>link.addEventListener('click',async event=>{
        if(event.ctrlKey||event.metaKey||event.shiftKey||event.altKey) return;
        event.preventDefault();previousFocus=link;const serial=++dialogSerial;
        content.replaceChildren(node('p','Ładowanie szczegółów…','muted'));dialog.showModal();
        try {
            const response=await fetch('/api/v1/plugins/'+encodeURIComponent(link.dataset.plugin),{headers:{Accept:'application/json'}});
            if(!response.ok)throw Error('Nie udało się wczytać aplikacji. Odśwież katalog.');
            const item=await response.json();if(serial!==dialogSerial||!dialog.open)return;
            const title=node('h2',item.name);title.id='dialog-title';
            const list=node('ul','','permissions');
            // Labels come from a local reviewed lookup, not HTML supplied by a publisher.
            const labels={'clients.read':'Odczyt przypisanych klientów','clients.write':'Edycja przypisanych klientów','tasks.read':'Odczyt przypisanych zadań','reports.read':'Podsumowania dostępnych rekordów','drive.files':'Pliki integracji Google Drive','storage':'Własne dane aplikacji','app.config':'Konfiguracja aplikacji','events.clients':'Zdarzenia klientów'};
            item.scopes.forEach(scope=>list.append(node('li',labels[scope]||scope)));
            const download=node('a','Pobierz manifest JSON','button primary');download.href='/api/v1/plugins/'+encodeURIComponent(item.id)+'/versions/'+encodeURIComponent(item.version)+'/manifest';
            const details=node('a','Pełne szczegóły →','button');details.href=link.href;
            const actions=node('div','','actions');actions.append(download,details);
            for(const asset of item.assets || []){if(!/^\/assets\/[a-f0-9]{32}$/.test(asset.url))continue;const link=node('a',asset.name,'button');link.href=asset.url;actions.append(link);}
            content.replaceChildren(node('span',item.category,'eyebrow'),title,node('p',item.publisher+' · v'+item.version,'muted'),
                node('p',item.description,'lead'),node('h3','Zakres dostępu'),list,
                node('p',item.delivery==='bundled'?'Ta aplikacja jest dostarczana z ZenCRM. Dodasz ją z lokalnego sklepu CRM.':'Administrator CRM importuje manifest, zatwierdza uprawnienia i udostępnia aplikację użytkownikom.','install-note'),actions);
        } catch(error) {if(serial===dialogSerial&&dialog.open)content.replaceChildren(node('p',error.message,'notice error'));}
    }));
}
document.querySelector('[data-manifest-import]')?.addEventListener('change',async event=>{
    const file=event.target.files[0];event.target.value='';if(!file)return;
    if(file.size>32768){alert('Manifest może mieć maksymalnie 32 KB.');return;}
    try {const raw=await file.text();JSON.parse(raw);document.querySelector('#manifest').value=raw;}
    catch(_){alert('Wybierz poprawny plik JSON.');}
});

const setupForm=document.querySelector('[data-setup-form]');
if(setupForm){
    const tokenInput=setupForm.querySelector('[data-setup-token]');
    const fragment=location.hash.slice(1);
    let token=fragment;
    if(!token)token=sessionStorage.getItem('zenplugins-setup-token')||'';
    if(/^[A-Za-z0-9_-]{32,128}$/.test(token)){
        tokenInput.value=token;
        tokenInput.type='hidden';
        setupForm.querySelector('[data-setup-token-label]').hidden=true;
        sessionStorage.setItem('zenplugins-setup-token',token);
    }
    if(fragment)history.replaceState(null,'',location.pathname+location.search);
}else if(location.pathname==='/admin/login'){
    sessionStorage.removeItem('zenplugins-setup-token');
}
