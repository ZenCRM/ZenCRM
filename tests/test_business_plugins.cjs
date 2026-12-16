const test=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
function setup(provider='brevo'){
 const stores={},watchers={};let init;
 const window={Alpine:{store:(key,value)=>value?(stores[key]=value):stores[key]},ZenI18n:{t:k=>k}};
 const sandbox={window,URL,setTimeout,document:{addEventListener:(kind,fn)=>init=fn}};
 vm.runInNewContext(fs.readFileSync('frontend/js/plugins/navigation.js','utf8'),sandbox);init();
 for(const path of ['frontend/js/plugins/host.js','plugin-source/zenplugins/static/invoices.js','plugin-source/zenplugins/static/business.js','frontend/js/core/navigation.js'])vm.runInNewContext(fs.readFileSync(path,'utf8'),sandbox);
 const c=window.pluginBusiness({app:{id:'zencrm-'+provider}});
 Object.assign(c,{token:'one',currentView:'plugin/zencrm-'+provider+'/main',slot:'menu.view',detailView:{open:false},active:()=>true,$watch:(key,fn)=>watchers[key]=fn});
 return {c,window,stores,watchers};
}
test('business settings clear passwords before sending and discard late responses after logout',async()=>{
 const {c}=setup();c.connection={revision:7};c.fields={api_token:'private-key'};let resolve,body;
 c.api=async(path,options)=>{body=JSON.parse(options.body);return new Promise(r=>resolve=r);};
 const pending=c.save();assert.equal(c.fields.api_token,'');assert.equal(body.fields.api_token,'private-key');
 c.token='';c.reset();resolve({fields:{},events:[],secret_set:{api_token:true},connected:true});await pending;
 assert.equal(c.connection,null);assert.equal(c.message,'');
});
test('customer change discards old results and keeps secrets out of user storage',async()=>{
 const {c}=setup('woocommerce');c.clientId='1';let resolve;c.api=()=>new Promise(r=>resolve=r);
 const pending=c.execute();c.clientId='2';resolve({items:[{id:91}],has_more:true});await pending;assert.equal(c.items.length,0);
 assert.equal(fs.readFileSync('plugin-source/zenplugins/static/business.js','utf8').includes('localStorage'),false);
});
test('direct views work independently of the applications group, still obey their own menu permission',async()=>{
 const {window,stores}=setup();const route='plugin/zencrm-brevo/main';
 stores.pluginNavigation.entries=[{id:route,app_id:'zencrm-brevo',view_id:'main',menu:'main',icon:'mail',label:'Brevo',bundled:true}];
 const root=window.ZenCore.navigation();Object.assign(root,{menu:[{id:'plugins',label:'Apps'}],user:{role:'employee'},settingsForm:{menu_permissions:{plugins:{enabled:false}}}});
 assert.equal(root.canAccessView(route),true);assert.equal(root.visibleMenu[0].label,'Brevo');assert.ok(root.visibleMenu[0].icon.includes('<svg'));
 root.settingsForm.menu_permissions[route]={enabled:false};assert.equal(root.canAccessView(route),false);
 assert.equal(window.ZenPluginVisual.named('<img src=x onerror=evil()>').includes('<img'),false);
});
test('Sheets links accept only canonical Google spreadsheet URLs',()=>{
 const {window}=setup('sheets');assert.equal(window.ZenBusiness.sheetURL('https://docs.google.com/spreadsheets/d/id/edit'),'https://docs.google.com/spreadsheets/d/id/edit');
 for(const url of ['javascript:alert(1)','https://docs.google.com.evil.test/spreadsheets/d/id/edit','https://docs.google.com/spreadsheets/d/id/edit?secret=1'])assert.equal(window.ZenBusiness.sheetURL(url),'');
});

test('invoice filters and paging preserve customer scope and discard responses after filter changes',async()=>{
 const {c}=setup('fakturownia');c.clientId='1';c.connection={connected:true};c.invoiceNumber=' FV/7 ';c.invoiceFrom='2026-01-01';c.invoiceTo='2026-12-31';
 let resolve,body;c.api=(path,options)=>{body=JSON.parse(options.body);return new Promise(r=>resolve=r);};
 const pending=c.loadInvoices(2);
 assert.deepEqual(body,{operation:'invoices',params:{client_id:1,page:2,number:'FV/7',status:'',date_from:'2026-01-01',date_to:'2026-12-31'}});
 c.invoiceStatus='paid';c.invalidateInvoices();resolve({items:[{id:99}],page:2,has_more:true});await pending;
 assert.equal(c.items.length,0);assert.equal(c.invoicesLoaded,false);assert.equal(c.busy,false);
 c.invoiceTo='';let called=false;c.api=()=>{called=true;};await c.loadInvoices();assert.equal(called,false);assert.ok(c.error);
});

test('closing invoice dialog or switching customers discards late details, logout clears them',async()=>{
 const {c}=setup('fakturownia');c.clientId='1';c.connection={connected:true};let resolve;
 const dialog={open:false,showModal(){this.open=true;},close(){this.open=false;}};c.$refs={invoiceDialog:dialog};
 c.api=()=>new Promise(r=>resolve=r);let focused=0;const trigger={isConnected:true,focus(){focused++;}};
 const pending=c.showInvoice({id:21},trigger);assert.equal(dialog.open,true);
 c.closeInvoice();resolve({invoice:{id:21,buyer:'Private'}});await pending;
 assert.equal(c.invoice,null);assert.equal(c.busy,false);assert.equal(focused,1);
 const other=c.showInvoice({id:21},trigger);c.clientId='2';c.invalidateInvoices();resolve({invoice:{id:21}});await other;
 assert.equal(c.invoice,null);assert.equal(dialog.open,false);
 c.invoice={id:77};c.invoiceNumber='Private number';c.token='';c.reset();assert.equal(c.invoice,null);assert.equal(c.invoiceNumber,'');
});

test('invoice dates and amounts format safely including localized decimals and missing values',()=>{
 const {c}=setup('fakturownia');assert.equal(c.invoiceMoney('10,50','PLN'),c.invoiceMoney('10.50','PLN'));
 assert.equal(c.invoiceMoney('', 'PLN'),'—');assert.equal(c.invoiceDate(null),'—');assert.equal(c.invoiceStatusText('unknown'),'Inny status');
 assert.ok(c.invoiceDate('2026-10-07'));assert.equal(c.invoiceDate('2026-02-30'),'—');assert.equal(c.invoiceMoney('NaN','PLN'),'NaN PLN');
});

test('customer detail opens invoices after the initial client watcher settles',async()=>{
 const {c}=setup('fakturownia');c.slot='client.detail.tab';c.detailView={open:true,data:{id:1}};
 c.$nextTick=async()=>c.invalidateInvoices();const calls=[];
 c.api=async(path,options)=>{calls.push(path);return options?{items:[{id:21}],page:1,has_more:false}:{connected:true,fields:{origin:'https://test.fakturownia.pl'},events:[]};};
 await c.refresh();assert.equal(c.connection.connected,true);assert.equal(c.clientId,'1');
 assert.equal(c.invoicesLoaded,true);assert.equal(c.items[0].id,21);assert.equal(calls.length,2);
});

test('all invoices load for permitted employees and scope changes discard late results',async()=>{
 const {c}=setup('fakturownia');c.user={role:'employee'};c.$nextTick=async()=>{};const calls=[];
 c.api=async(path,options)=>{
  const body=options?JSON.parse(options.body):null;calls.push(body);
  return !options?{connected:true,can_view_all_invoices:true,fields:{},events:[]}:
   body.operation==='clients.list'?{items:[]}:{items:[{id:21,status:'paid'}],page:1,has_more:true};
 };
 await c.refresh();assert.equal(c.invoiceScope,'all');assert.equal(c.invoicesLoaded,true);
 assert.deepEqual(JSON.parse(JSON.stringify(calls[1].params)),{scope:'all',page:1,number:'',status:'',date_from:'',date_to:''});assert.equal(calls.length,2);
 assert.equal(c.invoiceCount('paid'),1);assert.equal(c.invoiceCount('unpaid'),0);
 let resolve;c.api=()=>new Promise(r=>resolve=r);const pending=c.loadInvoices(2);
 c.clients=[{id:1}];c.invoiceScope='client';await c.changeInvoiceScope();resolve({items:[{id:99}],page:2});await pending;
 assert.equal(c.items.length,0);assert.equal(c.busy,false);assert.equal(c.canLoadInvoices(),false);
 c.invoiceScope='all';c.connection.can_view_all_invoices=false;assert.equal(c.canLoadInvoices(),false);
});

test('editing invoice filters preserves the visible table until applying them',()=>{
 const {c}=setup('fakturownia');c.items=[{id:1}];c.invoicesLoaded=true;c.editInvoiceFilters();
 assert.equal(c.items.length,1);assert.equal(c.invoicesLoaded,true);assert.equal(c.invoiceFiltersDirty,true);
 c.invalidateInvoices();assert.equal(c.items.length,0);assert.equal(c.invoiceFiltersDirty,false);
});

test('business initialization evaluates watches without workspaceApp in menu and customer views',()=>{
 for(const slot of ['menu.view','client.detail.tab','app.page']){
  const {c}=setup('fakturownia');c.slot=slot;if(slot==='app.page')c.workspaceApp='zencrm-fakturownia';
  const watches={};let refreshes=0;c.refresh=()=>refreshes++;
  c.$watch=(key,callback)=>{
   if(typeof key==='string')new Function('scope','with(scope){return '+key+';}')(c);
   else key();
   watches[key]=callback;
  };
  assert.doesNotThrow(()=>c.init());assert.equal(refreshes,1);
  assert.equal(Object.hasOwn(watches,'workspaceApp'),slot==='app.page');
  assert.doesNotThrow(()=>c.context());
  if(slot==='app.page'){watches.workspaceApp();assert.equal(refreshes,2);}
 }
});
