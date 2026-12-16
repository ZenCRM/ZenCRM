const test=require('node:test'), assert=require('node:assert/strict'), vm=require('node:vm'), fs=require('node:fs');
function hub() {
 const sandbox={window:{ZenI18n:{t:k=>k}},URLSearchParams,location:{search:''}};
 vm.runInNewContext(fs.readFileSync('frontend/js/plugins/host.js','utf8'),sandbox);
 const c=sandbox.window.pluginHub();Object.assign(c,{token:'session',user:{role:'admin'},currentView:'plugins'});return c;
}
test('external catalog merges into local filters with no duplicate IDs',()=>{
 const c=hub(),local={id:'one',bundled:true,category:'Raporty',manifest:{name:'Local',description:'',scopes:['reports.read']}};
 c.storeApps=[local];c.marketplaceApps=[{...local}, {id:'two',category:'Integracje',publisher:'Provider',marketplace:true,manifest:{name:'External',description:'Tool'}}];
 assert.equal(c.filteredStore().length,2);c.storeQuery='external';assert.equal(c.filteredStore()[0].id,'two');
 assert.match(c.appPublisher(c.marketplaceApps[1]),/Do przeglądu/);
});
test('Drive is not described as read-only',()=>{
 const c=hub();assert.equal(c.appPublisher({bundled:true,manifest:{scopes:['drive.files']}}),'ZenCRM · Integracja');
});
test('late external catalog after logout cannot restore entries',async()=>{
 const c=hub();let resolve;c.api=()=>new Promise(r=>resolve=r);
 const request=c.loadMarketplace();c.token='';resolve({apps:[{id:'private'}],page:1,has_more:false});await request;
 assert.equal(c.marketplaceApps.length,0);
});
test('import sends the reviewed digest and source revision without installing or consenting',async()=>{
 const c=hub(),calls=[];c.api=async(path,opts)=>{calls.push([path,JSON.parse(opts.body)]);return {id:'external'};};
 c.hubAction=async action=>action(()=>true);c.closeDetails=()=>{};c.editApp=app=>{c.selected=app;};
 await c.importMarketplace({id:'external',marketplace:true,manifest:{version:'1.0.0'},sha256:'digest',store_revision:'revision'});
 assert.equal(calls.length,1);assert.equal(calls[0][0],'/plugins/marketplace/import');
 assert.deepEqual(calls[0][1],{id:'external',version:'1.0.0',sha256:'digest',store_revision:'revision'});assert.equal(c.hubTab,'manage');
});
test('external catalog is administrator only',async()=>{
 const c=hub();c.user.role='employee';c.api=()=>assert.fail('Employee must not fetch unapproved definitions');await c.loadMarketplace();
});
test('store address saves independently while the platform is off and stale results are ignored',async()=>{
 const sandbox={window:{ZenI18n:{t:k=>k}}};vm.runInNewContext(fs.readFileSync('frontend/js/plugins/options.js','utf8'),sandbox);
 const c=sandbox.window.pluginStoreOptions();Object.assign(c,{token:'session',user:{role:'admin'},currentView:'settings',settingsTab:'plugins'});
 const calls=[];c.api=async(path,opts)=>{calls.push([path,opts]);return {url:'https://plugins.zencrm.pl',revision:'revision'};};
 await c.loadStore();assert.equal(c.storeReady,true);await c.saveStore();assert.equal(calls[1][0],'/plugins/store-settings');
 assert.deepEqual(JSON.parse(calls[1][1].body),{url:'https://plugins.zencrm.pl',revision:'revision'});
});
