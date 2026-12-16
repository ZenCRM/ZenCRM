const test=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');

test('runtime measures content once per frame and ignores unchanged resize notifications',async()=>{
    let notify,stopped=false,height=740,overflow=740,queued=[],sizes=[],cleanup;
    const content={getBoundingClientRect:()=>({height,top:20}),get scrollHeight(){return overflow;}};
    const sdk={ready:async()=>({app_id:'zencrm-report-studio',host_origin:'http://localhost:5000',theme:'light',locale:'pl',slot:'app.page'}),
        call:async()=>({role:'admin'}),resize:async value=>sizes.push(value)};
    const window={scrollY:0,ZenRuntimeConfig:{app_id:'zencrm-report-studio',host_origin:'http://localhost:5000',local:true},ZenPlugin:()=>sdk,fetch:async()=>{},addEventListener:(event,fn)=>{if(event==='pagehide')cleanup=fn;}};
    const context={window,document:{body:{classList:{add(){}}},documentElement:{classList:{toggle(){}}},querySelector:()=>content},
        ResizeObserver:class{constructor(fn){notify=fn;}observe(element){assert.equal(element,content);}disconnect(){stopped=true;}},
        requestAnimationFrame:fn=>{queued.push(fn);return queued.length;},cancelAnimationFrame:()=>{queued=[];}};
    vm.runInNewContext(fs.readFileSync('plugin-source/zenplugins/static/runtime.js','utf8'),context);
    const app=window.runtimeApp();await app.init();assert.equal(app.token,'local-session');
    notify();notify();assert.equal(queued.length,1);queued.shift()();await Promise.resolve();assert.deepEqual(sizes,[761]);
    notify();queued.shift()();await Promise.resolve();assert.deepEqual(sizes,[761]);
    height=900;notify();queued.shift()();await Promise.resolve();assert.deepEqual(sizes,[761,921]);
    overflow=950;notify();queued.shift()();await Promise.resolve();assert.deepEqual(sizes,[761,921,971]);
    notify();cleanup();assert.equal(stopped,true);assert.equal(queued.length,0);
});
