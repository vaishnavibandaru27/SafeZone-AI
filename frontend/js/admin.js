/**
 * Admin & Researcher Dashboard Controller:
 * Chart.js visualizations, KPI data, ML evaluation tables, and report moderation.
 */

let chartInstances = {};

document.addEventListener("DOMContentLoaded", async () => {
  loadAdminKPIs();
  loadAdminCharts();
  loadMLEvaluationMetrics();
  loadAdminReports();
  loadAdminSosAlerts();
});

async function loadAdminKPIs() {
  try {
    const res = await fetch("/api/admin/statistics");
    const data = await res.json();
    if (data.success && data.statistics) {
      const s = data.statistics;
      document.getElementById("statTotalIncidents").textContent = s.total_incidents.toLocaleString();
      document.getElementById("statHighSevIncidents").textContent = s.high_severity_incidents.toLocaleString();
      document.getElementById("statCitizenReports").textContent = s.total_citizen_reports.toLocaleString();
      document.getElementById("statPendingReports").textContent = `${s.pending_reports} Pending Review (${s.verified_reports} Verified)`;
      document.getElementById("statSosAlerts").textContent = s.total_sos_alerts.toLocaleString();
    }
  } catch (e) {
    console.warn("Could not load admin stats:", e);
  }
}

async function loadAdminCharts() {
  try {
    const res = await fetch("/api/admin/charts-data");
    const data = await res.json();
    if (data.success && data.charts) {
      const c = data.charts;

      // 1. Incident Types (Horizontal or Vertical Bar)
      renderChart("chartIncidentTypes", "bar", {
        labels: c.incident_types.labels,
        datasets: [{
          label: "Number of Incidents",
          data: c.incident_types.counts,
          backgroundColor: "#6366f1",
          borderRadius: 6
        }]
      }, {
        indexAxis: 'y',
        plugins: { legend: { display: false } },
        scales: { x: { beginAtZero: true } }
      });

      // 2. Severity Distribution (Doughnut)
      renderChart("chartSeverity", "doughnut", {
        labels: c.severity_distribution.labels,
        datasets: [{
          data: c.severity_distribution.counts,
          backgroundColor: ["#10b981", "#3b82f6", "#f59e0b", "#ef4444"],
          borderWidth: 2
        }]
      }, {
        plugins: { legend: { position: "right" } }
      });

      // 3. Hourly Distribution (Line / Area)
      renderChart("chartHourly", "line", {
        labels: c.time_distribution.labels,
        datasets: [{
          label: "Hourly Incident Volume",
          data: c.time_distribution.counts,
          borderColor: "#06b6d4",
          backgroundColor: "rgba(6, 182, 212, 0.15)",
          fill: true,
          tension: 0.35,
          pointRadius: 4
        }]
      }, {
        plugins: { legend: { display: false } },
        scales: { y: { beginAtZero: true } }
      });

      // 4. Risk Zones (Pie)
      renderChart("chartRiskZones", "pie", {
        labels: c.risk_distribution.labels,
        datasets: [{
          data: c.risk_distribution.counts,
          backgroundColor: ["#ef4444", "#f59e0b", "#10b981"]
        }]
      }, {
        plugins: { legend: { position: "bottom" } }
      });
    }
  } catch (e) {
    console.warn("Could not render charts:", e);
  }
}

function renderChart(canvasId, type, chartData, options = {}) {
  const ctx = document.getElementById(canvasId);
  if (!ctx) return;

  if (chartInstances[canvasId]) {
    chartInstances[canvasId].destroy();
  }

  chartInstances[canvasId] = new Chart(ctx, {
    type: type,
    data: chartData,
    options: {
      responsive: true,
      maintainAspectRatio: false,
      ...options
    }
  });
}

async function loadMLEvaluationMetrics() {
  const tableBody = document.getElementById("mlEvaluationTableBody");
  try {
    const res = await fetch("/api/admin/ml-metrics");
    const data = await res.json();

    if (data.success && data.metrics) {
      const m = data.metrics;
      if (m.dataset_size) document.getElementById("mlDatasetSize").textContent = `${m.dataset_size.toLocaleString()} samples`;
      if (m.feature_count) document.getElementById("mlFeatureCount").textContent = `${m.feature_count} features`;

      tableBody.innerHTML = (m.models_evaluated || []).map(evalItem => {
        const isSelected = evalItem.is_selected;
        return `
          <tr class="${isSelected ? 'table-success fw-semibold' : ''}">
            <td>
              <strong>${escapeHTML(evalItem.algorithm)}</strong>
              ${isSelected ? '<span class="badge bg-success ms-2"><i class="bi bi-check-circle-fill me-1"></i>Selected Best Model</span>' : ''}
            </td>
            <td>${(evalItem.accuracy * 100).toFixed(2)}%</td>
            <td>${(evalItem.precision || evalItem.precision_score || 0).toFixed(4)}</td>
            <td>
              <span class="text-primary fw-bold">${(evalItem.recall || evalItem.recall_score || 0).toFixed(4)}</span>
            </td>
            <td>${(evalItem.f1_score || 0).toFixed(4)}</td>
            <td>
              ${isSelected ? '<span class="badge bg-primary">Active in Production</span>' : '<span class="text-muted">Candidate</span>'}
            </td>
          </tr>
        `;
      }).join("");
    }
  } catch (err) {
    console.error("ML evaluation metrics fetch error:", err);
  }
}

async function triggerModelRetrain() {
  const btn = document.getElementById("btnRetrainModel");
  btn.disabled = true;
  btn.innerHTML = `<span class="spinner-border spinner-border-sm me-1"></span> Training & Benchmarking...`;

  try {
    const res = await fetch("/api/admin/train-model", { method: "POST" });
    const data = await res.json();
    if (data.success) {
      alert("Model re-training and benchmarking completed successfully!");
      loadMLEvaluationMetrics();
    } else {
      alert(`Retraining failed: ${data.error}`);
    }
  } catch (e) {
    alert("Connection error during retraining.");
  } finally {
    btn.disabled = false;
    btn.innerHTML = `<i class="bi bi-cpu-fill me-1"></i> Re-Train & Benchmark ML Models`;
  }
}

async function loadAdminReports() {
  const tableBody = document.getElementById("adminReportsTableBody");
  try {
    const res = await fetch("/api/admin/reports");
    const data = await res.json();

    if (data.success && data.reports && data.reports.length > 0) {
      tableBody.innerHTML = data.reports.map(r => {
        let badge = "bg-warning text-dark";
        if (r.status === "Verified") badge = "bg-success";
        else if (r.status === "Reviewed") badge = "bg-info text-dark";
        else if (r.status === "Rejected") badge = "bg-secondary";

        return `
          <tr>
            <td>#${r.report_id}</td>
            <td><strong>${escapeHTML(r.incident_type)}</strong></td>
            <td><span class="badge bg-light text-dark border">Level ${r.severity}</span></td>
            <td><small>${r.latitude.toFixed(4)}, ${r.longitude.toFixed(4)}</small></td>
            <td><small class="text-muted">${escapeHTML(r.date)} ${escapeHTML(r.time)}</small></td>
            <td><small>${escapeHTML(r.reporter_name)}</small></td>
            <td><span class="badge ${badge}">${escapeHTML(r.status)}</span></td>
            <td>
              <div class="btn-group btn-group-sm">
                <button class="btn btn-outline-success" onclick="updateReportStatus(${r.report_id}, 'Verified')" title="Mark Verified">
                  <i class="bi bi-check-lg"></i>
                </button>
                <button class="btn btn-outline-info" onclick="updateReportStatus(${r.report_id}, 'Reviewed')" title="Mark Reviewed">
                  <i class="bi bi-eye"></i>
                </button>
                <button class="btn btn-outline-danger" onclick="updateReportStatus(${r.report_id}, 'Rejected')" title="Reject Report">
                  <i class="bi bi-x-lg"></i>
                </button>
              </div>
            </td>
          </tr>
        `;
      }).join("");
    } else {
      tableBody.innerHTML = `<tr><td colspan="8" class="text-center py-3 text-muted">No citizen reports recorded yet.</td></tr>`;
    }
  } catch (err) {
    console.error("Failed to load admin reports:", err);
  }
}

async function updateReportStatus(reportId, newStatus) {
  try {
    const res = await fetch(`/api/admin/reports/${reportId}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status: newStatus })
    });
    const data = await res.json();
    if (data.success) {
      loadAdminReports();
      loadAdminKPIs();
    } else {
      alert(data.error || "Failed to update report status.");
    }
  } catch (e) {
    alert("Network error updating report.");
  }
}

async function loadAdminSosAlerts() {
  const tableBody = document.getElementById("adminSosTableBody");
  try {
    const res = await fetch("/api/admin/sos-alerts");
    const data = await res.json();

    if (data.success && data.alerts && data.alerts.length > 0) {
      tableBody.innerHTML = data.alerts.map(a => `
        <tr>
          <td><strong>#${a.alert_id}</strong></td>
          <td>${escapeHTML(a.user_name || 'User #' + a.user_id)} <small class="text-muted">(${escapeHTML(a.user_email || 'N/A')})</small></td>
          <td><small>${a.latitude.toFixed(5)}, ${a.longitude.toFixed(5)}</small></td>
          <td><small class="text-muted">${a.timestamp}</small></td>
          <td><span class="badge bg-danger">${escapeHTML(a.status)}</span></td>
          <td>
            <a href="https://www.google.com/maps?q=${a.latitude},${a.longitude}" target="_blank" class="btn btn-outline-primary btn-sm py-0 px-2 small">
              <i class="bi bi-box-arrow-up-right me-1"></i>Map
            </a>
          </td>
        </tr>
      `).join("");
    } else {
      tableBody.innerHTML = `<tr><td colspan="6" class="text-center py-3 text-muted">No SOS alerts recorded.</td></tr>`;
    }
  } catch (e) {
    console.error("Failed to load SOS alerts:", e);
  }
}
