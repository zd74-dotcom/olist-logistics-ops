"""Evaluate a future paired pickup trial. The historical release has no treatment arm."""
from __future__ import annotations

import argparse
import json

import numpy as np
import pandas as pd

MATCH = ["seller_id", "ship_week", "promised_days", "size_band"]
FIELDS = ["pair_id", "order_id", "arm", *MATCH, "promised_date", "final_promise",
          "carrier_scan", "delivered_at", "freight_brl", "cancelled"]


def evaluate(frame: pd.DataFrame, ceiling: float = 40.0, seed: int = 42) -> dict:
    """Compare equal-size pickup and usual-service arms without dropping missing outcomes."""
    if not set(FIELDS).issubset(frame) or frame.empty:
        raise ValueError(f"Required fields: {FIELDS}")
    records = frame[FIELDS].copy()
    if not np.isfinite(ceiling) or ceiling < 0:
        raise ValueError("Use a nonnegative BRL ceiling.")
    required = [c for c in FIELDS if c not in ("carrier_scan", "delivered_at")]
    if records[required].isna().any().any() or not records.order_id.is_unique:
        raise ValueError("Check missing required values or duplicate order IDs.")
    if set(records.arm) != {"pickup", "usual"} or records.duplicated(["pair_id", "arm"]).any():
        raise ValueError("Each pair must contain one order from each arm.")
    by_pair = records.groupby("pair_id")
    if not by_pair.size().eq(2).all() or by_pair[MATCH].nunique().gt(1).any().any():
        raise ValueError("Unpaired order or mismatched seller/week/promise/size.")
    if not records.cancelled.isin([0, 1]).all():
        raise ValueError("Use a binary cancellation flag.")
    if not np.isfinite(records.freight_brl).all() or records.freight_brl.lt(0).any():
        raise ValueError("Use nonnegative freight costs in BRL.")
    for col in ("promised_date", "final_promise", "carrier_scan", "delivered_at"):
        records[col] = pd.to_datetime(records[col], errors="raise", format="mixed")
    if (records.delivered_at < records.carrier_scan).any():
        raise ValueError("Check deliveries preceding the carrier scan.")
    records["on_time"] = (records.delivered_at.dt.normalize().le(records.promised_date.dt.normalize())
                          & records.cancelled.eq(0))
    records["missing_scan"] = records.carrier_scan.isna()
    records["incomplete"] = records.delivered_at.isna() & records.cancelled.eq(0)
    records["transit"] = (records.delivered_at - records.carrier_scan).dt.total_seconds() / 86400
    arms = {k: df.set_index("pair_id").sort_index() for k, df in records.groupby("arm")}
    t, c = arms["pickup"], arms["usual"]
    diff = t.on_time.astype(int) - c.on_time.astype(int)
    # Cluster the resampling by seller to keep repeat observations together.
    clusters = diff.groupby(t.seller_id).agg(["sum", "size"]).to_numpy()
    ci = None
    if len(clusters) > 1:
        rng = np.random.default_rng(seed)
        rates = []
        for _ in range(2000):
            outcomes, n = clusters[rng.integers(0, len(clusters), size=len(clusters))].sum(axis=0)
            rates.append(outcomes / n)
        ci = np.quantile(rates, [.025, .975]).tolist()
    gain = int(diff.sum())
    added = float((t.freight_brl - c.freight_brl).sum())
    cost = added / gain if gain > 0 else None
    def metrics(arm):
        return {"on_time": float(arm.on_time.mean()), "cancelled": float(arm.cancelled.mean()),
                "missing_scan": float(arm.missing_scan.mean()), "mean_freight": float(arm.freight_brl.mean()),
                "p90_transit_days": float(arm.transit.quantile(.90)) if arm.transit.notna().any() else None}
    guards = {
        "promises_unchanged": bool(records.final_promise.dt.normalize().eq(
            records.promised_date.dt.normalize()).all()),
        "complete_follow_up": not bool(records.incomplete.any()),
        "no_increase_in_missing_scans": bool(t.missing_scan.sum() <= c.missing_scan.sum()),
        "transit_observable": all(bool(arm.transit.notna().any()) for arm in arms.values()),
        "no_increase_in_cancellations": bool(t.cancelled.sum() <= c.cancelled.sum()),
        "within_budget": cost is not None and cost <= ceiling,
        "positive_lower_bound": ci is not None and ci[0] > 0,
    }
    return {"pairs": len(t), "sellers": len(clusters), "pickup": metrics(t), "usual": metrics(c),
            "extra_on_time": gain, "paired_difference": float(diff.mean()), "seller_bootstrap_95": ci,
            "extra_cost_brl": added, "brl_per_extra_on_time": cost, "ceiling_brl": ceiling,
            "checks": guards, "decision": "Review for expansion" if all(guards.values()) else "Hold"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("orders", help="Local CSV of paired pickup and usual-service shipments")
    parser.add_argument("--ceiling", type=float, default=40.0, help="BRL per additional on-time order")
    args = parser.parse_args()
    print(json.dumps(evaluate(pd.read_csv(args.orders), args.ceiling), indent=2, allow_nan=False))
