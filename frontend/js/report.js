/**
 * Citizen Incident Reporting Controller:
 * Mini-map pin placement, browser GPS auto-fill, report submission, and report history.
 */

let miniMap = null;
let reportMarker = null;

document.addEventListener("DOMContentLoaded", () => {
  // Pre-fill date and time
  const now = new Date();
  document.getElementById("reportDate").value = now.toISOString().split("T")[0];
  document.getElementById("reportTime").value = now.toTimeString().split(" ")[0].slice(0, 5);

  // Default coordinate
  const defaultLat = 13.0827;
  const defaultLng = 80.2707;
  document.getElementById("reportLat").value = "";
  document.getElementById("reportLng").value = "";

  initMiniMap(defaultLat, defaultLng);
  loadMyReports();
});

function initMiniMap(lat, lng) {
  miniMap = L.map("reportMiniMap").setView([lat, lng], 13);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 18,
    attribution: '&copy; OpenStreetMap'
  }).addTo(miniMap);

  reportMarker = L.marker([lat, lng], { draggable: true }).addTo(miniMap);

  reportMarker.on("dragend", (e) => {
    const pos = reportMarker.getLatLng();
    updateCoordInputs(pos.lat, pos.lng);
  });

  miniMap.on("click", (e) => {
    reportMarker.setLatLng(e.latlng);
    updateCoordInputs(e.latlng.lat, e.latlng.lng);
  });
}

function updateCoordInputs(lat, lng) {
  document.getElementById("reportLat").value = lat.toFixed(6);
  document.getElementById("reportLng").value = lng.toFixed(6);
}

function updateSeverityLabel(val) {
  const mapLabel = {
    "1": "Level 1 (Low Concern)",
    "2": "Level 2 (Moderate Concern)",
    "3": "Level 3 (High Concern)",
    "4": "Level 4 (Critical Concern)"
  };
  document.getElementById("severityLabel").textContent = mapLabel[val] || `Level ${val}`;
}

function fillGPSLocation() {
  if (!navigator.geolocation) {
    alert("Geolocation is not supported by your browser.");
    return;
  }

  navigator.geolocation.getCurrentPosition(
    (pos) => {
      const lat = pos.coords.latitude;
      const lng = pos.coords.longitude;
      updateCoordInputs(lat, lng);
      reportMarker.setLatLng([lat, lng]);
      miniMap.setView([lat, lng], 14);
    },
    (err) => {
      alert(`Could not fetch GPS location: ${err.message}. Please click on the mini-map to pinpoint.`);
    },
    { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 }
  );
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
      successAlert.innerHTML = `
        <i class="bi bi-check-circle-fill me-1"></i> ${escapeHTML(data.message)} 
        (Report ID: <strong>#${Number(data.report_id)}</strong>)
      `;
      successAlert.classList.remove("d-none");
      document.getElementById("reportDesc").value = "";
      loadMyReports();
    } else {
      errorAlert.textContent = data.error || "Failed to submit report. Please check required fields.";
      errorAlert.classList.remove("d-none");
    }
  } catch (err) {
    errorAlert.textContent = "Network error. Please try again.";
    errorAlert.classList.remove("d-none");
  } finally {
    submitBtn.disabled = false;
  }
});

async function loadMyReports() {
  const tableBody = document.getElementById("myReportsTableBody");
  try {
    const res = await fetch("/api/incidents/my-reports");
    const data = await res.json();

    if (data.success && data.reports && data.reports.length > 0) {
      tableBody.innerHTML = data.reports.map(r => {
        let badge = "bg-warning text-dark";
        if (r.status === "Verified") badge = "bg-success";
        else if (r.status === "Reviewed") badge = "bg-info text-dark";
        else if (r.status === "Rejected") badge = "bg-secondary";

        return `
          <tr>
            <td>
              <div class="fw-semibold text-dark">${escapeHTML(r.incident_type)}</div>
              <small class="text-muted">Severity ${r.severity}</small>
            </td>
            <td class="text-muted">${escapeHTML(r.date)}</td>
            <td><span class="badge ${badge}">${escapeHTML(r.status)}</span></td>
          </tr>
        `;
      }).join("");
    } else {
      tableBody.innerHTML = `
        <tr>
          <td colspan="3" class="text-center py-3 text-muted">
            No incident reports submitted yet.
          </td>
        </tr>
      `;
    }
  } catch (err) {
    tableBody.innerHTML = `
      <tr>
        <td colspan="3" class="text-center py-3 text-muted">
          Login to view your previously submitted citizen reports.
        </td>
      </tr>
    `;
  }
}
