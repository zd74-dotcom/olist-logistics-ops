"""Order-level SP → RJ evidence, pickup trial planning and hub break-even costs."""
from __future__ import annotations

import numpy as np
import pandas as pd

RULES = ("calendar", "timestamp")
PLANNING_TARGETS = (4.5, 5.5, 6.5)
COST_BRL = 2.0
CEILING_BRL = 40.0


def _summarize(frame, flag):
    late = frame[flag].eq(1)
    on_time = frame.is_seller_late.eq(0)
    n = int(late.sum())
    passed = int((late & on_time).sum())
    return {
        "orders": len(frame), "late": n, "late_rate": n / len(frame) if len(frame) else None,
        "handoff_met": passed, "handoff_late": int((late & ~on_time).sum()),
        "met_share": passed / n if n else None,
    }


def _counts(delay, excess, fraction):
    """Strict timestamp sensitivity. Assignment probability is independent of outcomes."""
    if not 0 <= fraction <= 1:
        raise ValueError("Fraction must be between zero and one")
    after_partial = np.count_nonzero(delay - fraction * excess > 0)
    after_full = np.count_nonzero(delay - excess > 0)
    after_random = (1 - fraction) * np.count_nonzero(delay > 0) + fraction * after_full
    return int(after_partial), float(after_random)


def _transit_case(orders, target, fraction, per_order=COST_BRL):
    """Apply the same fraction of excess to ALL eligible orders and charge all of them."""
    reduction = fraction * (orders.h3_carrier_days - target).clip(lower=0)
    proposed = orders.order_delivered_customer_date - pd.to_timedelta(reduction, unit="D")
    actual = orders.order_delivered_customer_date
    promised = orders.order_estimated_delivery_date
    rates = {}
    for rule in RULES:
        if rule == "calendar":
            due = promised.dt.normalize() + pd.Timedelta(days=1)
            before, after = actual.ge(due), proposed.ge(due)
        else:
            before, after = actual.gt(promised), proposed.gt(promised)
        recovered = int(before.sum() - after.sum())
        rates[rule] = {
            "before_late": int(before.sum()), "after_late": int(after.sum()),
            "incremental_on_time": recovered,
            "brl_per_recovered": per_order * len(orders) / recovered if recovered else None,
        }
    return {"target_days": target, "orders": len(orders), "p90_days": float(
        (orders.h3_carrier_days - reduction).quantile(.90)), **rates}


def hub_economics(orders, benchmarks, *, fee=COST_BRL, ceiling=CEILING_BRL):
    """Compare transit-only scenarios over the historical sample at unchanged promises.

    Every geographically eligible order incurs the variable fee, even if it has
    no excess transit. Fixed cost is unknown, so solve for the maximum supported
    fixed cost and keep negative values when variable charges alone exceed value.
    """
    if not np.isfinite([fee, ceiling]).all() or min(fee, ceiling) < 0:
        raise ValueError("Costs and values must be finite nonnegative BRL amounts")
    if not orders.order_id.is_unique:
        raise ValueError("Count each eligible order once")
    areas = []
    for code, benchmark in benchmarks.items():
        eligible = orders.loc[orders.hub_zone.eq(code)]
        if len(eligible) != benchmark["orders"] or eligible.empty:
            raise ValueError(f"Inconsistent hub eligibility for {code}")
        cost = len(eligible) * fee
        cases = {}
        for percent in (0, 40, 60, 80, 100):
            results = _transit_case(eligible, benchmark["target_carrier_days"], percent / 100, fee)
            cases[str(percent)] = {}
            for rule in RULES:
                gain = results[rule]["incremental_on_time"]
                if gain < 0 or gain > len(eligible):
                    raise ValueError("Invalid estimated on-time count")
                cases[str(percent)][rule] = {
                    "recovered": gain, "unit_cost_brl": results[rule]["brl_per_recovered"],
                    "value_brl": gain * ceiling,
                    "fixed_budget_brl": gain * ceiling - cost,
                }
        areas.append({
            "id": code, "label": benchmark["label"], "orders": len(eligible),
            "target_days": benchmark["target_carrier_days"], "target_source": benchmark["target_source"],
            "variable_brl": cost, "cases": cases,
        })
    return {"fee_brl": fee, "ceiling_brl": ceiling, "areas": areas}


def analyze_route(sim, benchmarks, combined):
    if not sim.order_id.is_unique or sim.is_seller_late.isna().any():
        raise ValueError("The comparison needs unique orders and a handoff deadline")
    lane = sim[sim.corridor.eq("SP -> RJ")]
    single = lane[lane.seller_nunique.eq(1)]
    promise = sim.order_estimated_delivery_date
    analysis = {
        "orders": len(sim), "midnight": int(promise.eq(promise.dt.normalize()).sum()),
        "changed": int(sim.is_delivery_late.ne(sim.is_calendar_late).sum()),
    }
    for rule, flag in zip(RULES, ("is_calendar_late", "is_delivery_late")):
        analysis[rule] = {
            "national": _summarize(sim, flag), "lane": _summarize(lane, flag),
            "single": _summarize(single, flag),
            "year": {str(y): _summarize(group, flag)
                     for y, group in lane.groupby(lane.order_purchase_timestamp.dt.year)},
        }

    params = combined["params"]
    fraction = params["hub_excess_reduction"]
    fixed = (params["boleto_excess_reduction"] * sim.boleto_excess
             + params["seller_tail_reduction"] * sim.seller_excess)
    eligible = sim.hub_zone.isin(params["active_hubs"])
    excess = sim.hub_excess.where(eligible, 0)
    delay = sim.delivery_delay_vs_est_days - fixed
    partial, random = _counts(delay, excess, fraction)
    if partial != combined["late_delivery_count"]:
        raise ValueError("Scenario and sensitivity must share a baseline")
    analysis["assignment"] = {
        "eligible": int(eligible.sum()), "fraction": fraction,
        "partial_late": partial, "partial_rate": partial / len(sim),
        "random_expected_late": random, "random_rate": random / len(sim),
    }
    # Keep all other routes and the two upstream assumptions fixed.
    sensitivity = []
    floor = benchmarks["rj_crossdock"]["target_carrier_days"]
    for target in (floor, *PLANNING_TARGETS):
        new_excess = excess.mask(sim.hub_zone.eq("rj_crossdock"),
                                 (sim.h3_carrier_days - target).clip(lower=0))
        saved = fixed + fraction * new_excess
        sensitivity.append({
            "target_days": target, "mean_cycle_days": float((sim.total_cycle_days - saved).mean()),
            "cycle_reduction": float(saved.mean() / sim.total_cycle_days.mean()),
            "timestamp_late": float((sim.delivery_delay_vs_est_days - saved).gt(0).mean()),
        })
    analysis["combined_sensitivity"] = sensitivity
    analysis["pilot"] = {
        "eligible": len(single), "p90_days": float(single.h3_carrier_days.quantile(.9)),
        "mean_freight_brl": float(single.total_freight.mean()), "time_fraction": fraction,
        "extra_per_order_brl": COST_BRL, "ceiling_brl": CEILING_BRL,
        "cases": [_transit_case(single, target, fraction) for target in PLANNING_TARGETS],
    }
    analysis["hub_economics"] = hub_economics(sim, benchmarks)
    return analysis
