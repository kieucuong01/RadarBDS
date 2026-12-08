const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const runtime = require('../../static/js/main/filter_runtime.js');

function harness(fetcher) {
  const elements=new Map();
  const element=id=>{
    if (!elements.has(id)) elements.set(id,{innerHTML:'',textContent:'',classList:{toggle(){}}});
    return elements.get(id);
  };
  const c=vm.createContext({
    console:{error(){}},URLSearchParams,Map,Set,
    window:{RadarFilterRuntime:runtime}, document:{getElementById:element},
    signalLoading:false, signalRunSeq:0,signalRenderSeq:0,signalPageNo:1,signalHasMore:false,
    inflightSignalQueryKey:'',firstSignalsLoaded:true,currentFilters:'',renderedSignalIds:new Set(),
    fetchJSONCached:fetcher,hideLoader(){},
  });
  vm.runInContext(fs.readFileSync('static/js/main/signals.js','utf8'),c);
  c.signalQuery=page=>`page=${page}&q=${c.currentFilters}`;
  c.setSignalLoadingUI=()=>{};
  c.renderSignals=(items,{append})=>{element('signalsGrid').innerHTML=(append ? element('signalsGrid').innerHTML : '')+items.map(x=>x.id).join(',');};
  return {c,element};
}

test('signals page-two errors keep cards and pause observers until a single explicit retry',async()=>{
  let calls=0;
  const {c,element}=harness(async()=>{
    calls++;
    if(calls===2) throw new Error('offline');
    return {signals:[{id:calls}],has_more:true,page:calls===1 ? 1 : 2};
  });
  await c.loadSignals(1,{reset:true});
  await c.loadSignals(2);
  assert.equal(element('signalsGrid').innerHTML,'1');
  assert.equal(c.signalPageNo,1);
  assert.match(element('sig-scroll-sentinel').innerHTML,/Thử lại/);
  await c.loadSignals(2);
  assert.equal(calls,2);
  await Promise.all([c.retrySignals(),c.retrySignals()]);
  assert.equal(calls,3);
  assert.equal(c.signalPageNo,2);
  assert.equal(element('signalsGrid').innerHTML,'13');
});

test('superseded signal failure never clears the newest filter result',async()=>{
  let rejectOld;
  const old=new Promise((_,reject)=>{rejectOld=reject;});
  let calls=0;
  const {c,element}=harness(()=>++calls===1 ? old : Promise.resolve({signals:[{id:22}],has_more:false}));
  const first=c.loadSignals(1,{reset:true});
  c.currentFilters='new';
  await c.loadSignals(1,{reset:true});
  rejectOld(new Error('old request failed'));
  await first;
  assert.equal(element('signalsGrid').innerHTML,'22');
  assert.equal(c.signalLoading,false);
});

test('initial signal error offers retry and does not claim zero matches',async()=>{
  const {c,element}=harness(async()=>{throw new Error('offline');});
  await c.loadSignals(1,{reset:true});
  assert.match(element('signalsGrid').innerHTML,/Không tải được/);
  assert.match(element('signalsGrid').innerHTML,/Thử lại/);
  assert.doesNotMatch(element('signalsGrid').innerHTML,/Không có tin/);
});
