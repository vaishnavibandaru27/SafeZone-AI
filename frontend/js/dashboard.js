/**
 * Dashboard Controller:
 * Handles Geolocation checks, ML safety evaluation, circular gauge animation,
 * nearby incidents table rendering, and demo location switcher.
 */

let currentLat = 13.0827;
let currentLng = 80.2707;
let currentRadius = 5.0;

document.addEventListener("DOMContentLoaded", async () => {
  // Load demo preset locations
  loadDemoLocations();

  // Initial safety assessment on dashboard load
});

async function loadDemoLocations() {
  try {
    const res = await fetch("/api/sample-locations");
    const data = await res.json();
    if (data.success && data.locations) {
      const container = document.getElementById("demoLocationsList");
      if (!container) return;
      container.innerHTML = data.locations.map(loc => `
        <li>
          <button class="dropdown-item py-2" onclick="selectDemoLocation(${loc.latitude}, ${loc.longitude}, '${escapeHTML(loc.name)}')">
            <div class="fw-semibold text-dark">${escapeHTML(loc.name)}</div>
            <div class="d-flex justify-content-between text-muted" style="font-size:0.75rem;">
              <span>${escapeHTML(loc.category)}</span>
              <span class="badge ${loc.expected_risk === 'HIGH' ? 'bg-danger' : (loc.expected_risk === 'MEDIUM' ? 'bg-warning text-dark' : 'bg-secondary')}">${loc.expected_risk}</span>
            </div>
          </button>
        </li>
      `).join("");
    }
  } catch (e) {
    console.warn("Could not load demo locations:", e);
  }
}

function selectDemoLocation(lat, lng, name) {
  currentLat = lat;
  currentLng = lng;
  document.getElementById("displayCoords").textContent = `${lat.toFixed(6)}° N, ${lng.toFixed(6)}° E (${name})`;
  performSafetyEvaluation(currentLat, currentLng, currentRadius);
}

function updateRadius(val) {
  currentRadius = parseFloat(val);
  document.getElementById("radiusValueLabel").textContent = `${currentRadius.toFixed(1)} km`;
  performSafetyEvaluation(currentLat, currentLng, currentRadius);
}

/**
 * Triggers Browser Geolocation API permission prompt
 */
function performSafetyCheck() {
  const btn = document.getElementById("btnCheckSafety");
  btn.disabled = true;
  btn.innerHTML = `<span class="spinner-border spinner-border-sm me-1"></span> Locating...`;

  if (!navigator.geolocation) {
    alert("Geolocation is not supported by your browser. Using current coordinates.");
    btn.disabled = false;
    btn.innerHTML = `<i class="bi bi-geo-alt-fill me-1"></i> Check My Safety`;
    performSafetyEvaluation(currentLat, currentLng, currentRadius);
    return;
  }

  navigator.geolocation.getCurrentPosition(
    (position) => {
      currentLat = position.coords.latitude;
      currentLng = position.coords.longitude;
      document.getElementById("displayCoords").textContent = `${currentLat.toFixed(6)}° N, ${currentLng.toFixed(6)}° E (Browser GPS)`;
      btn.disabled = false;
      btn.innerHTML = `<i class="bi bi-geo-alt-fill me-1"></i> Check My Safety`;
      performSafetyEvaluation(currentLat, currentLng, currentRadius);
    },
    (error) => {
      console.warn("Browser GPS permission error:", error);
      let msg = "Could not access browser location. ";
      if (error.code === error.PERMISSION_DENIED) {
        msg += "Location permission was denied. You can select one of the Demo Locations above to test.";
      } else {
        msg += error.message;
      }
      alert(msg);
      btn.disabled = false;
      btn.innerHTML = `<i class="bi bi-geo-alt-fill me-1"></i> Check My Safety`;
    },
    { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 }
  );
}

/**
 * Sends request to backend /api/check-safety and updates UI
 */
async function performSafetyEvaluation(lat, lng, radius) {
  const now = new Date();
  const isoTime = now.toISOString();

  try {
    const res = await fetch("/api/check-safety", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        latitude: lat,
        longitude: lng,
        radius_km: radius,
        datetime: isoTime
      })
    });

    const data = await res.json();
    if (data.success) {
      renderSafetyResults(data);
    } else {
      alert(`Safety Check Error: ${data.error || 'Server error'}`);
    }
  } catch (err) {
    console.error("Safety evaluation network error:", err);
  }
}

function renderSafetyResults(data) {
  const risk = data.risk_assessment;
  const geo = data.geospatial_summary;
  const ctx = data.query_context;
  const v2 = data.location_context?.context_v2;
  const v2Valid = v2?.status === "mapped_evidence" && Number.isFinite(v2.infrastructure_deficit);
  const score = v2Valid ? v2.infrastructure_deficit : risk.risk_score;
  const level = v2Valid ? "V2" : risk.risk_level;

  // 1. Update Gauge & Badges
  const scoreEl = document.getElementById("gaugeScoreText");
  const levelBadge = document.getElementById("riskLevelBadge");
  const descriptor = document.getElementById("riskLevelDescriptor");
  const progressCircle = document.getElementById("gaugeProgressCircle");

  const hasNum = typeof score === "number" && Number.isFinite(score);
  scoreEl.textContent = hasNum ? score.toFixed(1) : "—";

  // Calculate stroke dashoffset for r=75 (circumference = 2 * PI * 75 ~= 471.24)
  const circumference = 471.24;
  const offset = circumference - ((hasNum ? score : 0) / 100) * circumference;
  progressCircle.style.strokeDashoffset = offset;

  if (level === "V2") {
    progressCircle.style.stroke = "#6366f1";
    scoreEl.style.color = "";
    levelBadge.className = "badge bg-secondary";
    levelBadge.textContent = "V2.2 · INFRASTRUCTURE DEFICIT";
    descriptor.textContent = `${v2.dimensions_detected}/6 mapped dimensions (${data.location_context?.period === "night" ? "Night" : "Day"}) — not a crime probability`;
  } else if (level === "UNKNOWN") {
    progressCircle.style.stroke = "#64748b";
    scoreEl.style.color = "";
    levelBadge.className = "badge bg-secondary";
    levelBadge.textContent = "INSUFFICIENT EVIDENCE";
    descriptor.textContent = Number.isInteger(v2?.dimensions_detected)
      ? `${v2.dimensions_detected}/6 dimensions detected (need >= 3 for numerical index)`
      : (risk.warning || "Insufficient evidence");
  } else if (level === "LOW") {
    progressCircle.style.stroke = "#10b981";
    scoreEl.style.color = "#10b981";
    levelBadge.className = "badge-risk-low";
    levelBadge.innerHTML = `<i class="bi bi-shield-check me-1"></i>LOW RISK`;
    descriptor.textContent = "Historically Low Incident Frequency";
  } else if (level === "MEDIUM") {
    progressCircle.style.stroke = "#f59e0b";
    scoreEl.style.color = "#b45309";
    levelBadge.className = "badge-risk-medium";
    levelBadge.innerHTML = `<i class="bi bi-shield-exclamation me-1"></i>MODERATE RISK`;
    descriptor.textContent = "Moderate Historical Activity";
  } else {
    progressCircle.style.stroke = "#ef4444";
    scoreEl.style.color = "#ef4444";
    levelBadge.className = "badge-risk-high";
    levelBadge.innerHTML = `<i class="bi bi-shield-slash-fill me-1"></i>HIGH POTENTIAL RISK`;
    descriptor.textContent = "Elevated Historical Incidents & Density";
  }

  // 2. High Risk Warning Banner
  const warningBanner = document.getElementById("highRiskWarning");
  if (level === "HIGH") {
    warningBanner.classList.remove("d-none");
    if (risk.warning) {
      document.getElementById("warningMessageText").textContent = risk.warning;
    }
    // Attempt subtle browser notification if permitted
    triggerBrowserNotification(score, level);
  } else {
    warningBanner.classList.add("d-none");
  }

  // 3. Status Metadata
  document.getElementById("evaluatedTime").textContent = ctx.timestamp || new Date().toLocaleTimeString();
  const timeBadge = document.getElementById("timePeriodBadge");
  if (ctx.is_night) {
    timeBadge.className = "badge bg-dark text-white";
    timeBadge.innerHTML = `<i class="bi bi-moon-stars-fill me-1 text-warning"></i>Night-time (${ctx.hour}:00)`;
  } else {
    timeBadge.className = "badge bg-light text-dark";
    timeBadge.innerHTML = `<i class="bi bi-sun-fill me-1 text-warning"></i>Daytime (${ctx.hour}:00)`;
  }

  // 4. Metric Cards
  document.getElementById("statNearbyCount").textContent = geo.total_count;
  document.getElementById("statDensityText").textContent = `Density: ${geo.incident_density} / km²`;
  document.getElementById("statHighSevCount").textContent = geo.high_severity_count;
  document.getElementById("statNearestDist").textContent = geo.nearest_incident_km !== null ? `${geo.nearest_incident_km} km` : "None in radius";
  document.getElementById("statAvgSev").textContent = geo.avg_severity > 0 ? `${geo.avg_severity} / 4.0` : "1.0 / 4.0";

  // 5. Recommendations List
  const recList = document.getElementById("recommendationsList");
  recList.innerHTML = (risk.recommendations || []).map(r => `
    <li class="mb-1"><i class="bi bi-shield-check text-primary me-2"></i>${escapeHTML(r)}</li>
  `).join("");

  // 6. Nearby Incidents Table
  const tableBody = document.getElementById("nearbyIncidentsTableBody");
  const incidents = data.nearby_incidents || [];
  if (incidents.length === 0) {
    tableBody.innerHTML = `
      <tr>
        <td colspan="5" class="text-center py-4 text-muted">
          <i class="bi bi-check-circle-fill text-success me-1"></i> No recorded incidents found within ${geo.search_radius_km} km of this location.
        </td>
      </tr>
    `;
  } else {
    tableBody.innerHTML = incidents.slice(0, 10).map(inc => {
      let sevBadge = "bg-success";
      let sevLabel = "Low";
      if (inc.severity === 2) { sevBadge = "bg-info text-dark"; sevLabel = "Moderate"; }
      else if (inc.severity === 3) { sevBadge = "bg-warning text-dark"; sevLabel = "High"; }
      else if (inc.severity >= 4) { sevBadge = "bg-danger"; sevLabel = "Critical"; }

      return `
        <tr>
          <td><strong class="text-dark">${escapeHTML(inc.type)}</strong></td>
          <td><span class="badge ${sevBadge}">Level ${inc.severity} (${sevLabel})</span></td>
          <td><span class="text-primary fw-semibold">${inc.distance_km} km</span></td>
          <td class="text-muted">${escapeHTML(inc.date)} <small class="text-secondary">${escapeHTML(inc.time)}</small></td>
          <td class="text-muted text-truncate" style="max-width: 250px;">${escapeHTML(inc.description || 'Public record')}</td>
        </tr>
      `;
    }).join("");
  }
}

function triggerBrowserNotification(score, level) {
  if (!("Notification" in window)) return;
  if (Notification.permission === "granted") {
    new Notification("SafeZone AI Warning", {
      body: `Elevated potential risk (${score}/100) estimated around your location based on historical patterns. Stay alert.`,
      icon: "/favicon.ico"
    });
  } else if (Notification.permission !== "denied") {
    Notification.requestPermission();
  }
}
