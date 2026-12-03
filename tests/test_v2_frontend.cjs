// Dependency-free DOM-stub tests of rendering logic, not a browser E2E test.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const elements = new Map();
function element(id) {
  if (!elements.has(id)) elements.set(id, {textContent:'',innerHTML:'',style:{},className:'',classList:{add(){},remove(){},toggle(){}},addEventListener(){},querySelectorAll(){return []}});
  return elements.get(id);
}
const sandbox = {document:{getElementById:element,addEventListener(){}},console,escapeHTML:s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')};
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(path.join(__dirname,'../frontend/js/unified_app.js'),'utf8'),sandbox);
let count=0;
function test(name,f) { f(); console.log('PASS',name); count++; }
const v={status:'mapped_evidence',index:22.1,infrastructure_deficit:77.9,dimensions_detected:3,dimension_strength_pct:{lighting:0,activity:0,emergency:68.2},positive_indicator_coverage_pct:100,low_tail_support_index:12,longest_sparse_support_m:400,weights:{lighting:30,activity:25,settlement:5,emergency:15,transport:10,pedestrian:15}};
const info={period:'night',scenario_time_ist:'22:00',infrastructure_deficit:60,context_v2:v};
const r={route_id:'route_0',name:'Road route 1',distance_km:4.99,duration_minutes:6.6,context_assessment:info,higher_mapped_evidence:true};
test('gauge uses V2 not V1',()=>{sandbox.renderLocationGauge(info);assert.equal(element('gaugeScoreText').textContent,'77.9');assert.equal(element('statHighSevCount').textContent,'68.2%');assert.equal(element('statNearbyCount').textContent,'3/6');});
test('missing V2 never falls back to V1',()=>{sandbox.renderLocationGauge({infrastructure_deficit:60});assert.equal(element('gaugeScoreText').textContent,'—');});
test('limited evidence cannot show numeric gauge',()=>{sandbox.renderLocationGauge({...info,context_v2:{...v,status:'limited_evidence'}});assert.equal(element('gaugeScoreText').textContent,'—');});
test('unavailable data clears previous KPIs',()=>{sandbox.renderLocationGauge({context_v2:{status:'unavailable'}});assert.equal(element('statHighSevCount').textContent,'—');});
test('valid zero deficit is not missing',()=>{sandbox.renderLocationGauge({...info,context_v2:{...v,infrastructure_deficit:0}});assert.equal(element('gaugeScoreText').textContent,'0.0');});
test('single-route status is explicit',()=>{sandbox.renderRouteAlternatives([r],{status:'single_route',reason:'no_alternative_returned',fastest_route_id:'route_0',candidates:[]});const html=element('routeCardsRow').innerHTML;assert.match(html,/Only one road route/);assert.doesNotMatch(html,/Infrastructure-preferred|Balanced preference/);});
test('compared route receives V2 badges and utility',()=>{sandbox.renderRouteAlternatives([r],{status:'compared',balanced_route_id:r.route_id,infrastructure_preferred_route_id:r.route_id,candidates:[{route_id:r.route_id,infrastructure_utility:15.59,balanced_utility:15.59,extra_time_pct:0,within_detour_limit:true}]});const html=element('routeCardsRow').innerHTML;assert.match(html,/Infrastructure-preferred/);assert.match(html,/Balanced preference/);assert.match(html,/15\.6/);assert.match(html,/77\.9/);});
test('legacy preferred flag cannot assign V2 preference',()=>{sandbox.renderRouteAlternatives([r],{status:'not_comparable',reason:'some_routes_have_limited_evidence',infrastructure_preferred_route_id:r.route_id});assert.doesNotMatch(element('routeCardsRow').innerHTML,/Infrastructure-preferred|Balanced preference/);});
test('missing comparison does not assign preference',()=>{sandbox.renderRouteAlternatives([r]);assert.match(element('routeCardsRow').innerHTML,/No preference assigned/);});
test('no numeric route index for limited evidence',()=>{assert.match(sandbox.contextSummary({...info,context_v2:{...v,status:'limited_evidence'}}),/—\/100/);});
test('population coverage is explained',()=>{const p={location_sample:{estimated_people_valid_cells:138.47,valid_pixels:18,eligible_for_proxy:false}}; assert.match(sandbox.populationLocationText(p),/18\/25.*not used in scoring/);});
test('population does not fill insufficient gauge',()=>{sandbox.renderLocationGauge({...info,context_v2:{...v,status:'limited_evidence',dimensions_detected:2,population_context:{location_sample:{estimated_people_valid_cells:2484.39,valid_pixels:25,eligible_for_proxy:true}}}}); assert.equal(element('gaugeScoreText').textContent,'—'); assert.match(element('riskLevelDescriptor').textContent,/Insufficient evidence/); assert.match(element('recommendationsList').textContent,/WorldPop 2025/);});
test('VIIRS location shows radiance and quality',()=>{sandbox.renderLocationGauge({...info,context_v2:{...v,illumination_context:{location_sample:{radiance:42.79396,cloud_free_count:87,eligible_for_proxy:true}}}});assert.match(element('recommendationsList').textContent,/42\.79.*87 cloud-free/);assert.match(element('recommendationsList').textContent,/not street lighting/);});
test('VIIRS low coverage is explained',()=>{assert.match(sandbox.illuminationLocationText({location_sample:{radiance:4.9,cloud_free_count:2,eligible_for_proxy:false}}),/Insufficient observations/);});
test('VIIRS route coverage guard notice',()=>{assert.match(sandbox.comparisonNotice({reason:'different_illumination_coverage'}),/VIIRS observation coverage differs/);});
test('offline research labels and warning',()=>{sandbox.renderRouteAlternatives([{...r,routing_engine:'offline_research',shared_length_with_fastest_pct:30.03}],{status:'single_route',reason:'no_alternative_returned'},{origin_snap_m:18.58,destination_snap_m:24,grid_limited:false}); const h=element('routeCardsRow').innerHTML; assert.match(h,/not for navigation/); assert.match(h,/18\.6 m/); assert.match(h,/Assumed time/); assert.match(h,/Shared length with fastest/);});
test('grid fallback notice',()=>assert.match(sandbox.researchNotice({grid_limited:true}),/baseline route only/));
test('provider unchanged',()=>{sandbox.renderRouteAlternatives([r]); assert.doesNotMatch(element('routeCardsRow').innerHTML,/Offline V3 research preview/);});

console.log(`${count} frontend rendering tests passed`);
