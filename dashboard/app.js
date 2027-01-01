/* Interactive Operations Control Tower for Olist Brazilian E-Commerce */
(function () {
  "use strict";

  const COLORS = {
    slate: "#0F172A",
    muted: "#475569",
    grid: "#E2E8F0",
    teal: "#0D9488",
    blue: "#2563EB",
    indigo: "#4F46E5",
    amber: "#D97706",
    red: "#DC2626",
    purple: "#7C3AED",
  };

  const RDYLGN_REV_SCALE = [
    [0.0, "#059669"],
    [0.25, "#34d399"],
    [0.5, "#fef08a"],
    [0.75, "#f97316"],
    [1.0, "#dc2626"],
  ];

  const PLOT_CONFIG = { responsive: true, displayModeBar: false };

  let DATA = null;
  let activeTab = "route";
  let routeRule = "calendar";
  let selectedLaneId = "carrier";
  let corridorSortKey = "orders";
  let corridorSortDir = -1;
  let throughputMode = "overall";
  let paretoMode = "states";
  let heatmapMetric = "days";

  const simState = {
    boleto: 80,
    seller: 75,
    transitReduction: 60,
    activeHubs: new Set(["northeast_hub", "north_hub", "rj_crossdock", "south_hub"]),
  };

  const renderedTabs = new Set();

  function fmtInt(n) {
    return Number(n || 0).toLocaleString("en-US", { maximumFractionDigits: 0 });
  }
  function fmtNum(n, d = 2) {
    return Number(n || 0).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
  }
  function fmtPct(r, d = 1) {
    return `${(Number(r || 0) * 100).toFixed(d)}%`;
  }

  function escHtml(s) {
    return String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function ragClass(val, good, warn, higherBetter = true) {
    if (higherBetter) return val >= good ? "teal" : (val >= warn ? "amber" : "red");
    return val <= good ? "teal" : (val <= warn ? "amber" : "red");
  }

  function baseLayout(overrides = {}) {
    return Object.assign(
      {
        margin: { t: 22, r: 22, b: 48, l: 54 },
        paper_bgcolor: "#FFFFFF",
        plot_bgcolor: "#FFFFFF",
        font: { family: "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif", color: COLORS.slate, size: 11.5 },
        legend: { orientation: "h", y: 1.13, x: 0, bgcolor: "rgba(0,0,0,0)" },
        xaxis: { gridcolor: "#F1F5F9", zeroline: false },
        yaxis: { gridcolor: COLORS.grid, zeroline: false },
        hovermode: "closest",
      },
      overrides
    );
  }

  /* ================= TAB 1: KPI CONTROL TOWER ================= */
  function renderExecKPIs() {
    const k = DATA.summary_kpis;
    const wk = DATA.weekly_kpis;
    const cards = [
      {
        cls: ragClass(k.mean_weekly_throughput, 1000, 700, true),
        label: "Mean Weekly Throughput",
        val: `${fmtNum(k.mean_weekly_throughput, 0)} / wk`,
        sub: `Peak ${fmtInt(k.peak_weekly_throughput)} (${wk.throughput.peak_delivered_week})`,
      },
      {
        cls: ragClass(k.mean_cycle_days, 11.0, 14.0, false),
        label: "Mean Cycle Time",
        val: `${fmtNum(k.mean_cycle_days, 2)} d`,
        sub: `Median ${fmtNum(k.median_cycle_days, 1)}d · P90 ${fmtNum(k.p90_cycle_days, 1)}d`,
      },
      {
        cls: ragClass(k.mean_carrier_utilization, 0.70, 0.85, false),
        label: "Seller / Carrier Util.",
        val: `${fmtPct(k.mean_seller_utilization, 0)} / ${fmtPct(k.mean_carrier_utilization, 0)}`,
        sub: `Avg % of peak weekly capacity`,
      },
      {
        cls: ragClass(k.mean_unshipped_backlog_ratio, 0.85, 1.10, false),
        label: "Unshipped Backlog Ratio",
        val: `${fmtNum(k.mean_unshipped_backlog_ratio, 2)} wks`,
        sub: `Peak ${fmtNum(k.peak_unshipped_backlog_ratio, 2)} wks (${fmtInt(wk.utilization.mean_unshipped_wip)} avg WIP)`,
      },
      {
        cls: ragClass(k.late_delivery_rate, 0.05, 0.08, false),
        label: "Late Delivery Rate",
        val: fmtPct(k.late_delivery_rate, 1),
        sub: `${fmtInt(k.late_delivery_count)} late · Cancel/Unavail ${fmtPct(k.cancellation_rate, 2)}`,
      },
      {
        cls: ragClass(k.one_star_risk_multiplier, 3.0, 5.0, false),
        label: "1-Star Review Risk",
        val: `${fmtNum(k.one_star_risk_multiplier, 2)}x`,
        sub: `Late ${fmtPct(k.one_star_rate_late, 1)} vs On-Time ${fmtPct(k.one_star_rate_ontime, 1)}`,
      },
    ];
    document.getElementById("exec-kpi-grid").innerHTML = cards
      .map(
        (c) => `
      <div class="kpi-card ${c.cls}">
        <div class="kpi-label">${escHtml(c.label)}</div>
        <div class="kpi-value">${escHtml(c.val)}</div>
        <div class="kpi-sub">${escHtml(c.sub)}</div>
      </div>`
      )
      .join("");
  }

  function renderThroughputChart() {
    const wk = DATA.weekly_kpis;
    const x = wk.weeks;
    let traces = [];

    if (throughputMode === "overall") {
      traces = [
        {
          x,
          y: wk.throughput.delivered_total,
          type: "scatter",
          mode: "lines",
          name: "Delivered / wk",
          line: { color: COLORS.teal, width: 2.4 },
          fill: "tozeroy",
          fillcolor: "rgba(13,148,136,0.12)",
        },
        {
          x,
          y: wk.throughput.shipped_total,
          type: "scatter",
          mode: "lines",
          name: "Seller Shipped / wk",
          line: { color: COLORS.blue, width: 1.8, dash: "dot" },
        },
      ];
    } else if (throughputMode === "region") {
      const regCols = {
        Southeast: COLORS.blue,
        South: COLORS.teal,
        Northeast: COLORS.amber,
        "Central-West": COLORS.indigo,
        North: COLORS.red,
      };
      traces = Object.keys(wk.throughput.by_region).map((reg) => ({
        x,
        y: wk.throughput.by_region[reg],
        type: "scatter",
        mode: "lines",
        stackgroup: "one",
        name: reg,
        line: { color: regCols[reg] || COLORS.slate, width: 0.8 },
      }));
    } else {
      const catCols = [COLORS.blue, COLORS.teal, COLORS.amber, COLORS.indigo, COLORS.red, COLORS.purple, "#0284C7", "#64748B"];
      traces = wk.throughput.top_categories.map((cat, idx) => ({
        x,
        y: wk.throughput.by_category[cat],
        type: "scatter",
        mode: "lines",
        stackgroup: "one",
        name: cat.length > 20 ? cat.slice(0, 19) + "…" : cat,
        line: { color: catCols[idx % catCols.length], width: 0.8 },
      }));
    }

    Plotly.newPlot(
      "chart-throughput",
      traces,
      baseLayout({
        margin: { t: 28, r: 22, b: 44, l: 56 },
        hovermode: "x unified",
        yaxis: { title: "Orders / Week", gridcolor: COLORS.grid },
        xaxis: { gridcolor: "#F1F5F9" },
      }),
      PLOT_CONFIG
    );
  }

  function renderUtilizationChart() {
    const wk = DATA.weekly_kpis;
    const x = wk.weeks;
    const traces = [
      {
        x,
        y: wk.utilization.seller_util_peak.map((v) => v * 100),
        name: "Seller Util %",
        type: "scatter",
        mode: "lines",
        line: { color: COLORS.blue, width: 1.9 },
      },
      {
        x,
        y: wk.utilization.carrier_util_peak.map((v) => v * 100),
        name: "Carrier Util %",
        type: "scatter",
        mode: "lines",
        line: { color: COLORS.teal, width: 1.9 },
      },
      {
        x,
        y: wk.utilization.unshipped_backlog_ratio,
        name: "Unshipped Backlog (wks)",
        type: "scatter",
        mode: "lines",
        yaxis: "y2",
        line: { color: COLORS.amber, width: 2.0, dash: "dash" },
      },
    ];
    Plotly.newPlot(
      "chart-utilization",
      traces,
      baseLayout({
        margin: { t: 30, r: 54, b: 44, l: 50 },
        hovermode: "x unified",
        yaxis: { title: "Util % of Peak", range: [0, 112], gridcolor: COLORS.grid },
        yaxis2: { title: "Backlog (Weeks)", overlaying: "y", side: "right", showgrid: false, rangemode: "tozero" },
      }),
      PLOT_CONFIG
    );
  }

  function renderDefectsChart() {
    const wk = DATA.weekly_kpis;
    const x = wk.weeks;
    const toPct = (arr) => arr.map((v) => (v === null ? null : v * 100));
    const traces = [
      {
        x,
        y: toPct(wk.defects.late_delivery_rate),
        name: "Late Delivery %",
        type: "scatter",
        mode: "lines",
        line: { color: COLORS.red, width: 2.1 },
      },
      {
        x,
        y: toPct(wk.defects.one_star_rate),
        name: "1-Star Review %",
        type: "scatter",
        mode: "lines",
        line: { color: COLORS.indigo, width: 1.9 },
      },
      {
        x,
        y: toPct(wk.defects.cancellation_rate),
        name: "Cancel / Unavail %",
        type: "scatter",
        mode: "lines",
        line: { color: COLORS.slate, width: 1.5, dash: "dot" },
      },
    ];
    Plotly.newPlot(
      "chart-defects",
      traces,
      baseLayout({
        margin: { t: 30, r: 22, b: 44, l: 50 },
        hovermode: "x unified",
        yaxis: { title: "Defect Rate (%)", gridcolor: COLORS.grid, rangemode: "tozero" },
      }),
      PLOT_CONFIG
    );
  }

  /* ================= TAB 2: SWIMLANE PROCESS MAP ================= */
  function renderSwimlaneSVG() {
    const sw = DATA.swimlane;
    const ho = sw.handoffs;
    const lanes = sw.lanes;
    document.getElementById("swimlane-nva-pill").textContent = `Est. NVA Excess: ${fmtNum(
      ho.total.nva_total_mean_days,
      2
    )}d (${fmtPct(ho.total.nva_share_of_total)} of cycle)`;

    const laneMeta = [
      { id: "customer", y: 12, accent: "#2563EB", badgeBg: "#DBEAFE", badgeText: "#1E40AF" },
      { id: "payment", y: 108, accent: "#D97706", badgeBg: "#FEF3C7", badgeText: "#92400E" },
      { id: "seller", y: 204, accent: "#0D9488", badgeBg: "#CCFBF1", badgeText: "#115E59" },
      { id: "carrier", y: 300, accent: "#DC2626", badgeBg: "#FEE2E2", badgeText: "#991B1B" },
    ];

    const lanesMarkup = lanes
      .map((ln, idx) => {
        const m = laneMeta[idx];
        const sel = ln.id === selectedLaneId ? "selected" : "";
        return `
        <g class="swimlane-lane-group ${sel}" data-lane="${ln.id}">
          <rect class="lane-bg" x="10" y="${m.y}" width="1140" height="86" rx="10" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="1.2" />
          <rect x="10" y="${m.y}" width="212" height="86" rx="10" fill="#F1F5F9" stroke="#CBD5E1" stroke-width="1" />
          <rect x="10" y="${m.y}" width="6" height="86" rx="3" fill="${m.accent}" />
          <text x="24" y="${m.y + 30}" font-size="13.5" font-weight="700" fill="#0F172A">${ln.name}</text>
          <text x="24" y="${m.y + 49}" font-size="9.2" fill="#475569" font-family="monospace">${ln.timestamp}</text>
          <text x="24" y="${m.y + 68}" font-size="10.2" font-weight="600" fill="#334155">In: ${fmtInt(ln.entered_orders)} · Out: ${fmtInt(ln.completed_orders)}</text>
        </g>`;
      })
      .join("");

    // Process nodes, diamond SLA gates, handoff arrows, dropoffs
    const svg = `
    <svg viewBox="0 0 1160 400" width="100%" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="4-Lane Swimlane Fulfillment Process Map">
      <defs>
        <marker id="arr-slate" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
          <path d="M0,0 L8,4 L0,8 Z" fill="#334155" />
        </marker>
        <marker id="arr-red" markerWidth="7" markerHeight="7" refX="6" refY="3.5" orient="auto">
          <path d="M0,0 L7,3.5 L0,7 Z" fill="#DC2626" />
        </marker>
      </defs>

      ${lanesMarkup}

      <!-- Lane 1: Customer Start & End -->
      <rect x="232" y="30" width="166" height="50" rx="25" fill="#DBEAFE" stroke="#2563EB" stroke-width="1.6" />
      <text x="315" y="51" text-anchor="middle" font-size="12" font-weight="700" fill="#1E3A8A">Order Placed</text>
      <text x="315" y="67" text-anchor="middle" font-size="10.5" fill="#1E40AF">${fmtInt(lanes[0].entered_orders)} orders</text>

      <!-- Handoff 1 Arrow: Customer -> Payment -->
      <path d="M315,80 L315,122" stroke="#334155" stroke-width="2" fill="none" marker-end="url(#arr-slate)" />
      <rect x="325" y="88" width="150" height="26" rx="5" fill="#FEF3C7" stroke="#D97706" stroke-width="1" />
      <text x="400" y="105" text-anchor="middle" font-size="10" font-weight="700" fill="#92400E">H1: ${fmtNum(ho.h1_payment.mean_hours, 1)}h avg (${fmtPct(ho.h1_payment.share_of_total)})</text>

      <!-- Lane 2: Payment Gateway -->
      <rect x="232" y="126" width="218" height="50" rx="8" fill="#FEF3C7" stroke="#D97706" stroke-width="1.5" />
      <text x="341" y="147" text-anchor="middle" font-size="12" font-weight="700" fill="#78350F">Payment Authorization</text>
      <text x="341" y="163" text-anchor="middle" font-size="10.2" fill="#92400E">Med ${fmtNum(ho.h1_payment.median_hours, 1)}h · P90 ${fmtNum(ho.h1_payment.p90_hours, 1)}h · WIP ≈ ${fmtInt(ho.h1_payment.littles_law_wip)}</text>

      <!-- Payment dropoff -->
      <path d="M341,176 L341,188 L322,188" stroke="#DC2626" stroke-width="1.3" stroke-dasharray="3,2" fill="none" marker-end="url(#arr-red)" />
      <text x="315" y="191" text-anchor="end" font-size="9.2" fill="#991B1B" font-weight="600">${fmtInt(lanes[1].dropoff_orders)} unapproved</text>

      <!-- Handoff 2 Arrow: Payment -> Seller -->
      <path d="M450,151 L512,151 L512,218" stroke="#334155" stroke-width="2" fill="none" marker-end="url(#arr-slate)" />
      <rect x="462" y="176" width="166" height="26" rx="5" fill="#DBEAFE" stroke="#2563EB" stroke-width="1" />
      <text x="545" y="193" text-anchor="middle" font-size="10" font-weight="700" fill="#1E40AF">H2: ${fmtNum(ho.h2_seller.mean, 2)}d avg (${fmtPct(ho.h2_seller.share_of_total)})</text>

      <!-- Lane 3: Seller Pick/Pack + Diamond Gate -->
      <rect x="438" y="222" width="194" height="50" rx="8" fill="#CCFBF1" stroke="#0D9488" stroke-width="1.5" />
      <text x="535" y="243" text-anchor="middle" font-size="12" font-weight="700" fill="#115E59">Pick, Pack &amp; Carrier Tender</text>
      <text x="535" y="259" text-anchor="middle" font-size="10.2" fill="#0F766E">Med ${fmtNum(ho.h2_seller.median, 2)}d · P90 ${fmtNum(ho.h2_seller.p90, 2)}d · WIP ≈ ${fmtInt(ho.h2_seller.littles_law_wip)}</text>

      <!-- Seller SLA Diamond -->
      <polygon points="694,218 738,247 694,276 650,247" fill="#FFFFFF" stroke="#D97706" stroke-width="1.8" />
      <text x="694" y="244" text-anchor="middle" font-size="9.5" font-weight="700" fill="#92400E">SLA Gate</text>
      <text x="694" y="256" text-anchor="middle" font-size="8.7" fill="#92400E">${fmtPct(ho.h2_seller.sla_breach_rate, 1)} late</text>
      <path d="M632,247 L649,247" stroke="#334155" stroke-width="1.8" fill="none" marker-end="url(#arr-slate)" />

      <!-- Seller dropoff badge -->
      <text x="694" y="286" text-anchor="middle" font-size="9.2" fill="#991B1B" font-weight="600">${fmtInt(lanes[2].dropoff_orders)} never shipped</text>

      <!-- Handoff 3 Arrow: Seller -> Carrier -->
      <path d="M738,247 L788,247 L788,314" stroke="#334155" stroke-width="2" fill="none" marker-end="url(#arr-slate)" />
      <rect x="745" y="274" width="166" height="26" rx="5" fill="#FEE2E2" stroke="#DC2626" stroke-width="1" />
      <text x="828" y="291" text-anchor="middle" font-size="10" font-weight="700" fill="#991B1B">H3: ${fmtNum(ho.h3_carrier.mean, 2)}d avg (${fmtPct(ho.h3_carrier.share_of_total)})</text>

      <!-- Lane 4: Logistics Carrier + SLA Gate -->
      <rect x="650" y="318" width="222" height="50" rx="8" fill="#FEE2E2" stroke="#DC2626" stroke-width="1.5" />
      <text x="761" y="339" text-anchor="middle" font-size="12" font-weight="700" fill="#7F1D1D">Linehaul &amp; Last-Mile Transit</text>
      <text x="761" y="355" text-anchor="middle" font-size="10.2" fill="#991B1B">Med ${fmtNum(ho.h3_carrier.median, 1)}d · P90 ${fmtNum(ho.h3_carrier.p90, 1)}d · WIP ≈ ${fmtInt(ho.h3_carrier.littles_law_wip)}</text>

      <!-- Carrier SLA Diamond -->
      <polygon points="944,314 988,343 944,372 900,343" fill="#FFFFFF" stroke="#DC2626" stroke-width="1.8" />
      <text x="944" y="340" text-anchor="middle" font-size="9.5" font-weight="700" fill="#991B1B">Est. SLA</text>
      <text x="944" y="352" text-anchor="middle" font-size="8.7" fill="#991B1B">${fmtPct(ho.h3_carrier.sla_breach_rate, 1)} late</text>
      <path d="M872,343 L899,343" stroke="#334155" stroke-width="1.8" fill="none" marker-end="url(#arr-slate)" />

      <!-- Carrier non-delivered -->
      <text x="944" y="383" text-anchor="middle" font-size="9.2" fill="#991B1B" font-weight="600">${fmtInt(lanes[3].dropoff_orders)} in-transit / lost</text>

      <!-- Return arrow up to Customer Received -->
      <path d="M988,343 L1054,343 L1054,84" stroke="#0D9488" stroke-width="2.2" fill="none" marker-end="url(#arr-slate)" />
      <rect x="966" y="30" width="166" height="50" rx="25" fill="#CCFBF1" stroke="#0D9488" stroke-width="1.8" />
      <text x="1049" y="51" text-anchor="middle" font-size="12" font-weight="700" fill="#115E59">Delivered</text>
      <text x="1049" y="67" text-anchor="middle" font-size="10.2" fill="#0F766E">Avg ${fmtNum(ho.total.mean, 2)}d total</text>
    </svg>`;

    const wrap = document.getElementById("swimlane-svg-container");
    wrap.innerHTML = svg;
    wrap.querySelectorAll(".swimlane-lane-group").forEach((g) => {
      g.addEventListener("click", () => {
        selectedLaneId = g.getAttribute("data-lane");
        renderSwimlaneSVG();
        renderLaneInspector();
      });
    });
  }

  function renderLaneInspector() {
    const ln = DATA.swimlane.lanes.find((l) => l.id === selectedLaneId) || DATA.swimlane.lanes[3];
    const ho = DATA.swimlane.handoffs;
    let wip = ho.total.littles_law_total_wip;
    let nva = `${fmtNum(ho.total.nva_total_mean_days, 2)} d`;
    if (ln.id === "payment") {
      wip = ho.h1_payment.littles_law_wip;
      nva = `${fmtNum(ho.h1_payment.nva_mean_hours, 1)} h excess`;
    } else if (ln.id === "seller") {
      wip = ho.h2_seller.littles_law_wip;
      nva = `${fmtNum(ho.h2_seller.nva_mean_days, 2)} d overrun`;
    } else if (ln.id === "carrier") {
      wip = ho.h3_carrier.littles_law_wip;
      nva = `${fmtNum(ho.h3_carrier.nva_mean_days, 2)} d excess`;
    }

    document.getElementById("lane-inspector").innerHTML = `
      <div>
        <div class="insp-title">${ln.name} <span class="pill pill-amber" style="margin-left:6px;">${ln.bottleneck_tag}</span></div>
        <div class="insp-role">${ln.role}</div>
      </div>
      <div>
        <div class="insp-stat-label">${ln.primary_metric_label}</div>
        <div class="insp-stat-val">${ln.primary_metric_value}</div>
      </div>
      <div>
        <div class="insp-stat-label">Flow Volume (In → Out)</div>
        <div class="insp-stat-val">${fmtInt(ln.entered_orders)} → ${fmtInt(ln.completed_orders)}</div>
      </div>
      <div>
        <div class="insp-stat-label">Little's Law Avg WIP</div>
        <div class="insp-stat-val">${fmtInt(wip)} orders</div>
      </div>
      <div>
        <div class="insp-stat-label">NVA Excess Estimate</div>
        <div class="insp-stat-val">${nva}</div>
      </div>
    `;
  }

  function renderCycleDecompChart() {
    const ho = DATA.swimlane.handoffs;
    const x = ["H1 Payment", "H2 Seller", "H3 Carrier", "Total Cycle"];
    const va = [ho.h1_payment.va_mean_days, ho.h2_seller.va_mean_days, ho.h3_carrier.va_mean_days, ho.total.va_total_mean_days];
    const nva = [ho.h1_payment.nva_mean_days, ho.h2_seller.nva_mean_days, ho.h3_carrier.nva_mean_days, ho.total.nva_total_mean_days];
    const p90 = [ho.h1_payment.p90, ho.h2_seller.p90, ho.h3_carrier.p90, ho.total.p90];

    Plotly.newPlot(
      "chart-cycle-decomp",
      [
        { x, y: va, name: "Core Benchmark Flow", type: "bar", marker: { color: COLORS.teal } },
        { x, y: nva, name: "Excess Wait / Overrun (NVA)", type: "bar", marker: { color: COLORS.amber } },
        { x, y: p90, name: "P90 Tail (Days)", type: "scatter", mode: "markers+text", text: p90.map((v) => `P90 ${v.toFixed(1)}d`), textposition: "top center", marker: { color: COLORS.red, size: 10, symbol: "diamond" } },
      ],
      baseLayout({ barmode: "stack", yaxis: { title: "Days", gridcolor: COLORS.grid }, margin: { t: 32, r: 16, b: 40, l: 48 } }),
      PLOT_CONFIG
    );
  }

  function renderDelayCliffChart() {
    const rows = DATA.delay_review_cliff;
    const maxVal = Math.max(...rows.map((r) => r.one_star_rate * 100), 10);
    Plotly.newPlot(
      "chart-delay-cliff",
      [
        {
          x: rows.map((r) => r.bin),
          y: rows.map((r) => r.one_star_rate * 100),
          type: "bar",
          marker: { color: rows.map((r) => (r.is_late_bin ? COLORS.red : COLORS.teal)) },
          text: rows.map((r) => `${(r.one_star_rate * 100).toFixed(1)}%`),
          textposition: "outside",
          cliponaxis: false,
          hovertemplate: "%{x}<br>1-Star Rate: %{y:.1f}%<extra></extra>",
        },
      ],
      baseLayout({
        margin: { t: 28, r: 16, b: 76, l: 50 },
        xaxis: { tickangle: -28, gridcolor: "#F1F5F9" },
        yaxis: { title: "1-Star Review Rate (%)", gridcolor: COLORS.grid, range: [0, maxVal * 1.18] },
        showlegend: false,
      }),
      PLOT_CONFIG
    );
  }

  /* ================= TAB 3: NVA & BOTTLENECKS ================= */
  function renderPaymentSection() {
    const pay = DATA.bottlenecks.payment;
    Plotly.newPlot(
      "chart-payment",
      [
        { x: pay.map((p) => p.label), y: pay.map((p) => p.mean_hours), name: "Mean Hours", type: "bar", marker: { color: COLORS.blue } },
        { x: pay.map((p) => p.label), y: pay.map((p) => p.p90_hours), name: "P90 Hours", type: "bar", marker: { color: COLORS.amber } },
      ],
      baseLayout({
        barmode: "group",
        margin: { t: 30, r: 16, b: 36, l: 52 },
        yaxis: { title: "Approval Latency (Hours)", gridcolor: COLORS.grid },
      }),
      PLOT_CONFIG
    );

    const rowsHtml = pay
      .map(
        (p) => `<tr>
          <td><strong>${p.label}</strong></td>
          <td>${fmtInt(p.clean_orders)} (${fmtPct(p.order_share)})</td>
          <td>${fmtNum(p.mean_hours, 1)} h</td>
          <td>${fmtNum(p.p90_hours, 1)} h</td>
          <td><strong>${fmtPct(p.share_of_total_wait_hours)}</strong></td>
          <td>${fmtPct(p.cancellation_rate, 2)}</td>
        </tr>`
      )
      .join("");
    document.getElementById("table-payment").innerHTML = `
      <table>
        <thead><tr><th>Method</th><th>Orders (%)</th><th>Mean Wait</th><th>P90 Wait</th><th>Share of Wait Hrs</th><th>Cancel %</th></tr></thead>
        <tbody>${rowsHtml}</tbody>
      </table>`;
  }

  function renderSellerSection() {
    const sb = DATA.bottlenecks.seller.sla_buckets;
    Plotly.newPlot(
      "chart-seller-buckets",
      [
        {
          x: sb.map((b) => b.bucket),
          y: sb.map((b) => b.orders),
          name: "Orders",
          type: "bar",
          marker: { color: sb.map((b) => (b.is_late ? COLORS.red : COLORS.teal)) },
        },
        {
          x: sb.map((b) => b.bucket),
          y: sb.map((b) => b.late_delivery_rate * 100),
          name: "Late Delivery %",
          type: "scatter",
          mode: "lines+markers",
          yaxis: "y2",
          line: { color: COLORS.slate, width: 2.2 },
          marker: { size: 6 },
        },
      ],
      baseLayout({
        margin: { t: 30, r: 48, b: 70, l: 54 },
        xaxis: { tickangle: -24 },
        yaxis: { title: "Delivered Orders", gridcolor: COLORS.grid },
        yaxis2: { title: "Late Delivery %", overlaying: "y", side: "right", showgrid: false, rangemode: "tozero" },
      }),
      PLOT_CONFIG
    );

    const risk = DATA.bottlenecks.seller.conditional_risk;
    const conc = DATA.bottlenecks.seller.concentration;
    document.getElementById("seller-risk-summary").innerHTML = `
      <div class="callout-box">
        <h4>${risk[0].group} (${fmtPct(risk[0].share)})</h4>
        <div class="big">${fmtPct(risk[0].late_delivery_rate)} late · ${fmtPct(risk[0].one_star_rate)} 1★</div>
        <small>Avg cycle ${fmtNum(risk[0].mean_total_cycle_days, 2)}d · Mean review ${fmtNum(risk[0].mean_review_score, 2)}</small>
      </div>
      <div class="callout-box danger">
        <h4>${risk[1].group} (${fmtPct(risk[1].share)})</h4>
        <div class="big">${fmtPct(risk[1].late_delivery_rate)} late · ${fmtPct(risk[1].one_star_rate)} 1★</div>
        <small>Top 10% of sellers drive ${fmtPct(conc.top_10pct_share)} of late handoffs (${fmtInt(conc.sellers_with_10plus_orders)} sellers w/ 10+ orders)</small>
      </div>
    `;
  }

  function renderCorridorsSection() {
    const raw = DATA.bottlenecks.corridors.top20_by_volume.slice();
    const keyLabels = new Set(["SP -> SP", "SP -> RJ", "SP -> BA", "SP -> CE", "SP -> PE", "SP -> RS", "SP -> DF", "SP -> MG"]);
    const maxLate = Math.max(...raw.map((c) => c.late_rate * 100), 10);
    const maxDays = Math.max(...raw.map((c) => c.mean_carrier_days), 10);
    Plotly.newPlot(
      "chart-corridors-scatter",
      [
        {
          x: raw.map((c) => c.mean_carrier_days),
          y: raw.map((c) => c.late_rate * 100),
          text: raw.map((c) => (keyLabels.has(c.corridor) ? c.corridor : "")),
          customdata: raw.map((c) => [c.corridor, fmtInt(c.orders), c.mean_carrier_days.toFixed(1), (c.late_rate * 100).toFixed(1), (c.one_star_rate * 100).toFixed(1)]),
          hovertemplate: "<b>%{customdata[0]}</b><br>Orders: %{customdata[1]}<br>Mean Carrier: %{customdata[2]}d<br>Late Rate: %{customdata[3]}%<br>1-Star Rate: %{customdata[4]}%<extra></extra>",
          mode: "markers+text",
          textposition: "top center",
          textfont: { size: 9.5, color: COLORS.slate },
          type: "scatter",
          marker: {
            size: raw.map((c) => Math.max(10, Math.sqrt(c.orders) * 0.34)),
            color: raw.map((c) => c.one_star_rate * 100),
            colorscale: "YlOrRd",
            reversescale: true,
            showscale: true,
            colorbar: { title: "1★ %", thickness: 12 },
            line: { color: "#FFFFFF", width: 1 },
          },
        },
      ],
      baseLayout({
        margin: { t: 26, r: 24, b: 48, l: 50 },
        xaxis: { title: "Mean Carrier Transit (Days)", gridcolor: COLORS.grid, range: [3, maxDays * 1.1] },
        yaxis: { title: "Late Delivery Rate (%)", gridcolor: COLORS.grid, range: [0, maxLate * 1.18] },
        showlegend: false,
      }),
      PLOT_CONFIG
    );

    renderCorridorsTable();
  }

  function renderCorridorsTable() {
    const rows = DATA.bottlenecks.corridors.top20_by_volume.slice();
    rows.sort((a, b) => {
      const av = a[corridorSortKey] ?? 0;
      const bv = b[corridorSortKey] ?? 0;
      if (typeof av === "string") return av.localeCompare(bv) * corridorSortDir;
      return (av - bv) * corridorSortDir;
    });
    const arrow = (k) => (corridorSortKey === k ? (corridorSortDir === -1 ? " ↓" : " ↑") : "");
    const headers = [
      ["corridor", "Corridor"],
      ["orders", "Orders"],
      ["mean_carrier_days", "Mean H3"],
      ["p90_carrier_days", "P90 H3"],
      ["late_rate", "Late %"],
      ["one_star_rate", "1★ %"],
    ];
    const html = `
      <table>
        <thead><tr>${headers.map(([k, lbl]) => `<th class="sortable" data-key="${k}">${lbl}${arrow(k)}</th>`).join("")}</tr></thead>
        <tbody>
          ${rows
            .map(
              (r) => `<tr>
                <td><strong>${r.corridor}</strong></td>
                <td>${fmtInt(r.orders)}</td>
                <td>${fmtNum(r.mean_carrier_days, 1)} d</td>
                <td>${fmtNum(r.p90_carrier_days, 1)} d</td>
                <td>${fmtPct(r.late_rate, 1)}</td>
                <td>${fmtPct(r.one_star_rate, 1)}</td>
              </tr>`
            )
            .join("")}
        </tbody>
      </table>`;
    const el = document.getElementById("table-corridors");
    el.innerHTML = html;
    el.querySelectorAll("th.sortable").forEach((th) => {
      th.addEventListener("click", () => {
        const k = th.getAttribute("data-key");
        if (corridorSortKey === k) corridorSortDir *= -1;
        else {
          corridorSortKey = k;
          corridorSortDir = -1;
        }
        renderCorridorsTable();
      });
    });
  }

  /* ================= TAB 4: PARETO ================= */
  function renderParetoChart() {
    const par = DATA.pareto;
    const badgesEl = document.getElementById("pareto-badges");
    badgesEl.innerHTML = `
      <span class="pill pill-indigo">States for 80%: ${par.states.states_for_80pct} / ${par.states.total_states}</span>
      <span class="pill pill-amber">Categories for 80%: ${par.categories.categories_for_80pct} / ${par.categories.total_categories}</span>
      <span class="pill pill-red">Corridors for 80%: ${par.corridors.corridors_for_80pct} / ${par.corridors.total_corridors}</span>
    `;

    let labels = [];
    let barVals = [];
    let cumVals = null;
    let yTitle = "Late Deliveries";

    if (paretoMode === "states") {
      const items = par.states.items.slice(0, 18);
      labels = items.map((s) => `${s.state}`);
      barVals = items.map((s) => s.late_orders);
      cumVals = items.map((s) => s.cum_late_share * 100);
      document.getElementById("pareto-title").textContent = "80/20 Pareto: Top 18 Destination States by Late Delivery Volume";
    } else if (paretoMode === "states_rate") {
      const items = par.states.ranked_by_rate_200plus;
      labels = items.map((s) => `${s.state}`);
      barVals = items.map((s) => s.late_rate * 100);
      yTitle = "Late Delivery Rate (%)";
      document.getElementById("pareto-title").textContent = "Destination States Ranked by Late Delivery Rate (≥ 200 Delivered Orders)";
    } else if (paretoMode === "categories") {
      const items = par.categories.items.slice(0, 18);
      labels = items.map((c) => (c.category.length > 20 ? c.category.slice(0, 19) + "…" : c.category));
      barVals = items.map((c) => c.late_orders);
      cumVals = items.map((c) => c.cum_late_share * 100);
      document.getElementById("pareto-title").textContent = "80/20 Pareto: Top 18 Product Categories by Late Delivery Volume";
    } else {
      const items = par.corridors.items;
      labels = items.map((c) => c.corridor);
      barVals = items.map((c) => c.late_orders);
      cumVals = items.map((c) => c.cum_late_share * 100);
      document.getElementById("pareto-title").textContent = "80/20 Pareto: Top 20 Corridors by Late Delivery Volume";
    }

    const traces = [
      {
        x: labels,
        y: barVals,
        type: "bar",
        name: yTitle,
        marker: { color: paretoMode === "states_rate" ? COLORS.red : COLORS.blue },
      },
    ];
    const layout = baseLayout({
      margin: { t: 28, r: cumVals ? 54 : 20, b: 92, l: 58 },
      xaxis: { tickangle: -34, gridcolor: "#F1F5F9" },
      yaxis: { title: yTitle, gridcolor: COLORS.grid },
    });

    if (cumVals) {
      traces.push({
        x: labels,
        y: cumVals,
        type: "scatter",
        mode: "lines+markers",
        name: "Cumulative %",
        yaxis: "y2",
        line: { color: COLORS.red, width: 2.3 },
        marker: { size: 5 },
      });
      layout.yaxis2 = {
        title: "Cumulative Share (%)",
        overlaying: "y",
        side: "right",
        range: [0, 106],
        showgrid: false,
      };
      layout.shapes = [
        {
          type: "line",
          xref: "paper",
          x0: 0,
          x1: 1,
          yref: "y2",
          y0: 80,
          y1: 80,
          line: { color: COLORS.amber, width: 1.5, dash: "dash" },
        },
      ];
    }

    Plotly.newPlot("chart-pareto", traces, layout, PLOT_CONFIG);
  }

  function renderRegionHeatmap() {
    const regions = DATA.bottlenecks.corridors.regions;
    const mat = DATA.bottlenecks.corridors.region_matrix;
    const map = {};
    mat.forEach((m) => (map[`${m.origin}|${m.destination}`] = m));

    const z = [];
    const text = [];
    for (const orig of regions) {
      const zRow = [];
      const tRow = [];
      for (const dest of regions) {
        const cell = map[`${orig}|${dest}`];
        if (!cell || cell.orders === 0) {
          zRow.push(null);
          tRow.push("—");
        } else if (heatmapMetric === "days") {
          zRow.push(cell.mean_carrier_days);
          tRow.push(`${cell.mean_carrier_days.toFixed(1)}d (n=${fmtInt(cell.orders)})`);
        } else {
          zRow.push(cell.late_delivery_rate * 100);
          tRow.push(`${(cell.late_delivery_rate * 100).toFixed(1)}% (n=${fmtInt(cell.orders)})`);
        }
      }
      z.push(zRow);
      text.push(tRow);
    }

    Plotly.newPlot(
      "chart-region-heatmap",
      [
        {
          x: regions,
          y: regions,
          z,
          text,
          texttemplate: "%{text}",
          textfont: { size: 11 },
          type: "heatmap",
          colorscale: heatmapMetric === "days" ? "YlOrRd" : RDYLGN_REV_SCALE,
          reversescale: heatmapMetric === "days",
          hovertemplate: "Origin: %{y}<br>Destination: %{x}<br>%{text}<extra></extra>",
        },
      ],
      baseLayout({
        margin: { t: 18, r: 24, b: 56, l: 100 },
        xaxis: { title: "Destination Region (Customer)" },
        yaxis: { title: "Origin Region (Seller)", autorange: "reversed" },
      }),
      PLOT_CONFIG
    );
  }

  /* ================= TAB 5: REDESIGN SIMULATOR ================= */
  function interpOneStar(delay) {
    const xs = DATA.redesign.one_star_curve.midpoints;
    const ys = DATA.redesign.one_star_curve.monotone_rates;
    if (delay <= xs[0]) return ys[0];
    if (delay >= xs[xs.length - 1]) return ys[ys.length - 1];
    for (let i = 0; i < xs.length - 1; i++) {
      if (delay >= xs[i] && delay <= xs[i + 1]) {
        const t = (delay - xs[i]) / Math.max(xs[i + 1] - xs[i], 1e-9);
        return ys[i] + t * (ys[i + 1] - ys[i]);
      }
    }
    return ys[ys.length - 1];
  }

  function runBrowserSimulation() {
    const bRate = simState.boleto / 100;
    const sRate = simState.seller / 100;
    const hRate = simState.transitReduction / 100;
    const scenarios = DATA.redesign.scenarios;
    const named = Object.values(scenarios).find(s => {
      const p = s.params;
      return bRate === p.boleto_excess_reduction && sRate === p.seller_tail_reduction &&
        hRate === p.hub_excess_reduction && p.active_hubs.length === simState.activeHubs.size &&
        p.active_hubs.every(id => simState.activeHubs.has(id));
    });
    const base = scenarios.baseline;
    if (named) {
      return {
        exact: named.id, totalN: named.orders_simulated,
        baseMean: base.mean_cycle_days, newMean: named.mean_cycle_days, saved: named.mean_days_saved,
        savedPct: named.cycle_reduction_pct, dh1:named.mean_h1_saved_days,
        dh2:named.mean_h2_saved_days, dh3:named.mean_h3_saved_days,
        baseLateRate:base.late_delivery_count/base.orders_simulated,
        newLateRate:named.late_delivery_count/named.orders_simulated,
        lateEliminated:named.late_orders_eliminated, base1sRate:base.expected_one_star_rate,
        new1sRate:named.expected_one_star_rate, oneStarAvoided:named.expected_one_star_avoided,
        wipFreed:named.wip_freed_orders
      };
    }
    const cohorts = DATA.redesign.micro_cohorts;
    const lam = DATA.redesign.daily_throughput_lambda;

    let totalN = 0;
    let sumBaseTot = 0, sumNewTot = 0;
    let sumDH1 = 0, sumDH2 = 0, sumDH3 = 0;
    let baseLate = 0, newLate = 0;
    let base1s = 0, new1s = 0;

    for (let i = 0; i < cohorts.length; i++) {
      const c = cohorts[i];
      const n = c.n;
      const dh1 = bRate * c.be;
      const dh2 = sRate * c.se;
      const dh3 = simState.activeHubs.has(c.z) ? hRate * c.he : 0;

      const bTot = c.h1 + c.h2 + c.h3;
      const nTot = Math.max(0, c.h1 - dh1) + Math.max(0, c.h2 - dh2) + Math.max(0, c.h3 - dh3);
      const bDy = c.dy;
      const nDy = bDy - (dh1 + dh2 + dh3);

      totalN += n;
      sumBaseTot += n * bTot;
      sumNewTot += n * nTot;
      sumDH1 += n * dh1;
      sumDH2 += n * dh2;
      sumDH3 += n * dh3;
      if (bDy > 0) baseLate += n;
      if (nDy > 0) newLate += n;
      base1s += n * interpOneStar(bDy);
      new1s += n * interpOneStar(nDy);
    }

    const baseMean = sumBaseTot / totalN;
    const newMean = sumNewTot / totalN;
    const saved = baseMean - newMean;

    return {
      totalN,
      baseMean,
      newMean,
      saved,
      savedPct: saved / baseMean,
      dh1: sumDH1 / totalN,
      dh2: sumDH2 / totalN,
      dh3: sumDH3 / totalN,
      baseLateRate: baseLate / totalN,
      newLateRate: newLate / totalN,
      lateEliminated: baseLate - newLate,
      base1sRate: base1s / totalN,
      new1sRate: new1s / totalN,
      oneStarAvoided: Math.max(0, base1s - new1s),
      wipFreed: lam * saved,
    };
  }

  function renderHubToggles() {
    const benchmarks = DATA.redesign.hub_benchmarks;
    const wrap = document.getElementById("hub-toggles");
    wrap.innerHTML = DATA.redesign.hub_ids
      .map((hid) => {
        const hb = benchmarks[hid];
        const checked = simState.activeHubs.has(hid) ? "checked" : "";
        const activeCls = simState.activeHubs.has(hid) ? "active" : "";
        return `
        <label class="hub-chip ${activeCls}" data-hub="${hid}">
          <input type="checkbox" ${checked} />
          <span>${hb.label.split("(")[0].trim()}</span>
          <small style="color:#64748b;">(${fmtInt(hb.orders)} ord · ${fmtNum(hb.current_mean_carrier_days, 1)}d→${fmtNum(hb.target_carrier_days, 1)}d)</small>
        </label>`;
      })
      .join("");

    wrap.querySelectorAll(".hub-chip").forEach((chip) => {
      const inp = chip.querySelector("input");
      inp.addEventListener("change", () => {
        const hid = chip.getAttribute("data-hub");
        if (inp.checked) simState.activeHubs.add(hid);
        else simState.activeHubs.delete(hid);
        chip.classList.toggle("active", inp.checked);
        clearPresetActive();
        updateSimulator();
      });
    });
  }

  function clearPresetActive() {
    document.querySelectorAll("#preset-buttons .preset-btn").forEach((b) => b.classList.remove("active"));
  }

  function updateSimulator() {
    document.getElementById("val-boleto").textContent = `${simState.boleto}%`;
    document.getElementById("val-seller").textContent = `${simState.seller}%`;
    document.getElementById("val-hub").textContent = `${simState.transitReduction}%`;

    const res = runBrowserSimulation();
    const rd = DATA.redesign, a = rd.route.assignment;
    document.getElementById("sim-parity-note").textContent = res.exact ?
      `Order-level result · ${fmtInt(res.totalN)} orders · ${fmtPct(rd.scenarios[res.exact].calendar_late_rate,2)} late by calendar day` :
      `Approximate custom result · ${fmtInt(rd.micro_cohorts.length)} groups. The combined preset differs from its grouped estimate by ${rd.simulator_parity.late_rate_abs_diff_pp.toFixed(3)} percentage points.`;
    document.querySelectorAll("#preset-buttons .preset-btn").forEach(btn => {
      btn.classList.toggle("active", btn.dataset.preset === res.exact);
      btn.setAttribute("aria-pressed", String(btn.dataset.preset === res.exact));
    });
    document.getElementById("assignment-note").textContent =
      `Combined preset comparison · Removing ${fmtPct(a.fraction,0)} of excess transit on every eligible order gives ${fmtPct(a.partial_rate,2)} late. Randomly assigning the full reduction to ${fmtPct(a.fraction,0)} of eligible orders gives ${fmtPct(a.random_rate,2)} in expectation. Ratings are associations. All changes are modeled.`;
    const cards = [
      {
        cls: "indigo",
        label: "Simulated Cycle Time",
        val: `${fmtNum(res.newMean, 2)} d`,
        sub: `vs. ${fmtNum(res.baseMean, 2)} d baseline`,
        delta: res.saved > 0.005 ? `-${fmtNum(res.saved, 2)} d (-${fmtPct(res.savedPct, 1)})` : "No change",
      },
      {
        cls: "red",
        label: "Simulated Late Rate",
        val: fmtPct(res.newLateRate, 2),
        sub: `vs. ${fmtPct(res.baseLateRate, 2)} baseline`,
        delta: res.lateEliminated > 0 ? `${fmtInt(res.lateEliminated)} fewer late orders` : "No change",
      },
      {
        cls: "teal",
        label: "Fewer late orders",
        val: fmtInt(res.lateEliminated),
        sub: `${fmtPct(res.lateEliminated / Math.max(res.baseLateRate * res.totalN, 1), 1)} of all late orders`,
        delta: "Modeled change",
      },
      {
        cls: "amber",
        label: "Fewer one-star ratings",
        val: `~${fmtInt(res.oneStarAvoided)}`,
        sub: `Exp. ${fmtPct(res.new1sRate, 2)} vs ${fmtPct(res.base1sRate, 2)}`,
        delta: "Association only",
      },
      {
        cls: "blue",
        label: "Little's Law WIP Freed",
        val: `${fmtInt(res.wipFreed)}`,
        sub: `Orders out of pipeline`,
        delta: `At λ=${fmtNum(DATA.redesign.daily_throughput_lambda, 1)}/d`,
      },
    ];

    document.getElementById("sim-kpi-grid").innerHTML = cards
      .map(
        (c) => `
      <div class="kpi-card ${c.cls}">
        <div class="kpi-label">${c.label}</div>
        <div class="kpi-value">${c.val}</div>
        <div class="kpi-sub">${c.sub}</div>
        <span class="kpi-delta ${res.saved > 0.005 ? "delta-good" : "delta-neutral"}">${c.delta}</span>
      </div>`
      )
      .join("");

    // Waterfall chart
    Plotly.newPlot(
      "chart-sim-waterfall",
      [
        {
          type: "waterfall",
          x: ["Baseline Cycle", "Payment", "Seller", "Transit", "Simulated Future"],
          measure: ["absolute", "relative", "relative", "relative", "total"],
          y: [res.baseMean, -res.dh1, -res.dh2, -res.dh3, res.newMean],
          text: [
            `${res.baseMean.toFixed(2)}d`,
            `-${res.dh1.toFixed(2)}d`,
            `-${res.dh2.toFixed(2)}d`,
            `-${res.dh3.toFixed(2)}d`,
            `${res.newMean.toFixed(2)}d`,
          ],
          textposition: "outside",
          increasing: { marker: { color: COLORS.red } },
          decreasing: { marker: { color: COLORS.teal } },
          totals: { marker: { color: COLORS.indigo } },
          connector: { line: { color: "#CBD5E1", width: 1.5, dash: "dot" } },
        },
      ],
      baseLayout({
        margin: { t: 28, r: 20, b: 54, l: 50 },
        yaxis: { title: "Mean Cycle Time (Days)", gridcolor: COLORS.grid, range: [0, res.baseMean * 1.18] },
        showlegend: false,
      }),
      PLOT_CONFIG
    );

    // Scenario comparison including live state
    const scens = DATA.redesign.scenarios;
    const labels = ["Baseline", "Boleto 80%", "Seller 75%", "Hubs 60%", "Your Live Mix"];
    const lateArr = [
      scens.baseline.late_delivery_rate * 100,
      scens.payment_only.late_delivery_rate * 100,
      scens.seller_sla_only.late_delivery_rate * 100,
      scens.regional_hubs_only.late_delivery_rate * 100,
      res.newLateRate * 100,
    ];
    const osArr = [
      scens.baseline.expected_one_star_rate * 100,
      scens.payment_only.expected_one_star_rate * 100,
      scens.seller_sla_only.expected_one_star_rate * 100,
      scens.regional_hubs_only.expected_one_star_rate * 100,
      res.new1sRate * 100,
    ];
    Plotly.newPlot(
      "chart-sim-compare",
      [
        { x: labels, y: lateArr, name: "Late Delivery %", type: "bar", marker: { color: COLORS.red } },
        { x: labels, y: osArr, name: "Expected 1-Star %", type: "bar", marker: { color: COLORS.indigo } },
      ],
      baseLayout({
        barmode: "group",
        margin: { t: 30, r: 20, b: 46, l: 50 },
        yaxis: { title: "Rate (%)", gridcolor: COLORS.grid, rangemode: "tozero" },
      }),
      PLOT_CONFIG
    );
  }

  /* ================= TAB ROUTING & INIT ================= */
  function renderTab(tabId) {
    if (tabId === "route") {
      renderRoute();
    } else if (tabId === "kpis") {
      if (!renderedTabs.has("kpis")) {
        renderExecKPIs();
        renderThroughputChart();
        renderUtilizationChart();
        renderDefectsChart();
        renderedTabs.add("kpis");
      } else {
        ["chart-throughput", "chart-utilization", "chart-defects"].forEach((id) => Plotly.Plots.resize(id));
      }
    } else if (tabId === "swimlane") {
      if (!renderedTabs.has("swimlane")) {
        renderSwimlaneSVG();
        renderLaneInspector();
        renderCycleDecompChart();
        renderDelayCliffChart();
        renderedTabs.add("swimlane");
      } else {
        ["chart-cycle-decomp", "chart-delay-cliff"].forEach((id) => Plotly.Plots.resize(id));
      }
    } else if (tabId === "bottlenecks") {
      if (!renderedTabs.has("bottlenecks")) {
        renderPaymentSection();
        renderSellerSection();
        renderCorridorsSection();
        renderedTabs.add("bottlenecks");
      } else {
        ["chart-payment", "chart-seller-buckets", "chart-corridors-scatter"].forEach((id) => Plotly.Plots.resize(id));
      }
    } else if (tabId === "pareto") {
      if (!renderedTabs.has("pareto")) {
        renderParetoChart();
        renderRegionHeatmap();
        renderedTabs.add("pareto");
      } else {
        ["chart-pareto", "chart-region-heatmap"].forEach((id) => Plotly.Plots.resize(id));
      }
    } else if (tabId === "redesign") {
      if (!renderedTabs.has("redesign")) {
        renderHubToggles();
        updateSimulator();
        renderedTabs.add("redesign");
      } else {
        ["chart-sim-waterfall", "chart-sim-compare"].forEach((id) => Plotly.Plots.resize(id));
      }
    }
  }

  function renderRoute() {
    const r = DATA.redesign.route, current = r[routeRule], lane = current.lane;
    const text = (id,value) => { document.getElementById(id).textContent = value; };
    text("route-share",fmtPct(lane.met_share,2));
    text("route-count",`${fmtInt(lane.handoff_met)} of ${fmtInt(lane.late)} late deliveries · ${fmtInt(lane.orders)} total orders on the route.`);
    const groups = [lane,current.single,current.national];
    const labels = ["SP → RJ","One seller¹","Brazil"];
    const traces = [true,false].map(met => ({
      name:met ? "On time" : "Late", type:"bar", orientation:"h", y:labels,
      x:groups.map(g => (met ? g.met_share : 1-g.met_share) * 100),
      text:groups.map(g => fmtPct(met ? g.met_share : 1-g.met_share,1)),textposition:"inside",
      insidetextanchor:"middle",textfont:{size:13,color:met ? "white" : "#362b16"},
      marker:{color:met ? "#3653ac" : "#f6c574"},
      customdata:groups.map(g=>fmtInt(met ? g.handoff_met : g.handoff_late)),
      hovertemplate:"%{y} · %{customdata} orders<extra>%{fullData.name}</extra>"
    }));
    Plotly.react("route-plot",traces,baseLayout({
      barmode:"stack",bargap:.3,height:210,margin:{t:8,l:78,r:8,b:45},
      legend:{orientation:"h",y:-.1,x:0},uniformtext:{minsize:9,mode:"hide"},
      xaxis:{visible:false,range:[0,100],fixedrange:true},
      yaxis:{fixedrange:true,autorange:"reversed",tickfont:{size:12},automargin:true}
    }),PLOT_CONFIG);
    text("route-compare",`¹ Single-seller SP → RJ orders only. ${fmtInt(current.single.handoff_met)} of ${fmtInt(current.single.late)} late deliveries met the seller deadline.`);
    text("route-midnight",`${fmtInt(r.midnight)} of ${fmtInt(r.orders)} promises are recorded at midnight. Counting the full promised day as on time changes ${fmtInt(r.changed)} orders nationwide.`);
    document.getElementById("rule-table").innerHTML = ["calendar","timestamp"].map(rule => {
      const row = r[rule];
      return `<tr class="${routeRule===rule?"selected-rule":""}"><th scope="row">${rule==="calendar"?"End of day":"Stored time"}</th>
        <td>${fmtInt(row.national.late)} (${fmtPct(row.national.late_rate,2)})</td><td>${fmtInt(row.lane.late)}</td>
        <td>${fmtInt(row.lane.handoff_met)} (${fmtPct(row.lane.met_share,2)})</td></tr>`;
    }).join("");
    text("route-detail",`Compare like seasons. The on-time handoff share among late route orders was ${fmtPct(current.year["2017"].met_share,1)} in 2017 and ${fmtPct(current.year["2018"].met_share,1)} in 2018.`);
    renderPilot();
  }

  function renderPilot() {
    const pilot = DATA.redesign.route.pilot;
    const sample = pilot.cases[Number(document.getElementById("pilot-target").value)];
    const fee = document.getElementById("pilot-fee");
    const result = sample[routeRule];
    const cost = fee.valueAsNumber * pilot.eligible;
    const each = result.incremental_on_time ? cost/result.incremental_on_time : null;
    const money = v => "R$" + fmtNum(v,2);
    document.getElementById("pilot-size").textContent =
      `${fmtInt(pilot.eligible)} single-seller orders · ${fmtPct(pilot.time_fraction,0)} of excess transit removed · payment and seller times unchanged.`;
    const valid = fee.validity.valid && Number.isFinite(cost);
    document.getElementById("pilot-output").innerHTML = !valid ? "Enter a cost from 0 to 1,000 in increments of 0.25." :
      `<strong>${each===null ? "No improvement" : money(each)}</strong> per extra on-time delivery
        <p>${money(cost)} ÷ ${fmtInt(result.incremental_on_time)} additional on-time orders. Modeled P90 transit falls from ${fmtNum(pilot.p90_days,1)} to ${fmtNum(sample.p90_days,1)} days.</p>`;
    document.getElementById("pilot-rule").textContent =
      `Illustrative ceiling · ${money(pilot.ceiling_brl)} per additional on-time delivery. ${valid && each!==null && each<=pilot.ceiling_brl ? "Within budget for a controlled test." : "Revisit the cost before testing."} These estimates assume the extra fee applies to every eligible shipment.`;
  }

  function renderHubBudget() {
    const model = DATA.redesign.route.hub_economics;
    const rule = document.getElementById("budget-rule").value;
    const share = document.getElementById("budget-share").value;
    const inputs = ["unit", "benefit", "fixed"].map(id => document.getElementById("budget-" + id));
    const rows = document.getElementById("budget-cards");
    const note = document.getElementById("budget-note");
    if (inputs.some(input => !input.validity.valid || !Number.isFinite(input.valueAsNumber))) {
      rows.replaceChildren();
      note.textContent = "Enter nonnegative costs and values in BRL with up to two decimal places, within the input limits.";
      return;
    }
    // Work in integer cents, including values entered directly in the browser.
    const [unit, benefit, fixed] = inputs.map(input => Math.round(100 * input.valueAsNumber));
    const currency = cents => (cents < 0 ? "−" : "") + "R$" + fmtNum(Math.abs(cents)/100, 2);
    const options = model.areas.map(area => {
      const recovered = area.cases[share][rule].recovered;
      const cost = area.orders * unit + fixed;
      const remaining = recovered * benefit - cost;
      return {area, recovered, cost, remaining};
    });
    rows.innerHTML = options.map(({area,recovered,cost,remaining}) => `
      <article class="hub-card" data-hub-budget="${area.id}">
        <h3>${area.label}</h3>
        <span>${fmtInt(area.orders)} shipments · ${fmtNum(area.target_days)} day target</span>
        <dl>
          <div><dt>Extra on time</dt><dd class="budget-gain">${fmtInt(recovered)}</dd></div>
          <div><dt>Total cost</dt><dd>${currency(cost)}</dd></div>
          <div><dt>Cost per extra</dt><dd>${recovered ? currency(cost/recovered) : "—"}</dd></div>
        </dl>
        <div class="budget-balance ${remaining < 0 ? 'negative' : ''}">${currency(remaining)}</div>
        <span>${remaining < 0 ? "Over budget" : (remaining === 0 ? "No budget remaining" : "Budget remaining")}</span>
        <p>${area.target_source.replace("->"," → ")}</p>
      </article>`).join("");
    const supported = options.filter(x => x.recovered > 0 && x.remaining >= 0);
    note.textContent = `${supported.length} of ${options.length} options cover the entered costs with a positive on-time gain. These figures are modeled limits for this sample. Real hub operating costs and customer value are unknown.`;
  }

  function wireControls() {
    const model = DATA.redesign.route.hub_economics;
    document.getElementById("budget-unit").value = model.fee_brl.toFixed(2);
    document.getElementById("budget-benefit").value = model.ceiling_brl.toFixed(2);
    document.querySelectorAll(".hub-budget select").forEach(el => el.addEventListener("change",renderHubBudget));
    document.querySelectorAll(".hub-budget input").forEach(el => el.addEventListener("input",renderHubBudget));
    renderHubBudget();
    const pilot = DATA.redesign.route.pilot;
    const targets = document.getElementById("pilot-target");
    targets.innerHTML = pilot.cases.map((c,i) => `<option value="${i}">${c.target_days} days</option>`).join("");
    targets.value = "1";
    targets.addEventListener("change",renderPilot);
    const fee = document.getElementById("pilot-fee");
    fee.value = pilot.extra_per_order_brl.toFixed(2);
    fee.addEventListener("input",renderPilot);
    const rules = document.querySelectorAll("#rule button");
    rules.forEach(btn => btn.addEventListener("click", () => {
      routeRule = btn.dataset.rule;
      rules.forEach(b => { b.classList.toggle("active",b===btn); b.setAttribute("aria-pressed",String(b===btn)); });
      renderRoute();
    }));
    const tabBtns = Array.from(document.querySelectorAll(".tab-btn"));
    const activateTab = (btn, moveFocus = false) => {
      const target = btn.getAttribute("data-tab");
      if (target === activeTab && !moveFocus) return;
      activeTab = target;
      tabBtns.forEach((b) => {
        const isAct = b === btn;
        b.classList.toggle("active", isAct);
        b.setAttribute("aria-selected", String(isAct));
        b.setAttribute("tabindex", isAct ? "0" : "-1");
      });
      document.querySelectorAll(".tab-panel").forEach((p) => {
        const isAct = p.id === `tab-${target}`;
        p.classList.toggle("active", isAct);
        p.setAttribute("aria-hidden", String(!isAct));
      });
      if (moveFocus) btn.focus();
      renderTab(target);
    };
    tabBtns.forEach((btn, idx) => {
      const target = btn.getAttribute("data-tab");
      const panel = document.getElementById(`tab-${target}`);
      if (!btn.id) btn.id = `tab-btn-${target}`;
      btn.setAttribute("aria-controls", `tab-${target}`);
      btn.setAttribute("tabindex", btn.classList.contains("active") ? "0" : "-1");
      if (panel) {
        panel.setAttribute("role", "tabpanel");
        panel.setAttribute("aria-labelledby", btn.id);
        panel.setAttribute("aria-hidden", String(!panel.classList.contains("active")));
      }
      btn.addEventListener("click", () => activateTab(btn, false));
      btn.addEventListener("keydown", (e) => {
        if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
          e.preventDefault();
          const step = e.key === "ArrowRight" ? 1 : -1;
          activateTab(tabBtns[(idx + step + tabBtns.length) % tabBtns.length], true);
        } else if (e.key === "Home") {
          e.preventDefault();
          activateTab(tabBtns[0], true);
        } else if (e.key === "End") {
          e.preventDefault();
          activateTab(tabBtns[tabBtns.length - 1], true);
        }
      });
    });

    document.querySelectorAll("#throughput-mode .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        throughputMode = btn.getAttribute("data-mode");
        document.querySelectorAll("#throughput-mode .seg-btn").forEach((b) => b.classList.toggle("active", b === btn));
        renderThroughputChart();
      });
    });

    document.querySelectorAll("#pareto-mode .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        paretoMode = btn.getAttribute("data-mode");
        document.querySelectorAll("#pareto-mode .seg-btn").forEach((b) => b.classList.toggle("active", b === btn));
        renderParetoChart();
      });
    });

    document.querySelectorAll("#heatmap-metric .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        heatmapMetric = btn.getAttribute("data-metric");
        document.querySelectorAll("#heatmap-metric .seg-btn").forEach((b) => b.classList.toggle("active", b === btn));
        renderRegionHeatmap();
      });
    });

    const sliderMap = [
      ["slider-boleto", "boleto"],
      ["slider-seller", "seller"],
      ["slider-hub", "transitReduction"],
    ];
    sliderMap.forEach(([id, key]) => {
      document.getElementById(id).addEventListener("input", (e) => {
        simState[key] = Number(e.target.value);
        clearPresetActive();
        updateSimulator();
      });
    });

    document.querySelectorAll("#preset-buttons .preset-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const key = btn.getAttribute("data-preset");
        const sc = DATA.redesign.scenarios[key];
        if (!sc) return;
        simState.boleto = Math.round(sc.params.boleto_excess_reduction * 100);
        simState.seller = Math.round(sc.params.seller_tail_reduction * 100);
        simState.transitReduction = Math.round(sc.params.hub_excess_reduction * 100);
        simState.activeHubs = new Set(sc.params.active_hubs);
        document.getElementById("slider-boleto").value = simState.boleto;
        document.getElementById("slider-seller").value = simState.seller;
        document.getElementById("slider-hub").value = simState.transitReduction;
        document.querySelectorAll("#preset-buttons .preset-btn").forEach((b) => b.classList.toggle("active", b === btn));
        renderHubToggles();
        updateSimulator();
      });
    });

    let resizeTimer = null;
    window.addEventListener("resize", () => {
      clearTimeout(resizeTimer);
      resizeTimer = setTimeout(() => renderTab(activeTab), 120);
    });
  }

  function hydrateHeaderAndFooter() {
    const a = DATA.audit;
    const wk = DATA.weekly_kpis.active_window;

    document.getElementById("header-subtitle").textContent =
      `Brazil · ${a.date_range.min_purchase.slice(0,4)}–${a.date_range.max_purchase.slice(0,4)} · ${fmtInt(a.clean_cycle_orders)} complete deliveries`;
    document.getElementById("pill-orders").textContent = `${fmtInt(a.total_orders)} orders`;
    document.getElementById("pill-window").textContent = `Weekly series · ${wk.start} to ${wk.end}`;
    document.getElementById("footer-audit").textContent =
      `${fmtInt(a.excluded_delivered_orders)} delivered timestamp anomalies excluded (${fmtPct(a.excluded_delivered_pct, 2)})`;
  }

  async function boot() {
    if (window.OLIST_DASHBOARD_DATA) {
      DATA = window.OLIST_DASHBOARD_DATA;
    } else {
      const resp = await fetch("data/dashboard_data.json");
      DATA = await resp.json();
    }
    hydrateHeaderAndFooter();
    wireControls();
    renderTab("route");
  }

  document.addEventListener("DOMContentLoaded", boot);
})();
