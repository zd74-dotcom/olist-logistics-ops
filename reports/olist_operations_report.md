# Olist Brazilian E-Commerce: Logistics & Operations Process Improvement Report

**Dataset:** [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce)  
**Scope:** 99,441 marketplace orders (2016-09-04 to 2018-10-17)  
**Clean 3-Handoff Cycle Cohort:** 95,082 delivered orders with strictly ordered timestamps  
**Active Control Tower Window:** 2017-01-02 to 2018-08-26 (86 full weeks)

---

## 1. Executive Summary

Analyzing **99,441 real marketplace orders** across **3,095 sellers** and all **27 Brazilian states** reveals that Olist's order-to-delivery cycle averages **12.62 days** (median **10.27 days**, P90 **23.16 days**). Rather than failing randomly, delays cluster sharply across three structural bottlenecks:

1. **Logistics Carrier Linehaul (H3):** Accounts for **74.2%** of total cycle time (9.36 days mean; P90 18.9 days). Southeast-to-Northeast and Southeast-to-North shipments experience multi-week transit times far above intra-state benchmarks (3.66 days median).
2. **Seller Handoff SLA Overruns (H2):** Accounts for **22.6%** of total cycle time (2.85 days mean), with **9.1%** (8,688 orders) tendered to carriers past `shipping_limit_date`. When a seller misses `shipping_limit_date`, downstream late deliveries and 1-star reviews spike sharply.
3. **Payment Gateway Approval Latency (H1):** Accounts for **3.2%** of total cycle time (9.7 hours mean). Asynchronous `boleto` bank slips drive the overwhelming majority of total payment waiting hours.

| Metric | Baseline (As-Is) | Combined Redesign (A+B+C) | Delta / Impact |
| --- | ---: | ---: | ---: |
| Mean Order-to-Delivery Cycle Time | 12.62 days | 10.78 days | -1.84 days (-14.6%) |
| Late Delivery Rate (Actual > Est.) | 8.2% | 4.3% | -3.9 pp (-47.3% rel.; 3,686 orders saved) |
| Expected 1-Star Review Rate | 9.9% | 8.1% | ~1,707 1-star reviews avoided |
| Little's Law Avg Pipeline WIP | 1,982 orders | 1,692 orders | 289 orders freed |
| Late Delivery 1-Star Multiplier | **7.02x** | Late: 46.3% vs On-Time: 6.6% | Delivery SLA is the #1 CX lever |

---

## 2. Dataset Scope & Data Quality Audit

All satellite tables (`items`, `payments`, `reviews`, `customers`, `sellers`, `products`) were aggregated strictly to **`order_id` grain** prior to joining, preventing fan-out duplication (551 duplicate review rows removed by taking latest `review_creation_date`).

- **Raw Table Row Counts:** Orders `99,441` · Order Items `112,650` · Payments `103,886` · Reviews `99,224` · Customers `99,441` · Sellers `3,095` · Products `32,951`.
- **Order Status Breakdown:** Delivered `96,478` · Shipped `1,107` · Canceled `625` · Unavailable `609` · Invoiced/Processing/Other `622`.
- **Excluded Delivered Timestamp Anomalies (1,396 orders, 1.45% of delivered):**
  - Missing `order_approved_at`: 14
  - Missing `order_delivered_carrier_date`: 2
  - Missing `order_delivered_customer_date`: 8
  - Negative H1 (approval before purchase): 0
  - Negative H2 (carrier handoff logged before payment approval): 1,350
  - Negative H3 (customer delivery logged before carrier handoff): 23

---

## 3. 4-Lane Swimlane Process Map & Cycle Time Decomposition

The end-to-end fulfillment workflow spans **4 operational lanes** connected by 3 measurable timestamp handoffs. Using Little's Law ($L = \lambda W$) at the active operational throughput of **$\lambda = 157.1$ orders/day**, we quantify both elapsed duration and average WIP trapped inside each lane.

| Handoff / Lane | Mean | Median | P90 | P95 | % of Cycle | Avg WIP (Little's Law) | NVA Excess Mean |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **H1: Customer → Payment Gateway** | 9.7 h (0.40 d) | 0.3 h | 33.3 h | 45.8 h | 3.2% | 63 orders | 9.4 h |
| **H2: Payment → Seller / Warehouse** | 2.85 d | 1.85 d | 6.02 d | 8.13 d | 22.6% | 448 orders | 0.28 d |
| **H3: Seller → Logistics Carrier** | 9.36 d | 7.11 d | 18.95 d | 24.33 d | 74.2% | 1,471 orders | 6.06 d |
| **Total Order-to-Delivery** | **12.62 d** | **10.27 d** | **23.16 d** | **29.40 d** | **100.0%** | **1,982 orders** | **6.73 d (53.3%)** |

**NVA Benchmark Definitions:**
- H1 NVA wait = $\max(0,\ H_1 - \text{Credit Card Median})$ where credit card median is **0.27 hours**.
- H2 NVA overrun = $\max(0,\ \text{carrier\_date} - \text{shipping\_limit\_date})$.
- H3 NVA excess transit = $\max(0,\ H_3 - \text{Intra-State P50})$ where intra-state carrier median is **3.66 days**.

![Cycle Time Decomposition](figures/01_cycle_time_decomposition.png)

---

## 4. NVA Steps & Root-Cause Bottlenecks

### 4.1 Payment Gateway Bottleneck (`boleto` vs. Instant Methods)

| Payment Type | Clean Orders | Order Share | Mean Wait | Median | P90 | Share of Total Wait Hours | Cancel/Unavail Rate | Late Delivery Rate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Credit Card | 71,814 | 75.5% | 3.9 h | 0.3 h | 17.7 h | 30.4% | 1.15% | 8.0% |
| Boleto | 18,888 | 19.9% | 32.2 h | 28.8 h | 65.4 h | 66.2% | 1.24% | 9.0% |
| Voucher | 2,940 | 3.1% | 7.2 h | 0.3 h | 24.1 h | 2.3% | 3.62% | 7.1% |
| Debit Card | 1,439 | 1.5% | 6.9 h | 0.8 h | 23.2 h | 1.1% | 0.85% | 7.9% |

### 4.2 Seller Fulfillment Handoffs (`shipping_limit_date` Overruns)

| Group | Orders (% Share) | Mean H2 | Mean H3 | Mean Total Cycle | Late Delivery Rate | 1-Star Rate | Mean Review |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Seller On-Time | 86,394 (90.9%) | 2.21 d | 9.31 d | 11.91 d | 6.6% | 8.9% | 4.20 |
| Seller Late (> shipping_limit_date) | 8,688 (9.1%) | 9.27 d | 9.90 d | 19.61 d | 24.5% | 19.0% | 3.70 |

**Seller Concentration:** Among **1,210 sellers** with $\ge 10$ orders (7,993 late handoffs):
- Top **5%** of sellers drive **47.9%** of late handoffs.
- Top **10%** of sellers drive **63.2%** of late handoffs.
- Top **20%** of sellers drive **79.2%** of late handoffs.

![Payment and Seller Bottlenecks](figures/02_payment_and_seller_bottlenecks.png)

### 4.3 Regional Carrier Transit & High-Volume Corridors

Intra-state shipments represent **35.9%** of clean orders with **4.82d** mean carrier transit (6.1% late), whereas interstate shipments (**64.1%** of orders) average **11.91d** carrier transit (9.3% late).

| Corridor (Seller → Customer) | Orders | Mean Carrier | P90 Carrier | Late Orders | Late Rate | 1-Star Rate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| SP -> SP | 30,277 | 4.8 d | 9.6 d | 1,906 | 6.3% | 7.9% |
| SP -> RJ | 8,060 | 12.9 d | 26.7 d | 1,260 | 15.6% | 16.2% |
| SP -> MG | 7,339 | 9.1 d | 15.7 d | 471 | 6.4% | 9.5% |
| SP -> RS | 3,531 | 13.0 d | 22.8 d | 273 | 7.7% | 9.8% |
| SP -> PR | 3,061 | 9.6 d | 16.8 d | 167 | 5.5% | 8.6% |
| PR -> SP | 2,889 | 7.7 d | 13.2 d | 103 | 3.6% | 7.9% |
| MG -> SP | 2,511 | 7.7 d | 13.9 d | 108 | 4.3% | 6.9% |
| SP -> SC | 2,290 | 12.6 d | 22.2 d | 256 | 11.2% | 11.2% |
| SP -> BA | 2,279 | 16.5 d | 28.0 d | 341 | 15.0% | 14.4% |
| MG -> MG | 1,489 | 5.6 d | 10.4 d | 46 | 3.1% | 6.4% |

![Regional Corridors Heatmap](figures/04_regional_corridors_heatmap.png)

---

## 5. 80/20 Pareto Analysis

- **States:** Just **8 of 27 states** account for **80%** of all late deliveries (7,792 late orders).
- **Categories:** Just **15 of 74 categories** account for **80%** of all late deliveries.
- **Corridors:** Just **21 of 408 origin-destination corridors** account for **80%** of all late deliveries.

### Top 10 Destination States by Late Delivery Volume

| Rank | State | Region | Delivered | Late Orders | Late Rate | Cum. Share | Mean Carrier | 1-Star Rate |
| ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | SP (Sao Paulo) | Southeast | 39,902 | 2,376 | 5.9% | 30.5% | 5.6 d | 8.0% |
| 2 | RJ (Rio de Janeiro) | Southeast | 12,210 | 1,660 | 13.6% | 51.8% | 12.1 d | 14.8% |
| 3 | MG (Minas Gerais) | Southeast | 11,186 | 634 | 5.7% | 59.9% | 8.8 d | 9.0% |
| 4 | BA (Bahia) | Northeast | 3,210 | 452 | 14.1% | 65.7% | 16.1 d | 13.3% |
| 5 | RS (Rio Grande do Sul) | South | 5,260 | 382 | 7.3% | 70.6% | 12.1 d | 9.0% |
| 6 | SC (Santa Catarina) | South | 3,492 | 346 | 9.9% | 75.1% | 11.7 d | 9.8% |
| 7 | PR (Parana) | South | 4,842 | 245 | 5.1% | 78.2% | 8.8 d | 7.9% |
| 8 | ES (Espirito Santo) | Southeast | 1,968 | 242 | 12.3% | 81.3% | 12.4 d | 11.0% |
| 9 | CE (Ceara) | Northeast | 1,259 | 196 | 15.6% | 83.8% | 18.0 d | 13.5% |
| 10 | PE (Pernambuco) | Northeast | 1,573 | 172 | 10.9% | 86.1% | 15.2 d | 11.7% |

### Top 10 Product Categories by Late Delivery Volume

| Rank | Category | Delivered | Late Orders | Late Rate | Seller Late % | Cum. Share | Mean Cycle | 1-Star Rate |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | Bed Bath Table | 9,043 | 806 | 8.9% | 8.0% | 10.3% | 13.1 d | 11.9% |
| 2 | Health Beauty | 8,462 | 771 | 9.1% | 9.0% | 20.2% | 12.2 d | 9.0% |
| 3 | Sports Leisure | 7,410 | 582 | 7.8% | 6.9% | 27.7% | 12.3 d | 8.8% |
| 4 | Furniture Decor | 6,112 | 529 | 8.7% | 11.9% | 34.5% | 13.2 d | 11.1% |
| 5 | Computers Accessories | 6,425 | 502 | 7.8% | 10.3% | 40.9% | 13.2 d | 11.3% |
| 6 | Watches Gifts | 5,380 | 466 | 8.7% | 7.1% | 46.9% | 12.9 d | 10.4% |
| 7 | Housewares | 5,575 | 398 | 7.1% | 9.5% | 52.0% | 11.2 d | 8.5% |
| 8 | Telephony | 4,024 | 347 | 8.6% | 9.8% | 56.5% | 13.0 d | 10.2% |
| 9 | Auto | 3,731 | 326 | 8.7% | 7.4% | 60.7% | 12.4 d | 9.8% |
| 10 | Toys | 3,733 | 282 | 7.5% | 9.3% | 64.3% | 11.8 d | 9.0% |

![Pareto States and Categories](figures/03_pareto_states_categories.png)

---

## 6. Operations Control Tower KPIs

Over the **86-week** active window (`2017-01-02` to `2018-08-26`):
- **Throughput:** Mean **1,099.3** fulfilled orders/week; peak **2,073** orders/week (`2018-05-14`).
- **Utilization (vs. Peak Capacity):** Sellers average **39.3%** utilization (peak 2,870/wk); carriers average **53.0%** utilization.
- **Backlog Ratio (Unshipped Seller WIP / Weekly Shipped):** Averages **0.82 weeks** of backlog (peak **1.58 weeks** across weeks with ≥100 shipments; avg **901** unshipped orders waiting in warehouse queue).
- **Defect Rates:** Late delivery rate **8.2%** (7,792 orders) · Cancellation/unavailable rate **1.24%** (625 canceled + 609 unavailable) · 1-star review rate **9.8%** (jumping from **6.6%** on-time to **46.3%** late — a **7.02x** risk multiplier).

![KPI Control Tower Trends](figures/05_kpi_control_tower_trends.png)

---

## 7. Cycle Time & Process Redesign Counterfactual Model

Every scenario is replayed **order-by-order across all 95,082 clean delivered orders** with valid SLA timestamps. Expected 1-star review impacts use a monotone-smoothed empirical response curve fitted directly to Olist's reviewed deliveries.

### Regional Hub Benchmarks

| Hub / Cross-Dock Intervention | Eligible Orders | Current Mean H3 | Target H3 | Current Late % | Potential Avg Saving | Benchmark Source |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Northeast Regional Hub (Recife / Salvador) | 7,491 | 16.82 d | 8.41 d | 14.5% | 8.69 d | Intra-Northeast median (n=423) |
| North Regional Hub (Belém / Manaus Gateway) | 1,491 | 19.29 d | 10.48 d | 10.2% | 9.30 d | SE->Central-West median fallback (n=4,579) |
| SP → RJ Cross-Dock Express Corridor | 8,060 | 12.94 d | 2.23 d | 15.6% | 10.71 d | Intra-RJ median (n=940) |
| South Regional Hub (Curitiba / Porto Alegre) | 10,321 | 11.75 d | 6.23 d | 7.7% | 5.80 d | Intra-South median (n=3,012) |

### Counterfactual Scenario Comparison

| Scenario | Mean Cycle | Saved (% Red.) | Late Rate | Late Orders Eliminated | Exp. 1-Star Rate | 1-Star Avoided | WIP Freed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Current Baseline (As-Is) | 12.62 d | -0.00 d (0.0%) | 8.2% | 0 | 9.9% | ~0 | 0 orders |
| Lever A: Instant Boleto / Pix (80%) | 12.41 d | -0.21 d (1.7%) | 7.9% | 242 | 9.8% | ~90 | 33 orders |
| Lever B: Seller SLA Tail-Shift (75%) | 12.41 d | -0.21 d (1.7%) | 7.4% | 720 | 9.5% | ~346 | 33 orders |
| Lever C: Regional Hub Rerouting (60%) | 11.20 d | -1.42 d (11.3%) | 5.3% | 2,763 | 8.5% | ~1,321 | 223 orders |
| Combined Future State (A+B+C) | 10.78 d | -1.84 d (14.6%) | 4.3% | 3,686 | 8.1% | ~1,707 | 289 orders |

*Interactive Browser Simulator Parity:* Micro-cohort aggregation (835 buckets) reproduces the exact 95,082-order combined replay within **0.0002 days** cycle time and **0.087 percentage points** late delivery rate.

### 7.1 Sensitivity Analysis, Causal Caveats & Operational Guardrails
- **SP → RJ Cross-Dock Realism Check (`4.5–6.5 d` vs. `2.23 d` Floor):** Applying the intra-RJ median (`2.23 d`) to 430 km interstate SP → RJ shipments is an aspirational forward-stocking floor. Under a realistic **`4.5–6.5 d`** cross-dock transit range (accounting for interstate linehaul & Rio security routing), the combined A+B+C redesign still delivers **`10.89–10.99 d` mean cycle (`−1.62 d to −1.73 d`, `−12.9% to −13.7%`)** — confirming Lever C remains the #1 lever.
- **1-Star Review Observational Caveat:** `~1,707` 1-star reviews avoided is computed from a monotone observational response curve (`n = 94,443` reviewed orders) without causal A/B identification or bootstrap CIs. Run a **30-day pilot corridor test** before committing regional DC capex.
- **Goodhart's Law, Seller Churn & Promise-Padding Guardrails:**
  - *Scan-Gaming Alert:* **`1,350` delivered orders (`1.40%`)** had carrier handoff logged *before* payment approval (negative H2). Seller SLA enforcement requires a **carrier-confirmed intake scan gate** + automated negative-H2 anomaly alerts.
  - *Seller Churn Protection:* Top `5%` of sellers drive **`47.9%`** of late handoffs — segment penalties by **SKU uniqueness & GMV** (offer coaching/pickup milk-runs before demoting unique-catalog sellers).
  - *Checkout Conversion vs. Promise Buffer:* Average estimated delivery promise already carries **`+11.13 d` buffer** (`23.74 d` promised vs. `12.62 d` actual); avoid hiding late rates by widening promises further — pair SLA metrics with checkout conversion rate.
- **2018 Quasi-Steady-State Little's Law Note:** The `1,982`-order WIP figure uses full-window throughput (`λ = 157.1/d`) across a `3.2×` 2017–2018 volume ramp (`495 → 1,577/wk`) and excludes `1,729` unshipped/in-transit orders. Quasi-steady-state **2018 throughput** (`34` active weeks) averages **`1,576.5 orders/wk` (`λ ≈ 225.2/d`)**.

![Redesign Before and After](figures/06_redesign_before_after.png)

---

## 8. Prioritized Implementation Roadmap

1. **Immediate (0–30 Days) — Boleto → Pix / Instant Settlement Incentives:** Offer small instant-payment discounts or checkout nudges targeting `boleto` orders (~19.9% of volume) to eliminate multi-day pre-pick approval latency without capex.
2. **Near-Term (30–90 Days) — Automated Seller SLA Tail-Shifting:** Focus account management and automated dispatch reminders on the top 10–20% of sellers generating the majority of late handoffs past `shipping_limit_date`. Introduce penalty/ranking tiers linked to on-time tender compliance *(with carrier-confirmed scan gate & unique-SKU churn guardrails)*.
3. **Medium-Term (90–180 Days) — SP → RJ Cross-Dock & Regional Forward Stocking:** Prioritize **SP → RJ** (the highest-volume bottleneck corridor) for dedicated daily cross-dock consolidation, followed by forward-stocking fast-moving SKUs in top Pareto categories into **Northeast** and **South** regional fulfillment hubs.
4. **Ongoing Governance — Control Tower Cadence:** Track weekly unshipped backlog ratio, utilization headroom ahead of Q4/Black Friday peaks, and corridor-level P90 transit against dynamically calibrated `order_estimated_delivery_date` promises.

---

## 9. DMAIC Control Phase — 2018 SPC Limits, TIMWOODS & Control Plan

### A. 2018 Quasi-Steady-State SPC Limits (`34` Active Weeks: `2018-01-01` → `2018-08-20`, `shipped ≥ 100/wk`)
- **Unshipped Backlog Ratio (`XmR`):** `CL = 0.841 wks`, `MR-bar = 0.230`, `LCL = 0.230`, `UCL = 1.452 wks` — **`2` special-cause signals:** **`2018-05-28` (`1.575 wks`, Brazil truckers' strike)** and **`2018-07-09` (`1.461 wks`)**.
- **Late Delivery Rate (`p-chart`, `n = 53,613` delivered):** `p-bar = 10.18%`, **`27 / 34` weeks outside `±3σ`** (Mar–Apr Correios spike up to **`22.4%`**; May 28–Jun 4 strike spike **`15.9%–16.7%`**; Jun–Jul lows **`1.1%–3.5%`**).
- **1-Star Review Rate (`p-chart`, `n = 53,613` delivered):** `p-bar = 11.00%`, **`18 / 34` weeks outside `±3σ`** (mirroring late-delivery spikes up to **`18.5%`** in Apr 2018).

### B. Lean TIMWOODS Summary & To-Be Swimlane

| Handoff / Waste | Lean Class | Mean / Share | Key Countermeasure |
| :--- | :---: | :---: | :--- |
| **H1: Payment Approval (`boleto` `32.2 h`)** | **NVA (Wait)** | `0.40 d` (`3.2%`) | Instant payment incentives (`Pix` / card; dataset is pre-Pix 2016–2018). |
| **H2: Seller Overrun (`> shipping_limit_date`)** | **NVA (Overrun / Defects)** | `2.85 d` (`22.6%`; `9.1%` late) | Automated reminder at `T−24h`, carrier-scan gate, coaching for top 10%. |
| **H3: Carrier Linehaul (Interstate `11.9 d`)** | **VA + NVA Excess** | `9.36 d` (`74.2%`; `6.06 d` excess) | SP → RJ cross-dock + NE/South regional forward stocking. |

```mermaid
flowchart LR
    subgraph ASIS["As-Is (12.62 d Mean, 8.2% Late, 9.8% 1-Star)"]
        A1["Order Placed\n(19.9% Boleto)"] --> A2["H1: Async Clear\n(32.2h Boleto)"]
        A2 --> A3["H2: Seller Prep\n(9.1% Late Tender)"]
        A3 --> A4["H3: Interstate Linehaul\n(SP->RJ 12.9d, NE 16.8d)"]
    end

    subgraph TOBE["To-Be (10.78–10.99 d Mean, 4.3% Late, Carrier-Scan Gate)"]
        B1["Order Placed\n(Instant Pay Nudge)"] --> B2["H1: Instant Auth\n(~0.3h Med)"]
        B2 --> B3["H2: T-24h Alert +\nCarrier Scan Gate"]
        B3 --> B4["H3: SP->RJ Cross-Dock\n& Regional Hubs"]
    end
```

### C. Operational Control Plan & RACI

| KPI / Guardrail | Target | Yellow / Red Trigger | SPC Rule | Owner (R) / Accountable (A) | Cadence & Escalation Playbook |
| :--- | :---: | :---: | :--- | :--- | :--- |
| **Unshipped Backlog Ratio** | `≤ 0.85 wks` | `1.1–1.45` / `> 1.45 wks` | Weekly `XmR` (`UCL=1.45`) | Seller Ops (R) / MP Dir (A) | Weekly WBR -> Throttle promos on lagging sellers. |
| **Late Delivery Rate** | `≤ 5.0%` | `5.1–8.0%` / `> 8.0%` | Variable-`n` `p-chart` | Logistics Mgr (R) / COO (A) | Weekly WBR -> Reallocate volume off failing carriers. |
| **Seller Late Tender %** | `≤ 5.0%` | `5.1–7.5%` / `> 7.5%` | Weekly `p-chart` | Merchant Ops (R) / MP Mgr (A) | Biweekly -> Coach unique-SKU sellers; penalize repeaters. |
| **Negative-H2 Scan Rate** | **`≤ 0.2%`** | `0.21–0.5%` / `> 0.5%` | Anomaly Alert Gate | Data Eng (R) / Fraud Ops (A) | Automated daily -> Audit early label-scan gaming. |
| **1-Star Review Rate** | `≤ 8.0%` | `8.1–10.0%` / `> 10.0%` | Variable-`n` `p-chart` | CX Lead (R) / VP Ops (A) | Weekly WBR -> Correlate vs. `SP→RJ` & NE P90 transit. |
| **Checkout Conversion** *(guardrail)* | `≥ Baseline` | `−0.5 pp` / `−1.0 pp` | Weekly Trend | Product Mgr (R) / VP Growth (A) | Guard against hiding late deliveries via promise padding. |
