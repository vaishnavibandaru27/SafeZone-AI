/**
 * Interactive Safety Map Controller:
 * Leaflet.js + OpenStreetMap integration.
 * Renders user position, radius boundary, color-coded incidents, and risk zones.
 */

let map = null;
let userMarker = null;
let radiusCircle = null;
let incidentLayerGroup = null;
let riskZoneLayerGroup = null;

let currentMapLat = 13.0827;
let currentMapLng = 80.2707;
let currentMapRadius = 5.0;
let rawIncidentsData = [];
let clickInspectionEnabled = false;

document.addEventListener("DOMContentLoaded", () => {
  initMap();
  loadRiskZones();
  fetchMapIncidents(currentMapLat, currentMapLng, currentMapRadius);
});

function initMap() {
  // Initialize map centered at default coordinates
  map = L.map("safetyMap").setView([currentMapLat, currentMapLng], 13);

  // Free OpenStreetMap tile layer (no API key required, non-copyright restricted)
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
  }).addTo(map);

  incidentLayerGroup = L.layerGroup().addTo(map);
  riskZoneLayerGroup = L.layerGroup().addTo(map);

  // User location marker
  const userPulseIcon = L.divIcon({
    className: "user-marker-pulse",
    iconSize: [20, 20],
    iconAnchor: [10, 10]
  });

  userMarker = L.marker([currentMapLat, currentMapLng], { icon: userPulseIcon })
    .addTo(map)
    .bindPopup("<strong>Map center — not GPS</strong><br>Center point of safety radius.")
    .openPopup();

  // Search Radius Circle
  radiusCircle = L.circle([currentMapLat, currentMapLng], {
    radius: currentMapRadius * 1000,
    color: "#6366f1",
    weight: 2,
    dashArray: "6, 6",
    fillColor: "#6366f1",
    fillOpacity: 0.08
  }).addTo(map);

  // Map Click Listener
  map.on("click", (e) => {
    if (clickInspectionEnabled) {
      inspectLocationAt(e.latlng.lat, e.latlng.lng);
    }
  });
}

async function loadRiskZones() {
  try {
    const res = await fetch("/api/risk-zones");
    const data = await res.json();
    if (data.success && data.risk_zones) {
      riskZoneLayerGroup.clearLayers();
      data.risk_zones.forEach(zone => {
        let color = "#10b981";
        if (zone.risk_level === "MEDIUM") color = "#f59e0b";
        else if (zone.risk_level === "HIGH") color = "#ef4444";

        const zoneCircle = L.circle([zone.latitude, zone.longitude], {
          radius: zone.radius * 1000,
          color: color,
          weight: 2,
          fillColor: color,
          fillOpacity: 0.18
        });

        zoneCircle.bindPopup(`
          <div class="p-1">
            <h6 class="fw-bold mb-1">${escapeHTML(zone.zone_name)}</h6>
            <div class="d-flex justify-content-between align-items-center mb-2">
              <span class="badge ${zone.risk_level === 'HIGH' ? 'bg-danger' : (zone.risk_level === 'MEDIUM' ? 'bg-warning text-dark' : 'bg-success')}">${zone.risk_level} RISK</span>
              <small class="fw-bold">Score: ${zone.risk_score}/100</small>
            </div>
            <div class="small text-muted">Radius: ${zone.radius} km</div>
          </div>
        `);

        riskZoneLayerGroup.addLayer(zoneCircle);
      });
    }
  } catch (err) {
    console.warn("Could not load risk zones:", err);
  }
}

async function fetchMapIncidents(lat, lng, radius) {
  try {
    const res = await fetch(`/api/incidents/nearby?lat=${lat}&lng=${lng}&radius=${radius}`);
    const data = await res.json();
    if (data.success) {
      rawIncidentsData = data.incidents || [];
      renderIncidentMarkers(rawIncidentsData);
    }
  } catch (err) {
    console.error("Map incidents load error:", err);
  }
}

function renderIncidentMarkers(incidents) {
  incidentLayerGroup.clearLayers();

  incidents.forEach(inc => {
    let color = "#10b981";
    let badgeClass = "bg-success";
    if (inc.severity === 2) { color = "#3b82f6"; badgeClass = "bg-info text-dark"; }
    else if (inc.severity === 3) { color = "#f59e0b"; badgeClass = "bg-warning text-dark"; }
    else if (inc.severity >= 4) { color = "#ef4444"; badgeClass = "bg-danger"; }

    const marker = L.circleMarker([inc.latitude, inc.longitude], {
      radius: 7,
      fillColor: color,
      color: "#ffffff",
      weight: 2,
      opacity: 1,
      fillOpacity: 0.85
    });

    marker.bindPopup(`
      <div style="min-width: 200px;">
        <div class="d-flex justify-content-between align-items-center mb-1">
          <strong class="text-dark small">${escapeHTML(inc.type)}</strong>
          <span class="badge ${badgeClass}">Severity ${inc.severity}</span>
        </div>
        <div class="text-muted small mb-1">
          <i class="bi bi-calendar3 me-1"></i>${escapeHTML(inc.date)} &bull; ${escapeHTML(inc.time)}
        </div>
        <div class="text-secondary small mb-2">${escapeHTML(inc.description || 'Public safety report')}</div>
        <div class="d-flex justify-content-between small text-muted border-top pt-1">
          <span>Distance: <strong>${inc.distance_km} km</strong></span>
          <span class="text-secondary" style="font-size:0.7rem;">${escapeHTML(inc.source)}</span>
        </div>
      </div>
    `);

    incidentLayerGroup.addLayer(marker);
  });
}

function applyFilters() {
  const cat = document.getElementById("categoryFilter").value;
  const sev = document.getElementById("severityFilter").value;

  const filtered = rawIncidentsData.filter(inc => {
    const matchCat = (cat === "ALL" || inc.type === cat);
    const matchSev = (sev === "ALL" || inc.severity.toString() === sev);
    return matchCat && matchSev;
  });

  renderIncidentMarkers(filtered);
}

function changeMapRadius(val) {
  currentMapRadius = parseFloat(val);
  document.getElementById("mapRadiusLabel").textContent = `${currentMapRadius.toFixed(1)} km`;
  radiusCircle.setRadius(currentMapRadius * 1000);
  fetchMapIncidents(currentMapLat, currentMapLng, currentMapRadius);
}

function selectMapPreset(coordStr) {
  if (!coordStr) return;
  const [lat, lng] = coordStr.split(",").map(Number);
  updateMapCenter(lat, lng);
}

function updateMapCenter(lat, lng) {
  currentMapLat = lat;
  currentMapLng = lng;
  userMarker.setLatLng([lat, lng]);
  radiusCircle.setLatLng([lat, lng]);
  map.setView([lat, lng], 13);
  fetchMapIncidents(lat, lng, currentMapRadius);
}

function recenterToGPS() {
  const btn = document.getElementById("btnRecenterGPS");
  btn.disabled = true;
  btn.innerHTML = `<span class="spinner-border spinner-border-sm me-1"></span> Getting GPS...`;

  if (!navigator.geolocation) {
    alert("Geolocation is not supported by your browser.");
    btn.disabled = false;
    btn.innerHTML = `<i class="bi bi-crosshair me-1"></i> Recenter to My GPS`;
    return;
  }

  navigator.geolocation.getCurrentPosition(
    (pos) => {
      updateMapCenter(pos.coords.latitude, pos.coords.longitude);
      btn.disabled = false;
      btn.innerHTML = `<i class="bi bi-crosshair me-1"></i> Recenter to My GPS`;
    },
    (err) => {
      alert(`Location permission denied or unavailable: ${err.message}.`);
      btn.disabled = false;
      btn.innerHTML = `<i class="bi bi-crosshair me-1"></i> Recenter to My GPS`;
    },
    { enableHighAccuracy: true, timeout: 7000 }
  );
}

function toggleClickInspectionMode() {
  clickInspectionEnabled = !clickInspectionEnabled;
  const label = document.getElementById("inspectionModeLabel");
  if (clickInspectionEnabled) {
    label.textContent = "Click on Map: ACTIVE (Tap Anywhere)";
    map.getContainer().style.cursor = "crosshair";
  } else {
    label.textContent = "Click-to-Inspect Risk";
    map.getContainer().style.cursor = "";
  }
}

async function inspectLocationAt(lat, lng) {
  updateMapCenter(lat, lng);

  const toast = document.getElementById("mapInspectionToast");
  const coordsText = document.getElementById("inspectedCoordsText");
  const badge = document.getElementById("inspectedScoreBadge");

  coordsText.textContent = `${lat.toFixed(5)}° N, ${lng.toFixed(5)}° E`;
  badge.textContent = "Calculating...";
  toast.classList.remove("d-none");

  try {
    const res = await fetch("/api/check-safety", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        latitude: lat,
        longitude: lng,
        radius_km: currentMapRadius
      })
    });
    const data = await res.json();
    if (data.success) {
      const v2 = data.location_context?.context_v2;
      if (v2?.status === "mapped_evidence" && Number.isFinite(v2.infrastructure_deficit)) {
        badge.textContent = `${v2.infrastructure_deficit.toFixed(1)}/100 deficit (${v2.dimensions_detected}/6 dims)`;
        badge.className = "badge bg-secondary";
      } else if (v2?.status === "limited_evidence") {
        badge.textContent = `Insufficient evidence (${v2.dimensions_detected ?? 0}/6 dims)`;
        badge.className = "badge bg-secondary";
      } else {
        const risk = data.risk_assessment;
        badge.textContent = risk.risk_score === null ? "Insufficient evidence" : `${risk.risk_score}/100 (${risk.risk_level})`;
        badge.className = `badge ${risk.risk_level === 'HIGH' ? 'bg-danger' : (risk.risk_level === 'MEDIUM' ? 'bg-warning text-dark' : 'bg-secondary')}`;
      }
    }
  } catch (err) {
    badge.textContent = "Network Error";
  }
}
