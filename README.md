# Olist Brazilian E-Commerce — Logistics & Operations Control Tower

**Python 3.10+ · Offline Plotly.js · MIT License · Real Olist Public Dataset (99,441 orders)**

An end-to-end **Logistics, Supply-Chain & Process Improvement** analytics project built on the real [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) (**99,441 marketplace orders**; **95,082 clean 3-handoff cycle orders** across **3,095 sellers** and all **27 Brazilian states**).

---

## Executive Impact Summary

| Metric | Baseline (As-Is) | Combined Redesign (A+B+C) | Delta / Impact |
| :--- | ---: | ---: | ---: |
| Mean Order-to-Delivery Cycle Time | **12.62 days** | **10.78 days** *(10.89–10.99 d SP→RJ sens.)* | **-1.84 days (-14.6%)** *(−12.9% to −13.7%)* |
| Late Delivery Rate (`actual > estimated`) | **8.20%** (`7,792` orders) | **4.32%** | **-3.9 pp (-47.3% rel.; `3,686` orders saved)** |
| Expected 1-Star Review Rate | **9.86%** | **8.06%** | **~1,707 1-star reviews avoided** *(obs. curve)* |
| Little's Law Avg Pipeline WIP (λ = 157.1/d) | **1,982 orders** | **1,692 orders** | **~289 orders freed** *(2018 steady-state λ ≈ 225/d)* |
| Late-Delivery 1-Star Risk Multiplier | **7.02×** | Late: `46.3%` vs. On-Time: `6.6%` | Delivery SLA is the #1 CX lever |

- **3-Handoff Cycle Breakdown:** **H1 Payment Gateway** `9.7 h` (`3.2%`) · **H2 Seller / Warehouse** `2.85 d` (`22.6%`; `9.14%` tendered past `shipping_limit_date`) · **H3 Logistics Carrier** `9.36 d` (`74.2%`, dominant bottleneck).
- **80/20 Pareto Concentration:** **8 of 27 states**, **15 of 74 product categories**, and **21 of 408 origin–destination corridors** drive **80%** of all late deliveries.
- **Volume-Guarded Backlog & Defects:** Unshipped seller backlog averages **0.82 weeks** (peak **1.58 weeks** across weeks with `≥ 100` shipments during the May 2018 truckers' strike), with **8.20%** late delivery, **1.24%** canceled/unavailable (`625` canceled + `609` unavailable), and `53.3%` (`6.73 d`) NVA excess.
- **Browser Simulator Fidelity:** `835` micro-cohorts reproduce the exact `95,082`-order replay within **0.0002 days** cycle time and **0.087 percentage points** late delivery rate.

---

## Key Visual Previews

### Cycle-Time Decomposition & Little's Law WIP
![Cycle Time Decomposition & Little's Law WIP](reports/figures/01_cycle_time_decomposition.png)

### 80/20 Pareto Analysis — States & Product Categories
![80/20 Pareto Analysis — States & Categories](reports/figures/03_pareto_states_categories.png)

### Counterfactual Redesign Before & After (A+B+C)
![Counterfactual Redesign Before & After](reports/figures/06_redesign_before_after.png)

All 6 high-DPI analytical figures:
1. [01_cycle_time_decomposition.png](reports/figures/01_cycle_time_decomposition.png) — H1/H2/H3 VA vs. NVA & P90 tail + WIP
2. [02_payment_and_seller_bottlenecks.png](reports/figures/02_payment_and_seller_bottlenecks.png) — Boleto wait share & Seller SLA overrun curve
3. [03_pareto_states_categories.png](reports/figures/03_pareto_states_categories.png) — 80/20 Pareto concentration across states & categories
4. [04_regional_corridors_heatmap.png](reports/figures/04_regional_corridors_heatmap.png) — 5×5 IBGE macro-region transit days & late %
5. [05_kpi_control_tower_trends.png](reports/figures/05_kpi_control_tower_trends.png) — 86-week throughput, utilization/backlog & defects
6. [06_redesign_before_after.png](reports/figures/06_redesign_before_after.png) — Counterfactual lever comparison

Full written findings, sensitivity analysis, Goodhart/scan-gaming guardrails, prioritized roadmap, and 2018 SPC Control Plan: [Executive Operations Report](reports/olist_operations_report.md).

---

## Project Structure

```text
olist-logistics-ops/
├── .github/workflows/
│   └── ci.yml                # GitHub Actions CI (standalone repo)
├── data/
│   ├── raw/                  # 8 validated real Olist CSVs (gitignored; auto-downloaded)
│   └── processed/            # dashboard_data.json (orders_enriched.csv gitignored)
├── src/
│   ├── download_data.py      # Kaggle primary + GitHub mirror fallback downloader
│   ├── data_prep.py          # Strict order_id joins, handoff timing, anomaly audit
│   ├── analytics.py          # Swimlane, NVA, Pareto, & weekly Control Tower KPIs
│   ├── redesign_model.py     # Counterfactual replay + micro-cohort simulator data
│   ├── charts.py             # 6 publication-quality static PNG charts
│   ├── report_generator.py   # Auto-populated executive Markdown report
│   └── run_pipeline.py       # Single CLI entrypoint orchestrating all stages
├── dashboard/
│   ├── index.html            # 5-tab interactive Operations Control Tower
│   ├── styles.css
│   ├── app.js
│   ├── data/                 # dashboard_data.json & dashboard_data.js
│   └── vendor/plotly.min.js  # Bundled offline Plotly.js (zero CDN dependency)
├── reports/
│   ├── olist_operations_report.md  # Includes Sec. 7.1 sensitivity/guardrails & Sec. 9 2018 SPC
│   └── figures/              # 01_*.png .. 06_*.png
├── tests/
│   └── test_pipeline.py      # Unit, parity, & data-grain test suite
├── .gitignore
├── .nojekyll                 # Clean GitHub Pages static serving
├── index.html                # Root GitHub Pages redirect -> dashboard/
├── LICENSE
├── README.md
└── requirements.txt
```

---

## Quickstart

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Fresh-clone verification (validates committed JSON, Pareto, redesign, parity & artifacts)
python3 -m unittest discover -s tests -v

# 3. Full end-to-end pipeline (downloads real Olist CSVs if missing, regenerates all outputs)
python3 src/run_pipeline.py

# Or re-run analytics/charts/report on existing raw CSVs
python3 src/run_pipeline.py --skip-download

# 4. Strict full test suite including raw-data grain & additive handoff checks (7/7 tests)
OLIST_REQUIRE_RAW_DATA=1 python3 -m unittest discover -s tests -v

# 5. Launch the interactive 5-tab Control Tower locally (or open dashboard/index.html directly)
python3 -m http.server 8050 --directory dashboard
```

---

## Deliverables

1. **Interactive 5-Tab Control Tower Dashboard ([dashboard/index.html](dashboard/index.html)):** Live URL once GitHub Pages is enabled on `main` / `/ (root)`: `https://zd74-dotcom.github.io/olist-logistics-ops/`
   - **KPI Control Tower:** Dynamic threshold-driven RAG cards, Weekly Throughput (Overall / Region / Top Categories), Utilization % & volume-guarded Unshipped Seller Backlog Ratio (`0.82 wks` avg / `1.58 wks` peak), Defect Rates (Late %, Cancel %, 1-Star %).
   - **Swimlane Process Map:** Clickable 4-lane SVG diagram (`Customer` → `Payment Gateway` → `Seller / Warehouse` → `Logistics Carrier`) with diamond SLA gates, drop-offs, Little's Law WIP, Cycle-Time NVA Decomposition, and the Late-Delivery-to-1-Star Cliff.
   - **NVA & Bottlenecks:** Boleto vs. Card approval delay, Seller SLA variance vs. downstream late rate, Top 20 Corridors bubble plot & sortable table.
   - **Pareto Analysis (80/20):** States (Volume & Rate), Product Categories, Corridors, and 5×5 Macro-Region Transit Matrix heatmap (colorscale-corrected, WCAG AA & keyboard/ARIA accessible).
   - **Redesign & What-If Simulator:** Live interactive sliders (Boleto/Pix conversion, Seller SLA compliance, Hub reroute share) + regional hub toggles + scenario presets.
   - Fully offline self-contained: bundled `dashboard/vendor/plotly.min.js` and `dashboard/data/dashboard_data.js` (zero external CDN dependencies).
2. **Executive Report (with Sec. 7.1 Sensitivity/Guardrails & Sec. 9 2018 SPC Control Plan):** [reports/olist_operations_report.md](reports/olist_operations_report.md) — covers `SP → RJ` `4.5–6.5 d` cross-dock sensitivity, `1,350` negative-H2 scan-gaming guardrail, 1-star observational caveat, and 2018 `XmR` / `p-chart` limits.
3. **Static Charts:** 6 high-DPI PNG figures under [reports/figures/](reports/figures/).

---

## Dataset Attribution & License

- **Code & Documentation License:** Released under the [MIT License](LICENSE).
- **Source Dataset:** [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) (licensed **CC BY-NC-SA 4.0** by Olist on Kaggle). Raw CSV files are intentionally excluded via `.gitignore`; run `python3 src/run_pipeline.py` to fetch and validate them locally.
