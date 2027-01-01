"""Counterfactual process redesign simulation model for Olist logistics.

Models three operational levers on the real order-level clean delivered cohort:
  1. Payment Modernization: converting asynchronous boleto approval wait to credit-card median.
  2. Seller SLA Tail-Shifting: eliminating a share of seller overrun past shipping_limit_date.
  3. Transit: shortening time above benchmark for geographically eligible orders.

Also builds a compact micro-cohort table so the browser dashboard can replay
arbitrary slider combinations instantaneously with high fidelity.
"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd

from src.route_analysis import analyze_route

HUB_IDS = ["northeast_hub", "north_hub", "rj_crossdock", "south_hub"]

HUB_LABELS = {
    "northeast_hub": "Northeast Regional Hub (Recife / Salvador)",
    "north_hub": "North Regional Hub (Belém / Manaus Gateway)",
    "rj_crossdock": "SP → RJ Cross-Dock Express Corridor",
    "south_hub": "South Regional Hub (Curitiba / Porto Alegre)",
}


def _fit_one_star_curve(clean_df: pd.DataFrame) -> Dict[str, Any]:
    """Compute empirical P(1-star | delivery_delay_vs_est_days) breakpoints."""
    rev = clean_df[clean_df["review_score"].notna() & clean_df["delivery_delay_vs_est_days"].notna()].copy()
    edges = [-1000.0, -15.0, -10.0, -5.0, -2.0, 0.0, 2.0, 5.0, 10.0, 15.0, 25.0, 1000.0]
    midpoints: List[float] = []
    rates: List[float] = []
    counts: List[int] = []
    labels: List[str] = []

    for i in range(len(edges) - 1):
        lo, hi = edges[i], edges[i + 1]
        sub = rev[(rev["delivery_delay_vs_est_days"] > lo) & (rev["delivery_delay_vs_est_days"] <= hi)]
        n = len(sub)
        if n == 0:
            continue
        med_x = float(sub["delivery_delay_vs_est_days"].median())
        r = float(sub["is_one_star"].mean())
        midpoints.append(round(med_x, 3))
        rates.append(round(r, 5))
        counts.append(int(n))
        lo_str = f"{int(lo)}" if lo > -999 else "-inf"
        hi_str = f"{int(hi)}" if hi < 999 else "+inf"
        labels.append(f"({lo_str}, {hi_str}]")

    # Light isotonic smoothing (pool-adjacent-violators) so curve is non-decreasing
    # with delivery delay while staying faithful to empirical data
    smoothed = rates.copy()
    weights = counts.copy()
    blocks: List[List[float]] = [[smoothed[i], float(weights[i]), 1] for i in range(len(smoothed))]
    idx = 0
    while idx < len(blocks) - 1:
        if blocks[idx][0] > blocks[idx + 1][0]:
            w1, w2 = blocks[idx][1], blocks[idx + 1][1]
            avg = (blocks[idx][0] * w1 + blocks[idx + 1][0] * w2) / max(w1 + w2, 1.0)
            blocks[idx] = [avg, w1 + w2, blocks[idx][2] + blocks[idx + 1][2]]
            blocks.pop(idx + 1)
            if idx > 0:
                idx -= 1
        else:
            idx += 1
    mono_rates: List[float] = []
    for avg, _, cnt in blocks:
        mono_rates.extend([round(float(avg), 5)] * int(cnt))

    return {
        "midpoints": midpoints,
        "empirical_rates": rates,
        "monotone_rates": mono_rates,
        "counts": counts,
        "labels": labels,
    }


def _interp_one_star(delays: np.ndarray, curve: Dict[str, Any]) -> np.ndarray:
    xs = np.array(curve["midpoints"], dtype=float)
    ys = np.array(curve["monotone_rates"], dtype=float)
    return np.interp(delays, xs, ys)


def _compute_hub_benchmarks(clean_df: pd.DataFrame) -> Dict[str, Dict[str, Any]]:
    """Derive empirically grounded carrier transit target benchmarks for each hub."""
    intra_state_p25 = float(
        clean_df.loc[clean_df["is_interstate"] == False, "h3_carrier_days"].quantile(0.25)  # noqa: E712
    )
    ne_intra = clean_df[
        (clean_df["seller_region"] == "Northeast") & (clean_df["customer_region"] == "Northeast")
    ]
    north_intra = clean_df[
        (clean_df["seller_region"] == "North") & (clean_df["customer_region"] == "North")
    ]
    rj_intra = clean_df[(clean_df["seller_state"] == "RJ") & (clean_df["customer_state"] == "RJ")]
    south_intra = clean_df[
        (clean_df["seller_region"] == "South") & (clean_df["customer_region"] == "South")
    ]
    se_cw = clean_df[
        (clean_df["seller_region"] == "Southeast") & (clean_df["customer_region"] == "Central-West")
    ]

    # Target benchmarks: intra-region P50 floored at intra-state P25 (conservative floor)
    ne_target = max(intra_state_p25, float(ne_intra["h3_carrier_days"].median())) if len(ne_intra) >= 50 else 7.5
    if len(north_intra) >= 50:
        north_target = max(intra_state_p25, float(north_intra["h3_carrier_days"].median()))
        north_source = f"Intra-North median (n={len(north_intra):,})"
    elif len(se_cw) >= 50:
        north_target = max(intra_state_p25, float(se_cw["h3_carrier_days"].median()))
        north_source = f"SE->Central-West median fallback (n={len(se_cw):,})"
    else:
        north_target = 6.5
        north_source = "Conservative 6.5d fallback"

    rj_target = max(intra_state_p25, float(rj_intra["h3_carrier_days"].median())) if len(rj_intra) >= 50 else 6.0
    south_target = (
        max(intra_state_p25, float(south_intra["h3_carrier_days"].median())) if len(south_intra) >= 50 else 6.5
    )

    zone_masks = {
        "northeast_hub": (clean_df["seller_region"] == "Southeast") & (clean_df["customer_region"] == "Northeast"),
        "north_hub": (clean_df["seller_region"] == "Southeast") & (clean_df["customer_region"] == "North"),
        "rj_crossdock": (clean_df["seller_state"] == "SP") & (clean_df["customer_state"] == "RJ"),
        "south_hub": (clean_df["seller_region"] == "Southeast") & (clean_df["customer_region"] == "South"),
    }
    targets = {
        "northeast_hub": (ne_target, f"Intra-Northeast median (n={len(ne_intra):,})"),
        "north_hub": (north_target, north_source),
        "rj_crossdock": (rj_target, f"Intra-RJ median (n={len(rj_intra):,})"),
        "south_hub": (south_target, f"Intra-South median (n={len(south_intra):,})"),
    }

    benchmarks: Dict[str, Dict[str, Any]] = {}
    for hub_id in HUB_IDS:
        sub = clean_df[zone_masks[hub_id]]
        tgt, src = targets[hub_id]
        benchmarks[hub_id] = {
            "id": hub_id,
            "label": HUB_LABELS[hub_id],
            "orders": int(len(sub)),
            "current_mean_carrier_days": round(float(sub["h3_carrier_days"].mean()), 2),
            "current_median_carrier_days": round(float(sub["h3_carrier_days"].median()), 2),
            "current_late_rate": round(float(sub["is_delivery_late"].mean()), 4),
            "current_late_orders": int(sub["is_delivery_late"].sum()),
            "target_carrier_days": round(float(tgt), 2),
            "target_source": src,
            "potential_avg_saving_days": round(float(np.maximum(0.0, sub["h3_carrier_days"] - tgt).mean()), 2),
        }
    return benchmarks


def _assign_hub_zone(df: pd.DataFrame) -> pd.Series:
    cond_ne = (df["seller_region"] == "Southeast") & (df["customer_region"] == "Northeast")
    cond_no = (df["seller_region"] == "Southeast") & (df["customer_region"] == "North")
    cond_rj = (df["seller_state"] == "SP") & (df["customer_state"] == "RJ")
    cond_so = (df["seller_region"] == "Southeast") & (df["customer_region"] == "South")
    return pd.Series(
        np.select(
            [cond_ne, cond_no, cond_rj, cond_so],
            ["northeast_hub", "north_hub", "rj_crossdock", "south_hub"],
            default="other",
        ),
        index=df.index,
    )


def _prepare_sim_df(
    clean_df: pd.DataFrame,
    cc_median_days: float,
    hub_benchmarks: Dict[str, Dict[str, Any]],
) -> pd.DataFrame:
    sim = clean_df[
        clean_df["shipping_limit_date"].notna() & clean_df["order_estimated_delivery_date"].notna()
    ].copy()
    sim["hub_zone"] = _assign_hub_zone(sim)
    sim["is_boleto"] = sim["primary_payment_type"] == "boleto"
    sim["boleto_excess"] = np.where(
        sim["is_boleto"], np.maximum(0.0, sim["h1_payment_days"] - cc_median_days), 0.0
    )
    # Seller excess capped by actual h2_seller_days so h2' >= 0
    raw_seller_excess = np.maximum(0.0, sim["seller_delay_vs_limit_days"].fillna(0.0))
    sim["seller_excess"] = np.minimum(raw_seller_excess, sim["h2_seller_days"])
    sim["hub_target"] = sim["hub_zone"].map({k: v["target_carrier_days"] for k, v in hub_benchmarks.items()})
    sim["hub_excess"] = np.where(
        sim["hub_zone"] != "other",
        np.maximum(0.0, sim["h3_carrier_days"] - sim["hub_target"].fillna(sim["h3_carrier_days"])),
        0.0,
    )
    return sim


def simulate_scenario(
    sim_df: pd.DataFrame,
    curve: Dict[str, Any],
    daily_lambda: float,
    boleto_excess_reduction: float,
    seller_tail_reduction: float,
    active_hubs: List[str],
    hub_excess_reduction: float,
) -> Dict[str, Any]:
    """Replay a counterfactual lever configuration across every order in sim_df."""
    if not all(0 <= value <= 1 for value in
               (boleto_excess_reduction, seller_tail_reduction, hub_excess_reduction)):
        raise ValueError("Stage reductions must be fractions between 0 and 1")
    if not set(active_hubs) <= set(HUB_IDS):
        raise ValueError("Select a known geographic corridor")
    delta_h1 = boleto_excess_reduction * sim_df["boleto_excess"].values
    delta_h2 = seller_tail_reduction * sim_df["seller_excess"].values
    in_hub = sim_df["hub_zone"].isin(active_hubs).values
    delta_h3 = np.where(in_hub, hub_excess_reduction * sim_df["hub_excess"].values, 0.0)

    new_h1 = np.maximum(0.0, sim_df["h1_payment_days"].values - delta_h1)
    new_h2 = np.maximum(0.0, sim_df["h2_seller_days"].values - delta_h2)
    new_h3 = np.maximum(0.0, sim_df["h3_carrier_days"].values - delta_h3)
    new_total = new_h1 + new_h2 + new_h3

    base_total = sim_df["total_cycle_days"].values
    base_delay = sim_df["delivery_delay_vs_est_days"].values
    new_delay = base_delay - (delta_h1 + delta_h2 + delta_h3)

    base_late = base_delay > 0
    new_late = new_delay > 0
    due_day_end = sim_df.order_estimated_delivery_date.dt.normalize() + pd.Timedelta(days=1)
    new_delivery = sim_df.order_delivered_customer_date - pd.to_timedelta(
        delta_h1 + delta_h2 + delta_h3, unit="D")
    calendar_count = int(new_delivery.ge(due_day_end).sum())
    n_orders = len(sim_df)

    # Calibrated 1-star probability using empirical monotone curve
    base_p1 = _interp_one_star(base_delay, curve)
    new_p1 = _interp_one_star(new_delay, curve)

    # Actual observed 1-star baseline for transparency
    obs_rev = sim_df["review_score"].notna().values
    obs_1s_rate = float(sim_df.loc[obs_rev, "is_one_star"].mean()) if obs_rev.any() else float(base_p1.mean())

    base_mean_tot = float(base_total.mean())
    new_mean_tot = float(new_total.mean())
    days_saved = base_mean_tot - new_mean_tot

    base_late_count = int(base_late.sum())
    new_late_count = int(new_late.sum())
    late_eliminated = base_late_count - new_late_count

    base_1s_expected = float(base_p1.sum())
    new_1s_expected = float(new_p1.sum())
    one_star_avoided = max(0.0, base_1s_expected - new_1s_expected)

    # Little's Law WIP saved (orders)
    wip_saved = daily_lambda * days_saved

    # Regional late delivery breakdown
    reg_breakdown: Dict[str, Dict[str, float]] = {}
    for reg in ["Southeast", "South", "Northeast", "Central-West", "North"]:
        mask = (sim_df["customer_region"] == reg).values
        if mask.sum() == 0:
            continue
        reg_breakdown[reg] = {
            "orders": int(mask.sum()),
            "baseline_late_rate": round(float(base_late[mask].mean()), 4),
            "new_late_rate": round(float(new_late[mask].mean()), 4),
            "baseline_mean_cycle_days": round(float(base_total[mask].mean()), 2),
            "new_mean_cycle_days": round(float(new_total[mask].mean()), 2),
        }

    return {
        "params": {
            "boleto_excess_reduction": round(boleto_excess_reduction, 3),
            "seller_tail_reduction": round(seller_tail_reduction, 3),
            "active_hubs": list(active_hubs),
            "hub_excess_reduction": round(hub_excess_reduction, 3),
        },
        "orders_simulated": int(n_orders),
        "mean_h1_days": round(float(new_h1.mean()), 4),
        "mean_h2_days": round(float(new_h2.mean()), 4),
        "mean_h3_days": round(float(new_h3.mean()), 4),
        "mean_h1_saved_days": round(float(delta_h1.mean()), 4),
        "mean_h2_saved_days": round(float(delta_h2.mean()), 4),
        "mean_h3_saved_days": round(float(delta_h3.mean()), 4),
        "mean_cycle_days": round(new_mean_tot, 3),
        "median_cycle_days": round(float(np.median(new_total)), 3),
        "p90_cycle_days": round(float(np.quantile(new_total, 0.90)), 3),
        "mean_days_saved": round(days_saved, 3),
        "cycle_reduction_pct": round(days_saved / max(base_mean_tot, 1e-9), 4),
        "late_delivery_rate": round(float(new_late.mean()), 4),
        "late_delivery_count": new_late_count,
        "calendar_late_count": calendar_count,
        "calendar_late_rate": round(calendar_count / n_orders, 6),
        "late_orders_eliminated": int(late_eliminated),
        "late_reduction_pct": round(late_eliminated / max(base_late_count, 1), 4),
        "expected_one_star_rate": round(float(new_p1.mean()), 4),
        "expected_one_star_avoided": round(one_star_avoided, 1),
        "observed_baseline_one_star_rate": round(obs_1s_rate, 4),
        "wip_freed_orders": round(float(wip_saved), 1),
        "by_region": reg_breakdown,
    }


def _build_micro_cohorts(sim_df: pd.DataFrame) -> List[Dict[str, Any]]:
    """Aggregate ~95k orders into fine buckets for fast, accurate in-browser simulation."""
    tmp = sim_df.copy()
    # Fine 1-day bins from -16 to +20, 4-day bins outside, clamped to [-32, 40]
    d = tmp["delivery_delay_vs_est_days"].values
    fine_bin = np.where(
        (d >= -16.0) & (d <= 20.0),
        np.floor(d),
        np.where(d < -16.0, np.maximum(-32.0, np.floor(d / 4.0) * 4.0), np.minimum(40.0, np.floor(d / 4.0) * 4.0)),
    )
    tmp["delay_bin"] = fine_bin.astype(int)
    tmp["has_seller_late"] = (tmp["seller_excess"] > 0).astype(int)
    tmp["b_flag"] = tmp["is_boleto"].astype(int)

    # Compact grouping by (boleto, seller_late, hub_zone, delay_bin)
    grouped = (
        tmp.groupby(["b_flag", "has_seller_late", "hub_zone", "delay_bin"], as_index=False)
        .agg(
            n=("order_id", "count"),
            h1=("h1_payment_days", "mean"),
            h2=("h2_seller_days", "mean"),
            h3=("h3_carrier_days", "mean"),
            be=("boleto_excess", "mean"),
            se=("seller_excess", "mean"),
            he=("hub_excess", "mean"),
            dy=("delivery_delay_vs_est_days", "mean"),
        )
    )

    cohorts: List[Dict[str, Any]] = []
    for _, r in grouped.iterrows():
        cohorts.append(
            {
                "n": int(r["n"]),
                "b": int(r["b_flag"]),
                "s": int(r["has_seller_late"]),
                "z": str(r["hub_zone"]),
                "h1": round(float(r["h1"]), 4),
                "h2": round(float(r["h2"]), 4),
                "h3": round(float(r["h3"]), 4),
                "be": round(float(r["be"]), 4),
                "se": round(float(r["se"]), 4),
                "he": round(float(r["he"]), 4),
                "dy": round(float(r["dy"]), 4),
            }
        )
    return cohorts


def replay_from_micro_cohorts(
    cohorts: List[Dict[str, Any]],
    curve: Dict[str, Any],
    daily_lambda: float,
    boleto_excess_reduction: float,
    seller_tail_reduction: float,
    active_hubs: List[str],
    hub_excess_reduction: float,
) -> Dict[str, float]:
    """Python mirror of the browser JS cohort simulator (used to test fidelity)."""
    hub_set = set(active_hubs)
    total_n = 0
    sum_base_tot = 0.0
    sum_new_tot = 0.0
    sum_new_late = 0.0
    sum_base_late = 0.0
    sum_new_1s = 0.0
    sum_base_1s = 0.0

    for c in cohorts:
        n = c["n"]
        dh1 = boleto_excess_reduction * c["be"]
        dh2 = seller_tail_reduction * c["se"]
        dh3 = hub_excess_reduction * c["he"] if c["z"] in hub_set else 0.0
        b_tot = c["h1"] + c["h2"] + c["h3"]
        n_tot = max(0.0, c["h1"] - dh1) + max(0.0, c["h2"] - dh2) + max(0.0, c["h3"] - dh3)
        b_dy = c["dy"]
        n_dy = b_dy - (dh1 + dh2 + dh3)

        total_n += n
        sum_base_tot += n * b_tot
        sum_new_tot += n * n_tot
        if b_dy > 0:
            sum_base_late += n
        if n_dy > 0:
            sum_new_late += n
        sum_base_1s += n * float(_interp_one_star(np.array([b_dy]), curve)[0])
        sum_new_1s += n * float(_interp_one_star(np.array([n_dy]), curve)[0])

    mean_new_tot = sum_new_tot / max(total_n, 1)
    mean_base_tot = sum_base_tot / max(total_n, 1)
    return {
        "mean_cycle_days": mean_new_tot,
        "mean_days_saved": mean_base_tot - mean_new_tot,
        "late_delivery_rate": sum_new_late / max(total_n, 1),
        "baseline_late_rate": sum_base_late / max(total_n, 1),
        "expected_one_star_rate": sum_new_1s / max(total_n, 1),
        "wip_freed_orders": daily_lambda * (mean_base_tot - mean_new_tot),
    }


def run_redesign_simulations(df: pd.DataFrame, daily_lambda: float) -> Dict[str, Any]:
    """Run all named counterfactual scenarios and build browser micro-cohorts."""
    clean_df = df[df["is_clean_cycle"]].copy()
    cc_median_days = float(
        clean_df.loc[clean_df["primary_payment_type"] == "credit_card", "h1_payment_days"].median()
    )
    curve = _fit_one_star_curve(clean_df)
    hub_benchmarks = _compute_hub_benchmarks(clean_df)
    sim_df = _prepare_sim_df(clean_df, cc_median_days, hub_benchmarks)

    scenario_specs: List[Tuple[str, str, float, float, List[str], float]] = [
        ("baseline", "Current Baseline (As-Is)", 0.0, 0.0, [], 0.0),
        ("payment_only", "Boleto excess reduced by 80%", 0.80, 0.0, [], 0.0),
        ("seller_sla_only", "Seller overrun reduced by 75%", 0.0, 0.75, [], 0.0),
        (
            "regional_hubs_only",
            "Excess transit reduced by 60%",
            0.0,
            0.0,
            list(HUB_IDS),
            0.60,
        ),
        (
            "combined_target",
            "Combined assumptions",
            0.80,
            0.75,
            list(HUB_IDS),
            0.60,
        ),
    ]

    scenarios: Dict[str, Dict[str, Any]] = {}
    for key, label, b_adopt, s_red, hubs, h_share in scenario_specs:
        res = simulate_scenario(sim_df, curve, daily_lambda, b_adopt, s_red, hubs, h_share)
        res["id"] = key
        res["label"] = label
        scenarios[key] = res

    cohorts = _build_micro_cohorts(sim_df)

    # Compute exact vs micro-cohort parity metadata
    combined_exact = scenarios["combined_target"]
    combined_cohort = replay_from_micro_cohorts(cohorts, curve, daily_lambda, 0.80, 0.75, list(HUB_IDS), 0.60)
    parity = {
        "micro_cohort_count": len(cohorts),
        "cycle_days_abs_diff": round(abs(combined_exact["mean_cycle_days"] - combined_cohort["mean_cycle_days"]), 4),
        "late_rate_abs_diff_pp": round(
            abs(combined_exact["late_delivery_rate"] - combined_cohort["late_delivery_rate"]) * 100.0, 3
        ),
    }

    return {
        "route": analyze_route(sim_df, hub_benchmarks, combined_exact),
        "simulation_cohort_orders": int(len(sim_df)),
        "daily_throughput_lambda": round(float(daily_lambda), 2),
        "credit_card_median_days": round(cc_median_days, 4),
        "hub_ids": list(HUB_IDS),
        "hub_benchmarks": hub_benchmarks,
        "one_star_curve": curve,
        "scenarios": scenarios,
        "scenario_order": [s[0] for s in scenario_specs],
        "micro_cohorts": cohorts,
        "simulator_parity": parity,
    }
