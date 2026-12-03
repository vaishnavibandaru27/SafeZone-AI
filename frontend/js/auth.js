/**
 * Authentication and Global Application Utilities.
 * Handles session state, user authentication checks, navbar dynamic state,
 * and global Emergency SOS trigger.
 */

let currentUser = null;

async function checkAuthStatus() {
  try {
    const res = await fetch("/api/user");
    const data = await res.json();
    if (data.public_demo) { document.body.dataset.publicDemo = "true"; return null; }
    if (data.success && data.authenticated) {
      currentUser = data.user;
      renderNavbarUser(currentUser);
      annotateNavigationHub(currentUser);
      return currentUser;
    } else {
      currentUser = null;
      renderNavbarGuest();
      annotateNavigationHub(null);
      return null;
    }
  } catch (err) {
    console.warn("Auth check failed:", err);
    renderNavbarGuest();
    annotateNavigationHub(null);
    return null;
  }
}

function annotateNavigationHub(user) {
  document.querySelectorAll?.('.feature-hub-pill')?.forEach(pill => {
    pill.querySelector('.hub-auth-note')?.remove();
    const href = pill.getAttribute('href');
    if (['/dashboard', '/report', '/contacts'].includes(href) && !user) {
      const note = document.createElement('span');
      note.className = 'hub-auth-note badge bg-warning-subtle text-warning border border-warning-subtle ms-auto';
      note.style.fontSize = '0.65rem';
      note.textContent = 'Sign in';
      pill.append(note);
    } else if (href === '/admin' && (!user || user.role !== 'admin')) {
      const note = document.createElement('span');
      note.className = 'hub-auth-note badge bg-danger-subtle text-danger border border-danger-subtle ms-auto';
      note.style.fontSize = '0.65rem';
      note.textContent = 'Admin';
      pill.append(note);
    }
  });
}

function renderNavbarUser(user) {
  const container = document.getElementById("navAuthContainer");
  if (!container) return;

  const isAdmin = user.role === "admin";
  container.innerHTML = `
    <li class="nav-item dropdown">
      <a class="nav-link dropdown-toggle d-flex align-items-center gap-2" href="#" id="userMenu" role="button" data-bs-toggle="dropdown" aria-expanded="false">
        <span class="badge bg-primary rounded-circle p-2"><i class="bi bi-person-fill"></i></span>
        <span class="fw-semibold">${escapeHTML(user.name)}</span>
        ${isAdmin ? '<span class="badge bg-dark ms-1">Admin</span>' : ''}
      </a>
      <ul class="dropdown-menu dropdown-menu-end shadow-sm border-0" aria-labelledby="userMenu">
        <li><h6 class="dropdown-header">${escapeHTML(user.email)}</h6></li>
        <li><a class="dropdown-item" href="/dashboard"><i class="bi bi-speedometer2 me-2"></i>Dashboard</a></li>
        <li><a class="dropdown-item" href="/map"><i class="bi bi-map me-2"></i>Safety Map</a></li>
        <li><a class="dropdown-item" href="/contacts"><i class="bi bi-people me-2"></i>Trusted Contacts</a></li>
        <li><a class="dropdown-item" href="/report"><i class="bi bi-flag me-2"></i>Report Incident</a></li>
        ${isAdmin ? '<li><hr class="dropdown-divider"></li><li><a class="dropdown-item text-primary fw-semibold" href="/admin"><i class="bi bi-shield-lock me-2"></i>Admin Dashboard</a></li>' : ''}
        <li><hr class="dropdown-divider"></li>
        <li><button class="dropdown-item text-danger" onclick="logoutUser()"><i class="bi bi-box-arrow-right me-2"></i>Logout</button></li>
      </ul>
    </li>
  `;
}

function renderNavbarGuest() {
  if (document.body.dataset.publicDemo === "true") return;
  const container = document.getElementById("navAuthContainer");
  if (!container) return;

  container.innerHTML = `
    <li class="nav-item">
      <a class="nav-link" href="/login"><i class="bi bi-box-arrow-in-right me-1"></i>Login</a>
    </li>
    <li class="nav-item">
      <a class="btn btn-primary btn-sm px-3 ms-lg-2 rounded-pill text-nowrap" href="/register">Sign Up</a>
    </li>
  `;
}

async function logoutUser() {
  try {
    await fetch("/api/logout", { method: "POST" });
    window.location.href = "/login";
  } catch (e) {
    window.location.href = "/login";
  }
}

/**
 * Global Emergency SOS Trigger
 */
/**
 * Play a gentle Web Audio synthesizer beep
 */
function playEmergencyBeep(freq = 880, duration = 0.2) {
  try {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) return;
    const ctx = new AudioCtx();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = "sine";
    osc.frequency.setValueAtTime(freq, ctx.currentTime);
    gain.gain.setValueAtTime(0.25, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.01, ctx.currentTime + duration);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start();
    osc.stop(ctx.currentTime + duration);
  } catch (e) {
    // Ignore audio restrictions
  }
}

let sosCountdownTimer = null;

/**
 * Global Emergency SOS Trigger with Interactive 4-Second Countdown
 */
async function triggerEmergencySOS() {
  if (document.body.dataset.publicDemo === "true") { alert("Public demo: SOS delivery is disabled. Call 112 in an emergency."); return; }
  // Clear any existing countdown
  if (sosCountdownTimer) clearInterval(sosCountdownTimer);
  const existingConfirm = document.getElementById("sosCountdownModal");
  if (existingConfirm) existingConfirm.remove();

  playEmergencyBeep(920, 0.25);

  const countdownModalHtml = `
    <div class="modal fade" id="sosCountdownModal" data-bs-backdrop="static" tabindex="-1" aria-hidden="true">
      <div class="modal-dialog modal-dialog-centered">
        <div class="modal-content border-0 shadow-lg text-center" style="background:#111a30; border: 1px solid rgba(239, 68, 68, 0.5) !important; color:#f8fafc; border-radius: 20px;">
          <div class="modal-body p-4">
            <div class="mx-auto mb-3" style="width: 80px; height: 80px; border-radius: 50%; background: rgba(239, 68, 68, 0.15); border: 2px solid #ef4444; display: flex; align-items: center; justify-content: center; box-shadow: 0 0 30px rgba(239, 68, 68, 0.6); animation: pulse-sim-marker 1s infinite;">
              <i class="bi bi-exclamation-triangle-fill text-danger fs-1"></i>
            </div>
            
            <h4 class="fw-bold text-white mb-1">Emergency SOS Activated</h4>
            <p class="text-secondary small mb-3">Requesting location and preparing a contact alert. No authorities are automatically contacted.</p>

            <div class="p-3 rounded-4 mb-4" style="background: rgba(239,68,68,0.08); border: 1px solid rgba(239,68,68,0.3);">
              <span class="text-secondary small d-block mb-1">AUTO-DISPATCHING IN</span>
              <div id="sosCountdownNumber" class="display-3 fw-bold text-danger font-monospace">4</div>
              <span class="text-secondary" style="font-size: 0.75rem;">Seconds remaining to cancel if accidental</span>
            </div>

            <div class="d-flex gap-2 justify-content-center">
              <button type="button" class="btn btn-outline-secondary text-light px-4 py-2 rounded-pill fw-semibold" id="btnCancelSosCountdown" onclick="cancelEmergencySOS()">
                <i class="bi bi-x-circle me-1"></i> Cancel (False Alarm)
              </button>
              <button type="button" class="btn btn-danger px-4 py-2 rounded-pill fw-bold shadow" onclick="executeSOSDispatch()">
                <i class="bi bi-send-fill me-1"></i> Dispatch Now
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  `;

  document.body.insertAdjacentHTML("beforeend", countdownModalHtml);
  const modalEl = document.getElementById("sosCountdownModal");
  const modalInstance = new bootstrap.Modal(modalEl);
  modalInstance.show();

  let secondsLeft = 4;
  sosCountdownTimer = setInterval(() => {
    secondsLeft--;
    playEmergencyBeep(700 + secondsLeft * 80, 0.15);
    const numEl = document.getElementById("sosCountdownNumber");
    if (numEl) numEl.textContent = secondsLeft;

    if (secondsLeft <= 0) {
      clearInterval(sosCountdownTimer);
      executeSOSDispatch();
    }
  }, 1000);
}

function cancelEmergencySOS() {
  if (sosCountdownTimer) clearInterval(sosCountdownTimer);
  const modalEl = document.getElementById("sosCountdownModal");
  if (modalEl) {
    const inst = bootstrap.Modal.getInstance(modalEl);
    if (inst) inst.hide();
    modalEl.remove();
  }
}

async function executeSOSDispatch() {
  cancelEmergencySOS();

  const btn = document.getElementById("globalSosBtn");
  if (btn) btn.disabled = true;

  // Obtain geolocation
  if (!navigator.geolocation) {
    alert("Location unavailable. No SOS sent. Call 112 directly if in danger.");
    if (btn) btn.disabled = false;
    return;
  }

  navigator.geolocation.getCurrentPosition(
    async (pos) => {
      await sendSOSPayload(pos.coords.latitude, pos.coords.longitude);
      if (btn) btn.disabled = false;
    },
    async (err) => {
      alert("GPS unavailable or permission denied. No SOS sent. Call 112 directly if in danger.");
      if (btn) btn.disabled = false;
    },
    { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 }
  );
}

async function sendSOSPayload(lat, lng) {
  try {
    const res = await fetch("/api/sos", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        latitude: lat,
        longitude: lng,
        address_hint: "Triggered via Web Emergency SOS button"
      })
    });

    const data = await res.json();
    if (data.success) {
      // No affirmative delivery signal. // High affirmative chime
      const modalHtml = `
        <div class="modal fade" id="sosSuccessModal" tabindex="-1" aria-hidden="true">
          <div class="modal-dialog modal-dialog-centered">
            <div class="modal-content border-0 shadow-lg text-start" style="background:#111a30; border:1px solid rgba(16,185,129,0.4) !important; color:#f8fafc; border-radius: 20px;">
              <div class="modal-header border-bottom" style="border-color: rgba(255,255,255,0.08) !important;">
                <h5 class="modal-title fw-bold text-success"><i class="bi bi-shield-fill-check me-2"></i>SOS Recorded — Delivery Unconfirmed</h5>
                <button type="button" class="btn-close btn-close-white" data-bs-dismiss="modal"></button>
              </div>
              <div class="modal-body p-4">
                <div class="p-3 rounded-3 mb-3" style="background: rgba(16,185,129,0.08); border: 1px solid rgba(16,185,129,0.25);">
                  <div class="d-flex justify-content-between small text-secondary">
                    <span>GPS Coordinates:</span>
                    <strong class="text-white font-monospace">${lat.toFixed(5)}° N, ${lng.toFixed(5)}° E</strong>
                  </div>
                  <div class="d-flex justify-content-between small text-secondary mt-1">
                    <span>Alert Tracking ID:</span>
                    <strong class="text-primary font-monospace">#${data.alert_id}</strong>
                  </div>
                </div>

                <h6 class="fw-bold mb-2 text-white small">Notification attempts (${data.contacts_count} Contacts):</h6>
                <div class="d-flex flex-column gap-2 mb-3">
                  ${(data.dispatched_to || []).map(c => `
                    <div class="p-2 rounded-3 d-flex justify-content-between align-items-center" style="background: rgba(255,255,255,0.03); border:1px solid rgba(255,255,255,0.06);">
                      <div>
                        <strong class="text-white small">${escapeHTML(c.name)}</strong>
                        <span class="badge bg-dark text-secondary border border-secondary ms-1" style="font-size:0.65rem;">${escapeHTML(c.relationship)}</span>
                      </div>
                      <span class="badge bg-success-subtle text-success border border-success-subtle px-2 py-1">${escapeHTML(c.channel)}: ${escapeHTML(c.status)}</span>
                    </div>
                  `).join("")}
                </div>

                <div class="d-grid gap-2">
                  <a href="${String(data.maps_links?.google || '').startsWith('https://') ? escapeHTML(data.maps_links.google) : '#'}" target="_blank" rel="noopener noreferrer" class="btn btn-outline-info btn-sm rounded-pill py-2">
                    <i class="bi bi-geo-alt-fill me-1"></i>Open Emergency Pin on Google Maps
                  </a>
                </div>
              </div>
              <div class="modal-footer border-top" style="border-color: rgba(255,255,255,0.08) !important;">
                <button type="button" class="btn btn-secondary btn-sm px-4 rounded-pill" data-bs-dismiss="modal">Close</button>
              </div>
            </div>
          </div>
        </div>
      `;

      const existing = document.getElementById("sosSuccessModal");
      if (existing) existing.remove();

      document.body.insertAdjacentHTML("beforeend", modalHtml);
      const sosModal = new bootstrap.Modal(document.getElementById("sosSuccessModal"));
      sosModal.show();
    } else {
      alert(`SOS Alert Failed: ${data.error || "Please check your network."}`);
    }
  } catch (err) {
    alert("Network error sending SOS alert. Please try again or call emergency 112 directly.");
  }
}

// Auto-run auth check on page load
document.addEventListener("DOMContentLoaded", () => {
  checkAuthStatus();
});
