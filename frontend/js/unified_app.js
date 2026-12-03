/**
 * Unified SafeZone AI Application Controller:
 * Unifies Risk Prediction, Leaflet Live Map, Reporting, Contacts, and Admin ML Benchmarks
 * onto a single interactive page.
 */

let unifiedMap = null;
let unifiedUserMarker = null;
let unifiedRadiusCircle = null;
let unifiedIncidentLayer = null;
let unifiedZoneLayer = null;
let routeLayerGroup = null;

let currentLat = 13.0827;
let selectedLocation = false;
let currentLng = 80.2707;
let currentRadius = 5.0;
let rawIncidents = [];
let chartInstances = {};
let pickDestinationMode = false;
let currentCalculatedRoutes = [];
let routingEngineUserTouched = false;
const routePolylines = new Map();

document.addEventListener("DOMContentLoaded", async () => {
  // 1. Initialize Map
  initUnifiedMap();

  // 2. Pre-fill Report Dates
  initReportFormFields();

  // 3. Load Demo Locations
  loadDemoHotspots();

  // Wait for explicit GPS or map selection.

  // 5. Load Tab Data
  document.getElementById("locationAssessmentPeriod")?.addEventListener("change", () => {
    if (selectedLocation) performSafetyEvaluation(currentLat, currentLng, currentRadius);
  });
  document.getElementById("locationSearchInput")?.addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); assessLocationFromInput(); }
  });
  document.getElementById("routingEngine")?.addEventListener("change", () => {
    routingEngineUserTouched = true;
    syncTravelModeControls();
  });
  for (const id of ["routeOriginInput", "routeDestInput", "assessmentPeriod", "routingEngine", "travelMode"]) {
    document.getElementById(id)?.addEventListener("change", () => {
      ++routeAssessmentRequest;
      routeLayerGroup.clearLayers();
      routePolylines.clear();
      setRouteMapStatus("Inputs changed. No route drawn.");
      currentCalculatedRoutes = [];
      document.getElementById("routeCardsRow").textContent = "Inputs changed. Click Find Routes to update the assessment.";
      const button = document.getElementById("btnComputeRoutes");
      if (button) { button.disabled = false; button.innerHTML = '<i class="bi bi-signpost-split me-1"></i> Find Routes'; }
    });
  }
  syncTravelModeControls();
  loadRoutingStatus();
  loadRiskZones();
  resetFacilities();
  if (document.body.dataset.publicDemo !== "true") loadContacts();
  document.getElementById("tab-admin-btn")?.addEventListener("shown.bs.tab", loadPublicAnalytics);
  activateTabFromHash();
  window.addEventListener("hashchange", activateTabFromHash);
});

function activateTabFromHash() {
  const hash = window.location.hash;
  const map = {
    "#route-planner": "tab-routes-btn",
    "#tab-routes": "tab-routes-btn",
    "#tab-incidents": "tab-incidents-btn",
    "#tab-report": "tab-report-btn",
    "#tab-contacts": "tab-contacts-btn",
    "#tab-admin": "tab-admin-btn"
  };
  const btnId = map[hash];
  if (!btnId) return;
  const btn = document.getElementById(btnId);
  if (btn && typeof bootstrap !== "undefined" && bootstrap.Tab) {
    bootstrap.Tab.getOrCreateInstance(btn).show();
    btn.scrollIntoView({ behavior: "smooth", block: "start" });
  }
}

/* -------------------------------------------------------------
 * 1. LEAFLET MAP & GEOSPATIAL VISUALIZATION
 * ------------------------------------------------------------- */
function initUnifiedMap() {
  unifiedMap = L.map("mainSafetyMap").setView([currentLat, currentLng], 13);

  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
  }).addTo(unifiedMap);

  unifiedIncidentLayer = L.layerGroup().addTo(unifiedMap);
  unifiedZoneLayer = L.layerGroup().addTo(unifiedMap);
  routeLayerGroup = L.layerGroup().addTo(unifiedMap);

  // User Marker
  const userPulseIcon = L.divIcon({
    className: "user-marker-pulse",
    iconSize: [20, 20],
    iconAnchor: [10, 10]
  });

  unifiedUserMarker = L.marker([currentLat, currentLng], { icon: userPulseIcon })
    .bindPopup("<strong>Selected location</strong>");

  // Radius Circle
  unifiedRadiusCircle = L.circle([currentLat, currentLng], {
    radius: currentRadius * 1000,
    color: "#6366f1",
    weight: 2,
    dashArray: "6, 6",
    fillColor: "#6366f1",
    fillOpacity: 0.08
  });

  // Click on map
  unifiedMap.on("click", (e) => {
    if (pickDestinationMode) {
      document.getElementById("routeDestInput").value = `${e.latlng.lat.toFixed(5)}, ${e.latlng.lng.toFixed(5)}`;
      pickDestinationMode = false;
      unifiedMap.getContainer().style.cursor = "";
      alert("Destination selected on map! Requesting road routes...");
      computeSafeRoutes();
      return;
    }

    selectedLocation = true;
    currentLat = e.latlng.lat;
    currentLng = e.latlng.lng;
    document.getElementById("displayCoords").textContent = `${currentLat.toFixed(5)}, ${currentLng.toFixed(5)} (Map selection)`;
    updateMapPosition(currentLat, currentLng);
    performSafetyEvaluation(currentLat, currentLng, currentRadius);

    const toast = document.getElementById("unifiedMapToast");
    document.getElementById("mapToastCoords").textContent = `${currentLat.toFixed(5)}, ${currentLng.toFixed(5)}`;
    toast.classList.remove("d-none");
  });
}

function updateMapPosition(lat, lng) {
  resetFacilities();
  unifiedUserMarker.setLatLng([lat, lng]);
  unifiedRadiusCircle.setLatLng([lat, lng]);
  if (!unifiedMap.hasLayer(unifiedUserMarker)) unifiedUserMarker.addTo(unifiedMap);
  if (!unifiedMap.hasLayer(unifiedRadiusCircle)) unifiedRadiusCircle.addTo(unifiedMap);
  unifiedMap.setView([lat, lng], 13);
}

let mapShowRoutes = true;
let mapShowHazards = true;
let mapShowZones = true;

function revealRouteLayer() {
  if (!unifiedMap.hasLayer(routeLayerGroup)) unifiedMap.addLayer(routeLayerGroup);
  mapShowRoutes = true;
  document.getElementById("btnToggleRoutes")?.classList.toggle("active", true);
}
function setRouteMapStatus(message) {
  const el = document.getElementById("routeMapStatus");
  if (el) el.textContent = message;
}
function inChennai(lat, lon) {
  return Number.isFinite(lat) && Number.isFinite(lon) && lat >= 12.75 && lat <= 13.35 && lon >= 79.95 && lon <= 80.4;
}
function syncTravelModeControls() {
  const engineEl = document.getElementById("routingEngine");
  const modeEl = document.getElementById("travelMode");
  if (!engineEl || !modeEl) return;
  const isOffline = engineEl.value === "offline_research";
  for (const opt of modeEl.options) {
    if (opt.value !== "driving") opt.disabled = !isOffline;
  }
  if (!isOffline && modeEl.value !== "driving") {
    modeEl.value = "driving";
  }
}
async function loadRoutingStatus() {
  const el = document.getElementById("routingEngineStatus");
  const engineEl = document.getElementById("routingEngine");
  if (!el) return;
  try {
    const res = await fetch('/api/routes/routing-status');
    if (!res.ok) throw Error('Status unavailable');
    const data = await res.json();
    const offlineReady = Boolean(data.offline_enabled && data.road_database_present);
    if (engineEl) {
      const offlineOpt = Array.from(engineEl.options).find(o => o.value === 'offline_research');
      if (offlineOpt) offlineOpt.disabled = !offlineReady;
      if (offlineReady && !routingEngineUserTouched) {
        engineEl.value = 'offline_research';
      } else if (!offlineReady && engineEl.value === 'offline_research') {
        engineEl.value = 'provider';
      }
      syncTravelModeControls();
    }
    el.textContent = offlineReady
      ? 'Offline V3 (experimental) active by default for local Chennai demonstration. OSRM provider remains selectable.'
      : !data.offline_enabled
        ? 'Offline V3 disabled (remote or opted out). Using OSRM road provider (driving only).'
        : 'Offline V3 road_network.db not found. Using OSRM road provider (driving only).';
  } catch (err) { el.textContent = 'Cannot check routing availability. Confirm the updated local server is running.'; }
}
function fillChennaiRoute() {
  document.getElementById('routeOriginInput').value = '13.0827, 80.2707';
  document.getElementById('routeDestInput').value = '13.0600, 80.2500';
  document.getElementById('assessmentPeriod').value = 'night';
  const modeEl = document.getElementById('travelMode');
  if (modeEl) modeEl.value = 'driving';
  ++routeAssessmentRequest;
  routeLayerGroup.clearLayers(); routePolylines.clear(); currentCalculatedRoutes = [];
  document.getElementById('routeCardsRow').textContent = 'Chennai test coordinates ready. Click Find Routes to run the comparison.';
  setRouteMapStatus('No route drawn yet.');
  const btn = document.getElementById('btnComputeRoutes');
  if (btn) { btn.disabled = false; btn.innerHTML = '<i class="bi bi-signpost-split me-1"></i> Find Routes'; }
}
function toggleMapRoutes() {
  mapShowRoutes = !mapShowRoutes;
  if (mapShowRoutes) {
    unifiedMap.addLayer(routeLayerGroup);
  } else {
    unifiedMap.removeLayer(routeLayerGroup);
  }
  const btn = document.getElementById("btnToggleRoutes");
  if (btn) btn.classList.toggle("active", mapShowRoutes);
}

function toggleMapHazards() {
  mapShowHazards = !mapShowHazards;
  if (mapShowHazards) {
    unifiedMap.addLayer(unifiedIncidentLayer);
  } else {
    unifiedMap.removeLayer(unifiedIncidentLayer);
  }
  const btn = document.getElementById("btnToggleHazards");
  if (btn) btn.classList.toggle("active", mapShowHazards);
}

function toggleMapZones() {
  mapShowZones = !mapShowZones;
  if (mapShowZones) {
    unifiedMap.addLayer(unifiedZoneLayer);
  } else {
    unifiedMap.removeLayer(unifiedZoneLayer);
  }
  const btn = document.getElementById("btnToggleZones");
  if (btn) btn.classList.toggle("active", mapShowZones);
}

async function loadRiskZones() {
  try {
    const res = await fetch("/api/risk-zones");
    const data = await res.json();
    if (data.success && data.risk_zones) {
      unifiedZoneLayer.clearLayers();
      data.risk_zones.forEach(z => {
        let color = "#10b981";
        if (z.risk_level === "MEDIUM") color = "#f59e0b";
        else if (z.risk_level === "HIGH") color = "#ef4444";

        const c = L.circle([z.latitude, z.longitude], {
          radius: z.radius * 1000,
          color: color,
          weight: 2,
          fillColor: color,
          fillOpacity: 0.15
        });
        c.bindPopup(`<strong>${escapeHTML(z.zone_name)}</strong><br>Risk: ${z.risk_level} (${z.risk_score}/100)<br>Radius: ${z.radius} km`);
        unifiedZoneLayer.addLayer(c);
      });
    }
  } catch (e) {
    console.warn("Could not load risk zones:", e);
  }
}

function renderMapIncidentPins(incidents) {
  unifiedIncidentLayer.clearLayers();
  incidents.forEach(inc => {
    let color = "#10b981";
    if (inc.severity === 2) color = "#3b82f6";
    else if (inc.severity === 3) color = "#f59e0b";
    else if (inc.severity >= 4) color = "#ef4444";

    const pin = L.circleMarker([inc.latitude, inc.longitude], {
      radius: 6,
      fillColor: color,
      color: "#fff",
      weight: 2,
      opacity: 1,
      fillOpacity: 0.85
    });

    pin.bindPopup(`
      <div style="min-width: 190px;">
        <strong class="small">${escapeHTML(inc.type)}</strong><br>
        <span class="badge bg-secondary mb-1">Severity Level ${inc.severity}</span><br>
        <small class="text-muted"><i class="bi bi-calendar3 me-1"></i>${escapeHTML(inc.date)} ${escapeHTML(inc.time)}</small><br>
        <small class="text-secondary">${escapeHTML(inc.description || 'Public incident report')}</small><br>
        <strong class="text-primary small">Distance: ${inc.distance_km} km</strong>
      </div>
    `);

    unifiedIncidentLayer.addLayer(pin);
  });
}

function applyUnifiedMapFilters() {
  const cat = document.getElementById("mapCategoryFilter").value;
  const sev = document.getElementById("mapSeverityFilter").value;

  const filtered = rawIncidents.filter(inc => {
    const matchCat = (cat === "ALL" || inc.type === cat);
    const matchSev = (sev === "ALL" || inc.severity.toString() === sev);
    return matchCat && matchSev;
  });

  renderMapIncidentPins(filtered);
}

function recenterMapGPS() {
  performSafetyCheck();
}

/* -------------------------------------------------------------
 * 2. SAFETY RISK PREDICTION & CIRCULAR GAUGE CONTROLLER
 * ------------------------------------------------------------- */
async function loadDemoHotspots() {
  try {
    const res = await fetch("/api/sample-locations");
    const data = await res.json();
    if (data.success && Array.isArray(data.locations)) {
      data.locations = data.locations.filter(loc => inChennai(Number(loc.latitude), Number(loc.longitude)));
      const quickContainer = document.getElementById("quickHotspotPills");
      if (quickContainer) {
        quickContainer.replaceChildren();
        data.locations.slice(0, 6).forEach((loc, idx) => {
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = `hotspot-chip ${idx === 0 ? 'active' : ''}`;
          const icon = document.createElement("i");
          icon.className = "bi bi-geo-alt-fill text-primary";
          const label = document.createElement("span");
          label.textContent = String(loc.name || '').split(' (')[0];
          btn.append(icon, label);
          btn.addEventListener("click", () => selectHotspot(Number(loc.latitude), Number(loc.longitude), String(loc.name || ''), btn));
          quickContainer.append(btn);
        });
      }

      const container = document.getElementById("demoLocationsList");
      if (container) {
        container.replaceChildren();
        data.locations.forEach(loc => {
          const li = document.createElement("li");
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "dropdown-item py-2";
          const title = document.createElement("div");
          title.className = "fw-semibold text-white";
          title.textContent = loc.name;
          const sub = document.createElement("div");
          sub.className = "d-flex justify-content-between text-secondary";
          sub.style.fontSize = "0.75rem";
          const cat = document.createElement("span");
          cat.textContent = loc.category || "Chennai";
          const badge = document.createElement("span");
          badge.className = "badge bg-secondary";
          badge.textContent = "Chennai";
          sub.append(cat, badge);
          btn.append(title, sub);
          btn.addEventListener("click", () => selectHotspot(Number(loc.latitude), Number(loc.longitude), String(loc.name || '')));
          li.append(btn);
          container.append(li);
        });
      }

      const presets = document.getElementById("routeDestPresets");
      if (presets) {
        presets.replaceChildren();
        const hdr = document.createElement("li");
        hdr.innerHTML = '<h6 class="dropdown-header text-secondary">Chennai Reference Areas</h6>';
        presets.append(hdr);
        data.locations.forEach(loc => {
          const li = document.createElement("li");
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "dropdown-item py-1";
          btn.textContent = loc.name;
          btn.addEventListener("click", () => setRouteDestination(Number(loc.latitude), Number(loc.longitude), String(loc.name || '')));
          li.append(btn);
          presets.append(li);
        });
        const div = document.createElement("li");
        div.innerHTML = '<hr class="dropdown-divider border-secondary">';
        const pick = document.createElement("li");
        const pickBtn = document.createElement("button");
        pickBtn.type = "button";
        pickBtn.className = "dropdown-item py-1 text-primary fw-semibold";
        pickBtn.textContent = "Tap Location on Map";
        pickBtn.addEventListener("click", enableMapPickDestination);
        pick.append(pickBtn);
        presets.append(div, pick);
      }
    }
  } catch (e) {
    console.warn("Demo locations error:", e);
  }
}

function selectHotspot(lat, lng, name, element) {
  selectedLocation = true;
  currentLat = lat;
  currentLng = lng;
  document.getElementById("displayCoords").textContent = `${lat.toFixed(5)}° N, ${lng.toFixed(5)}° E (${name})`;
  const locInput = document.getElementById("locationSearchInput");
  if (locInput) locInput.value = `${lat.toFixed(5)}, ${lng.toFixed(5)}`;

  if (element) {
    document.querySelectorAll?.(".hotspot-chip")?.forEach(el => el.classList.remove("active"));
    element.classList.add("active");
  }

  unifiedMap.flyTo([lat, lng], 13.5, { duration: 0.8 });
  updateMapPosition(lat, lng);
  performSafetyEvaluation(currentLat, currentLng, currentRadius);

  const originInput = document.getElementById("routeOriginInput");
  if (originInput) originInput.value = `${lat.toFixed(4)}, ${lng.toFixed(4)}`;
  resetFacilities();

  const destVal = document.getElementById("routeDestInput")?.value.trim();
  if (destVal) computeSafeRoutes();
}

async function assessLocationFromInput() {
  const input = document.getElementById("locationSearchInput")?.value.trim();
  if (!input) {
    renderLocationGauge(null, "Enter coordinates (e.g. 13.06184, 80.25449) or click the map.");
    return;
  }
  try {
    const coords = await resolvePlace(input);
    if (!inChennai(...coords)) {
      renderLocationGauge(null, "Location outside Chennai study region (12.75–13.35 N, 79.95–80.40 E).");
      return;
    }
    selectedLocation = true;
    currentLat = coords[0];
    currentLng = coords[1];
    document.getElementById("displayCoords").textContent = `${currentLat.toFixed(5)}° N, ${currentLng.toFixed(5)}° E (Manual input)`;
    updateMapPosition(currentLat, currentLng);
    performSafetyEvaluation(currentLat, currentLng, currentRadius);
    const toast = document.getElementById("unifiedMapToast");
    if (toast) {
      document.getElementById("mapToastCoords").textContent = `${currentLat.toFixed(5)}, ${currentLng.toFixed(5)}`;
      toast.classList.remove("d-none");
    }
  } catch (err) {
    renderLocationGauge(null, err.message || "Invalid location input.");
  }
}

function updateRadius(val) {
  currentRadius = parseFloat(val);
  document.getElementById("radiusValueLabel").textContent = `${currentRadius.toFixed(1)} km`;
  unifiedRadiusCircle.setRadius(currentRadius * 1000);
  // Update incident search once on slider release; the location index uses fixed proximity thresholds.
  performSafetyEvaluation(currentLat, currentLng, currentRadius);
}

function performSafetyCheck() {
  const btn = document.getElementById("btnCheckSafetyHero");
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = `<span class="spinner-border spinner-border-sm me-1"></span> Locating...`;
  }

  if (!navigator.geolocation) {
    alert("Geolocation unavailable. Select a location manually.");
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = `<i class="bi bi-geo-alt-fill me-1 text-danger"></i> Check My Location (GPS)`;
    }
    return;
  }

  navigator.geolocation.getCurrentPosition(
    (pos) => {
      selectedLocation = true;
      currentLat = pos.coords.latitude;
      currentLng = pos.coords.longitude;
      document.getElementById("displayCoords").textContent = `${currentLat.toFixed(5)}° N, ${currentLng.toFixed(5)}° E (Browser GPS)`;
      updateMapPosition(currentLat, currentLng);
      performSafetyEvaluation(currentLat, currentLng, currentRadius);
      if (btn) {
        btn.disabled = false;
        btn.innerHTML = `<i class="bi bi-geo-alt-fill me-1 text-danger"></i> Check My Location (GPS)`;
      }
    },
    (err) => {
      alert(`Location access notice: ${err.message}. Select a point on the map or enter route coordinates.`);
      if (btn) {
        btn.disabled = false;
        btn.innerHTML = `<i class="bi bi-geo-alt-fill me-1 text-danger"></i> Check My Location (GPS)`;
      }
      },
    { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 }
  );
}

let locationAssessmentRequest = 0;
async function performSafetyEvaluation(lat, lng, radius) {
  if (!selectedLocation) return;
  const requestId = ++locationAssessmentRequest;
  renderLocationGauge(null, "Assessing selected location…");
  try {
    const res = await fetch("/api/check-safety", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        latitude: lat,
        longitude: lng,
        radius_km: radius,
        datetime: new Date().toISOString(),
        assessment_period: document.getElementById("locationAssessmentPeriod")?.value || "auto"
      })
    });

    const data = await res.json();
    if (requestId !== locationAssessmentRequest) return;
    if (res.ok && data.success) {
      rawIncidents = data.nearby_incidents || [];
      renderSafetyMetrics(data);
      renderMapIncidentPins(rawIncidents);
      renderIncidentsTable(rawIncidents);
    } else {
      renderLocationGauge(null, "Assessment request failed. Try again.");
    }
  } catch (err) {
    if (requestId === locationAssessmentRequest) renderLocationGauge(null, "Assessment request failed. Try again.");
    console.error("Safety check error:", err);
  }
}

function v2Percent(value) {
  return Number.isFinite(value) && value >= 0 && value <= 100 ? `${value.toFixed(1)}%` : "—";
}
function v2Score(value) {
  return Number.isFinite(value) && value >= 0 && value <= 100 ? value.toFixed(1) : "—";
}
function populationLocationText(p) {
  const sample = p?.location_sample;
  if (!sample || !Number.isFinite(sample.estimated_people_valid_cells)) return "WorldPop 2025: neighbourhood data unavailable.";
  return `WorldPop 2025: ${sample.estimated_people_valid_cells.toFixed(1)} estimated residents in valid cells (${sample.valid_pixels}/25). ${sample.eligible_for_proxy ? "Eligible for capped settlement proxy." : "Partial coverage; not used in scoring."} Not live footfall.`;
}
function illuminationLocationText(p) {
  const sample = p?.location_sample;
  if (!sample || !Number.isFinite(sample.radiance)) return "VIIRS 2024: area radiance unavailable.";
  const count = Number.isInteger(sample.cloud_free_count) ? sample.cloud_free_count : "unknown";
  return `VIIRS 2024: ${sample.radiance.toFixed(2)} nW/cm²/sr · ${count} cloud-free observations. ${sample.eligible_for_proxy ? "Eligible for capped night proxy, subject to mapped tags." : "Insufficient observations; not used in scoring."} Annual area brightness, not street lighting.`;
}
function renderLocationGauge(info, message) {
  const v2 = info?.context_v2;
  const value = v2?.status === "mapped_evidence" ? v2.infrastructure_deficit : null;
  const valid = v2Score(value) !== "—";
  const count = v2?.dimensions_detected;
  const hasDims = Number.isInteger(count) && count >= 0 && count <= 6 && v2?.status !== "unavailable";
  const score = valid ? v2Score(value) : "—";
  const text = message || (!v2 || v2.status === "unavailable"
    ? (info?.reason === "outside_context_coverage" ? "Outside regional map snapshot" : "V2 assessment unavailable")
    : valid
      ? `${count}/6 mapped dimensions · ${info.period === "night" ? "Night" : "Day"} scenario`
      : hasDims
        ? `Insufficient Evidence (${count}/6 dimensions detected; need at least 3 to publish index)`
        : "Select GPS or a point on the map");
  const scoreEl = document.getElementById("gaugeScoreText");
  scoreEl.textContent = score;
  scoreEl.style.color = "";
  const progress = document.getElementById("gaugeProgressCircle");
  progress.style.strokeDashoffset = 471.24 * (1 - (valid ? value / 100 : 0));
  progress.style.stroke = valid ? "#6366f1" : "#64748b";
  const badge = document.getElementById("riskLevelBadge");
  badge.textContent = valid ? "V2.2 · MAPPED EVIDENCE" : (hasDims ? "INSUFFICIENT EVIDENCE" : "V2.2 · CONTEXT EVIDENCE");
  badge.className = valid ? "badge bg-primary" : "badge bg-secondary";
  document.getElementById("riskLevelDescriptor").textContent = text;
  document.getElementById("highRiskWarning").classList.add("d-none");
  document.getElementById("statNearbyCount").textContent = hasDims ? `${count}/6` : "—";
  const evidence = k => hasDims ? v2Percent(v2.dimension_strength_pct?.[k]) : "—";
  document.getElementById("statNearestDist").textContent = evidence("lighting");
  document.getElementById("statHighSevCount").textContent = evidence("emergency");
  document.getElementById("statAvgSev").textContent = evidence("activity");
  const setEl = document.getElementById("statSettlement"); if (setEl) setEl.textContent = evidence("settlement");
  const trnEl = document.getElementById("statTransport"); if (trnEl) trnEl.textContent = evidence("transport");
  const pedEl = document.getElementById("statPedestrian"); if (pedEl) pedEl.textContent = evidence("pedestrian");
  document.getElementById("timePeriodBadge").textContent = info?.scenario_time_ist ? `${info.period === "night" ? "Night" : "Day"} (${info.scenario_time_ist} IST)` : "—";
  document.getElementById("recommendationsList").textContent = "V2 uses distance-sensitive mapped support and scenario weights. Percentages are indicator strengths, not verified conditions. Missing OSM tags do not imply danger. In an emergency call 112. " + populationLocationText(v2?.population_context) + " " + illuminationLocationText(v2?.illumination_context);
  const toast = document.getElementById("mapToastBadge");
  if (toast) { toast.textContent = valid ? `${score}/100 infrastructure deficit (V2)` : (hasDims ? "Insufficient evidence (<3 dims)" : "Selected location"); toast.className = "badge bg-secondary"; }
}

function renderSafetyMetrics(data) {
  renderLocationGauge(data.location_context);
}

function renderIncidentsTable(incidents) {
  const tableBody = document.getElementById("nearbyIncidentsTableBody");
  const countBadge = document.getElementById("tableRecordCountBadge");
  countBadge.textContent = `${incidents.length} Incidents in Radius`;

  if (!incidents || incidents.length === 0) {
    tableBody.innerHTML = `<tr><td colspan="5" class="text-center py-4 text-muted"><i class="bi bi-check-circle text-success me-1"></i>No validated incident data available for this location.</td></tr>`;
    return;
  }

  tableBody.innerHTML = incidents.slice(0, 15).map(inc => {
    let sevBadge = "bg-success";
    let sevLabel = "Low";
    if (inc.severity === 2) { sevBadge = "bg-info text-dark"; sevLabel = "Moderate"; }
    else if (inc.severity === 3) { sevBadge = "bg-warning text-dark"; sevLabel = "High"; }
    else if (inc.severity >= 4) { sevBadge = "bg-danger"; sevLabel = "Critical"; }

    return `
      <tr>
        <td><strong>${escapeHTML(inc.type)}</strong></td>
        <td><span class="badge ${sevBadge}">Level ${inc.severity} (${sevLabel})</span></td>
        <td><span class="text-primary fw-semibold">${inc.distance_km} km</span></td>
        <td class="text-muted">${escapeHTML(inc.date)} <small>${escapeHTML(inc.time)}</small></td>
        <td class="text-muted">${escapeHTML(inc.description || 'Public safety report')}</td>
      </tr>
    `;
  }).join("");
}

/* -------------------------------------------------------------
 * 3. CITIZEN INCIDENT REPORTING
 * ------------------------------------------------------------- */
function initReportFormFields() {
  const now = new Date();
  document.getElementById("reportDate").value = now.toISOString().split("T")[0];
  document.getElementById("reportTime").value = now.toTimeString().split(" ")[0].slice(0, 5);
  if (!selectedLocation) return;
  document.getElementById("reportLat").value = currentLat.toFixed(6);
  document.getElementById("reportLng").value = currentLng.toFixed(6);
}

function fillReportFromCurrentCoords() {
  if (!selectedLocation) return;
  document.getElementById("reportLat").value = currentLat.toFixed(6);
  document.getElementById("reportLng").value = currentLng.toFixed(6);
}

function updateSeverityLabel(val) {
  const mapLabel = { "1": "Level 1 (Low)", "2": "Level 2 (Moderate)", "3": "Level 3 (High)", "4": "Level 4 (Critical)" };
  document.getElementById("severityLabel").textContent = mapLabel[val] || `Level ${val}`;
}

document.getElementById("incidentForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const submitBtn = document.getElementById("btnSubmitReport");
  const successAlert = document.getElementById("reportSuccessAlert");
  const errorAlert = document.getElementById("reportErrorAlert");

  successAlert.classList.add("d-none");
  errorAlert.classList.add("d-none");
  submitBtn.disabled = true;

  const payload = {
    incident_type: document.getElementById("incidentType").value,
    severity: parseInt(document.getElementById("severityRange").value, 10),
    latitude: parseFloat(document.getElementById("reportLat").value),
    longitude: parseFloat(document.getElementById("reportLng").value),
    date: document.getElementById("reportDate").value,
    time: document.getElementById("reportTime").value + ":00",
    description: document.getElementById("reportDesc").value.trim()
  };

  try {
    const res = await fetch("/api/incidents/report", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    const data = await res.json();
    if (data.success) {
      successAlert.innerHTML = `<i class="bi bi-check-circle-fill me-1"></i> ${escapeHTML(data.message)} (Report ID: <strong>#${Number(data.report_id)}</strong>)`;
      successAlert.classList.remove("d-none");
      document.getElementById("reportDesc").value = "";

    } else {
      errorAlert.textContent = data.error || "Submission failed.";
      errorAlert.classList.remove("d-none");
    }
  } catch (err) {
    errorAlert.textContent = "Network error. Please try again.";
    errorAlert.classList.remove("d-none");
  } finally {
    submitBtn.disabled = false;
  }
});

/* -------------------------------------------------------------
 * 4. TRUSTED CONTACTS MANAGEMENT
 * ------------------------------------------------------------- */
async function loadContacts() {
  const grid = document.getElementById("contactsGrid");
  try {
    const res = await fetch("/api/trusted-contacts");
    const data = await res.json();

    if (data.success && data.contacts && data.contacts.length > 0) {
      grid.innerHTML = data.contacts.map(c => {
        const isEmail = c.contact.includes("@");
        const actionHref = isEmail ? `mailto:${escapeHTML(c.contact)}` : `tel:${escapeHTML(c.contact)}`;
        return `
          <div class="col-md-6 col-lg-4">
            <div class="p-3 rounded-4 h-100 position-relative" style="background: rgba(255,255,255,0.03); border: 1px solid rgba(255,255,255,0.08); transition: all 0.2s ease;">
              <div class="d-flex justify-content-between align-items-start mb-2">
                <div>
                  <h6 class="fw-bold mb-0 text-white">${escapeHTML(c.name)}</h6>
                  <span class="badge bg-primary-subtle text-primary border border-primary-subtle mt-1 rounded-pill" style="font-size:0.75rem;">${escapeHTML(c.relationship)}</span>
                </div>
                <button class="btn btn-outline-danger btn-sm p-1 rounded-circle" onclick="deleteContact(${Number(c.contact_id)})" title="Delete">
                  <i class="bi bi-trash"></i>
                </button>
              </div>
              <div class="small text-secondary font-monospace mb-3">${escapeHTML(c.contact)}</div>
              <div class="d-flex gap-2">
                <a href="${actionHref}" class="btn btn-outline-primary btn-sm flex-fill rounded-pill fw-semibold">${isEmail ? '<i class="bi bi-envelope-fill me-1"></i>Email' : '<i class="bi bi-telephone-fill me-1"></i>Call'}</a>
                <button class="btn btn-outline-danger btn-sm rounded-pill px-3" onclick="triggerEmergencySOS()" title="Trigger SOS Alert"><i class="bi bi-bell-fill"></i></button>
              </div>
            </div>
          </div>
        `;
      }).join("");
    } else {
      grid.innerHTML = `
        <div class="col-12 text-center py-4 text-muted">
          No trusted contacts added yet. Add family or friends to receive your location during SOS.
        </div>
      `;
    }
  } catch (e) {
    grid.innerHTML = `<div class="col-12 text-center py-3 text-muted">Sign in to view and manage your emergency contacts.</div>`;
  }
}

document.getElementById("addContactForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const name = document.getElementById("contactName").value.trim();
  const contact = document.getElementById("contactDetail").value.trim();
  const relationship = document.getElementById("contactRel").value;

  try {
    const res = await fetch("/api/trusted-contacts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, contact, relationship })
    });
    const data = await res.json();
    if (data.success) {
      const modalEl = document.getElementById("addContactModal");
      const instance = bootstrap.Modal.getInstance(modalEl);
      if (instance) instance.hide();
      document.getElementById("addContactForm").reset();
      loadContacts();
    } else {
      alert(data.error || "Failed to add contact.");
    }
  } catch (err) {
    alert("Network error.");
  }
});

async function deleteContact(id, name) {
  if (!confirm(`Remove this contact from your trusted emergency contacts?`)) return;
  try {
    const res = await fetch(`/api/trusted-contacts/${id}`, { method: "DELETE" });
    const data = await res.json();
    if (data.success) loadContacts();
  } catch (e) {
    alert("Network error.");
  }
}

/* -------------------------------------------------------------
 * 5. ADMIN ANALYTICS & MACHINE LEARNING EVALUATION
 * ------------------------------------------------------------- */
let analyticsLoading = false;
function showPublicCounts(id, summary) {
  const container = document.getElementById(id);
  container.replaceChildren();
  if (summary.status !== "available") { container.textContent = "Dataset not available."; return; }
  const entries = Object.entries(summary.categories).sort((a,b) => b[1]-a[1]);
  if (!entries.length) { container.textContent = "No mapped records in this snapshot."; return; }
  const maximum = Math.max(1, ...entries.map(e=>e[1]));
  for (const [category,count] of entries) {
    const row = document.createElement("div"); row.className = "mb-2";
    const label = document.createElement("div"); label.className = "small d-flex justify-content-between gap-2";
    const name = document.createElement("span"); name.textContent = category.replaceAll("_", " ");
    const number = document.createElement("strong"); number.textContent = count.toLocaleString();
    label.append(name, number); row.append(label);
    const progress = document.createElement("progress"); progress.max = maximum; progress.value = count; progress.className = "w-100";
    progress.setAttribute("aria-label", name.textContent); row.append(progress); container.append(row);
  }
}
async function loadPublicAnalytics() {
  if (analyticsLoading) return;
  analyticsLoading = true;
  const status = document.getElementById("publicAnalyticsStatus");
  status.textContent = "Loading local dataset summaries…";
  try {
    const response = await fetch("/api/public-analytics");
    if (!response.ok) throw Error("Analytics request failed");
    const data = await response.json();
    if (!data.success) throw Error("Analytics unavailable");
    for (const [key,totalId,chartId] of [["infrastructure","publicInfrastructureTotal","publicInfrastructureChart"],["route_context","publicContextTotal","publicContextChart"]]) {
      const summary = data[key];
      document.getElementById(totalId).textContent = summary.total == null ? "—" : summary.total.toLocaleString();
      showPublicCounts(chartId, summary);
    }
    const benchmark = data.benchmark;
    const tbody = document.getElementById("publicMLTable"); tbody.replaceChildren();
    for (const model of benchmark.models) {
      const tr = document.createElement("tr");
      for (const value of [model.algorithm, ...[model.accuracy, model.precision, model.recall, model.f1_score].map(v=>(100*v).toFixed(2)+"%")]) {
        const td = document.createElement("td"); td.textContent = value; tr.append(td);
      }
      tbody.append(tr);
    }
    document.getElementById("publicMLStatus").textContent = benchmark.models.length ? "Archived synthetic benchmark — research only" : "No archived benchmark available.";
    status.textContent = "Local dataset summaries loaded.";
  } catch (e) {
    status.textContent = "Could not load analytics. Reopen this tab to retry.";
  } finally { analyticsLoading = false; }
}

/* -------------------------------------------------------------
 * 6. AI SAFE ROUTE & SAFE HAVENS NAVIGATION ENGINE
 * ------------------------------------------------------------- */
function syncOriginWithCurrent() {
  if (!selectedLocation) { alert("Choose a point or use GPS first."); return; }
  document.getElementById("routeOriginInput").value = `${currentLat.toFixed(5)}, ${currentLng.toFixed(5)}`;
  computeSafeRoutes();
}

function setRouteDestination(lat, lng, name) {
  document.getElementById("routeDestInput").value = `${lat.toFixed(5)}, ${lng.toFixed(5)}`;
  computeSafeRoutes();
}

function enableMapPickDestination() {
  pickDestinationMode = true;
  unifiedMap.getContainer().style.cursor = "crosshair";
  alert("Click anywhere on the map above to select your target destination.");
  document.getElementById("safety-map-section").scrollIntoView({ behavior: "smooth" });
}

let routeAssessmentRequest = 0;
async function computeSafeRoutes() {
  const requestId = ++routeAssessmentRequest;
  const originStr = document.getElementById("routeOriginInput").value.trim();
  const destStr = document.getElementById("routeDestInput").value.trim();
  const btn = document.getElementById("btnComputeRoutes");
  const container = document.getElementById("routeCardsRow");

  const period = document.getElementById("assessmentPeriod")?.value || "auto";
  const engine = document.getElementById("routingEngine")?.value || "provider";
  const travelMode = document.getElementById("travelMode")?.value || "driving";
  routeLayerGroup.clearLayers();
  currentCalculatedRoutes = [];
  container.textContent = "Calculating route alternatives…";
  routePolylines.clear();
  setRouteMapStatus("Calculating route alternatives…");
  if (btn) { btn.disabled = false; btn.innerHTML = '<i class="bi bi-signpost-split me-1"></i> Find Routes'; }
  let originCoords, destCoords;
  try { originCoords = await resolvePlace(originStr); destCoords = await resolvePlace(destStr); }
  catch (err) { if (requestId === routeAssessmentRequest) { container.textContent = err.message; setRouteMapStatus(err.message); } return; }
  if (requestId !== routeAssessmentRequest) return;

  if (originCoords.length !== 2 || destCoords.length !== 2 || !originCoords.every(Number.isFinite) || !destCoords.every(Number.isFinite)) {
    container.textContent = "Please provide valid coordinates for both origin and destination.";
    return;
  }

  if (![originCoords, destCoords].every(p => inChennai(...p))) {
    container.textContent = "Route planner coverage is Chennai region only.";
    setRouteMapStatus(container.textContent);
    return;
  }
  routeLayerGroup.clearLayers();
  currentCalculatedRoutes = [];
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = `<span class="spinner-border spinner-border-sm me-1"></span> Calculating...`;
  }

  try {
    const res = await fetch("/api/routes/safe-route", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        origin: originCoords,
        destination: destCoords,
        assessment_period: period,
        routing_engine: engine,
        travel_mode: engine === "offline_research" ? travelMode : "driving"
      })
    });

    let data;
    try { data = await res.json(); } catch (_) { throw Error(`Routing API returned HTTP ${res.status} without JSON.`); }
    if (requestId !== routeAssessmentRequest) return;
    if (res.ok && data.success && Array.isArray(data.routes)) {
      const validRoutes = data.routes.filter(validRouteGeometry);
      if (!validRoutes.length) { container.textContent = "Routing API returned no valid road geometry."; setRouteMapStatus(container.textContent); return; }
      currentCalculatedRoutes = validRoutes;
      // Draw geometry first. Card rendering errors must not suppress map paths.
      try { drawRoutesOnMap(validRoutes, originCoords, destCoords); }
      catch (err) { console.error("Route map rendering error", err); setRouteMapStatus(`Map rendering failed: ${err.message}`); }
      try { renderRouteAlternatives(validRoutes, validRoutes.length === data.routes.length ? data.comparison_v2 : null, data.research_context); }
      catch (err) { console.error("Route card rendering error", err); container.textContent = `Road geometry received, but route details failed to render: ${err.message}`; }
    } else {
      container.textContent = data.error || `Routing request failed (HTTP ${res.status}).`;
      setRouteMapStatus(container.textContent);
    }
  } catch (err) {
    console.error("Safe route calculation error:", err);
    if (requestId === routeAssessmentRequest) { container.textContent = `Route request failed: ${err.message}`; setRouteMapStatus(container.textContent); }
  } finally {
    if (btn && requestId === routeAssessmentRequest) {
      btn.disabled = false;
      btn.innerHTML = `<i class="bi bi-signpost-split me-1"></i> Find Routes`;
    }
  }
}

let simMarker = null;
let simInterval = null;

function infrastructureSummary(info) {
  if (!info || info.status !== 'mapped_records') return '<p class="small text-secondary">Route infrastructure data unavailable.</p>';
  const c = info.counts || {};
  const number = v => Number.isFinite(v) ? String(v) : 'Unknown';
  return `<div class="small text-secondary mb-3"><strong class="text-white">Mapped infrastructure along route</strong><br>
    Street lamps (50 m): ${number(c.street_lamps)} · ${number(info.lamp_records_per_km)} records/km<br>
    Police (1 km): ${number(c.police_stations)} · Hospitals: ${number(c.hospitals)} · Clinics: ${number(c.clinics)} · Fire stations: ${number(c.fire_stations)}<br>
    Bus stops (250 m): ${number(c.bus_stops)} · Railway stations: ${number(c.railway_stations)}<br>
    Nearest mapped police within corridor: ${Number.isFinite(info.nearest_m?.police_stations) ? number(info.nearest_m.police_stations) + " m" : "Not mapped within corridor"}; hospital: ${Number.isFinite(info.nearest_m?.hospitals) ? number(info.nearest_m.hospitals) + " m" : "Not mapped within corridor"}<br>
    Approximate straight-line distances to path, not access or detour distances. Zero means no mapped records found, not absence. Lighting operation and safety are unverified.</div>`;
}

function comparisonNotice(comparison) {
  const reasons = {
    no_alternative_returned: "Only one road route returned. No comparative preference is possible.",
    some_routes_have_limited_evidence: "Mapped support is not sufficient across all alternatives for a fair comparison.",
    different_snapshot_or_scenario: "The alternatives do not share the same map snapshot and scenario.",
    different_illumination_coverage: "VIIRS observation coverage differs across routes; no fair preference assigned.",
    different_population_coverage: "Population data coverage differs across alternatives; no fair preference assigned.",
    different_positive_indicator_coverage: "The alternatives have substantially different positive-indicator coverage.",
    no_alternative_within_25_percent_extra_time: "No other comparable route is within the 25% extra-time limit.",
    utility_difference_below_5_points: "No clear infrastructure or balanced preference: utility difference below 5 points."
  };
  if (!comparison) return "V2 route comparison unavailable. No preference assigned.";
  if (comparison.status === "compared") return "V2 comparison complete. Preferences apply only to returned driving alternatives, not verified safety.";
  return reasons[comparison.reason] || "No comparable V2 route preference available.";
}
function routeLabels(id, comparison) {
  const labels = [];
  if (comparison?.fastest_route_id === id) labels.push("Fastest returned route");
  if (comparison?.status === "compared") {
    if (comparison.infrastructure_preferred_route_id === id) labels.push("Infrastructure-preferred");
    if (comparison.balanced_route_id === id) labels.push("Balanced preference");
  }
  return labels.length ? labels : ["Route option"];
}
function contextSummary(info, candidate) {
  const v = info?.context_v2;
  if (!v || v.status === "unavailable") return '<p class="small text-secondary">V2 infrastructure assessment unavailable for this route or dataset coverage.</p>';
  const valid = v.status === "mapped_evidence";
  const dims = { lighting: 'Lighting (mapped features / capped annual area radiance at night)', activity: 'Public establishment evidence', settlement: 'Settlement (buildings / capped residential population proxy)', emergency: 'Emergency facilities', transport: 'Transit stops', pedestrian: 'Pedestrian infrastructure' };
  const numeric = n => Number.isFinite(n) ? n.toFixed(1) : '—';
  return `<div class="small border rounded p-2 mb-3 text-secondary">
    <strong class="text-white">V2 experimental infrastructure assessment</strong><br>
    <strong class="fs-5 text-white">${valid ? v2Score(v.infrastructure_deficit) : '—'}/100</strong> infrastructure deficit · ${info.period === 'night' ? 'Night' : 'Day'} · ${escapeHTML(String(info.scenario_time_ist || ''))} IST<br>
    Weighted support: ${valid ? v2Score(v.index) : '—'}/100 · ${Number.isInteger(v.dimensions_detected) ? v.dimensions_detected : '—'}/6 dimensions<br>
    ${Object.entries(dims).map(([k,label]) => `${label}: ${v2Percent(v.dimension_strength_pct?.[k])} (weight ${v2Percent(v.weights?.[k])})`).join('<br>')}<br>
    Positive-indicator coverage: ${v2Percent(v.positive_indicator_coverage_pct)}<br>
    WorldPop 2025: ${numeric(v.population_context?.mean_neighbourhood_people_valid_cells)} estimated residents per sampled neighbourhood (mean of valid-cell counts, not total route population). Proxy-eligible coverage: ${v2Percent(v.population_context?.proxy_eligible_coverage_pct)}<br>
    VIIRS 2024: ${numeric(v.illumination_context?.mean_radiance)} nW/cm²/sr mean eligible area radiance; proxy-eligible coverage: ${v2Percent(v.illumination_context?.proxy_eligible_coverage_pct)}. Night only; not street illumination.<br>
    Low-support tail (10th percentile): ${valid ? v2Score(v.low_tail_support_index) : '—'}/100<br>
    Longest sampled stretch with fewer than two positive dimensions: ${numeric(v.longest_sparse_support_m)} m<br>
    ${candidate ? `Extra time vs fastest: ${v2Percent(candidate.extra_time_pct) === '—' ? numeric(candidate.extra_time_pct) + '%' : v2Percent(candidate.extra_time_pct)} · ${candidate.within_detour_limit ? 'Within' : 'Outside'} 25% limit<br>Infrastructure utility: ${numeric(candidate.infrastructure_utility)} · Balanced utility: ${numeric(candidate.balanced_utility)}<br>` : ''}
    <p class="mb-0 mt-2">Inspect Path: blue = at least two positive dimensions, amber = one, grey = none. These are mapped support indicators, not danger levels. Missing features, opening hours and operating conditions are not verified.</p>
  </div>`;
}
function researchNotice(info) {
  if (!info) return '';
  const mode = info.travel_mode ? ` Mode: ${escapeHTML(info.travel_mode)}.` : '';
  return `<div class="col-12 small border rounded p-2 text-secondary" role="status"><strong>Offline V3 research preview — not for navigation.</strong>${mode} Assumed speeds, incomplete legal restrictions and no verified safety. Road-node snap: origin ${Number.isFinite(info.origin_snap_m) ? info.origin_snap_m.toFixed(1) : '—'} m; destination ${Number.isFinite(info.destination_snap_m) ? info.destination_snap_m.toFixed(1) : '—'} m. No door-to-door connectors. ${info.grid_limited ? 'Environmental grid unavailable; baseline route only.' : 'Environmental weighting and diverse alternatives attempted.'}</div>`;
}
function modeBreakdownSummary(mb) {
  if (!mb) return '';
  return `<div class="small text-secondary mb-2 border-top pt-2"><strong class="text-white">Mode road/path breakdown (OSM tags):</strong> Footways/paths: ${v2Percent(mb.footway_pedestrian_pct)} · Sidewalk-tagged: ${v2Percent(mb.sidewalk_tagged_pct)} · Steps: ${v2Percent(mb.steps_pct)} · Cycleways: ${v2Percent(mb.cycleway_pct)} · Residential/living: ${v2Percent(mb.residential_living_pct)} · Major roads: ${v2Percent(mb.major_road_pct)} · Lit-tagged: ${v2Percent(mb.lit_tagged_pct)}</div>`;
}
function renderRouteAlternatives(routes, comparison, research) {
  const container = document.getElementById("routeCardsRow");
  const candidates = Array.isArray(comparison?.candidates) ? comparison.candidates : [];
  container.innerHTML = researchNotice(research) + `<div class="col-12 small text-secondary" role="status">${escapeHTML(comparisonNotice(comparison))}</div>` + routes.map((r, idx) => {
    const candidate = candidates.find(c => c.route_id === r.route_id);
    const labels = routeLabels(r.route_id, comparison);
    const v = r.context_assessment?.context_v2;
    const swatch = r.line_style?.color || "#2563eb";
    return `<div class="col-md-6"><div class="p-3 h-100 border rounded d-flex flex-column justify-content-between">
      <div><div class="mb-2"><span class="legend-color-dot" style="background:${escapeHTML(swatch)};"></span>${labels.map(label => `<span class="badge bg-secondary me-1 mb-1">${escapeHTML(label)}</span>`).join('')}
      <h6 class="fw-bold mb-0 text-white">${escapeHTML(r.name)}</h6><small class="text-secondary">${r.routing_engine === "offline_research" ? `Offline V3 (${escapeHTML(r.travel_mode || 'car (assumed)')}) — assumed time` : "Road-network driving route"}</small>${r.routing_engine === "offline_research" ? `<div class="small text-secondary">Shared length with fastest: ${v2Percent(r.shared_length_with_fastest_pct)}</div>` : ""}</div>
      <div class="row g-2 text-center my-3 py-2 rounded-3 border">
        <div class="col-4"><span class="small text-secondary d-block">Distance</span><strong>${escapeHTML(String(r.distance_km))} km</strong></div>
        <div class="col-4"><span class="small text-secondary d-block">${r.routing_engine === "offline_research" ? "Assumed time" : "Travel time"}</span><strong>${escapeHTML(String(r.duration_minutes))} min</strong></div>
        <div class="col-4"><span class="small text-secondary d-block">Mapped coverage</span><strong>${v2Percent(v?.positive_indicator_coverage_pct)}</strong></div>
      </div></div>
      ${modeBreakdownSummary(r.mode_breakdown)}
      ${infrastructureSummary(r.infrastructure)}
      ${contextSummary(r.context_assessment, candidate)}
      <div class="pt-2 border-top"><button type="button" class="btn btn-sm btn-outline-light rounded-pill px-3" data-route-inspect="${idx}" data-route-id="${escapeHTML(r.route_id)}">Inspect Path</button></div>
    </div></div>`;
  }).join("");
  container.querySelectorAll('[data-route-inspect]').forEach(button => {
    button.addEventListener('click', () => { const r = routes[Number(button.dataset.routeInspect)]; if (r) highlightRouteOnMap(r.route_id); });
  });
}

function validRouteGeometry(route) {
  return Array.isArray(route?.waypoints) && route.waypoints.length >= 2 && route.waypoints.length <= 50000 && route.waypoints.every(p => Array.isArray(p) && p.length === 2 && p.every(Number.isFinite) && Math.abs(p[0]) <= 90 && Math.abs(p[1]) <= 180);
}
function drawRoutesOnMap(routes, origin, destination) {
  routeLayerGroup.clearLayers();
  routePolylines.clear();
  revealRouteLayer();
  unifiedMap.stop();
  unifiedMap.invalidateSize();

  const allLatlngs = [];

  // Draw valid road geometry; colors distinguish alternatives, not safety.
  routes.filter(validRouteGeometry).slice().reverse().forEach(r => {
    const latlngs = r.waypoints.map(pt => [pt[0], pt[1]]);
    allLatlngs.push(...latlngs);

    const poly = L.polyline(latlngs, {
      color: r.line_style?.color || "#2563eb",
      weight: Math.max(5, r.line_style?.weight || 5),
      opacity: 0.95,
      dashArray: r.line_style?.dashArray || null
    }).addTo(routeLayerGroup);

    routePolylines.set(r.route_id, poly);
    poly.bindPopup(`
      <div style="min-width: 180px;">
        <strong class="text-white">${escapeHTML(r.name)}</strong><br>
        <span class="badge bg-secondary mb-1">Route option</span><br>
        <small class="text-secondary">Distance: <strong>${escapeHTML(String(r.distance_km))} km</strong> (${escapeHTML(String(r.duration_minutes))} min (${escapeHTML(String(r.travel_mode))}))</small><br>
        <div class="mt-1 small text-secondary fw-bold">
          ${r.routing_engine === "offline_research" ? "Offline research path; not for navigation." : "Mapped infrastructure comparison; not a safety rating."}
        </div>
      </div>
    `);
  });

  // Origin Marker
  const startIcon = L.divIcon({
    html: '<div style="background:#6366f1; color:white; width:30px; height:30px; border-radius:50%; display:flex; align-items:center; justify-content:center; font-weight:bold; border:2px solid white; box-shadow:0 0 15px rgba(99,102,241,0.8);"><i class="bi bi-geo-alt-fill"></i></div>',
    iconSize: [30, 30],
    iconAnchor: [15, 30]
  });
  L.marker(origin, { icon: startIcon }).addTo(routeLayerGroup).bindPopup("<strong class='text-white'>Start Origin Point</strong>").openPopup();

  // Destination Marker
  const endIcon = L.divIcon({
    html: '<div style="background:#10b981; color:white; width:30px; height:30px; border-radius:50%; display:flex; align-items:center; justify-content:center; font-weight:bold; border:2px solid white; box-shadow:0 0 15px rgba(16,185,129,0.9);"><i class="bi bi-flag-fill"></i></div>',
    iconSize: [30, 30],
    iconAnchor: [15, 30]
  });
  L.marker(destination, { icon: endIcon }).addTo(routeLayerGroup).bindPopup("<strong class='text-white'>Destination</strong>");

  // Fit bounds to show route
  if (allLatlngs.length > 0) {
    unifiedMap.fitBounds(L.latLngBounds(allLatlngs), { padding: [50, 50], maxZoom: 17 });
    setRouteMapStatus(`${routePolylines.size} road route(s) drawn. Use Inspect Path to highlight an alternative.`);
  }
}

let routeEvidenceLayer = null;
function drawEvidenceSamples(assessment) {
  if (!routeEvidenceLayer) routeEvidenceLayer = L.layerGroup();
  routeEvidenceLayer.clearLayers();
  if (!routeLayerGroup.hasLayer(routeEvidenceLayer)) routeEvidenceLayer.addTo(routeLayerGroup);
  const samples = Array.isArray(assessment?.samples) ? assessment.samples : [];
  for (const sample of samples.slice(0,1500)) {
    if (!Number.isFinite(sample.latitude) || !Number.isFinite(sample.longitude) || Math.abs(sample.latitude)>90 || Math.abs(sample.longitude)>180) continue;
    const count = sample.v2_positive_dimensions;
    const measured = Number.isInteger(count) && count >= 0 && count <= 6;
    const color = measured && count >= 2 ? '#2563eb' : measured && count === 1 ? '#d97706' : '#94a3b8';
    const popup = document.createElement('div');
    popup.textContent = measured ? `V2 mapped support: ${v2Score(sample.v2_support_index)}/100 · ${count}/6 positive dimensions. Not a safety rating.` : 'V2 sample assessment unavailable.';
    L.circleMarker([sample.latitude,sample.longitude],{radius:4,color,fillColor:color,fillOpacity:.9,weight:1}).bindPopup(popup).addTo(routeEvidenceLayer);
  }
}

function highlightRouteOnMap(routeId) {
  const route = currentCalculatedRoutes.find(r => r.route_id === routeId);
  if (!route) return;

  revealRouteLayer();
  unifiedMap.stop();
  for (const [id, poly] of routePolylines) {
    poly.setStyle({weight:id === routeId ? 8 : 4,opacity:id === routeId ? 1 : 0.55});
    if (id === routeId) poly.bringToFront();
  }
  drawEvidenceSamples(route.context_assessment);
  document.querySelectorAll?.('[data-route-inspect]')?.forEach(btn => {
    const active = btn.dataset.routeId === routeId;
    btn.classList.toggle('btn-primary', active);
    btn.classList.toggle('btn-outline-light', !active);
    btn.textContent = active ? 'Inspecting Path' : 'Inspect Path';
  });
  const count = Array.isArray(route.context_assessment?.samples) ? route.context_assessment.samples.length : 0;
  setRouteMapStatus(`Inspecting ${route.name} (${count} sampled segment points plotted).`);
  const latlngs = route.waypoints.map(pt => [pt[0], pt[1]]);
  unifiedMap.fitBounds(L.latLngBounds(latlngs), { padding: [60, 60] });
  document.getElementById("safety-map-section").scrollIntoView({ behavior: "smooth" });
}

/**
 * Interactive Safe Walk Simulation along Waypoints
 */
function simulateSafeWalk(routeId) {
  const route = currentCalculatedRoutes.find(r => r.route_id === routeId);
  if (!route || !route.waypoints || route.waypoints.length === 0) return;

  // Scroll smoothly to map
  document.getElementById("safety-map-section").scrollIntoView({ behavior: "smooth" });

  if (simInterval) clearInterval(simInterval);
  if (simMarker) unifiedMap.removeLayer(simMarker);

  const waypoints = route.waypoints;
  let stepIndex = 0;

  const walkerIcon = L.divIcon({
    className: "sim-walker-icon",
    html: '<i class="bi bi-person-walking"></i>',
    iconSize: [32, 32],
    iconAnchor: [16, 16]
  });

  simMarker = L.marker([waypoints[0][0], waypoints[0][1]], { icon: walkerIcon }).addTo(unifiedMap);
  simMarker.bindPopup("<strong>Simulated road journey</strong><br>Route preview only.").openPopup();

  const toast = document.getElementById("unifiedMapToast");
  const coordsLabel = document.getElementById("mapToastCoords");
  const badgeLabel = document.getElementById("mapToastBadge");
  toast.classList.remove("d-none");

  simInterval = setInterval(() => {
    stepIndex++;
    if (stepIndex >= waypoints.length) {
      clearInterval(simInterval);
      simMarker.bindPopup("<strong class='text-success'>Route preview complete</strong><br>No actual travel verified.").openPopup();
      coordsLabel.textContent = "Preview destination";
      badgeLabel.className = "badge bg-success";
      badgeLabel.textContent = "PREVIEW COMPLETE";
      return;
    }

    const currentPt = waypoints[stepIndex];
    simMarker.setLatLng([currentPt[0], currentPt[1]]);
    coordsLabel.textContent = `Preview: ${currentPt[0].toFixed(4)}, ${currentPt[1].toFixed(4)} (${stepIndex + 1}/${waypoints.length})`;
    badgeLabel.className = "badge bg-primary";
    badgeLabel.textContent = "ROUTE PREVIEW";
  }, 450);
}

let facilityLayer = null;
let facilityRequest = 0;
function resetFacilities() {
  facilityRequest++;
  if (facilityLayer) facilityLayer.clearLayers();
  const container = document.getElementById("safeHavensGrid");
  if (container) container.textContent = "Select a location, then search for nearby mapped facilities.";
  const btn = document.getElementById("btnFacilities");
  if (btn) btn.disabled = false;
}
async function loadSafeHavens() {
  if (!selectedLocation) { alert("Choose your location first."); return; }
  const container = document.getElementById("safeHavensGrid");
  const btn = document.getElementById("btnFacilities");
  const requestId = ++facilityRequest;
  if (!facilityLayer) facilityLayer = L.layerGroup().addTo(unifiedMap);
  facilityLayer.clearLayers();
  container.textContent = "Searching offline infrastructure…";
  btn.disabled = true;
  try {
    const res = await fetch('/api/routes/facilities', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({latitude:currentLat,longitude:currentLng,radius_km:Number(document.getElementById("facilityRadius").value)})});
    const data = await res.json();
    if (requestId !== facilityRequest) return;
    if (!res.ok || !data.success) throw new Error(data.error || 'Facility lookup unavailable.');
    container.replaceChildren();
    const summary = document.createElement('div');
    summary.className = 'col-12 small text-secondary';
    summary.textContent = Object.entries(data.counts).map(([name,count]) => `${name}: ${count}`).join(' · ') + ` within ${data.radius_km} km (mapped records only). Showing up to five per category. Offline snapshot: ${data.source_file || "unknown"}.`;
    container.append(summary);
    if (!data.facilities.length) {
      const empty = document.createElement('div'); empty.className = 'col-12';
      empty.textContent = 'No mapped facilities returned. This does not mean none exist.'; container.append(empty);
    }
    for (const f of data.facilities) {
      if (!Number.isFinite(f.latitude) || !Number.isFinite(f.longitude)) continue;
      const col = document.createElement('div'); col.className = 'col-md-6 col-lg-3';
      const card = document.createElement('div'); card.className = 'p-3 safe-haven-card h-100';
      const title = document.createElement('h6'); title.textContent = f.name;
      const details = document.createElement('p'); details.className = 'small text-secondary';
      details.textContent = `${f.type} · ${f.distance_km} km straight-line distance. Hours: ${f.opening_hours ? f.opening_hours + ' (unverified map tag)' : 'unknown'}.`;
      const route = document.createElement('button'); route.className = 'btn btn-outline-primary btn-sm'; route.type = 'button'; route.textContent = 'Find road route';
      route.addEventListener('click', () => {document.getElementById('routeOriginInput').value = `${currentLat.toFixed(5)}, ${currentLng.toFixed(5)}`; navigateSafeToHaven(f.latitude, f.longitude, f.name);});
      card.append(title, details, route); col.append(card); container.append(col);
      const popup = document.createElement('div'); popup.textContent = `${f.name} — ${f.type} (unverified availability)`;
      L.circleMarker([f.latitude,f.longitude], {radius:7,color:f.type==='Police station'?'#2563eb':'#9333ea',fillOpacity:.85}).bindPopup(popup).addTo(facilityLayer);
    }
  } catch (e) {
    if (requestId === facilityRequest) container.textContent = e.message || 'Facility lookup failed.';
  } finally {
    if (requestId === facilityRequest) btn.disabled = false;
  }
}

function navigateSafeToHaven(lat, lng, name) {
  document.getElementById("routeDestInput").value = `${lat.toFixed(5)}, ${lng.toFixed(5)}`;
  const routeTabBtn = document.getElementById("tab-routes-btn");
  if (routeTabBtn) {
    const tabTrigger = new bootstrap.Tab(routeTabBtn);
    tabTrigger.show();
  }
  computeSafeRoutes();
  document.getElementById("tab-routes").scrollIntoView({ behavior: "smooth" });
}

async function resolvePlace(value) {
  if (!value) throw new Error('Enter a start and destination.');
  const parts = value.split(',').map(x => x.trim() ? Number(x) : NaN);
  if (parts.length === 2 && parts.every(Number.isFinite)) {
    if (Math.abs(parts[0]) > 90 || Math.abs(parts[1]) > 180) throw new Error('Coordinates out of bounds.');
    return parts;
  }
  const res = await fetch('/api/routes/geocode', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({query:value})});
  const data = await res.json();
  if (!res.ok || !data.places?.length) throw new Error(data.error || 'No matching locations.');
  const choice = prompt('Confirm location by entering its number:\n' + data.places.map((p,i)=>`${i+1}. ${p.name}`).join('\n'));
  const selected = data.places[Number(choice)-1];
  if (!selected) throw new Error('No location selected.');
  return [selected.latitude, selected.longitude];
}
