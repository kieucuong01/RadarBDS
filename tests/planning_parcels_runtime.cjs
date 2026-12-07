const assert = require('node:assert/strict');
const api = require('../static/js/main/planning_parcels.js');
const nodes = [], pending = [], layers = new Set(), events = {};
const parcelEvents=[];let clearedTools=0;
const doc = {querySelector:()=>null, createElement(tag) {
  const el = {tag,style:{},attributes:{},children:[],events:{},textContent:'',
    appendChild(child){this.children.push(child);child.parentNode=this;return child;},
    replaceChildren(){this.children=[];},remove(){if(this.parentNode)this.parentNode.children=this.parentNode.children.filter(child=>child!==this);},focus(){this.focused=true;},
    setAttribute(k,v){this.attributes[k]=v;},addEventListener(k,fn){this.events[k]=fn;}};
  nodes.push(el);return el;
}};
let west=106.61;
const map = {createPane:()=>({style:{}}),on(k,f){events[k]=f;},off(k){delete events[k];},
  fire(name,data){parcelEvents.push({name,data});if(events[name])events[name](data);},
  getContainer:()=>({appendChild(){}}),
  getZoom:()=>18,getCenter:()=>({lat:11.02,lng:106.65}),
  getBounds:()=>({getWest:()=>west,getEast:()=>west+.004,getSouth:()=>11.02,getNorth:()=>11.024,intersects:()=>true}),
  removeLayer(l){layers.delete(l);},fitBounds(bounds){this.fitted=bounds;},setView(){}};
const L = {DomEvent:{disableClickPropagation(){},disableScrollPropagation(){},stopPropagation(){}},
  layerGroup(){},
  control:()=>({addTo(){},remove(){}}),geoJSON(data,options){
    const layer={data,options,addTo(){layers.add(this);return this;},getBounds:()=>[[11.02,106.65],[11.021,106.651]]};
    if(options && options.onEachFeature) for(const f of data.features||[]) {
      const polygon={bindTooltip(){},on(k,fn){this[k]=fn;}};
      options.onEachFeature(f,polygon);layer.polygon=polygon;
    }
    return layer;
  }};
const env={document:doc,AbortController,matchMedia:()=>({matches:false}),setTimeout:(f)=>{env.tick=f;return 1;},clearTimeout(id){if(id===1)env.tick=()=>{};},
  RadarParcelTools:{directions:()=>'/directions',mount:()=>({show:()=>({center:{lat:11.02,lng:106.65},outline:[{lat:11.02,lng:106.65},{lat:11.02,lng:106.651},{lat:11.021,lng:106.651}]}),clear(){clearedTools++;},dispose(){}})},
  fetch(url,options){return new Promise(resolve=>pending.push({url,options,resolve}));}};
const flush=()=>new Promise(r=>setImmediate(r));
const deliver=(i,data)=>pending[i].resolve({ok:true,json:async()=>data});
const feature={type:'Feature',id:900,geometry:{type:'Polygon',coordinates:[]},
  properties:{id:900,area_id:'25813',ward:'Mỹ Phước',city:'Bến Cát',sheet:'1',parcel:'2',area:100}};
(async()=>{
  const dispose=api.mount(map,L,env);
  deliver(0,{min_zoom:17,count:2,excluded_count:0,areas:[
    {area_id:'25765',ward:'Tân An',city:'Thủ Dầu Một',bounds:[[11.02,106.61],[11.03,106.62]],sample_id:33013},
    {area_id:'25813',ward:'Mỹ Phước',city:'Bến Cát',bounds:[[11.02,106.65],[11.03,106.66]],sample_id:900}]});
  await flush();
  map.fire('planning:check-location', {precision:{badge:'Theo tên đường',detail:'Điểm đại diện.'},exact:false});
  assert(nodes.some(n=>n.textContent.includes('Nhập tọa độ hoặc tờ/thửa trên hồ sơ')));
  assert(nodes.find(n=>n.attributes['aria-label']==='Tra cứu theo').focused);
  const initialToggle=nodes.find(n=>n.attributes['aria-label']==='Bật ranh thửa đất');
  assert.equal(initialToggle.checked,true,'Parcel boundaries start enabled');
  assert.equal(pending.length,2,'At parcel zoom the visible bounds load immediately');
  assert(pending[1].url.includes('viewport.json?bbox='),'All-ward config must load the visible area');
  deliver(1,{type:'FeatureCollection',features:[feature],matched:1});await flush();
  const old=[...layers][0];
  events.moveend();events.movestart();env.tick();
  assert.equal(pending.length,2,'A second drag cancels the scheduled parcel viewport read');
  west=106.65;events.moveend();env.tick();
  assert(layers.has(old),'Keep current geometry while the next view loads');
  deliver(2,{type:'FeatureCollection',features:[feature],matched:1});await flush();
  assert(!layers.has(old));
  [...layers][0].polygon.click({});
  assert.equal(pending.length,3,'Clicking a parcel must not request GIS planning');
  nodes.filter(n=>n.className==='planning-parcel-expand').at(-1).events.click();
  assert(pending[3].url.includes('/900/planning.json?area=25813'));
  assert(nodes.some(n=>n.textContent==='Mỹ Phước · Bến Cát (đơn vị cũ)'));
  deliver(3,{parcel:feature.properties,plans:[{name:'Đồ án thử',decision:'123/QĐ-UBND',date:'2026-10-01'}],queried_at:'2026-10-27'});await flush();
  assert(nodes.some(n=>n.textContent.includes('Quyết định theo GIS: 123/QĐ-UBND')));
  assert(nodes.some(n=>n.textContent==='Nguồn: Cổng GIS TP.HCM' && !n.hidden));
  const expanded=nodes.filter(n=>n.className==='planning-parcel-expand').at(-1);
  assert.equal(expanded.disabled,false);expanded.events.click();expanded.events.click();
  assert.equal(pending.length,4,'Reopening cached details must not repeat the GIS request');
  const field=name=>nodes.find(n=>n.attributes['aria-label']===name);
  const close=field('Đóng thông tin thửa');
  assert(close,'Parcel information needs an explicit close control');
  close.events.click();
  assert.equal(layers.size,2,'Closing parcel details keeps the selected outline as well as visible boundaries');
  assert.equal(clearedTools,0,'Closing the card keeps parcel dimensions and location pin');
  nodes.find(n=>n.textContent==='✎ Đo vẽ').events.click();
  assert(parcelEvents.some(e=>e.name==='planning:draw-request'&&!e.data),'Parcel action requests free drawing, not a copy of parcel edges');
  map.fire('planning:drawing-start');assert.equal(layers.size,2,'Starting a measurement preserves its reference parcel');
  map.fire('planning:clear-boundaries');assert.equal(layers.size,1);assert.equal(clearedTools,1);
  field('Quận / Huyện (Cũ)').value='Bến Cát';field('Quận / Huyện (Cũ)').events.change();
  field('Phường / Xã (Cũ)').value='25813';
  field('Số tờ bản đồ').value='1';field('Số thửa đất').value='2';
  field('Tra tờ thửa').events.submit({preventDefault(){}});
  assert(pending[4].url.includes('search.json?area=25813&sheet=1&parcel=2'));
  deliver(4,{type:'FeatureCollection',features:[feature],matched:1,truncated:false});await flush();
  assert.equal(pending.length,5,'Sheet search opens basic information without GIS');
  nodes.filter(n=>n.className==='planning-parcel-expand').at(-1).events.click();
  assert(pending[5].url.includes('/900/planning.json?area=25813'));
  close.events.click();
  deliver(5,{parcel:feature.properties,plans:[{type:'LATE RESULT'}],queried_at:'2026-10-27'});await flush();
  assert(!nodes.some(n=>n.textContent==='LATE RESULT'),'Closed details must ignore late responses');
  field('Tra tờ thửa').events.submit({preventDefault(){}});
  const beforePan=pending.length;events.movestart();
  deliver(beforePan-1,{type:'FeatureCollection',features:[feature],matched:1});await flush();
  assert.equal(pending.length,beforePan,'A late search must not move the map after a manual pan');
  const toggle=nodes.find(n=>n.attributes['aria-label']==='Bật ranh thửa đất');
  toggle.checked=false;toggle.events.change();assert.equal(layers.size,1,'Turning off viewport boundaries retains the selected parcel until explicit delete');
  dispose();assert.equal(Object.keys(events).length,0);
  env.RADAR_PLANNING_CONFIG={parcelBase:'/api/planning/parcels'};
  env.RADAR_PLANNING_REGIONS=[{id:'hcm-legacy',name:'TP.HCM (cũ)',bounds:[[10.3,106.3],[11.2,107.05]],max_zoom:12},
    {id:'dong-nai-expanded',name:'Đồng Nai mới',bounds:[[10.49,106.39],[12.33,107.6]],max_zoom:10,notice:'Bật QH 2030 để xem Đồng Nai và Bình Phước cũ.'}];
  const beforeProduction=pending.length;
  const disposeProduction=api.mount(map,L,env);
  assert.equal(pending[beforeProduction].url,'/api/planning/parcels/config.json');
  deliver(beforeProduction,{min_zoom:17,count:1,excluded_count:0,live_expanded:true,
    coverage_bounds:[[8.5,106.25],[11.65,107.65]],areas:[
    {area_id:'25813',ward:'Mỹ Phước',city:'Bến Cát',district:'721',bounds:[[11.02,106.65],[11.03,106.66]],sample_id:900},
    {area_id:'26740',ward:'Bến Nghé',city:'Quận 1',district:'760',bounds:[[10.77,106.69],[10.78,106.71]]},
    {area_id:'bp-689-25201',ward:'Phường Tân Bình',city:'Thành phố Đồng Xoài',district:'689',province:'binh-phuoc',bounds:[[11.5,106.8],[11.6,106.9]]},
    {area_id:'kh-570-22465',ward:'Cam An Bắc',city:'Huyện Cam Lâm',district:'570',province:'khanh-hoa',bounds:[[11.9,108.9],[12.2,109.3]]}]});
  await flush();
  const productionToggle=nodes.filter(n=>n.attributes['aria-label']==='Bật ranh thửa đất').at(-1);
  assert.equal(productionToggle.checked,true);
  assert.equal(pending.length,beforeProduction+2);
  assert(pending[beforeProduction+1].url.startsWith('/api/planning/parcels/viewport.json?bbox='));
  const province=nodes.filter(n=>n.attributes['aria-label']==='Tỉnh/TP').at(-1);
  const district=nodes.filter(n=>n.attributes['aria-label']==='Quận / Huyện (Cũ)').at(-1);
  const searchWard=nodes.filter(n=>n.attributes['aria-label']==='Phường / Xã (Cũ)').at(-1);
  assert(province.children.some(n=>n.value==='binh-phuoc'));
  province.value='binh-phuoc';province.events.change();
  assert.deepEqual(district.children.map(n=>n.value),['Thành phố Đồng Xoài']);
  assert.deepEqual(searchWard.children.map(n=>n.value),['bp-689-25201']);
  assert(province.children.some(n=>n.value==='khanh-hoa'));
  province.value='khanh-hoa';province.events.change();
  assert.deepEqual(district.children.map(n=>n.value),['Huyện Cam Lâm']);
  assert.deepEqual(searchWard.children.map(n=>n.value),['kh-570-22465']);
  province.value='hcm';province.events.change();
  assert.deepEqual(district.children.map(n=>n.value),['Quận 1']);
  assert.deepEqual(searchWard.children.map(n=>n.value),['26740']);
  province.value='brvt';province.events.change();
  assert.equal(district.children.length,0);assert.equal(searchWard.value,'');
  province.value='binh-duong';province.events.change();
  assert.deepEqual(searchWard.children.map(n=>n.value),['25813']);
  deliver(beforeProduction+1,{type:'FeatureCollection',features:[feature],matched:1});await flush();
  [...layers][0].polygon.click({});
  nodes.filter(n=>n.className==='planning-parcel-expand').at(-1).events.click();
  assert(pending[beforeProduction+2].url.startsWith('/api/planning/parcels/900/planning.json'));
  const city=nodes.filter(n=>n.attributes['aria-label']==='Thành phố trên bản đồ').at(-1);
  const ward=nodes.filter(n=>n.attributes['aria-label']==='Phường trên bản đồ').at(-1);
  assert(city.children.some(n=>n.value==='hcm-legacy'));
  city.value='hcm-legacy';city.events.change();assert.equal(ward.disabled,true);
  const beforeRegion=pending.length;
  const regionForm=nodes.filter(n=>n.tag==='form'&&!n.attributes['aria-label']).at(-1);
  regionForm.events.submit({preventDefault(){}});
  assert.deepEqual(map.fitted,[[10.3,106.3],[11.2,107.05]]);
  assert.equal(pending.length,beforeRegion,'Region navigation must not ask the Bình Dương-only listing service for bounds');
  city.value='dong-nai-expanded';city.events.change();
  regionForm.events.submit({preventDefault(){}});
  assert.deepEqual(map.fitted,[[10.49,106.39],[12.33,107.6]]);
  assert.equal(pending.length,beforeRegion);
  assert.ok(nodes.some(n=>n.textContent==='Bật QH 2030 để xem Đồng Nai và Bình Phước cũ.'));
  city.value='Quận 1';city.events.change();ward.value='26740';
  regionForm.events.submit({preventDefault(){}});
  assert.deepEqual(map.fitted,[[10.77,106.69],[10.78,106.71]]);
  assert.equal(pending.length,beforeRegion,'Expanded ward navigation uses public reference windows, not BD listing bounds');
  events.moveend();env.tick();
  const busy=pending.length-1;
  pending[busy].resolve({ok:false,status:503});await flush();
  assert(nodes.some(n=>n.textContent==='GIS đang bận; đang thử tải lại ranh…'));
  env.tick();assert.equal(pending.length,busy+2,'A settled view retries bounded upstream backpressure');
  const coordinateMethod=nodes.filter(n=>n.attributes['aria-label']==='Tra cứu theo').at(-1);
  coordinateMethod.value='coordinates';coordinateMethod.events.change();
  const first=nodes.filter(n=>n.attributes['aria-label']==='Vĩ độ').at(-1);
  const second=nodes.filter(n=>n.attributes['aria-label']==='Kinh độ').at(-1);
  first.value='11.53';second.value='106.89';
  first.events.input();
  assert(nodes.some(n=>n.textContent==='Chọn hệ tọa độ và nhập đủ hai giá trị.'));
  const coordinateForm=nodes.filter(n=>n.attributes['aria-label']==='Tra tờ thửa').at(-1);
  let coordinateIndex=pending.length;coordinateForm.events.submit({preventDefault(){}});
  assert(pending[coordinateIndex].url.includes('/coordinates.json?system=wgs84'));
  const coordinateFeature={...feature,id:1000000049268,properties:{...feature.properties,id:1000000049268,area_id:'bp-689-25201',source:'https://gis.dongnai.gov.vn/'}};
  deliver(coordinateIndex,{type:'FeatureCollection',features:[coordinateFeature],matched:1,point:[11.53,106.89]});await flush();
  assert(!pending.at(-1).url.includes('/1000000049268/planning.json'),'Coordinate lookup opens only basic information');
  nodes.filter(n=>n.className==='planning-parcel-expand').at(-1).events.click();
  assert(pending.at(-1).url.includes('/1000000049268/planning.json?area=bp-689-25201'),'Coordinate lookup opens the actual returned parcel, independent of the sheet-search ward');
  coordinateIndex=pending.length;coordinateForm.events.submit({preventDefault(){}});
  map.fitted=null;events.movestart();
  deliver(coordinateIndex,{type:'FeatureCollection',features:[coordinateFeature],matched:1,point:[11.53,106.89]});await flush();
  assert.equal(map.fitted,null,'A late coordinate result must not move the map after a manual pan');
  coordinateMethod.value='corners';coordinateMethod.events.change();
  const cornerField=nodes.filter(n=>n.attributes['aria-label']==='Danh sách góc ranh').at(-1);
  cornerField.value='11.02 106.61\n11.02 106.611\n11.021 106.611';
  assert.equal(first.required,false);assert.equal(cornerField.required,true);
  env.RadarParcelTools=require('../static/js/main/planning_parcel_tools.js');
  const fired=[];map.fire=(name,data)=>fired.push({name,data});
  const outline={type:'Feature',properties:{origin:'user_corners',area:6100},geometry:{type:'Polygon',coordinates:[[[106.61,11.02],[106.611,11.02],[106.611,11.021],[106.61,11.02]]]}};
  let cornersIndex=pending.length;coordinateForm.events.submit({preventDefault(){}});
  assert(pending[cornersIndex].url.endsWith('/corners.json'));assert.equal(pending[cornersIndex].options.method,'POST');
  assert.equal(JSON.parse(pending[cornersIndex].options.body).corners,cornerField.value);
  deliver(cornersIndex,outline);await flush();
  assert.equal(pending.length,cornersIndex+1,'Corner input must not start a planning lookup');
  assert(fired.some(e=>e.name==='planning:measure-parcel'&&e.data.origin==='user_corners'&&e.data.points.length===3));
  cornersIndex=pending.length;coordinateForm.events.submit({preventDefault(){}});
  map.fitted=null;events.movestart();const beforeLate=fired.length;
  deliver(cornersIndex,outline);await flush();
  assert.equal(map.fitted,null);assert.equal(fired.length,beforeLate,'Late corners cannot redraw after a manual pan');
  disposeProduction();
  // Exercise the real cell-to-widget status callback with settings hidden and menus closed.
  const root=doc.createElement('div'),shared={root,panels:[],areaSlot:doc.createElement('div'),parcelSlot:doc.createElement('div'),layerBody:doc.createElement('div')};
  shared.layerBody.hidden=true;root.appendChild(shared.areaSlot);root.appendChild(shared.parcelSlot);root.appendChild(shared.layerBody);
  L.canvas=()=>({});L.layerGroup=()=>({addTo(){return this;},addLayer(){},removeLayer(){},clearLayers(){}});
  const cellsEnv={...env,RadarParcelTools:undefined,RadarParcelCells:require('../static/js/main/planning_parcel_cells.js')};
  const configIndex=pending.length,disposeCells=api.mount(map,L,cellsEnv,shared);
  const visibleNotice=root.children.find(n=>n.className==='planning-parcel-source-status');
  assert(visibleNotice,'Boundary failures need a badge outside hidden settings and closed search menus');
  assert.equal(visibleNotice.hidden,true,'Normal map use has no persistent status badge');
  assert.equal(visibleNotice.attributes.role,'status');
  deliver(configIndex,{min_zoom:17,areas:[{area_id:'25813',ward:'Mỹ Phước',city:'Bến Cát',district:'721',bounds:[[11.02,106.65],[11.03,106.66]]}],parcel_cells:{template:'/cells/{x}/{y}',live_template:'/cells/live/{x}/{y}',zoom:16}});await flush();
  const cellFeature={...feature,geometry:{type:'Polygon',coordinates:[[[west,11.02],[west+.004,11.02],[west,11.024],[west,11.02]]]}};
  deliver(configIndex+1,{type:'FeatureCollection',features:[],needs_live:true});await flush();
  deliver(configIndex+2,{type:'FeatureCollection',features:[cellFeature],source_stale:true,cached_at:1796522400});await flush();
  assert.equal(visibleNotice.hidden,false);
  assert.ok(visibleNotice.textContent.includes('Ranh đã lưu lúc '+new Date(1796522400000).toLocaleString('vi-VN')));
  assert.ok(shared.panels.every(panel=>!panel.open),'The warning is visible without opening a menu');
  const sourceToggle=nodes.filter(n=>n.attributes['aria-label']==='Bật ranh thửa đất').at(-1);
  sourceToggle.checked=false;sourceToggle.events.change();assert.equal(visibleNotice.hidden,true,'Turning boundaries off hides the warning');
  sourceToggle.checked=true;sourceToggle.events.change();assert.equal(visibleNotice.hidden,false,'Reenabling warm saved boundaries restores the warning');
  west+=.01;events.moveend();env.tick();
  pending.at(-1).resolve({ok:false,status:502});await flush();
  assert.equal(visibleNotice.hidden,false);assert.ok(visibleNotice.textContent.includes('chưa tải được'));
  west+=.01;events.moveend();env.tick();
  assert.equal(visibleNotice.hidden,true,'Busy reads alone do not show an error badge');
  deliver(pending.length-1,{type:'FeatureCollection',features:[cellFeature],cached_at:1796608800});await flush();
  assert.equal(visibleNotice.hidden,true,'Fresh recovery removes the failure warning');
  const css=require('node:fs').readFileSync('static/css/main/planning_parcels.css','utf8');
  assert.match(css,/\.planning-parcel-source-status\s*\{[^}]*pointer-events:none/);
  disposeCells();assert.ok(!root.children.includes(visibleNotice),'Shared map roots remove the parcel-owned badge on disposal');
  console.log('Parcel viewport, multi-area selection, toggle, visible source status and cleanup passed');
})().catch(e=>{console.error(e);process.exitCode=1;});
