let currentBdm = null;
let allOutlets = [];
let activeTier = "ALL";
let activeStatus = "ALL";
let selectedOutletCode = null;

const bdmSelect = document.getElementById("bdmSelect");
const bdmAvatar = document.getElementById("bdmAvatar");
const territoryPill = document.getElementById("territoryPill");
const outletList = document.getElementById("outletList");
const shortlistGrid = document.getElementById("shortlistGrid");
const priorityDistChart = document.getElementById("priorityDistChart");
const directoryCount = document.getElementById("directoryCount");
const detailContent = document.getElementById("detailContent");
const searchInput = document.getElementById("searchInput");
const statusFilter = document.getElementById("statusFilter");
const navDetailBtn = document.getElementById("navDetailBtn");
const sidebar = document.getElementById("sidebar");
const sidebarBackdrop = document.getElementById("sidebarBackdrop");

function escapeHtml(str) {
  if (str === null || str === undefined) return "";
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function fmtINR(val) {
  if (val === null || val === undefined) return "— (No record)";
  if (val === 0) return "₹0";
  if (val >= 100000) return `₹${(val / 100000).toFixed(2)}L`;
  if (val >= 1000) return `₹${(val / 1000).toFixed(1)}K`;
  return `₹${Math.round(val).toLocaleString("en-IN")}`;
}

function switchView(viewName) {
  document.querySelectorAll(".view").forEach(v => v.classList.remove("active"));
  document.getElementById(`view-${viewName}`).classList.add("active");
  document.querySelectorAll(".nav-item").forEach(n => n.classList.remove("active"));
  const activeNav = document.querySelector(`.nav-item[data-view="${viewName}"]`);
  if (activeNav) activeNav.classList.add("active");

  const titles = {
    dashboard: ["BDM Dashboard", "Prioritized daily visit plan"],
    directory: ["Outlet Directory", "Search and filter all assigned outlets"],
    detail: ["Outlet Visit Prep", "Performance, checklist & field outcome"],
  };
  document.getElementById("pageTitle").textContent = titles[viewName][0];
  document.getElementById("pageSubtitle").textContent = titles[viewName][1];

  sidebar.classList.remove("open");
  sidebarBackdrop.classList.remove("open");
}

async function loadBdms() {
  const res = await fetch("/api/bdms");
  const bdms = await res.json();
  bdmSelect.innerHTML = bdms
    .map(b => `<option value="${b.bdm_code}" data-name="${b.name}" data-terr="${b.territory}">${b.name} (${b.territory})</option>`)
    .join("");
  if (bdms.length > 0) {
    currentBdm = bdms[0].bdm_code;
    updateProfileHeader();
    await loadDashboard(currentBdm);
  }
}

function updateProfileHeader() {
  const opt = bdmSelect.selectedOptions[0];
  if (!opt) return;
  const name = opt.dataset.name || "BDM";
  const initials = name.split(" ").map(p => p[0]).join("").slice(0, 2).toUpperCase();
  bdmAvatar.textContent = initials;
  territoryPill.textContent = opt.dataset.terr || "";
}

async function loadDashboard(bdmCode) {
  shortlistGrid.innerHTML = `<div class="sl-meta">Loading recommendations...</div>`;
  const res = await fetch(`/api/bdm/${bdmCode}/dashboard`);
  const data = await res.json();

  allOutlets = data.outlets || [];
  const julTotal = allOutlets.reduce((sum, o) => sum + (o.jul_value || 0), 0);

  document.getElementById("statTotal").textContent = data.summary.total_outlets;
  document.getElementById("statActive").textContent = data.summary.active_jul_outlets;
  document.getElementById("statHigh").textContent = data.summary.high_priority_count;
  document.getElementById("statJulBilling").textContent = fmtINR(julTotal);

  const shortlist = (data.shortlist && data.shortlist.length) ? data.shortlist : allOutlets.slice(0, 5);
  renderShortlist(shortlist);
  renderPriorityDist(allOutlets);
  renderOutlets();
}

function renderShortlist(shortlist) {
  if (!shortlist.length) {
    shortlistGrid.innerHTML = `<div class="sl-meta">No outlets assigned to this territory.</div>`;
    return;
  }
  shortlistGrid.innerHTML = shortlist
    .map(o => `
      <div class="shortlist-item" data-code="${o.outlet_code}">
        <div class="sl-top">
          <div class="sl-name">${o.outlet_name}</div>
          <span class="badge badge-${o.priority_tier}">${o.priority_tier} · ${o.priority_score}</span>
        </div>
        <div class="sl-meta">${o.outlet_code} · ${o.outlet_type} · ${o.status}</div>
        <div class="sl-reason">${o.reasons[0] || ""}</div>
      </div>
    `)
    .join("");
  shortlistGrid.querySelectorAll(".shortlist-item[data-code]").forEach(el => {
    el.addEventListener("click", () => openOutlet(el.dataset.code));
  });
}

function renderPriorityDist(outlets) {
  const total = outlets.length || 1;
  const counts = { High: 0, Medium: 0, Low: 0 };
  outlets.forEach(o => { counts[o.priority_tier] = (counts[o.priority_tier] || 0) + 1; });

  priorityDistChart.innerHTML = ["High", "Medium", "Low"].map(tier => {
    const pct = Math.round((counts[tier] / total) * 100);
    return `
      <div class="dist-row">
        <div class="dist-labels">
          <span>${tier} Priority</span>
          <span>${counts[tier]} outlets (${pct}%)</span>
        </div>
        <div class="dist-track">
          <div class="dist-fill fill-${tier}" style="width:${pct}%"></div>
        </div>
      </div>
    `;
  }).join("");
}

function renderOutlets() {
  const q = searchInput.value.trim().toLowerCase();
  const filtered = allOutlets.filter(o => {
    if (activeTier !== "ALL" && o.priority_tier !== activeTier) return false;
    if (activeStatus !== "ALL" && o.status !== activeStatus) return false;
    if (q) {
      const hay = `${o.outlet_name} ${o.outlet_code} ${o.owner_name} ${o.outlet_type}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  directoryCount.textContent = `Showing ${filtered.length} of ${allOutlets.length} outlets`;

  if (!filtered.length) {
    outletList.innerHTML = `<div class="outlet-card">No outlets match your current filters.</div>`;
    return;
  }

  outletList.innerHTML = filtered
    .map(o => {
      const momText = o.mom_pct === null ? "N/A" : `${o.mom_pct > 0 ? "+" : ""}${o.mom_pct}%`;
      return `
        <div class="outlet-card" data-code="${o.outlet_code}">
          <div class="sl-top">
            <div>
              <div class="sl-name">${o.outlet_name}</div>
              <div class="sl-meta">${o.outlet_code} · ${o.outlet_type} · ${o.status}</div>
            </div>
            <span class="badge badge-${o.priority_tier}">${o.priority_tier} (${o.priority_score})</span>
          </div>
          <div class="card-billing">
            <span><strong>Jul:</strong> ${fmtINR(o.jul_value)}</span>
            <span><strong>Jun:</strong> ${fmtINR(o.jun_value)}</span>
            <span><strong>MoM:</strong> ${momText}</span>
          </div>
          <ul class="reason-list">
            ${o.reasons.slice(0, 2).map(r => `<li>${r}</li>`).join("")}
          </ul>
        </div>
      `;
    })
    .join("");

  outletList.querySelectorAll(".outlet-card[data-code]").forEach(el => {
    el.addEventListener("click", () => openOutlet(el.dataset.code));
  });
}

async function openOutlet(outletCode) {
  selectedOutletCode = outletCode;
  navDetailBtn.disabled = false;
  switchView("detail");
  detailContent.innerHTML = `<div class="panel">Loading outlet visit prep...</div>`;

  let data;
  try {
    const res = await fetch(`/api/outlet/${encodeURIComponent(outletCode)}`);
    if (!res.ok) {
      throw new Error(`Server returned ${res.status}`);
    }
    data = await res.json();
  } catch (err) {
    detailContent.innerHTML = `
      <div class="panel">
        <p style="margin:0 0 12px 0;color:#b91c1c;">
          Unable to load outlet visit prep. The backend server may be unavailable (${escapeHtml(err.message || "Network error")}).
        </p>
        <button id="retryOutletBtn" class="btn btn-primary" type="button">Retry</button>
      </div>
    `;
    const retryBtn = document.getElementById("retryOutletBtn");
    if (retryBtn) {
      retryBtn.addEventListener("click", () => openOutlet(outletCode));
    }
    return;
  }
  const o = data.outlet;
  const p = data.priority;
  const maxVal = Math.max(...data.billing_series.map(b => b.value || 0), 1);

  const barsHtml = data.billing_series
    .map(b => {
      const v = b.value || 0;
      const h = b.has_record ? Math.max(4, Math.round((v / maxVal) * 90)) : 0;
      const lbl = !b.has_record ? "—" : (v > 0 ? fmtINR(v) : "₹0");
      return `
        <div class="bar-col">
          <div class="bar-val">${lbl}</div>
          <div class="bar-fill" style="height:${h}px;opacity:${b.has_record ? 1 : 0.2}"></div>
          <div class="bar-lbl">${b.month.slice(5)}</div>
        </div>
      `;
    })
    .join("");

  const checklistHtml = data.checklist
    .map((item, idx) => `
      <li>
        <input type="checkbox" id="chk-${idx}" />
        <label for="chk-${idx}">${item}</label>
      </li>
    `)
    .join("");

  const visitsHtml = data.visits.length
    ? data.visits.slice(0, 6).map(v => {
        const logBadge = v.is_new_log
          ? `<span class="badge badge-Low">New Field Log</span>`
          : `<span class="badge" style="background:#f1f5f9;color:#475569">Historical Log</span>`;
        return `
        <div class="visit-item">
          <div class="sl-top">
            <strong>${escapeHtml(v.visit_date)} · ${escapeHtml(v.purpose || "Visit")}</strong>
            ${logBadge}
          </div>
          ${v.challenges ? `<div><em>Challenges:</em> ${escapeHtml(v.challenges)}</div>` : ""}
          ${v.agreed_actions ? `<div><em>Action:</em> ${escapeHtml(v.agreed_actions)}</div>` : ""}
          ${v.remarks ? `<div class="sl-meta">${escapeHtml(v.remarks)}</div>` : ""}
        </div>
      `;
      }).join("")
    : `<div class="visit-item">No previous visits recorded in May–Jul 2026.</div>`;

  detailContent.innerHTML = `
    <div class="detail-grid">
      <div style="display:flex;flex-direction:column;gap:18px;">
        <div class="panel">
          <div class="sl-top">
            <div>
              <h2 style="margin:0;font-size:1.2rem">${escapeHtml(o.outlet_name)}</h2>
              <div class="sl-meta">${escapeHtml(o.outlet_code)} · ${escapeHtml(o.outlet_type)} · ${escapeHtml(o.town)}</div>
            </div>
            <span class="badge badge-${p.priority_tier}">${p.priority_tier} (${p.priority_score})</span>
          </div>
          <div class="info-grid">
            <div><strong>Owner:</strong> ${escapeHtml(o.owner_name || "N/A")}</div>
            <div><strong>Phone:</strong> ${escapeHtml(o.phone || "N/A")}</div>
            <div><strong>Status:</strong> ${escapeHtml(o.status)}</div>
            <div><strong>Credit:</strong> ${o.credit_days !== null ? (o.credit_days === 0 ? "COD" : o.credit_days + " days") : "N/A"}</div>
          </div>
        </div>

        <div class="panel">
          <div class="panel-header"><h2>Why Prioritize This Outlet</h2></div>
          <ul class="reason-list">${p.reasons.map(r => `<li>${r}</li>`).join("")}</ul>
        </div>

        <div class="panel">
          <div class="panel-header">
            <div>
              <h2>6-Month Billing Performance</h2>
              <p class="panel-sub">Feb–Jul 2026 (— indicates no billing record)</p>
            </div>
          </div>
          <div class="bar-chart">${barsHtml}</div>
        </div>

        <div class="panel">
          <div class="panel-header"><h2>Recent Visit History (May–Jul 2026)</h2></div>
          <div>${visitsHtml}</div>
        </div>
      </div>

      <div style="display:flex;flex-direction:column;gap:18px;">
        <div class="panel">
          <div class="panel-header">
            <div>
              <h2>Personalized Conversation Checklist</h2>
              <p class="panel-sub">Preparation aid for field conversation (not persisted; max 5)</p>
            </div>
          </div>
          <ul class="checklist">${checklistHtml}</ul>
        </div>

        <div class="panel">
          <div class="panel-header"><h2>Log Visit Outcome & Follow-up</h2></div>
          <div class="note-box">Adjacent outlets cannot be separated by GPS alone; recording concrete challenges and agreed actions ensures meaningful field follow-up.</div>
          <form class="visit-form" id="visitForm">
            <div>
              <label for="vPurpose">Visit Purpose</label>
              <select id="vPurpose">
                <option value="Performance Review & Order">Performance Review & Order</option>
                <option value="Payment Collection">Payment Collection</option>
                <option value="Reactivation">Reactivation</option>
                <option value="Routine Check-in">Routine Check-in</option>
              </select>
            </div>
            <div>
              <label for="vChallenges">Challenges Identified</label>
              <input type="text" id="vChallenges" placeholder="e.g., Competitor promo, stockout on 128GB" />
            </div>
            <div>
              <label for="vActions">Agreed Actions *</label>
              <input type="text" id="vActions" required placeholder="e.g., Place 10-unit order by Friday" />
            </div>
            <div>
              <label for="vFollowUp">Follow-up Date</label>
              <input type="date" id="vFollowUp" />
            </div>
            <div>
              <label for="vRemarks">Remarks</label>
              <textarea id="vRemarks" rows="2" placeholder="Optional field notes..."></textarea>
            </div>
            <button type="submit" class="btn-primary" id="saveVisitBtn">Save Visit Outcome</button>
            <div id="visitToast"></div>
          </form>
        </div>
      </div>
    </div>
  `;

  document.getElementById("visitForm").addEventListener("submit", async e => {
    e.preventDefault();
    const btn = document.getElementById("saveVisitBtn");
    btn.disabled = true;
    const payload = {
      bdm_code: currentBdm,
      outlet_code: o.outlet_code,
      visit_date: new Date().toISOString().slice(0, 10),
      purpose: document.getElementById("vPurpose").value,
      challenges: document.getElementById("vChallenges").value,
      agreed_actions: document.getElementById("vActions").value,
      follow_up_date: document.getElementById("vFollowUp").value,
      remarks: document.getElementById("vRemarks").value,
    };
    const resp = await fetch("/api/visits", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    btn.disabled = false;
    if (resp.ok) {
      document.getElementById("visitToast").innerHTML = `<div class="toast">Visit saved persistently!</div>`;
      setTimeout(() => openOutlet(o.outlet_code), 600);
    }
  });
}

// Event Listeners
document.querySelectorAll(".nav-item[data-view]").forEach(btn => {
  btn.addEventListener("click", () => switchView(btn.dataset.view));
});

document.getElementById("viewAllOutletsBtn").addEventListener("click", () => switchView("directory"));
document.getElementById("backToDirectoryBtn").addEventListener("click", () => switchView("directory"));

document.getElementById("menuToggle").addEventListener("click", () => {
  sidebar.classList.add("open");
  sidebarBackdrop.classList.add("open");
});
sidebarBackdrop.addEventListener("click", () => {
  sidebar.classList.remove("open");
  sidebarBackdrop.classList.remove("open");
});

bdmSelect.addEventListener("change", () => {
  currentBdm = bdmSelect.value;
  selectedOutletCode = null;
  navDetailBtn.disabled = true;
  updateProfileHeader();
  switchView("dashboard");
  loadDashboard(currentBdm);
});

searchInput.addEventListener("input", renderOutlets);
statusFilter.addEventListener("change", () => {
  activeStatus = statusFilter.value;
  renderOutlets();
});

document.querySelectorAll(".pill").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".pill").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    activeTier = btn.dataset.tier;
    renderOutlets();
  });
});

loadBdms();
