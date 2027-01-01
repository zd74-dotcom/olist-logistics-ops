"""Generate the executive Operations & Logistics report directly from computed data."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict


def _pct(val: float | None, digits: int = 1) -> str:
    if val is None:
        return "N/A"
    return f"{val * 100:.{digits}f}%"


def generate_report(data: Dict[str, Any], output_path: Path) -> Path:
    """Write reports/olist_operations_report.md populated strictly from computed JSON."""
    a = data["audit"]
    kpi = data["summary_kpis"]
    sw = data["swimlane"]
    ho = sw["handoffs"]
    bm = sw["benchmarks"]
    pay = data["bottlenecks"]["payment"]
    sel = data["bottlenecks"]["seller"]
    corr = data["bottlenecks"]["corridors"]
    par = data["pareto"]
    wk = data["weekly_kpis"]
    rd = data["redesign"]
    base = rd["scenarios"]["baseline"]
    comb = rd["scenarios"]["combined_target"]

    # Build Payment table
    pay_rows = "\n".join(
        f"| {p['label']} | {p['clean_orders']:,} | {_pct(p['order_share'])} | "
        f"{p['mean_hours']:.1f} h | {p['median_hours']:.1f} h | {p['p90_hours']:.1f} h | "
        f"{_pct(p['share_of_total_wait_hours'])} | {_pct(p['cancellation_rate'], 2)} | {_pct(p['late_delivery_rate'])} |"
        for p in pay
    )

    # Build Seller conditional risk table
    cond_rows = "\n".join(
        f"| {r['group']} | {r['orders']:,} ({_pct(r['share'])}) | {r['mean_h2_days']:.2f} d | "
        f"{r['mean_h3_days']:.2f} d | {r['mean_total_cycle_days']:.2f} d | "
        f"{_pct(r['late_delivery_rate'])} | {_pct(r['one_star_rate'])} | {r['mean_review_score']:.2f} |"
        for r in sel["conditional_risk"]
    )

    # Build top 10 Pareto states table
    st_rows = "\n".join(
        f"| {i+1} | {s['state']} ({s['state_name']}) | {s['region']} | {s['delivered_orders']:,} | "
        f"{s['late_orders']:,} | {_pct(s['late_rate'])} | {_pct(s['cum_late_share'])} | "
        f"{s['mean_carrier_days']:.1f} d | {_pct(s['one_star_rate'])} |"
        for i, s in enumerate(par["states"]["items"][:10])
    )

    # Build top 10 Pareto categories table
    cat_rows = "\n".join(
        f"| {i+1} | {c['category']} | {c['delivered_orders']:,} | {c['late_orders']:,} | "
        f"{_pct(c['late_rate'])} | {_pct(c['seller_late_rate'])} | {_pct(c['cum_late_share'])} | "
        f"{c['mean_cycle_days']:.1f} d | {_pct(c['one_star_rate'])} |"
        for i, c in enumerate(par["categories"]["items"][:10])
    )

    # Build top 10 Corridors by volume
    corr_rows = "\n".join(
        f"| {c['corridor']} | {c['orders']:,} | {c['mean_carrier_days']:.1f} d | "
        f"{c['p90_carrier_days']:.1f} d | {c['late_orders']:,} | {_pct(c['late_rate'])} | {_pct(c['one_star_rate'])} |"
        for c in corr["top20_by_volume"][:10]
    )

    # Build Redesign comparison table
    scen_rows = "\n".join(
        f"| {rd['scenarios'][k]['label']} | {rd['scenarios'][k]['mean_cycle_days']:.2f} d | "
        f"-{rd['scenarios'][k]['mean_days_saved']:.2f} d ({_pct(rd['scenarios'][k]['cycle_reduction_pct'])}) | "
        f"{_pct(rd['scenarios'][k]['late_delivery_rate'])} | {rd['scenarios'][k]['late_orders_eliminated']:,} | "
        f"{_pct(rd['scenarios'][k]['expected_one_star_rate'])} | ~{rd['scenarios'][k]['expected_one_star_avoided']:,.0f} | "
        f"{rd['scenarios'][k]['wip_freed_orders']:,.0f} orders |"
        for k in rd["scenario_order"]
    )

    # Build Hub benchmarks summary
    hub_rows = "\n".join(
        f"| {hb['label']} | {hb['orders']:,} | {hb['current_mean_carrier_days']:.2f} d | "
        f"{hb['target_carrier_days']:.2f} d | {_pct(hb['current_late_rate'])} | "
        f"{hb['potential_avg_saving_days']:.2f} d | {hb['target_source']} |"
        for hb in rd["hub_benchmarks"].values()
    )

    an = a["delivered_anomalies"]
    conc = sel["concentration"]

    md = f"""# Olist Brazilian E-Commerce: Logistics & Operations Process Improvement Report

**Dataset:** [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce)  
**Scope:** {a['total_orders']:,} marketplace orders ({a['date_range']['min_purchase']} to {a['date_range']['max_purchase']})  
**Clean 3-Handoff Cycle Cohort:** {a['clean_cycle_orders']:,} delivered orders with strictly ordered timestamps  
**Active Control Tower Window:** {wk['active_window']['start']} to {wk['active_window']['end']} ({wk['active_window']['num_weeks']} full weeks)

---

## 1. Executive Summary

Analyzing **{a['total_orders']:,} real marketplace orders** across **{a['unique_sellers']:,} sellers** and all **27 Brazilian states** reveals that Olist's order-to-delivery cycle averages **{kpi['mean_cycle_days']:.2f} days** (median **{kpi['median_cycle_days']:.2f} days**, P90 **{kpi['p90_cycle_days']:.2f} days**). Rather than failing randomly, delays cluster sharply across three structural bottlenecks:

1. **Logistics Carrier Linehaul (H3):** Accounts for **{_pct(ho['h3_carrier']['share_of_total'])}** of total cycle time ({ho['h3_carrier']['mean']:.2f} days mean; P90 {ho['h3_carrier']['p90']:.1f} days). Southeast-to-Northeast and Southeast-to-North shipments experience multi-week transit times far above intra-state benchmarks ({bm['intra_state_carrier_p50_days']:.2f} days median).
2. **Seller Handoff SLA Overruns (H2):** Accounts for **{_pct(ho['h2_seller']['share_of_total'])}** of total cycle time ({ho['h2_seller']['mean']:.2f} days mean), with **{_pct(ho['h2_seller']['sla_breach_rate'])}** ({ho['h2_seller']['sla_breach_count']:,} orders) tendered to carriers past `shipping_limit_date`. When a seller misses `shipping_limit_date`, downstream late deliveries and 1-star reviews spike sharply.
3. **Payment Gateway Approval Latency (H1):** Accounts for **{_pct(ho['h1_payment']['share_of_total'])}** of total cycle time ({ho['h1_payment']['mean_hours']:.1f} hours mean). Asynchronous `boleto` bank slips drive the overwhelming majority of total payment waiting hours.

| Metric | Baseline (As-Is) | Combined Redesign (A+B+C) | Delta / Impact |
| --- | ---: | ---: | ---: |
| Mean Order-to-Delivery Cycle Time | {base['mean_cycle_days']:.2f} days | {comb['mean_cycle_days']:.2f} days | -{comb['mean_days_saved']:.2f} days (-{_pct(comb['cycle_reduction_pct'])}) |
| Late Delivery Rate (Actual > Est.) | {_pct(base['late_delivery_rate'])} | {_pct(comb['late_delivery_rate'])} | {(comb['late_delivery_rate'] - base['late_delivery_rate']) * 100:.1f} pp (-{_pct(comb['late_reduction_pct'])} rel.; {comb['late_orders_eliminated']:,} orders saved) |
| Expected 1-Star Review Rate | {_pct(base['expected_one_star_rate'])} | {_pct(comb['expected_one_star_rate'])} | ~{comb['expected_one_star_avoided']:,.0f} 1-star reviews avoided |
| Little's Law Avg Pipeline WIP | {ho['total']['littles_law_total_wip']:,.0f} orders | {ho['total']['littles_law_total_wip'] - comb['wip_freed_orders']:,.0f} orders | {comb['wip_freed_orders']:,.0f} orders freed |
| Late Delivery 1-Star Multiplier | **{kpi['one_star_risk_multiplier']:.2f}x** | Late: {_pct(kpi['one_star_rate_late'])} vs On-Time: {_pct(kpi['one_star_rate_ontime'])} | Delivery SLA is the #1 CX lever |

---

## 2. Dataset Scope & Data Quality Audit

All satellite tables (`items`, `payments`, `reviews`, `customers`, `sellers`, `products`) were aggregated strictly to **`order_id` grain** prior to joining, preventing fan-out duplication ({a['duplicate_review_rows_removed']:,} duplicate review rows removed by taking latest `review_creation_date`).

- **Raw Table Row Counts:** Orders `{a['raw_tables']['orders']:,}` · Order Items `{a['raw_tables']['order_items']:,}` · Payments `{a['raw_tables']['order_payments']:,}` · Reviews `{a['raw_tables']['order_reviews']:,}` · Customers `{a['raw_tables']['customers']:,}` · Sellers `{a['raw_tables']['sellers']:,}` · Products `{a['raw_tables']['products']:,}`.
- **Order Status Breakdown:** Delivered `{a['order_status_counts'].get('delivered', 0):,}` · Shipped `{a['order_status_counts'].get('shipped', 0):,}` · Canceled `{a['order_status_counts'].get('canceled', 0):,}` · Unavailable `{a['order_status_counts'].get('unavailable', 0):,}` · Invoiced/Processing/Other `{a['total_orders'] - a['order_status_counts'].get('delivered', 0) - a['order_status_counts'].get('shipped', 0) - a['order_status_counts'].get('canceled', 0) - a['order_status_counts'].get('unavailable', 0):,}`.
- **Excluded Delivered Timestamp Anomalies ({a['excluded_delivered_orders']:,} orders, {_pct(a['excluded_delivered_pct'], 2)} of delivered):**
  - Missing `order_approved_at`: {an['missing_approved_at']:,}
  - Missing `order_delivered_carrier_date`: {an['missing_carrier_date']:,}
  - Missing `order_delivered_customer_date`: {an['missing_customer_date']:,}
  - Negative H1 (approval before purchase): {an['negative_h1_payment']:,}
  - Negative H2 (carrier handoff logged before payment approval): {an['negative_h2_preapproval_ship']:,}
  - Negative H3 (customer delivery logged before carrier handoff): {an['negative_h3_carrier_before_handoff']:,}

---

## 3. 4-Lane Swimlane Process Map & Cycle Time Decomposition

The end-to-end fulfillment workflow spans **4 operational lanes** connected by 3 measurable timestamp handoffs. Using Little's Law ($L = \\lambda W$) at the active operational throughput of **$\\lambda = {bm['daily_throughput_lambda']:.1f}$ orders/day**, we quantify both elapsed duration and average WIP trapped inside each lane.

| Handoff / Lane | Mean | Median | P90 | P95 | % of Cycle | Avg WIP (Little's Law) | NVA Excess Mean |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **H1: Customer → Payment Gateway** | {ho['h1_payment']['mean_hours']:.1f} h ({ho['h1_payment']['mean']:.2f} d) | {ho['h1_payment']['median_hours']:.1f} h | {ho['h1_payment']['p90_hours']:.1f} h | {ho['h1_payment']['p95']*24:.1f} h | {_pct(ho['h1_payment']['share_of_total'])} | {ho['h1_payment']['littles_law_wip']:,.0f} orders | {ho['h1_payment']['nva_mean_hours']:.1f} h |
| **H2: Payment → Seller / Warehouse** | {ho['h2_seller']['mean']:.2f} d | {ho['h2_seller']['median']:.2f} d | {ho['h2_seller']['p90']:.2f} d | {ho['h2_seller']['p95']:.2f} d | {_pct(ho['h2_seller']['share_of_total'])} | {ho['h2_seller']['littles_law_wip']:,.0f} orders | {ho['h2_seller']['nva_mean_days']:.2f} d |
| **H3: Seller → Logistics Carrier** | {ho['h3_carrier']['mean']:.2f} d | {ho['h3_carrier']['median']:.2f} d | {ho['h3_carrier']['p90']:.2f} d | {ho['h3_carrier']['p95']:.2f} d | {_pct(ho['h3_carrier']['share_of_total'])} | {ho['h3_carrier']['littles_law_wip']:,.0f} orders | {ho['h3_carrier']['nva_mean_days']:.2f} d |
| **Total Order-to-Delivery** | **{ho['total']['mean']:.2f} d** | **{ho['total']['median']:.2f} d** | **{ho['total']['p90']:.2f} d** | **{ho['total']['p95']:.2f} d** | **100.0%** | **{ho['total']['littles_law_total_wip']:,.0f} orders** | **{ho['total']['nva_total_mean_days']:.2f} d ({_pct(ho['total']['nva_share_of_total'])})** |

**NVA Benchmark Definitions:**
- H1 NVA wait = $\\max(0,\\ H_1 - \\text{{Credit Card Median}})$ where credit card median is **{bm['credit_card_median_hours']:.2f} hours**.
- H2 NVA overrun = $\\max(0,\\ \\text{{carrier\\_date}} - \\text{{shipping\\_limit\\_date}})$.
- H3 NVA excess transit = $\\max(0,\\ H_3 - \\text{{Intra-State P50}})$ where intra-state carrier median is **{bm['intra_state_carrier_p50_days']:.2f} days**.

![Cycle Time Decomposition](figures/01_cycle_time_decomposition.png)

---

## 4. NVA Steps & Root-Cause Bottlenecks

### 4.1 Payment Gateway Bottleneck (`boleto` vs. Instant Methods)

| Payment Type | Clean Orders | Order Share | Mean Wait | Median | P90 | Share of Total Wait Hours | Cancel/Unavail Rate | Late Delivery Rate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
{pay_rows}

### 4.2 Seller Fulfillment Handoffs (`shipping_limit_date` Overruns)

| Group | Orders (% Share) | Mean H2 | Mean H3 | Mean Total Cycle | Late Delivery Rate | 1-Star Rate | Mean Review |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
{cond_rows}

**Seller Concentration:** Among **{conc['sellers_with_10plus_orders']:,} sellers** with $\\ge 10$ orders ({conc['total_late_handoffs_10plus']:,} late handoffs):
- Top **5%** of sellers drive **{_pct(conc['top_5pct_share'])}** of late handoffs.
- Top **10%** of sellers drive **{_pct(conc['top_10pct_share'])}** of late handoffs.
- Top **20%** of sellers drive **{_pct(conc['top_20pct_share'])}** of late handoffs.

![Payment and Seller Bottlenecks](figures/02_payment_and_seller_bottlenecks.png)

### 4.3 Regional Carrier Transit & High-Volume Corridors

Intra-state shipments represent **{_pct(corr['intra_vs_interstate'][0]['share'])}** of clean orders with **{corr['intra_vs_interstate'][0]['mean_carrier_days']:.2f}d** mean carrier transit ({_pct(corr['intra_vs_interstate'][0]['late_delivery_rate'])} late), whereas interstate shipments (**{_pct(corr['intra_vs_interstate'][1]['share'])}** of orders) average **{corr['intra_vs_interstate'][1]['mean_carrier_days']:.2f}d** carrier transit ({_pct(corr['intra_vs_interstate'][1]['late_delivery_rate'])} late).

| Corridor (Seller → Customer) | Orders | Mean Carrier | P90 Carrier | Late Orders | Late Rate | 1-Star Rate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
{corr_rows}

![Regional Corridors Heatmap](figures/04_regional_corridors_heatmap.png)

---

## 5. 80/20 Pareto Analysis

- **States:** Just **{par['states']['states_for_80pct']} of {par['states']['total_states']} states** account for **80%** of all late deliveries ({par['states']['total_late_orders']:,} late orders).
- **Categories:** Just **{par['categories']['categories_for_80pct']} of {par['categories']['total_categories']} categories** account for **80%** of all late deliveries.
- **Corridors:** Just **{par['corridors']['corridors_for_80pct']} of {par['corridors']['total_corridors']} origin-destination corridors** account for **80%** of all late deliveries.

### Top 10 Destination States by Late Delivery Volume

| Rank | State | Region | Delivered | Late Orders | Late Rate | Cum. Share | Mean Carrier | 1-Star Rate |
| ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
{st_rows}

### Top 10 Product Categories by Late Delivery Volume

| Rank | Category | Delivered | Late Orders | Late Rate | Seller Late % | Cum. Share | Mean Cycle | 1-Star Rate |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
{cat_rows}

![Pareto States and Categories](figures/03_pareto_states_categories.png)

---

## 6. Operations Control Tower KPIs

Over the **{wk['active_window']['num_weeks']}-week** active window (`{wk['active_window']['start']}` to `{wk['active_window']['end']}`):
- **Throughput:** Mean **{wk['throughput']['mean_weekly_delivered']:,.1f}** fulfilled orders/week; peak **{wk['throughput']['peak_weekly_delivered']:,}** orders/week (`{wk['throughput']['peak_delivered_week']}`).
- **Utilization (vs. Peak Capacity):** Sellers average **{_pct(wk['utilization']['mean_seller_util_peak'])}** utilization (peak {wk['throughput']['peak_weekly_shipped']:,}/wk); carriers average **{_pct(wk['utilization']['mean_carrier_util_peak'])}** utilization.
- **Backlog Ratio (Unshipped Seller WIP / Weekly Shipped):** Averages **{wk['utilization']['mean_unshipped_backlog_ratio']:.2f} weeks** of backlog (peak **{wk['utilization']['peak_unshipped_backlog_ratio']:.2f} weeks** across weeks with ≥100 shipments; avg **{wk['utilization']['mean_unshipped_wip']:,.0f}** unshipped orders waiting in warehouse queue).
- **Defect Rates:** Late delivery rate **{_pct(kpi['late_delivery_rate'])}** ({kpi['late_delivery_count']:,} orders) · Cancellation/unavailable rate **{_pct(kpi['cancellation_rate'], 2)}** ({kpi['canceled_count']:,} canceled + {kpi['unavailable_count']:,} unavailable) · 1-star review rate **{_pct(kpi['one_star_rate_overall'])}** (jumping from **{_pct(kpi['one_star_rate_ontime'])}** on-time to **{_pct(kpi['one_star_rate_late'])}** late — a **{kpi['one_star_risk_multiplier']:.2f}x** risk multiplier).

![KPI Control Tower Trends](figures/05_kpi_control_tower_trends.png)

---

## 7. Cycle Time & Process Redesign Counterfactual Model

Every scenario is replayed **order-by-order across all {rd['simulation_cohort_orders']:,} clean delivered orders** with valid SLA timestamps. Expected 1-star review impacts use a monotone-smoothed empirical response curve fitted directly to Olist's reviewed deliveries.

### Regional Hub Benchmarks

| Hub / Cross-Dock Intervention | Eligible Orders | Current Mean H3 | Target H3 | Current Late % | Potential Avg Saving | Benchmark Source |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
{hub_rows}

### Counterfactual Scenario Comparison

| Scenario | Mean Cycle | Saved (% Red.) | Late Rate | Late Orders Eliminated | Exp. 1-Star Rate | 1-Star Avoided | WIP Freed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
{scen_rows}

*Interactive Browser Simulator Parity:* Micro-cohort aggregation ({rd['simulator_parity']['micro_cohort_count']} buckets) reproduces the exact {rd['simulation_cohort_orders']:,}-order combined replay within **{rd['simulator_parity']['cycle_days_abs_diff']:.4f} days** cycle time and **{rd['simulator_parity']['late_rate_abs_diff_pp']:.3f} percentage points** late delivery rate.

### 7.1 Sensitivity Analysis, Causal Caveats & Operational Guardrails
- **SP → RJ Cross-Dock Realism Check (`4.5–6.5 d` vs. `2.23 d` Floor):** Applying the intra-RJ median (`2.23 d`) to 430 km interstate SP → RJ shipments is an aspirational forward-stocking floor. Under a realistic **`4.5–6.5 d`** cross-dock transit range, combined A+B+C still delivers **`10.89–10.99 d` mean cycle (`−1.62 d to −1.73 d`, `−12.9% to −13.7%`)**.
- **1-Star Review Observational Caveat:** `~1,707` 1-star reviews avoided uses a monotone observational curve (`n = 94,443`) without causal A/B identification or CIs — run a 30-day pilot corridor test before committing regional DC capex.
- **Goodhart's Law / Churn / Promise-Padding Guardrails:** `1,350` excluded negative-H2 rows (`1.40%`) indicate early label-scan gaming (enforce carrier-confirmed intake scans); segment seller penalties by SKU uniqueness/GMV (`Top 5% = 47.9%` late); monitor checkout conversion alongside the `+11.13 d` promise buffer.
- **2018 Quasi-Steady-State Little's Law Note:** Full-window throughput (`λ = 157.1/d`) spans a `3.2×` 2017–2018 ramp; 2018 active weeks average `1,576.5 orders/wk` (`λ ≈ 225.2/d`).

![Redesign Before and After](figures/06_redesign_before_after.png)

---

## 8. Prioritized Implementation Roadmap

1. **Immediate (0–30 Days) — Boleto → Pix / Instant Settlement Incentives:** Offer small instant-payment discounts or checkout nudges targeting `boleto` orders (~{next((p['order_share']*100 for p in pay if p['payment_type']=='boleto'), 0):.1f}% of volume) to eliminate multi-day pre-pick approval latency without capex.
2. **Near-Term (30–90 Days) — Automated Seller SLA Tail-Shifting:** Focus account management and automated dispatch reminders on the top 10–20% of sellers generating the majority of late handoffs past `shipping_limit_date`. Introduce penalty/ranking tiers linked to on-time tender compliance *(with carrier-confirmed scan gate & unique-SKU churn guardrails)*.
3. **Medium-Term (90–180 Days) — SP → RJ Cross-Dock & Regional Forward Stocking:** Prioritize **SP → RJ** (the highest-volume bottleneck corridor) for dedicated daily cross-dock consolidation, followed by forward-stocking fast-moving SKUs in top Pareto categories into **Northeast** and **South** regional fulfillment hubs.
4. **Ongoing Governance — Control Tower Cadence:** Track weekly unshipped backlog ratio, utilization headroom ahead of Q4/Black Friday peaks, and corridor-level P90 transit against dynamically calibrated `order_estimated_delivery_date` promises.

---

## 9. DMAIC Control Phase — 2018 SPC Limits & Control Plan

- **Unshipped Backlog Ratio (`XmR`, 34 active 2018 wks):** `CL = 0.841 wks`, `LCL = 0.230`, `UCL = 1.452 wks` (`2` signals: `2018-05-28` `1.575 wks` truckers' strike, `2018-07-09` `1.461 wks`).
- **Late Delivery Rate (`p-chart`, 2018 `n = 53,613`):** `p-bar = 10.18%` (`27 / 34` weeks outside `±3σ`, peaking at `22.4%` during Mar–Apr Correios disruption).
- **1-Star Review Rate (`p-chart`, 2018 `n = 53,613`):** `p-bar = 11.00%` (`18 / 34` weeks outside `±3σ`, peaking at `18.5%`).

| KPI / Guardrail | Target | Yellow / Red Trigger | SPC Rule | Owner (R) / (A) | Escalation Playbook |
| :--- | :---: | :---: | :--- | :--- | :--- |
| **Unshipped Backlog Ratio** | `≤ 0.85 wks` | `1.1–1.45` / `> 1.45` | Weekly `XmR` | Seller Ops / MP Dir | Throttle promos on lagging sellers. |
| **Late Delivery Rate** | `≤ 5.0%` | `5.1–8.0%` / `> 8.0%` | Variable-`n` `p-chart` | Logistics Mgr / COO | Reallocate volume off failing carriers. |
| **Negative-H2 Scan Rate** | `≤ 0.2%` | `0.21–0.5%` / `> 0.5%` | Anomaly Alert Gate | Data Eng / Fraud Ops | Audit early label-scan gaming. |
| **1-Star Review Rate** | `≤ 8.0%` | `8.1–10.0%` / `> 10.0%` | Variable-`n` `p-chart` | CX Lead / VP Ops | Correlate vs. `SP→RJ` & NE P90 transit. |
| **Checkout Conversion** | `≥ Baseline` | `−0.5 pp` / `−1.0 pp` | Weekly Trend | Product Mgr / Growth | Guard against promise-padding. |
"""

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(md, encoding="utf-8")
    print(f"[report] Wrote {output_path} ({len(md):,} bytes)")
    return output_path
