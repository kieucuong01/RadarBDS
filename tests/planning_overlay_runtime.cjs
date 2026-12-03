const assert = require('node:assert/strict');
const api = require('../static/js/main/planning_overlay.js');
const nationalLanduse = require('../config/planning_landuse_2030.json').layers;
const ruleKeys=['tile_template','bounds','focus_bounds','overview','min_zoom','max_zoom','tile_size','min_native_zoom','max_native_zoom','coverage_windows'];
const nationalRules=Object.fromEntries(nationalLanduse.map(l=>[l.id,Object.fromEntries(ruleKeys.filter(k=>l.manifest[k]!==undefined).map(k=>[k,l.manifest[k]]))]));
const referenceTemplate = 'https://r4gmiynxmeobj.vcdn.cloud/binh-duong-2030/{z}/{x}/{y}.png';
assert.equal(api.referenceClipPath(referenceTemplate, {z:11,x:1630,y:960}),
  'path(evenodd, "M0 0H256V256H0Z M39 228L65.2 256L19.679 256L15 251Z")');
assert.equal(api.referenceClipPath(referenceTemplate, {z:12,x:3260,y:1921}),
  'path(evenodd, "M0 0H256V256H0Z M78 200L130.4 256L39.357 256L30 246Z")');
assert.equal(api.referenceClipPath(referenceTemplate, {z:11,x:1631,y:960}), '');
assert.equal(api.referenceClipPath(referenceTemplate, {z:11,x:1631,y:961}),
  'path(evenodd, "M0 0H256V256H0Z M190 174L256 174L256 203L190 203Z")');
assert.equal(api.referenceClipPath(referenceTemplate.replace('binh-duong','tp-ho-chi-minh'), {z:11,x:1630,y:960}), '');
for(const coords of [{z:17,x:104354,y:61497},{z:17,x:104354,y:61498},{z:17,x:104353,y:61497}]){
  assert.equal(api.referenceClipPath(referenceTemplate,coords),'','A diagonal footprint bounding box alone must not cause clipping');
}
const marks=require('../static/js/main/planning_reference_branding.js');
marks['test-clip']=[[[-10,-10],[266,-10],[266,266],[-10,266]]];
assert.equal(api.referenceClipPath('test-clip',{z:11,x:0,y:0}),
 'path(evenodd, "M0 0H256V256H0Z M0 256L0 0L256 0L256 256Z")','A fully covered tile retains a full-tile hole');
marks['test-clip']=[[[256,10],[280,10],[280,40],[256,40]]];
assert.equal(api.referenceClipPath('test-clip',{z:11,x:0,y:0}),'','Touching an edge with zero area needs no clip');
marks['test-clip']=[[[-10,10],[10,-10],[-10,-10]]];
assert.equal(api.referenceClipPath('test-clip',{z:11,x:0,y:0}),'','A bounding box overlap with only corner contact needs no clip');
marks['test-clip']=[[[10,20],[30,20],[30,40],[10,40]]];
assert.equal(api.referenceClipPath('test-clip',{z:11,x:0,y:0}),
 'path(evenodd, "M0 0H256V256H0Z M10 20L30 20L30 40L10 40Z")','An interior footprint is unchanged');
delete marks['test-clip'];

const manifest = {id: 'thoi-hoa-2909-qh01', status: 'local_experiment',
  bounds: [[11.07, 106.58], [11.14, 106.67]], title: 'Thoi Hoa', notice: 'Pilot',
  decision: '2909/2022', check_max_m: 53.6, check_count: 3};
const officialManifest = {...manifest, id:'my-phuoc-2913', source_kind:'official_gis',
  alignment_method:'official_coordinates', legend_available:false,
  bounds:[[11.01,106.55],[11.16,106.70]]};
delete officialManifest.check_max_m; delete officialManifest.check_count;
const catalog = {layers: [{id: manifest.id,name: 'Thới Hòa',status:'overlay_ready',
  decision: manifest.decision,source:'gis',source_url:'https://drive.google.com/file/d/example/view',manifest},
  {id:'tan-dinh-2910-qh01',name:'Tân Định',status:'overlay_ready',decision:'2910/2022',
   source:'gis',source_url:'https://drive.google.com/file/d/tan-dinh/view',manifest:{...manifest,id:'tan-dinh-2910-qh01'}},
  {id:'hoa-loi-2911-qh01',name:'Hòa Lợi',status:'document_only',decision:'2911/2022',
   source_url:'https://drive.google.com/file/d/hoa-loi/view',preview_url:'/local-planning/hoa-loi-2911-qh01/preview.webp',message:'Chờ căn chỉnh'},
  {id:officialManifest.id,name:'Mỹ Phước',status:'overlay_ready',decision:'2913/2022',
   source:'gis',source_url:'https://gisxaydung.tphcm.gov.vn/tracuuttqh',manifest:officialManifest}]};

function harness(cityValue, publicConfig, openingBounds, initialTheme, listingOptions, extraEnv) {
  const nodes = [], layers = new Set(), handlers = {}, zoomHandlers = new Set();
  let resolveFetch, removed = false, signal, visibleBounds = openingBounds, visibleZoom=13;
  const fetches=[];
  const env = {AbortController, RADAR_LANDUSE_SOURCE_RULES:nationalRules, RADAR_PLANNING_CONFIG:publicConfig, matchMedia: () => ({matches: false}),
    document: {getElementById(id) {return id==='cityInput'?{value:cityValue}:null;}, createElement(tag) {
      const el = {tag, style: {}, events: {}, attributes: {}, children: [],
        appendChild(child) {this.children.push(child);},
        replaceChildren() {this.children=[];},
        setAttribute(k,v) {this.attributes[k]=v;}, getAttribute(k) {return this.attributes[k];},
        removeAttribute(k) {delete this.attributes[k];},
        addEventListener(k,fn) {this.events[k]=fn;}};
      el.remove=()=>{removed=true;};
      nodes.push(el); return el;
    }},
    fetch(url, options) {fetches.push(url);signal=options.signal; return new Promise(r=>{resolveFetch=r;});}};
  const map = {createPane: () => ({style: {}}), removeLayer(x) {
      layers.delete(x); x.attached=false;
      if (x.events.remove) x.events.remove();
    },
    getContainer:()=>({appendChild(){}}),
    getCenter:()=>visibleBounds ? {lat:(visibleBounds[0][0]+visibleBounds[1][0])/2,lng:(visibleBounds[0][1]+visibleBounds[1][1])/2} : null,
    on(k,fn) {handlers[k]=fn;}, off(k) {delete handlers[k];}, fire(k){if(handlers[k])handlers[k]();},
    getZoom:()=>visibleZoom, getBoundsZoom:()=>11, setView(center,zoom){this.view={center,zoom};visibleZoom=zoom;},
    getBounds: () => ({intersects: b => !visibleBounds || (visibleBounds[0][0] <= b[1][0] && visibleBounds[1][0] >= b[0][0]
      && visibleBounds[0][1] <= b[1][1] && visibleBounds[1][1] >= b[0][1])}), fitBounds(bounds) {this.fitted=bounds;}};
  const L = {DomEvent: {disableClickPropagation() {}, disableScrollPropagation() {}},
    latLngBounds:b=>({getCenter:()=>({lat:(b[0][0]+b[1][0])/2,lng:(b[0][1]+b[1][1])/2})}),
    control: () => ({addTo() {}, remove() {removed=true;}}),
    tileLayer(url,options) {const layer=this.imageOverlay(url,options.bounds,options);layer.kind='tile';return layer;},
    imageOverlay(url,bounds,options) {
      return {events: {}, options, url, on(k,fn) {this.events[k]=fn;}, off() {this.events={};},
        _isValidTile(){return true;},_tileCoordsToBounds(coords){return {intersects:b=>coords.bounds[0][0]<=b[1][0]&&coords.bounds[1][0]>=b[0][0]&&coords.bounds[0][1]<=b[1][1]&&coords.bounds[1][1]>=b[0][1]};},
        addTo() {
          layers.add(this); this.attached=true;
          const zoom=()=>assert.equal(this.attached,true,'Detached layer retained a zoom handler');
          zoomHandlers.add(zoom);
          // Leaflet registers its own remove listener to unbind map events.
          this.events.remove=()=>zoomHandlers.delete(zoom);
        }, setOpacity(value) {this.options.opacity=value;}};
    }};
  env.RadarPlanningTransport={create(map,L,env,data,options){return L.imageOverlay(data.geojson_url,data.bounds,options);}};
  env.RadarAdministrativeBoundaries=env.RadarPlanningTransport;
  Object.assign(env,extraEnv);
  const dispose = api.mount(map,L,env,{initialTheme,...listingOptions});
  return {nodes,layers,handlers,dispose,map,fetches, zoom() {zoomHandlers.forEach(fn=>fn());},
    zoomTo(z){visibleZoom=z;handlers.moveend();},
    move(bounds) {visibleBounds=bounds;handlers.moveend();},
    get signal() {return signal;}, get removed() {return removed;},
    deliver(data=catalog) {resolveFetch({ok: true,json: async()=>data});}};
}
const flush = () => new Promise(resolve=>setImmediate(resolve));
(async () => {
  assert.equal(api.validManifest(manifest),true);
  assert.equal(api.validManifest({...manifest,status:'reference_overlay'}),true);
  assert.equal(api.validManifest({...manifest,bounds:[[0,0],[90,180]]}),false);
  assert.equal(api.validCatalog(catalog),true);
  assert.equal(api.validCatalog({layers:[{...catalog.layers[0],source_url:'javascript:alert(1)'}]}),false);
  assert.equal(api.validCatalog({layers:[{...catalog.layers[0],theme:'district_landuse'}]}),false);
  assert.equal(api.validCatalog({layers:[{...catalog.layers[0],source_url:'https://aapbinhduong.com/attachs/source.png'}]}),true);
  assert.equal(api.validCatalog({layers:[{...catalog.layers[0],source_url:'https://gisxaydung.tphcm.gov.vn.evil.invalid/'}]}),false);
  assert.equal(api.opacity(120),1); assert.equal(api.opacity(-5),0); assert.equal(api.opacity('bad'),.35);
  const general={...catalog.layers[0],id:'ben-cat-general-gis',name:'Bến Cát',city:'Bến Cát',theme:'urban_general',scope:'city',
    manifest:{...officialManifest,id:'ben-cat-general-gis',map_scale:10000}};
  const tdmWard={...catalog.layers[3],id:'tdm-phu-cuong',name:'Phú Cường',city:'Thủ Dầu Một',
    manifest:{...officialManifest,id:'tdm-phu-cuong',map_scale:2000,bounds:[[10.94,106.63],[11.09,106.72]]}};
  const tdmGeneral={...general,id:'tdm-general',name:'Thủ Dầu Một',city:'Thủ Dầu Một',
    manifest:{...tdmWard.manifest,id:'tdm-general',map_scale:null}};
  let listingsVisible=false,toggled=0;
  const visibility=harness('BẾN CÁT',undefined,undefined,'partition',{
    listingsVisible:false,onToggleListings(){toggled++;return listingsVisible=!listingsVisible;}});
  const visibilityButton=visibility.nodes.find(x=>x.className==='planning-listings-toggle');
  const visibilityToolbar=visibility.nodes.find(x=>x.className==='planning-map-toolbar');
  assert.ok(visibilityToolbar.children.indexOf(visibilityButton)===4,'Listing toggle immediately follows map layers and the new area slot');
  assert.equal(visibilityButton.textContent,'Hiện tin đăng');
  assert.equal(visibilityButton.attributes['aria-pressed'],'false');
  visibilityButton.events.click();assert.equal(toggled,1);
  assert.equal(visibilityButton.textContent,'Ẩn tin đăng');
  assert.equal(visibilityButton.attributes['aria-pressed'],'true');
  visibilityButton.events.click();assert.equal(visibilityButton.textContent,'Hiện tin đăng');
  visibility.deliver({layers:[catalog.layers[0],general,tdmWard,tdmGeneral]});await flush();
  assert.equal(visibility.nodes.find(x=>x.attributes['aria-label']==='Bật quy hoạch phân khu').checked,true);
  assert.equal(visibility.nodes.find(x=>x.attributes['aria-label']==='Bật quy hoạch chung đô thị').checked,false);
  assert.equal(visibility.nodes.find(x=>x.attributes['aria-label']==='Độ hiển thị quy hoạch phân khu').value,'75');
  assert.ok([...visibility.layers].every(x=>x.options.opacity===.75));
  visibility.dispose();
  const pdf={...catalog.layers[0],id:'thoi-hoa-document',source:'document',manifest:{...manifest,id:'thoi-hoa-document'}};
  const explicit=harness('BẾN CÁT',undefined,undefined,'urban_general');
  explicit.deliver({layers:[catalog.layers[0],general]});await flush();
  assert.equal(explicit.nodes.find(x=>x.attributes['aria-label']==='Bật quy hoạch chung đô thị').checked,true);
  assert.equal(explicit.nodes.find(x=>x.attributes['aria-label']==='Bật quy hoạch phân khu').checked,false);
  assert.equal(explicit.layers.size,1);
  assert.ok([...explicit.layers].every(x=>x.url.includes('ben-cat-general-gis')&&x.options.opacity===.75));
  explicit.dispose();
  const invalidEntry=harness('BẾN CÁT',undefined,undefined,'invalid-theme');
  invalidEntry.deliver({layers:[catalog.layers[0],general]});await flush();
  assert.equal(invalidEntry.layers.size,0);invalidEntry.dispose();
  const h=harness('THỦ DẦU MỘT');h.deliver({layers:[...catalog.layers,pdf,general,tdmWard,tdmGeneral]});await flush();
  const control=name=>h.nodes.find(x=>x.attributes['aria-label']===name);
  const part=control('Bật quy hoạch phân khu'),gen=control('Bật quy hoạch chung đô thị');
  const dock=h.nodes.find(n=>n.className==='planning-layer-dock');
  assert.deepEqual(dock.children.map(n=>n.textContent),['QH SDĐ 2030','QH Chung','QHCTP (QĐ 1125)','QH Phân khu','QH Chi tiết','QH Xây dựng','QH 100 năm (Đã phê duyệt)','QH Giao thông']);
  const toolbar=h.nodes.find(n=>n.className==='planning-map-toolbar');
  assert.deepEqual(toolbar.children.filter(n=>n.className==='planning-layer-chip').map(n=>n.textContent),['Địa giới (mới)','Địa giới (cũ)']);
  const partSource=control('Nguồn quy hoạch phân khu'),genSource=control('Nguồn quy hoạch chung đô thị');
  const partSlider=control('Độ hiển thị quy hoạch phân khu'),genSlider=control('Độ hiển thị quy hoạch chung đô thị');
  const inspect=control('Xem hồ sơ và chú giải quy hoạch');
  assert.equal(inspect.children.length,0,'Opening Maps builds no document choices');
  const change=(el,value)=>{el.value=value;el.events.change();};
  const toggle=(el,checked)=>{el.checked=checked;el.events.change();};
  assert.equal(h.layers.size,0,'Planning tiles stay off until the user enables them');
  assert.equal(part.checked,false);assert.equal(gen.checked,false);
  toggle(part,true);
  assert.equal(h.layers.size,4);
  const existingLayers=[...h.layers],writes=[];
  for(const chip of dock.children){
    const set=chip.setAttribute.bind(chip);
    chip.setAttribute=(name,value)=>{writes.push(name);set(name,value);};
  }
  h.handlers.moveend();
  assert.deepEqual([...h.layers],existingLayers);
  assert.deepEqual(writes,[],'Panning keeps existing controls and visible layers');
  assert.ok([...h.layers].every(x=>x.options.opacity===.75),'Partition first enable uses 75 percent opacity');
  const quickGen=control('Bật/tắt quy hoạch chung đô thị');
  const quickOpacity=control('Độ hiển thị lớp đang chọn');
  assert.ok(quickGen,'Planning types must be reachable outside the layers popover');
  quickGen.events.click();assert.equal(gen.checked,true);assert.equal(h.layers.size,6);
  const originalLayers=[...h.layers];
  quickOpacity.value='35';quickOpacity.events.input();
  assert.ok([...h.layers].filter(x=>x.url.includes('general')).every(x=>x.options.opacity===.35));
  assert.deepEqual([...h.layers],originalLayers,'Opacity must never rebuild or download images');
  quickGen.events.click();assert.equal(gen.checked,false);
  toggle(gen,true);assert.equal(h.layers.size,6);
  assert.equal(partSource.value,'gis');assert.equal(genSource.value,'gis');
  assert.equal(h.nodes.filter(x=>x.type==='checkbox').length,10,'Only map-type toggles remain');
  assert.ok(!h.nodes.some(x=>x.attributes['aria-label']?.startsWith('Chọn quy hoạch')));
  assert.ok(!h.nodes.some(x=>x.attributes['aria-label']?.startsWith('Chọn toàn bộ quy hoạch')));
  assert.equal(control('Bật các lớp quy hoạch đã chọn'),undefined);
  const fit=h.nodes.find(x=>x.tag==='button'&&x.textContent==='Xem vùng có quy hoạch');
  fit.events.click(); assert.deepEqual(h.map.fitted,[[10.94,106.55],[11.16,106.72]]);
  const credits=[...h.layers].filter(x=>x.url.includes('my-phuoc-2913')||x.url.includes('tdm-phu-cuong'));
  assert.equal(new Set(credits.map(x=>x.options.attribution)).size,1);
  const generalLayer=[...h.layers].find(x=>x.url.includes('ben-cat-general-gis'));
  genSlider.value='20';genSlider.events.input();
  assert.equal(generalLayer.options.opacity,.2);
  assert.ok([...h.layers].filter(x=>!x.url.includes('general')).every(x=>x.options.opacity===.75));
  change(partSource,'document');h.zoom();assert.equal(h.layers.size,3);
  assert.ok(h.layers.has(generalLayer),'Changing one source preserves the other map type');
  assert.ok([...h.layers].some(x=>x.url.includes('thoi-hoa-document')));
  change(partSource,'gis');assert.equal(h.layers.size,6);assert.equal(generalLayer.options.opacity,.2);
  change(genSource,'document');assert.equal(h.layers.size,4,'Missing general PDF never substitutes partition data');
  change(genSource,'gis');assert.equal(h.layers.size,6);
  const failed=[...h.layers].find(x=>x.url.includes('tdm-phu-cuong'));
  const staleLoad=failed.events.load,staleError=failed.events.error;
  failed.events.error();assert.equal(h.layers.size,5);
  const retryLayers=h.nodes.find(x=>x.textContent==='Thử tải lại lớp bị lỗi');
  assert.equal(retryLayers.hidden,false);
  const healthyLayers=[...h.layers];
  retryLayers.events.click();
  assert.equal(h.layers.size,6);
  assert.ok(healthyLayers.every(layer=>h.layers.has(layer)));
  assert.equal(retryLayers.hidden,true);
  toggle(part,false);h.zoom();assert.equal(h.layers.size,2);assert.equal(partSlider.disabled,true);
  toggle(part,true);h.zoom();assert.equal(h.layers.size,6,'Map-type off/on retries failed images');
  staleLoad();staleError();assert.equal(h.layers.size,6,'Old callbacks cannot remove a replacement layer');
  toggle(gen,false);assert.equal(h.layers.size,4);
  toggle(part,false);assert.equal(h.layers.size,0);assert.equal(fit.disabled,true);
  toggle(gen,true);assert.equal(h.layers.size,2);assert.equal(part.checked,false);
  toggle(part,true);assert.equal(h.layers.size,6);h.zoom();
  const legend=h.nodes.filter(x=>x.tag==='details')[1];legend.open=true;legend.events.toggle();
  const choices=inspect.children.slice();
  assert.equal(choices.length,catalog.layers.length+4);
  legend.open=false;legend.events.toggle();legend.open=true;legend.events.toggle();
  assert.deepEqual(inspect.children,choices);
  assert.equal(inspect.children[0],choices[0],'Reopening retains option nodes');
  change(inspect,'tdm-general');assert.equal(h.layers.size,6,'Inspecting documents never filters the map');
  assert.ok(h.nodes.some(x=>x.tag==='p'&&x.textContent?.includes('Chưa xác minh tỷ lệ')));
  assert.ok(!h.nodes.some(x=>x.tag==='p'&&x.textContent?.includes('Quy hoạch chung · 1/10.000')));
  assert.ok(!h.nodes.some(x=>x.textContent?.includes('undefined')));
  assert.equal(h.nodes.find(x=>x.tag==='img').hidden,true,'No fabricated native GIS legend');
  change(inspect,'hoa-loi-2911-qh01');assert.equal(h.layers.size,6,'Preview-only documents stay off the map');
  partSlider.value='58';partSlider.events.input();
  toggle(part,false);toggle(part,true);
  assert.ok([...h.layers].filter(x=>!x.url.includes('general')).every(x=>x.options.opacity===.58),'Off/on retains user opacity');
  h.dispose();h.dispose();h.zoom();assert.equal(h.layers.size,0);assert.equal(h.signal.aborted,true);
  assert.equal(h.removed,true);assert.deepEqual(h.handlers,{});
  const unavailable=harness();unavailable.deliver({layers:[pdf,{...catalog.layers[0],status:'source_unavailable',manifest:undefined,message:'GIS unavailable'}]});await flush();
  assert.equal(unavailable.layers.size,0,'Unavailable GIS never silently falls back to a PDF');
  const pdfSource=unavailable.nodes.find(x=>x.attributes['aria-label']==='Nguồn quy hoạch phân khu');
  const pdfToggle=unavailable.nodes.find(x=>x.attributes['aria-label']==='Bật quy hoạch phân khu');
  pdfToggle.checked=true;pdfToggle.events.change();
  pdfSource.value='document';pdfSource.events.change();assert.equal(unavailable.layers.size,1);
  unavailable.dispose();unavailable.zoom();
  const cityOnly=harness();cityOnly.deliver({layers:[general,tdmGeneral]});await flush();
  assert.equal(cityOnly.layers.size,0,'General plans stay off until explicitly enabled');
  const cityGeneral=cityOnly.nodes.find(x=>x.attributes['aria-label']==='Bật quy hoạch chung đô thị');
  cityGeneral.checked=true;cityGeneral.events.change();
  assert.equal(cityOnly.layers.size,2,'General plans render when explicitly enabled');
  cityOnly.dispose();cityOnly.zoom();
  const coverage=harness();coverage.deliver({layers:[{...tdmWard,id:'tdm-supplement',
    manifest:{...tdmWard.manifest,id:'tdm-supplement',map_scale:null}}]});await flush();
  const coverageToggle=coverage.nodes.find(x=>x.attributes['aria-label']==='Bật quy hoạch phân khu');
  coverageToggle.checked=true;coverageToggle.events.change();
  assert.equal(coverage.layers.size,1);
  assert.ok(!coverage.nodes.some(x=>x.textContent==='Quy hoạch phân khu · 1/2.000'),
    'A regional GIS supplement must not inherit a verified 1/2000 scale label');
  assert.ok(coverage.nodes.some(x=>x.tag==='p'&&x.textContent?.includes('Phân khu · Chưa xác minh tỷ lệ')));
  coverage.dispose();coverage.zoom();
  const prefix='/static/maps/planning/overlays/0123456789abcdef/';
  const config={catalogUrl:prefix+'catalog.json',assetBase:prefix};
  function mountEarly(response, url=config.catalogUrl) {
    const controller=new AbortController();
    const view=harness(undefined,config,undefined,'partition',{},{
      RADAR_EARLY_PLANNING_CATALOG:{url,controller,response}
    });
    return {view,controller};
  }
  const warm=mountEarly(Promise.resolve({ok:true,json:async()=>catalog}));
  await flush();
  assert.deepEqual(warm.view.fetches,[]);
  assert.ok(warm.view.layers.size>0,'Use the early response to display planning layers');
  warm.view.dispose();assert.equal(warm.controller.signal.aborted,true);
  const earlyFailure=mountEarly(Promise.resolve(null));await flush();
  assert.deepEqual(earlyFailure.view.fetches,[config.catalogUrl]);earlyFailure.view.dispose();
  let finish;
  const closed=mountEarly(new Promise(resolve=>{finish=resolve;}));
  closed.view.dispose();finish(null);await flush();
  assert.deepEqual(closed.view.fetches,[],'Closing Maps cancels the early read without a retry');
  const mismatched=mountEarly(Promise.resolve(null),'/old/catalog.json');
  assert.deepEqual(mismatched.view.fetches,[config.catalogUrl]);mismatched.view.dispose();
  const published=harness(undefined,{catalogUrl:prefix+'catalog.json',assetBase:prefix});
  published.deliver({layers:catalog.layers.filter(x=>x.status==='overlay_ready').map(x=>({...x,
    manifest:{...x.manifest,status:'reference_overlay'}}))});await flush();
  assert.deepEqual(published.fetches,[prefix+'catalog.json']);
  const publishedToggle=published.nodes.find(x=>x.attributes['aria-label']==='Bật quy hoạch phân khu');
  publishedToggle.checked=true;publishedToggle.events.change();
  assert.equal(published.layers.size,3);
  assert.ok([...published.layers].every(x=>x.url.startsWith(prefix)));
  assert.ok(!published.nodes.some(x=>x.textContent==='THỬ NGHIỆM LOCAL'));
  published.dispose();published.zoom();
  const nearBounds=[[11.01,106.59],[11.05,106.63]],farBounds=[[11.10,106.60],[11.16,106.70]];
  const lazy=harness(undefined,undefined,nearBounds);
  lazy.deliver({layers:[{...catalog.layers[0],manifest:{...manifest,bounds:nearBounds}},
    {...catalog.layers[1],manifest:{...manifest,id:catalog.layers[1].id,bounds:farBounds}}]});await flush();
  const lazyToggle=lazy.nodes.find(x=>x.attributes['aria-label']==='Bật quy hoạch phân khu');
  lazyToggle.checked=true;lazyToggle.events.change();
  assert.equal(lazy.layers.size,1,'Off-screen images must not start downloading');
  assert.ok([...lazy.layers][0].url.includes(manifest.id));
  lazy.move(farBounds);lazy.zoom();assert.equal(lazy.layers.size,1);
  assert.ok([...lazy.layers][0].url.includes(catalog.layers[1].id),'Panning loads the new region and detaches old zoom handlers');
  lazy.move([[11,106.5],[11.18,106.8]]);assert.equal(lazy.layers.size,2,'Zooming out loads all neighboring visible regions');
  lazy.move([[11.3,106.8],[11.4,106.9]]);lazy.zoom();assert.equal(lazy.layers.size,0);
  lazy.dispose();lazy.zoom();
  const nativePart={...catalog.layers[3],id:'bd-partition-tiles',city:'Bình Dương (cũ)',scope:'region',
    manifest:{...officialManifest,id:'bd-partition-tiles',render_mode:'xyz',tile_size:256,min_zoom:8,max_zoom:23,
      tile_template:'/local-planning/gis-tiles/partition/{z}/{x}/{y}.png'}};
  const nativeGeneral={...nativePart,id:'bd-general-tiles',theme:'urban_general',
    manifest:{...nativePart.manifest,id:'bd-general-tiles',tile_template:'/local-planning/gis-tiles/urban_general/{z}/{x}/{y}.png'}};
  assert.equal(api.validCatalog({layers:[nativePart,nativeGeneral]}),true);
  assert.equal(api.validManifest({...nativePart.manifest,bounds:[[8.5,106.25],[11.65,107.65]]}),true,'Native partition tiles cover the new HCM including islands');
  assert.equal(api.validManifest({...nativeGeneral.manifest,bounds:[[8.5,106.25],[11.65,107.65]]}),true,'General planning covers all three former regions');
  const sourceTiles={primary:'https://api-gisxaydung.tphcm.gov.vn/arcm/rest/services/HCM/SuDungDat_QHC_HCM/MapServer/tile/{z}/{y}/{x}',
    supplement:'https://api-gisxaydung.tphcm.gov.vn/arcm/rest/services/HCM/QHXD_SDD_2025_QHCDT/MapServer/tile/{z}/{y}/{x}'};
  assert.equal(api.validManifest({...nativeGeneral.manifest,source_tiles:sourceTiles}),true);
  assert.equal(api.validManifest({...nativeGeneral.manifest,source_tiles:{...sourceTiles,primary:'https://evil.invalid/tile/{z}/{y}/{x}'}}),false);
  assert.equal(api.validManifest({...nativePart.manifest,source_tiles:sourceTiles}),false,'Do not substitute another planning family');
  assert.equal(api.validManifest({...manifest,bounds:[[8.5,106.25],[11.65,107.65]]}),false,'Old drawing assets keep their verified footprint');
  assert.equal(api.validManifest({...nativePart.manifest,tile_template:'https://evil.invalid/{z}.png'}),false);
  const native=harness(undefined,undefined,nearBounds);
  native.deliver({layers:[{...catalog.layers[3],inspection_only:true},nativePart,nativeGeneral]});await flush();
  const nativeToggle=native.nodes.find(x=>x.attributes['aria-label']==='Bật quy hoạch phân khu');
  nativeToggle.checked=true;nativeToggle.events.change();
  assert.equal(native.layers.size,1,'Archived GIS snapshots must not overpaint the native grid');
  const nativeLayer=[...native.layers][0];assert.equal(nativeLayer.kind,'tile');
  assert.equal(nativeLayer.options.tileSize,256);assert.equal(nativeLayer.options.maxNativeZoom,23);
  native.move(farBounds);native.zoom();assert(native.layers.has(nativeLayer),'Panning/zooming reuses the native tile provider');
  nativeLayer.events.tileerror();assert(native.layers.has(nativeLayer),'One failed tile must not remove the whole GIS collection');
  native.dispose();native.zoom();assert.equal(native.layers.size,0);
  const detail={...nativePart,id:'hcm-detailed-tiles',theme:'detailed',
    manifest:{...nativePart.manifest,id:'hcm-detailed-tiles',bounds:[[8.5,106.25],[11.65,107.65]],
      tile_template:'/local-planning/gis-tiles/detailed/{z}/{x}/{y}.png'}};
  assert.equal(api.validCatalog({layers:[detail]}),true);
  const dt=harness(undefined,undefined,nearBounds);dt.deliver({layers:[nativePart,detail]});await flush();
  assert.equal(dt.nodes.find(n=>n.attributes['aria-label']==='Bật/tắt quy hoạch chi tiết').hidden,true,'Detailed planning button is retired');
  const detailedToggle=dt.nodes.find(n=>n.attributes['aria-label']==='Bật quy hoạch chi tiết');
  assert.equal(detailedToggle.checked,false);assert.equal(dt.layers.size,0);
  toggle(detailedToggle,true);const dl=[...dt.layers][0];assert(dl.url.includes('/detailed/'));
  assert.equal(dl.options.opacity,.75);assert.equal(dl.options.maxNativeZoom,23);
  toggle(detailedToggle,false);dt.zoom();assert.equal(dt.layers.size,0);
  toggle(detailedToggle,true);dt.zoom();assert.equal(dt.layers.size,1);
  dt.move([[8.68,106.6],[8.69,106.62]]);assert.equal(dt.layers.size,1);
  dt.dispose();dt.zoom();
  const landuse=require('../config/planning_landuse_2030.json').layers;
  assert.equal(api.validCatalog({layers:landuse},nationalRules),true);
  assert.equal(api.validCatalog({layers:[{...landuse[0],source:'gis'}]}),false,'Guland must not be relabeled as official GIS');
  assert.equal(api.validManifest({...landuse[0].manifest,tile_template:'https://r4gmiynxmeobj.vcdn.cloud.evil.invalid/binh-duong-2030/{z}/{x}/{y}.png'}),false);
  assert.equal(api.validManifest({...landuse[0].manifest,tile_template:landuse[0].manifest.tile_template+'?token=anything'}),false);
  assert.equal(api.validManifest({...landuse[0].manifest,max_native_zoom:23}),false);
  const lu=harness(undefined,undefined,[[11.2,106.6],[11.21,106.61]]);
  lu.deliver({layers:[{...nativePart,manifest:{...nativePart.manifest,bounds:[[10.75,106.25],[11.65,107.1]]}},...landuse]});await flush();
  const lut=lu.nodes.find(n=>n.attributes['aria-label']==='Bật quy hoạch sử dụng đất 2030');
  assert.equal(lut.checked,false);assert.equal(lu.layers.size,0,'2030 requests must stay off by default');
  toggle(lut,true);assert.equal(lu.layers.size,1);
  assert.equal(lu.nodes.some(n=>/guland/i.test(n.textContent||'')),false,'Visible controls and notes use generic source labels');
  const luLayer=[...lu.layers][0];assert(luLayer.url.includes('binh-duong-2030'));
  assert.equal(luLayer.options.maxNativeZoom,17);assert.equal(luLayer.options.tileSize,256);
  assert.equal(luLayer.options.opacity,.75);
  const lus=lu.nodes.find(n=>n.attributes['aria-label']==='Độ hiển thị quy hoạch sử dụng đất 2030');
  lus.value='60';lus.events.input();assert.equal(luLayer.options.opacity,.6);
  const other=lu.nodes.find(n=>n.attributes['aria-label']==='Bật quy hoạch phân khu');
  toggle(other,true);assert.equal(lu.layers.size,2);
  assert.equal([...lu.layers].find(l=>l!==luLayer).options.opacity,.75,'Partition opacity remains independent of 2030');
  toggle(lut,false);lu.zoom();assert.equal(lu.layers.size,1);
  toggle(other,false);
  lu.move([[8.68,106.6],[8.69,106.62]]);toggle(lut,true);
  assert.equal(lu.layers.size,0,'Panning to another province cannot silently load its 2030 provider');
  lu.move([[11.2,106.6],[11.21,106.61]]);
  assert.equal([...lu.layers][0].options.opacity,.6,'Toggling and moving preserve 2030 opacity');
  lu.dispose();lu.zoom();assert.equal(lu.layers.size,0);
  const dn=landuse.find(x=>x.area_id==='dong-nai-expanded');
  assert.equal(api.validManifest({...dn.manifest,min_native_zoom:8}),false,'Source images start at zoom 9');
  assert.equal(api.validManifest({...dn.manifest,bounds:[[10.49,106.39],[13,107.6]]}),false);
  assert.equal(api.validManifest({...landuse[0].manifest,bounds:dn.manifest.bounds}),false,'Existing HCM sources keep their original limits');
  assert.equal(api.validManifest({...dn.manifest,coverage_windows:[[[0,0],[90,180]]]}),false);
  const areaEnv={RADAR_LANDUSE_AREAS:require('../config/planning_landuse_areas.json').provinces,RadarPlanningArea:require('../static/js/main/planning_area.js')};
  for(const p of areaEnv.RADAR_LANDUSE_AREAS){
    const queued=[];
    const national=harness(undefined,undefined,[[7,101],[24,118]],'land_use_2030',{initialRegion:p.region_id},
      {...areaEnv,RadarPlanningNativeTiles:{createReference(L,env,manifest,options){
        queued.push(manifest.tile_template);return L.tileLayer(manifest.tile_template,options);
      }}});
    national.deliver({layers:landuse});await flush();
    assert.equal(national.layers.size,p.layer_ids.length,p.name+' only loads selected province providers');
    assert.equal(queued.length,p.layer_ids.length,p.name+' uses bounded cancellable image loading');
    assert([...national.layers].every(l=>p.layer_ids.some(id=>landuse.find(item=>item.id===id).manifest.tile_template===l.url)));
    if(p.id==='binh-duong'){
      national.zoomTo(19);
      assert(national.nodes.some(n=>n.textContent?.includes('phóng lớn từ ảnh gốc')),'Overzoom must explain the source detail limit');
      national.zoomTo(13);
      assert(!national.nodes.some(n=>n.textContent?.includes('phóng lớn từ ảnh gốc')),'Detail warning clears at native zoom');
    }
    if(p.id==='bac-giang'){
      const hint=national.nodes.find(n=>n.className==='planning-source-zoom-hint');assert.equal(hint.hidden,true);
      national.zoomTo(10);assert.equal(national.layers.size,0,'Do not downsample hundreds of native zoom-12 images at country scale');
      assert.equal(hint.hidden,false);hint.events.click();assert(national.map.view.zoom>=11);
      national.zoomTo(11);assert.equal(national.layers.size,1,'Source loads again at a useful viewing zoom');
      assert.equal(hint.hidden,true);
    }
    national.dispose();national.zoom();assert.equal(national.layers.size,0);
  }
  const isolated=harness(undefined,undefined,[[8.5,106.25],[12.33,107.65]],'land_use_2030',{},areaEnv);
  isolated.deliver({layers:landuse});await flush();assert.equal(isolated.layers.size,1,'Even a province-wide zoom-out loads only Binh Duong by default');
  assert([...isolated.layers][0].url.includes('binh-duong-2030'));
  const chooseProvince=isolated.nodes.find(n=>n.attributes['aria-label']==='Tỉnh/TP (Cũ)');chooseProvince.value='brvt';chooseProvince.events.change();
  isolated.nodes.find(n=>n.tag==='form').events.submit({preventDefault(){}});
  assert.equal(isolated.layers.size,2,'Only mainland BRVT and Con Dao are eligible for that historic province');
  assert([...isolated.layers].every(l=>l.url.includes('/qh-brvt/sdd/')));isolated.dispose();
  const western=harness(undefined,undefined,[[10.25,105.45],[11.85,106.85]],'land_use_2030',{initialRegion:'tay-ninh-legacy'},areaEnv);
  western.deliver({layers:landuse});await flush();assert.equal(western.layers.size,1);
  const tnTile=[...western.layers][0];assert(tnTile.url.includes('/tay-ninh-2030/'));assert.equal(tnTile.options.maxNativeZoom,18);
  const westernProvince=western.nodes.find(n=>n.attributes['aria-label']==='Tỉnh/TP (Cũ)');westernProvince.value='long-an';westernProvince.events.change();
  western.nodes.find(n=>n.tag==='form').events.submit({preventDefault(){}});
  assert.equal(western.layers.size,1);assert([...western.layers][0].url.includes('/long-an-2030/'));assert(!western.layers.has(tnTile));
  for(const item of landuse.filter(i=>['tay-ninh-legacy','long-an-legacy'].includes(i.area_id))){
    assert(api.validManifest(item.manifest));assert(!api.validManifest({...item.manifest,max_native_zoom:19}));
    assert(!api.validManifest({...item.manifest,tile_template:item.manifest.tile_template.replace('vcdn.cloud','vcdn.cloud.evil.invalid')}));
  }
  assert(!api.validManifest({...landuse[0].manifest,bounds:tnTile.options.bounds}),'Existing HCM/BD sources cannot gain western coverage');western.dispose();
  const dnh=harness(undefined,undefined,[[10.93,107.23],[10.94,107.24]],'land_use_2030',{initialRegion:'dong-nai-legacy'},areaEnv);
  const inspector=dnh.nodes.find(n=>n.children.some(child=>child.textContent==='Chú giải và hồ sơ gốc'));
  const docSelect=dnh.nodes.find(n=>n.attributes['aria-label']==='Xem hồ sơ và chú giải quy hoạch');
  inspector.open=true;inspector.events.toggle();
  assert.equal(docSelect.disabled,true,'Opening before the catalog arrives leaves the selector disabled');
  dnh.deliver({layers:[...landuse,{...nativePart,area_id:'hcm-expanded'},{...nativeGeneral,area_id:'hcm-expanded'}]});await flush();assert.equal(dnh.layers.size,1);
  const dnTile=[...dnh.layers][0];assert(dnTile.url.includes('/qh-dong-nai/sdd/'));
  assert.equal(docSelect.value,dn.id,'An already open inspector follows the opening region');
  assert.ok(docSelect.children.some(option=>option.value===dn.id));
  assert.equal(dnTile.options.minNativeZoom,9);assert.equal(dnTile.options.maxNativeZoom,17);
  assert.equal(dnTile._isValidTile({bounds:[[11.12,106.6],[11.13,106.61]]}),false,'Do not request Dong Nai images for Binh Duong-only cells');
  assert.equal(dnTile._isValidTile({bounds:[[11.8,106.88],[11.81,106.89]]}),false,'Dong Nai selection excludes Binh Phuoc-only cells even on the shared provider');
  dnh.move([[11.8,106.88],[11.81,106.89]]);assert.equal(dnh.layers.size,0);
  const provinceControl=dnh.nodes.find(n=>n.attributes['aria-label']==='Tỉnh/TP (Cũ)');
  provinceControl.value='binh-phuoc';provinceControl.events.change();
  const areaForm=dnh.nodes.find(n=>n.tag==='form');areaForm.events.submit({preventDefault(){}});
  assert.ok(docSelect.children.some(option=>option.value===dn.id),'Keep shared source documents in both covered provinces');
  assert.ok(docSelect.children.some(option=>option.value===docSelect.value));
  assert.equal(dnh.nodes.find(n=>n.attributes['aria-label']==='Bật/tắt quy hoạch phân khu').hidden,true);
  assert.equal(dnh.nodes.find(n=>n.attributes['aria-label']==='Bật/tắt quy hoạch chung đô thị').hidden,true);
  assert.equal(dnh.nodes.find(n=>n.attributes['aria-label']==='Bật/tắt quy hoạch sử dụng đất 2030').hidden,false);
  assert.equal(dnh.layers.size,1);const bpTile=[...dnh.layers][0];
  assert.notEqual(bpTile,dnTile,'Changing former province recreates the shared provider with the new loading bounds');
  assert.equal(bpTile.options.opacity,.75);
  dnh.move([[11.12,106.6],[11.13,106.61]]);
  assert.ok(!dnh.layers.has(dnTile),'A Binh Duong-only view does not load Dong Nai imagery');
  provinceControl.value='binh-duong';provinceControl.events.change();areaForm.events.submit({preventDefault(){}});
  assert.ok(!docSelect.children.some(option=>option.value===dn.id),'Remove documents outside the new province');
  assert.ok(docSelect.children.some(option=>option.value===docSelect.value));
  assert.equal(dnh.nodes.find(n=>n.attributes['aria-label']==='Bật/tắt quy hoạch phân khu').hidden,false,'HCM-new layers remain available for Binh Duong');
  dnh.dispose();dnh.zoom();
  const vision=require('../config/planning_vision_100.json').layers[0];
  const visionLayers=require('../config/planning_vision_100.json').layers;
  assert(api.validCatalog({layers:visionLayers}));
  assert.equal(api.validCatalog({layers:[{...vision,theme:'land_use_2030'}]}),false);
  assert.equal(api.validManifest({...vision.manifest,planning_status:'draft'}),false);
  assert.equal(api.validManifest({...vision.manifest,min_native_zoom:9}),false);
  assert.equal(api.validManifest({...vision.manifest,max_native_zoom:17}),false);
  assert.equal(api.validManifest({...vision.manifest,tile_template:vision.manifest.tile_template+'?token=x'}),false);
  const vh=harness(undefined,undefined,[[11.1,106.6],[11.2,106.7]],'urban_vision_100');
  vh.deliver({layers:visionLayers});await flush();
  assert.equal(vh.layers.size,1);
  const vl=[...vh.layers][0];assert.equal(vl.options.minNativeZoom,10);assert.equal(vl.options.maxNativeZoom,19);
  assert.equal(vl.options.opacity,.75);
  const vt=vh.nodes.find(n=>n.attributes['aria-label']==='Bật/tắt quy hoạch chung 100 năm (Đã phê duyệt)');
  vt.events.click();assert.equal(vh.layers.size,0);vh.zoom();vt.events.click();vh.zoom();assert.equal(vh.layers.size,1);
  vh.move([[8.65,106.6],[8.75,106.7]]);assert.equal(vh.layers.size,0,'Unverified island coverage is not requested');
  vh.dispose();
  const transport=require('../config/planning_transport.json').layers;
  assert(api.validCatalog({layers:transport}));
  transport.forEach(item=>{
    assert.equal(api.validCatalog({layers:[{...item,theme:'land_use_2030'}]}),false);
    if(item.manifest.render_mode==='xyz'){
      assert.equal(api.validManifest({...item.manifest,min_native_zoom:11}),false);
      assert.equal(api.validManifest({...item.manifest,max_native_zoom:19}),false);
      assert.equal(api.validManifest({...item.manifest,tile_template:item.manifest.tile_template+'?url=evil'}),false);
    }else{
      assert.equal(api.validManifest({...item.manifest,geojson_url:'https://evil.invalid/roads'}),false);
      assert.equal(api.validManifest({...item.manifest,bounds:[[0,0],[80,120]]}),false);
    }
  });
  assert.equal(api.validCatalog({layers:[{...vision,theme:'transport'}]}),false);
  const transportOff=harness();transportOff.deliver({layers:transport});await flush();
  assert.equal(transportOff.layers.size,0,'Transport stays off until requested');transportOff.dispose();
  const th=harness(undefined,undefined,[[10.77,106.65],[10.83,106.72]],'transport');
  th.deliver({layers:[...transport,vision]});await flush();
  assert.equal(th.layers.size,1,'Transport loads only the Guland road overlay');
  const tl=[...th.layers];
  assert(tl.every(l=>l.options.opacity===.75 && !l.options.interactive));
  assert.equal(tl[0].url,'https://datacdn2.guland.vn/qh-hcm-100nam/giao_thong/{z}/{x}/{y}.png');
  assert.equal(tl[0].options.minNativeZoom,10);
  const tt=th.nodes.find(n=>n.attributes['aria-label']==='Bật/tắt quy hoạch giao thông');
  const ts=th.nodes.find(n=>n.attributes['aria-label']==='Độ hiển thị quy hoạch giao thông');
  ts.value='80';ts.events.input();assert([...th.layers].every(l=>l.options.opacity===.8));
  const tv=th.nodes.find(n=>n.attributes['aria-label']==='Bật/tắt quy hoạch chung 100 năm (Đã phê duyệt)');
  tv.events.click();assert.equal(th.layers.size,2);
  assert.equal([...th.layers].find(l=>l.url.includes('/sdd/')).options.opacity,.75,'Other themes retain independent opacity');
  tv.events.click();
  tt.events.click();assert.equal(th.layers.size,0);th.zoom();
  tt.events.click();th.zoom();assert.equal(th.layers.size,1);
  assert([...th.layers].every(l=>l.options.opacity===.8),'Re-enabling retains chosen visibility');
  th.move([[13,106.6],[13.1,106.7]]);assert.equal(th.layers.size,0,'Do not load outside the verified transport extent');
  th.move([[10.77,106.65],[10.83,106.72]]);assert.equal(th.layers.size,1);
  th.dispose();th.zoom();
  const admin=require('../config/planning_administrative.json').layers[0];
  assert(api.validCatalog({layers:[admin]}));
  assert.equal(api.validCatalog({layers:[{...admin,theme:'partition'}]}),false);
  assert.equal(api.validManifest({...admin.manifest,unit_count:167}),false);
  assert.equal(api.validManifest({...admin.manifest,geojson_url:'https://evil.invalid/admin'}),false);
  const ah=harness(undefined,undefined,[[11.1,106.6],[11.2,106.7]],'administrative');
  ah.deliver({layers:[admin]});await flush();assert.equal(ah.layers.size,1);
  assert.equal([...ah.layers][0].options.opacity,.75);ah.dispose();ah.zoom();
  const legacy=require('../config/planning_administrative_legacy.json').layers.find(x=>x.coverage_provinces.includes('binh-duong'));
  const both=harness(undefined,undefined,[[11.1,106.6],[11.2,106.7]],'administrative_legacy');
  both.deliver({layers:[admin,legacy]});await flush();assert.equal(both.layers.size,1);
  const oldToggle=both.nodes.find(x=>x.attributes['aria-label']==='Bật/tắt địa giới hành chính cũ');
  const newToggle=both.nodes.find(x=>x.attributes['aria-label']==='Bật/tắt địa giới hành chính mới');
  assert.equal(oldToggle.attributes['aria-pressed'],'true');assert.equal(newToggle.attributes['aria-pressed'],'false');
  newToggle.events.click();assert.equal(both.layers.size,1);assert.equal(oldToggle.attributes['aria-pressed'],'false');
  oldToggle.events.click();assert.equal(both.layers.size,1);assert.equal(newToggle.attributes['aria-pressed'],'false');
  both.dispose();both.zoom();
  const late=harness();late.dispose();late.deliver();await flush();
  assert.equal(late.nodes.find(x=>x.type==='checkbox').disabled,true);assert.equal(late.layers.size,0);
  const invalid=harness();invalid.deliver({...manifest,status:'approved'});await flush();
  assert.equal(invalid.nodes.find(x=>x.type==='checkbox').disabled,true);assert.equal(invalid.layers.size,0);
  invalid.dispose();
  const ref=require('../config/planning_partition_reference.json').layers.find(x=>x.coverage_provinces.includes('binh-phuoc'));
  const province=require('../config/planning_landuse_areas.json').provinces.find(x=>x.id==='binh-phuoc');
  const refRules={[ref.id]:{...Object.fromEntries(ruleKeys.filter(k=>ref.manifest[k]!==undefined).map(k=>[k,ref.manifest[k]])),source_url:ref.source_url,coverage_provinces:ref.coverage_provinces,area_id:ref.area_id}};
  const rh=harness(undefined,undefined,ref.manifest.bounds,'partition',{initialRegion:'binh-phuoc-legacy'},
    {RADAR_LANDUSE_AREAS:[province],RADAR_PARTITION_SOURCE_RULES:refRules,RadarPlanningArea:require('../static/js/main/planning_area.js')});
  const bpLanduse=nationalLanduse.find(x=>province.layer_ids.includes(x.id));
  rh.deliver({layers:[ref,bpLanduse]});await flush();
  const bpLanduseToggle=rh.nodes.find(x=>x.attributes['aria-label']==='Bật quy hoạch sử dụng đất 2030');
  bpLanduseToggle.checked=true;bpLanduseToggle.events.change();
  const bpActive=rh.nodes.find(x=>x.attributes['aria-label']==='Lớp điều chỉnh độ hiển thị');
  bpActive.value='partition';bpActive.events.change();
  rh.nodes.find(x=>x.textContent==='Xem vùng có quy hoạch').events.click();
  if(ref.manifest.overview)assert(rh.map.view.zoom<ref.manifest.min_zoom,'Prepared overview no longer forces users to native zoom15');
  else assert.equal(rh.map.view.zoom,ref.manifest.min_zoom,'Fit reference planning must respect a native zoom floor above the whole-province fit');
  assert.equal(rh.map.fitted,undefined,'Reference fit must not zoom back out and remove all imagery');
  rh.dispose();
  const overviewRef={...ref,id:'overview-test',manifest:{...ref.manifest,id:'overview-test',overview:{tile_template:'/static/overview/{z}/{x}/{y}.png',min_zoom:0,max_zoom:14}}};
  const overviewRules={[overviewRef.id]:{...Object.fromEntries(ruleKeys.filter(k=>overviewRef.manifest[k]!==undefined).map(k=>[k,overviewRef.manifest[k]])),source_url:overviewRef.source_url,coverage_provinces:overviewRef.coverage_provinces,area_id:overviewRef.area_id}};
  const overviewMap=harness(undefined,undefined,ref.manifest.bounds,'partition',{initialRegion:ref.area_id},
    {RADAR_LANDUSE_AREAS:[province],RADAR_PARTITION_SOURCE_RULES:overviewRules,RadarPlanningArea:require('../static/js/main/planning_area.js')});
  overviewMap.deliver({layers:[overviewRef]});await flush();
  assert.equal(overviewMap.layers.size,1,'Prepared overview keeps partition visible below its source min zoom15');
  const overviewLayer=[...overviewMap.layers][0];assert.equal(overviewLayer.options.minNativeZoom,0);
  overviewMap.zoomTo(9);assert(overviewMap.layers.has(overviewLayer),'Zooming out reuses the visible layer');
  overviewMap.zoomTo(0);assert(overviewMap.layers.has(overviewLayer),'The overview stays enabled at world zoom without high-resolution fanout');
  overviewMap.zoomTo(17);assert(overviewMap.layers.has(overviewLayer));overviewMap.dispose();
  const manyPartitions=Array.from({length:350},(_,i)=>({...catalog.layers[0],id:'partition-'+i,
    theme:'partition',manifest:{...manifest,id:'partition-'+i}}));
  const detailed={...catalog.layers[0],id:'detail-priority',theme:'detailed',manifest:{...manifest,id:'detail-priority'}};
  const stack=harness(undefined,undefined,manifest.bounds,'partition');
  stack.deliver({layers:[detailed,...manyPartitions]});await flush();
  const detailToggle=stack.nodes.find(x=>x.attributes['aria-label']==='Bật quy hoạch chi tiết');
  detailToggle.checked=true;detailToggle.events.change();
  const stacked=[...stack.layers],detailZ=stacked.find(l=>l.url.includes('detail-priority')).options.zIndex;
  assert(stacked.filter(l=>l.url.includes('partition-')).every(l=>l.options.zIndex<detailZ),'Hundreds of partition sheets must stay below detailed planning');
  stack.dispose();
  const generalRefs=require('../config/planning_general_reference.json').layers;
  const generalRules=Object.fromEntries(generalRefs.map(l=>[l.id,{...l.manifest,...l}]));
  const generalProvinces=require('../config/planning_landuse_areas.json').provinces;
  for(const ref of generalRefs){
    const province=generalProvinces.find(p=>p.id===ref.coverage_provinces[0]);
    const gh=harness(undefined,undefined,ref.manifest.bounds,'urban_general',
      {initialArea:{province:province.id}},
      {RADAR_LANDUSE_AREAS:generalProvinces,RADAR_GENERAL_SOURCE_RULES:generalRules,RadarPlanningArea:require('../static/js/main/planning_area.js')});
    gh.deliver({layers:generalRefs});await flush();
    assert.equal(gh.layers.size,1,'QH chung loads only the selected historic province');
    const source=gh.nodes.find(n=>n.attributes['aria-label']==='Nguồn quy hoạch chung đô thị');
    assert.equal(source.value,'guland','Use the verified reference when GIS is absent');
    const layer=[...gh.layers][0];assert.equal(layer.url,ref.manifest.tile_template);assert.equal(layer.options.opacity,.75);
    gh.zoomTo(ref.manifest.min_zoom-1);assert.equal(gh.layers.size,0,'Never fan out native tiles when the viewport is below the verified minimum');
    gh.zoomTo(13);assert.equal(gh.layers.size,1);
    gh.move([[9,102],[9.1,102.1]]);assert.equal(gh.layers.size,0,'Leaving the source window unloads its imagery');
    gh.dispose();
  }
  const qd={...nativePart,id:'hcm-expanded-qhctp-1125-native-gis',theme:'qhctp_1125',city:'TP.HCM (cũ)',area_id:'hcm-legacy',coverage_provinces:['hcm'],
    manifest:{...nativePart.manifest,id:'hcm-expanded-qhctp-1125-native-gis',bounds:[[10.3,106.3],[11.2,107.05]],tile_template:'/api/planning/gis-tiles/qhctp_1125/{z}/{x}/{y}.png'}};
  delete qd.manifest.source_tiles;
  assert(api.validCatalog({layers:[qd]}));
  assert(!api.validCatalog({layers:[{...qd,coverage_provinces:['binh-duong']}]}));
  assert(!api.validManifest({...qd.manifest,tile_template:'https://example.invalid/{z}/{x}/{y}.png'}));
  for(const province of ['hcm','binh-duong']){
    const view=harness(undefined,undefined,[[10.76,106.67],[10.80,106.72]],'qhctp_1125',{initialArea:{province}},areaEnv);
    view.deliver({layers:[qd]});await flush();
    assert.equal(view.layers.size,province==='hcm'?1:0);
    const chip=view.nodes.find(n=>n.attributes['aria-label']==='Bật/tắt QHCTP (QĐ 1125)');
    assert.equal(chip.hidden,province!=='hcm');
    if(province==='hcm'){assert.equal([...view.layers][0].options.opacity,.75);chip.events.click();assert.equal(view.layers.size,0);chip.events.click();assert.equal(view.layers.size,1);}
    view.dispose();
  }
  console.log('Planning overlay: viewport loading, layers off by default, independent sources/opacity and zoom lifecycle passed.');
})().catch(error=>{console.error(error);process.exitCode=1;});
