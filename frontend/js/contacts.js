/**
 * Trusted Contacts Controller:
 * Add, delete, and list emergency contacts for SOS dispatching.
 */

document.addEventListener("DOMContentLoaded", () => {
  loadContacts();
});

async function loadContacts() {
  const grid = document.getElementById("contactsGrid");
  try {
    const res = await fetch("/api/trusted-contacts");
    const data = await res.json();

    if (data.success && data.contacts && data.contacts.length > 0) {
      grid.innerHTML = data.contacts.map(c => {
        const isEmail = c.contact.includes("@");
        const actionHref = isEmail ? `mailto:${escapeHTML(c.contact)}` : `tel:${escapeHTML(c.contact)}`;
        const actionIcon = isEmail ? "bi-envelope-fill" : "bi-telephone-fill";
        const actionLabel = isEmail ? "Send Email" : "Call Phone";

        return `
          <div class="col-md-6 col-lg-4">
            <div class="card-custom p-4 h-100 position-relative">
              <div class="d-flex justify-content-between align-items-start mb-3">
                <div class="d-flex align-items-center gap-3">
                  <div class="p-3 bg-primary-light text-primary rounded-circle fs-4">
                    <i class="bi bi-person-heart"></i>
                  </div>
                  <div>
                    <h5 class="fw-bold mb-0 text-dark">${escapeHTML(c.name)}</h5>
                    <span class="badge bg-light text-primary border">${escapeHTML(c.relationship)}</span>
                  </div>
                </div>
                <button class="btn btn-outline-danger btn-sm rounded-circle p-1" onclick="deleteContact(${Number(c.contact_id)})" title="Delete Contact">
                  <i class="bi bi-trash"></i>
                </button>
              </div>

              <div class="p-2 bg-light rounded-3 small mb-3">
                <span class="text-muted d-block" style="font-size:0.75rem;">Contact Endpoint</span>
                <strong class="text-dark">${escapeHTML(c.contact)}</strong>
              </div>

              <div class="d-flex gap-2 mt-auto">
                <a href="${actionHref}" class="btn btn-outline-primary btn-sm flex-fill rounded-pill">
                  <i class="bi ${actionIcon} me-1"></i>${actionLabel}
                </a>
                <button class="btn btn-outline-danger btn-sm rounded-pill px-3" onclick="triggerEmergencySOS()" title="Dispatch Test SOS">
                  <i class="bi bi-bell-fill"></i>
                </button>
              </div>
            </div>
          </div>
        `;
      }).join("");
    } else {
      grid.innerHTML = `
        <div class="col-12 text-center py-5">
          <div class="p-4 bg-white rounded-4 border max-w-500 mx-auto">
            <i class="bi bi-people text-muted fs-1 mb-2 d-block"></i>
            <h5 class="fw-bold text-dark">No Trusted Contacts Added Yet</h5>
            <p class="text-muted small mb-3">Add family members, guardians, or friends so they can receive instant location alerts if you trigger SOS.</p>
            <button class="btn btn-primary btn-sm px-4 rounded-pill" data-bs-toggle="modal" data-bs-target="#addContactModal">
              <i class="bi bi-person-plus-fill me-1"></i> Add Your First Contact
            </button>
          </div>
        </div>
      `;
    }
  } catch (err) {
    grid.innerHTML = `
      <div class="col-12 text-center py-4 text-muted">
        Please log in to manage your trusted emergency contacts.
      </div>
    `;
  }
}

document.getElementById("addContactForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const name = document.getElementById("contactName").value.trim();
  const contact = document.getElementById("contactDetail").value.trim();
  const relationship = document.getElementById("contactRel").value;
  const alertBox = document.getElementById("contactAlert");

  try {
    const res = await fetch("/api/trusted-contacts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, contact, relationship })
    });
    const data = await res.json();

    if (data.success) {
      // Hide modal
      const modalEl = document.getElementById("addContactModal");
      const modalInstance = bootstrap.Modal.getInstance(modalEl);
      if (modalInstance) modalInstance.hide();

      document.getElementById("addContactForm").reset();
      loadContacts();

      alertBox.className = "alert alert-success small";
      alertBox.textContent = "Contact added to your emergency alert circle.";
      alertBox.classList.remove("d-none");
      setTimeout(() => alertBox.classList.add("d-none"), 4000);
    } else {
      alert(`Error: ${data.error || 'Failed to add contact.'}`);
    }
  } catch (err) {
    alert("Network error adding contact.");
  }
});

async function deleteContact(id, name) {
  if (!confirm(`Are you sure you want to remove this contact from your trusted emergency circle?`)) return;

  try {
    const res = await fetch(`/api/trusted-contacts/${id}`, { method: "DELETE" });
    const data = await res.json();
    if (data.success) {
      loadContacts();
    } else {
      alert(data.error || "Failed to delete contact.");
    }
  } catch (err) {
    alert("Network error deleting contact.");
  }
}
