const assert=require('node:assert/strict');
const vm=require('node:vm');const fs=require('node:fs');const path=require('node:path');
const elements=new Map();
function element(id){if(!elements.has(id))elements.set(id,{value:'',textContent:'',innerHTML:'',classList:{toggle(){},add(){},remove(){}},addEventListener(){},querySelectorAll(){return []},scrollIntoView(){}});return elements.get(id);}
const layer={clearLayers(){},}; let shown=false, drawn=0, fitted=0;
const map={hasLayer(){return shown},addLayer(){shown=true},stop(){},invalidateSize(){},fitBounds(){fitted++}};
const L={polyline(){drawn++;return {addTo(){return this},bindPopup(){return this},setStyle(){},bringToFront(){}}},divIcon(){return {}},marker(){return {addTo(){return this},bindPopup(){return this},openPopup(){return this}}},latLngBounds(x){return x}};
const r={route_id:'offline_0',name:'Offline route',waypoints:[[13.0827,80.2707],[13.0600,80.2500]],distance_km:6.4,duration_minutes:11.3};
const sandbox={document:{getElementById:element,addEventListener(){}},console:{error(){},warn(){}},L, map,layer,escapeHTML:String,fetch:async()=>({ok:true,status:200,json:async()=>({success:true,routes:[r]})})};
vm.createContext(sandbox);vm.runInContext(fs.readFileSync(path.join(__dirname,'../frontend/js/unified_app.js'),'utf8'),sandbox);vm.runInContext('unifiedMap=map; routeLayerGroup=layer; mapShowRoutes=false;',sandbox);
(async()=>{
 assert.equal(sandbox.validRouteGeometry(r),true);assert.equal(sandbox.validRouteGeometry({waypoints:[[99,80],[13,80]]}),false);console.log('PASS geometry validation');
 assert.equal(sandbox.inChennai(13.0827,80.2707),true);assert.equal(sandbox.inChennai(16.995,81.783),false);console.log('PASS Chennai coverage');
 sandbox.drawRoutesOnMap([r],r.waypoints[0],r.waypoints[1]);assert.equal(shown,true);assert.equal(drawn,1);assert.equal(fitted,1);assert.match(element('routeMapStatus').textContent,/1 road route/);console.log('PASS hidden layer revealed and geometry drawn');
 sandbox.fillChennaiRoute();assert.equal(element('routeOriginInput').value,'13.0827, 80.2707');assert.equal(element('routeDestInput').value,'13.0600, 80.2500');console.log('PASS Chennai preset');
 vm.runInContext('renderRouteAlternatives = () => {throw Error("card test error")}',sandbox);drawn=0;await sandbox.computeSafeRoutes();assert.equal(drawn,1);assert.match(element('routeCardsRow').textContent,/details failed/);assert.match(element('routeMapStatus').textContent,/1 road route/);console.log('PASS card failure does not prevent drawing');
 sandbox.fetch=async()=>({ok:false,status:403,json:async()=>({success:false,error:'Offline research disabled'})});await sandbox.computeSafeRoutes();assert.match(element('routeMapStatus').textContent,/Offline research disabled/);console.log('PASS API error visible');
 console.log('6 route-map tests passed');
})().catch(e=>{console.error(e);process.exitCode=1});
