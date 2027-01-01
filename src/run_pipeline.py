"""Single CLI entrypoint orchestrating the entire Olist logistics ops pipeline."""

from __future__ import annotations

import argparse
import json
import math
import shutil
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

# Ensure src imports work regardless of CWD
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.analytics import compute_all_analytics
from src.charts import generate_charts
from src.data_prep import build_orders_dataset
from src.download_data import download_all
from src.redesign_model import run_redesign_simulations
from src.report_generator import generate_report

def _sanitize_json(obj: Any) -> Any:
    """Recursively convert numpy scalars/arrays to JSON-safe Python primitives (no NaN/Inf)."""
    if isinstance(obj, dict):
        return {str(k): _sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize_json(v) for v in obj]
    if isinstance(obj, (np.bool_, bool)):
        return bool(obj)
    if isinstance(obj, (np.integer, int)):
        return int(obj)
    if isinstance(obj, (np.floating, float)):
        f = float(obj)
        if math.isnan(f) or math.isinf(f):
            return None
        return f
    if isinstance(obj, np.ndarray):
        return [_sanitize_json(v) for v in obj.tolist()]
    if obj is None or isinstance(obj, str):
        return obj
    return str(obj)


def _vendor_plotly(dashboard_dir: Path) -> None:
    target = dashboard_dir / "vendor" / "plotly.min.js"
    target.parent.mkdir(parents=True, exist_ok=True)
    # Dynamic lookup via installed plotly package path
    import plotly

    alt = Path(plotly.__file__).resolve().parent / "package_data" / "plotly.min.js"
    if alt.exists():
        shutil.copy2(alt, target)
        print(f"[vendor] Copied plotly.min.js -> {target}")
    else:
        raise FileNotFoundError(f"Could not locate plotly.min.js at {alt}")


def run_pipeline(skip_download: bool = False) -> None:
    t0 = time.time()
    raw_dir = ROOT_DIR / "data" / "raw"
    proc_dir = ROOT_DIR / "data" / "processed"
    dashboard_dir = ROOT_DIR / "dashboard"
    figures_dir = ROOT_DIR / "reports" / "figures"
    report_path = ROOT_DIR / "reports" / "olist_operations_report.md"

    print("=== Olist Logistics & Operations Analytics Pipeline ===")
    if not skip_download:
        download_all(raw_dir)
    else:
        print("[pipeline] Skipping download (--skip-download).")

    print("[pipeline] Stage 1/5: Building order-grain enriched dataset...")
    df, audit_meta = build_orders_dataset(raw_dir, output_csv=proc_dir / "orders_enriched.csv")
    print(
        f"[prep] {audit_meta['total_orders']:,} orders | {audit_meta['delivered_orders']:,} delivered | "
        f"{audit_meta['clean_cycle_orders']:,} clean cycle ({audit_meta['excluded_delivered_orders']:,} excluded)"
    )

    print("[pipeline] Stage 2/5: Computing swimlane, NVA, Pareto & weekly KPIs...")
    analytics = compute_all_analytics(df, audit_meta)

    print("[pipeline] Stage 3/5: Running order-level counterfactual redesign simulations...")
    daily_lambda = analytics["swimlane"]["benchmarks"]["daily_throughput_lambda"]
    redesign = run_redesign_simulations(df, daily_lambda=daily_lambda)

    dashboard_data = _sanitize_json({**analytics, "redesign": redesign})

    # Verify strict JSON (zero NaN/Infinity)
    json_str = json.dumps(dashboard_data, allow_nan=False, separators=(",", ":"))
    pretty_json_str = json.dumps(dashboard_data, allow_nan=False, indent=2)

    proc_json = proc_dir / "dashboard_data.json"
    dash_json = dashboard_dir / "data" / "dashboard_data.json"
    dash_js = dashboard_dir / "data" / "dashboard_data.js"
    proc_dir.mkdir(parents=True, exist_ok=True)
    dash_json.parent.mkdir(parents=True, exist_ok=True)

    proc_json.write_text(pretty_json_str, encoding="utf-8")
    dash_json.write_text(json_str, encoding="utf-8")
    dash_js.write_text(f"window.OLIST_DASHBOARD_DATA = {json_str};\n", encoding="utf-8")
    print(f"[pipeline] Wrote dashboard_data.json ({len(json_str) / 1024:.1f} KB) & dashboard_data.js")

    print("[pipeline] Stage 4/5: Bundling offline Plotly & generating 6 static PNG charts...")
    _vendor_plotly(dashboard_dir)
    generate_charts(dashboard_data, figures_dir)

    print("[pipeline] Stage 5/5: Generating executive Markdown report...")
    generate_report(dashboard_data, report_path)

    # Headline summary
    k = dashboard_data["summary_kpis"]
    sw = dashboard_data["swimlane"]["handoffs"]
    comb = dashboard_data["redesign"]["scenarios"]["combined_target"]
    par = dashboard_data["redesign"]["simulator_parity"]
    print("\n=== HEADLINE RESULTS ===")
    print(f"Total Orders:            {k['total_orders']:,}")
    print(f"Clean Cycle Orders:      {k['clean_cycle_orders']:,}")
    print(
        f"Mean Cycle Time:         {k['mean_cycle_days']:.2f}d "
        f"(H1 {sw['h1_payment']['mean_hours']:.1f}h / H2 {sw['h2_seller']['mean']:.2f}d / H3 {sw['h3_carrier']['mean']:.2f}d)"
    )
    print(f"Seller SLA Late Rate:    {k['seller_late_rate']*100:.2f}%")
    print(f"Timestamp Late Rate:      {k['late_delivery_rate']*100:.2f}% ({k['late_delivery_count']:,} orders)")
    route = dashboard_data["redesign"]["route"]
    print(f"Calendar late rate:      {route['calendar']['national']['late_rate']:.2%}")
    print(f"Late SP to RJ orders with timely seller handoff (calendar): {route['calendar']['lane']['met_share']:.2%}")
    print(f"Cancel/Unavail Rate:     {k['cancellation_rate']*100:.2f}%")
    print(
        f"1-Star Review Risk:      {k['one_star_rate_ontime']*100:.1f}% on-time vs "
        f"{k['one_star_rate_late']*100:.1f}% late ({k['one_star_risk_multiplier']:.2f}x)"
    )
    print(
        f"Combined model:       {comb['mean_cycle_days']:.2f}d (-{comb['cycle_reduction_pct']*100:.1f}%) | "
        f"Late {comb['late_delivery_rate']*100:.2f}% ({comb['late_orders_eliminated']:,} fewer modeled) | "
        f"~{comb['expected_one_star_avoided']:,.0f} fewer associated one-star ratings | WIP change {comb['wip_freed_orders']:,.0f}"
    )
    print(
        f"Micro-cohort Parity:     {par['cycle_days_abs_diff']:.4f}d diff | "
        f"{par['late_rate_abs_diff_pp']:.3f} pp diff ({par['micro_cohort_count']} buckets)"
    )
    print(f"Pareto 80% States:       {dashboard_data['pareto']['states']['states_for_80pct']} / 27")
    print(
        f"Pareto 80% Categories:   {dashboard_data['pareto']['categories']['categories_for_80pct']} / "
        f"{dashboard_data['pareto']['categories']['total_categories']}"
    )
    print(f"Completed in {time.time() - t0:.1f}s")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Olist logistics & operations pipeline.")
    parser.add_argument("--skip-download", action="store_true", help="Use existing raw CSVs in data/raw/.")
    args = parser.parse_args()
    run_pipeline(skip_download=args.skip_download)


if __name__ == "__main__":
    main()
