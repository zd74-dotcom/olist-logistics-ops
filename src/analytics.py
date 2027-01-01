"""Core Logistics & Operations analytics: swimlane metrics, NVA, Pareto, KPIs."""

from __future__ import annotations

from typing import Any, Dict, List

import numpy as np
import pandas as pd

ACTIVE_WEEK_START = pd.Timestamp("2017-01-02")
ACTIVE_WEEK_END = pd.Timestamp("2018-08-26")  # inclusive Sunday of week starting 2018-08-20
IBGE_REGIONS = ["Southeast", "South", "Northeast", "Central-West", "North"]


def _safe_float(val: Any, ndigits: int = 4) -> float | None:
    if val is None or (isinstance(val, float) and (np.isnan(val) or np.isinf(val))):
        return None
    if pd.isna(val):
        return None
    f = float(val)
    if np.isnan(f) or np.isinf(f):
        return None
    return round(f, ndigits)


def _dist_stats(series: pd.Series, ndigits: int = 3) -> Dict[str, Any]:
    s = series.dropna()
    if len(s) == 0:
        return {"count": 0, "mean": None, "median": None, "p75": None, "p90": None, "p95": None}
    return {
        "count": int(len(s)),
        "mean": _safe_float(s.mean(), ndigits),
        "median": _safe_float(s.median(), ndigits),
        "p75": _safe_float(s.quantile(0.75), ndigits),
        "p90": _safe_float(s.quantile(0.90), ndigits),
        "p95": _safe_float(s.quantile(0.95), ndigits),
    }


def _compute_weekly_kpis(df: pd.DataFrame) -> Dict[str, Any]:
    """Compute weekly Throughput, Utilization/Backlog Ratio, and Defect Rates."""
    week_starts = pd.date_range(start=ACTIVE_WEEK_START, end="2018-08-20", freq="7D")
    week_ends = week_starts + pd.Timedelta(days=7) - pd.Timedelta(seconds=1)
    week_labels = [d.strftime("%Y-%m-%d") for d in week_starts]

    # Top 8 categories by delivered volume in active window
    deliv_all = df[df["order_delivered_customer_date"].notna() & df["is_delivered"]].copy()
    deliv_all["deliver_week"] = (
        deliv_all["order_delivered_customer_date"].dt.normalize()
        - pd.to_timedelta(deliv_all["order_delivered_customer_date"].dt.weekday, unit="D")
    )
    deliv_active = deliv_all[
        (deliv_all["deliver_week"] >= ACTIVE_WEEK_START)
        & (deliv_all["deliver_week"] <= pd.Timestamp("2018-08-20"))
    ]
    top8_cats = deliv_active["product_category"].value_counts().head(8).index.tolist()

    # Shipped orders weekly
    ship_all = df[df["order_delivered_carrier_date"].notna()].copy()
    ship_all["ship_week"] = (
        ship_all["order_delivered_carrier_date"].dt.normalize()
        - pd.to_timedelta(ship_all["order_delivered_carrier_date"].dt.weekday, unit="D")
    )
    ship_active_counts = ship_all.groupby("ship_week")["order_id"].count().reindex(week_starts, fill_value=0)
    deliv_active_counts = deliv_active.groupby("deliver_week")["order_id"].count().reindex(week_starts, fill_value=0)

    # Throughput by region and category (delivered orders)
    region_weekly: Dict[str, List[int]] = {}
    for reg in IBGE_REGIONS:
        counts = (
            deliv_active[deliv_active["customer_region"] == reg]
            .groupby("deliver_week")["order_id"]
            .count()
            .reindex(week_starts, fill_value=0)
        )
        region_weekly[reg] = [int(x) for x in counts.values]

    category_weekly: Dict[str, List[int]] = {}
    for cat in top8_cats:
        counts = (
            deliv_active[deliv_active["product_category"] == cat]
            .groupby("deliver_week")["order_id"]
            .count()
            .reindex(week_starts, fill_value=0)
        )
        category_weekly[cat] = [int(x) for x in counts.values]

    # Purchase cohort defect rates (cancellation, late delivery, 1-star review)
    purch_active = df[
        (df["purchase_week"] >= ACTIVE_WEEK_START) & (df["purchase_week"] <= pd.Timestamp("2018-08-20"))
    ].copy()
    purch_counts = purch_active.groupby("purchase_week")["order_id"].count().reindex(week_starts, fill_value=0)
    cancel_counts = (
        purch_active[purch_active["is_canceled_or_unavailable"]]
        .groupby("purchase_week")["order_id"]
        .count()
        .reindex(week_starts, fill_value=0)
    )
    cancel_rate = (cancel_counts / purch_counts.replace(0, np.nan)).reindex(week_starts)

    # Late delivery & 1-star rates by delivered week (and purchase cohort available too)
    deliv_late_counts = (
        deliv_active[deliv_active["is_delivery_late"] == True]  # noqa: E712
        .groupby("deliver_week")["order_id"]
        .count()
        .reindex(week_starts, fill_value=0)
    )
    late_rate_weekly = (deliv_late_counts / deliv_active_counts.replace(0, np.nan)).reindex(week_starts)

    reviewed_deliv = deliv_active[deliv_active["review_score"].notna()]
    rev_counts = reviewed_deliv.groupby("deliver_week")["order_id"].count().reindex(week_starts, fill_value=0)
    onestar_counts = (
        reviewed_deliv[reviewed_deliv["review_score"] == 1]
        .groupby("deliver_week")["order_id"]
        .count()
        .reindex(week_starts, fill_value=0)
    )
    onestar_rate_weekly = (onestar_counts / rev_counts.replace(0, np.nan)).reindex(week_starts)

    # Utilization vs Peak and P95 capacity
    peak_shipped = int(ship_active_counts.max())
    p95_shipped = float(ship_active_counts.quantile(0.95))
    peak_delivered = int(deliv_active_counts.max())
    p95_delivered = float(deliv_active_counts.quantile(0.95))

    seller_util_peak = (ship_active_counts / max(peak_shipped, 1)).round(4)
    carrier_util_peak = (deliv_active_counts / max(peak_delivered, 1)).round(4)

    # Exact end-of-week WIP & Backlog Ratios
    # Unshipped seller backlog: approved <= week_end AND (carrier_date is null OR carrier_date > week_end)
    # excluding orders already canceled/unavailable (and not waiting past order_estimated_delivery_date? No, exclude canceled/unavailable).
    eligible_seller = df[df["order_approved_at"].notna() & (~df["is_canceled_or_unavailable"])].copy()
    approved_ns = eligible_seller["order_approved_at"].values.astype("datetime64[s]").astype(np.int64)
    carrier_vals = eligible_seller["order_delivered_carrier_date"]
    carrier_ns = np.where(
        carrier_vals.notna().values,
        carrier_vals.fillna(pd.Timestamp("2099-12-31")).values.astype("datetime64[s]").astype(np.int64),
        np.int64(4102358400),  # 2099-12-31
    )

    # Carrier in-transit WIP: handed to carrier <= week_end AND (customer_date is null OR customer_date > week_end)
    eligible_carrier = df[df["order_delivered_carrier_date"].notna() & (~df["is_canceled_or_unavailable"])].copy()
    c_start_ns = eligible_carrier["order_delivered_carrier_date"].values.astype("datetime64[s]").astype(np.int64)
    cust_vals = eligible_carrier["order_delivered_customer_date"]
    c_end_ns = np.where(
        cust_vals.notna().values,
        cust_vals.fillna(pd.Timestamp("2099-12-31")).values.astype("datetime64[s]").astype(np.int64),
        np.int64(4102358400),
    )

    unshipped_wip: List[int] = []
    in_transit_wip: List[int] = []
    unshipped_ratio: List[float | None] = []
    in_transit_ratio: List[float | None] = []

    for idx, wend in enumerate(week_ends):
        wend_s = np.int64(int(wend.value // 10**9))
        u_cnt = int(np.sum((approved_ns <= wend_s) & (carrier_ns > wend_s)))
        t_cnt = int(np.sum((c_start_ns <= wend_s) & (c_end_ns > wend_s)))
        unshipped_wip.append(u_cnt)
        in_transit_wip.append(t_cnt)

        w_ship = int(ship_active_counts.iloc[idx])
        w_deliv = int(deliv_active_counts.iloc[idx])
        min_backlog_vol = 100
        unshipped_ratio.append(round(u_cnt / w_ship, 3) if w_ship >= min_backlog_vol else None)
        in_transit_ratio.append(round(t_cnt / w_deliv, 3) if w_deliv >= min_backlog_vol else None)

    return {
        "active_window": {
            "start": ACTIVE_WEEK_START.strftime("%Y-%m-%d"),
            "end": ACTIVE_WEEK_END.strftime("%Y-%m-%d"),
            "num_weeks": len(week_labels),
        },
        "weeks": week_labels,
        "throughput": {
            "delivered_total": [int(x) for x in deliv_active_counts.values],
            "shipped_total": [int(x) for x in ship_active_counts.values],
            "purchased_total": [int(x) for x in purch_counts.values],
            "by_region": region_weekly,
            "top_categories": top8_cats,
            "by_category": category_weekly,
            "mean_weekly_delivered": _safe_float(deliv_active_counts.mean(), 1),
            "peak_weekly_delivered": peak_delivered,
            "peak_delivered_week": week_labels[int(np.argmax(deliv_active_counts.values))],
            "p95_weekly_delivered": _safe_float(p95_delivered, 1),
            "mean_weekly_shipped": _safe_float(ship_active_counts.mean(), 1),
            "peak_weekly_shipped": peak_shipped,
            "peak_shipped_week": week_labels[int(np.argmax(ship_active_counts.values))],
            "p95_weekly_shipped": _safe_float(p95_shipped, 1),
        },
        "utilization": {
            "seller_util_peak": [_safe_float(x, 4) for x in seller_util_peak.values],
            "carrier_util_peak": [_safe_float(x, 4) for x in carrier_util_peak.values],
            "mean_seller_util_peak": _safe_float(seller_util_peak.mean(), 4),
            "mean_carrier_util_peak": _safe_float(carrier_util_peak.mean(), 4),
            "unshipped_wip": unshipped_wip,
            "in_transit_wip": in_transit_wip,
            "unshipped_backlog_ratio": unshipped_ratio,
            "in_transit_backlog_ratio": in_transit_ratio,
            "mean_unshipped_wip": _safe_float(np.mean(unshipped_wip), 1),
            "mean_in_transit_wip": _safe_float(np.mean(in_transit_wip), 1),
            "mean_unshipped_backlog_ratio": _safe_float(
                np.mean([v for v in unshipped_ratio if v is not None]), 3
            ),
            "peak_unshipped_backlog_ratio": _safe_float(
                np.max([v for v in unshipped_ratio if v is not None]), 3
            ),
            "mean_in_transit_backlog_ratio": _safe_float(
                np.mean([v for v in in_transit_ratio if v is not None]), 3
            ),
        },
        "defects": {
            "late_delivery_rate": [_safe_float(x, 4) for x in late_rate_weekly.values],
            "cancellation_rate": [_safe_float(x, 4) for x in cancel_rate.values],
            "one_star_rate": [_safe_float(x, 4) for x in onestar_rate_weekly.values],
        },
    }


def _compute_delay_review_cliff(clean_df: pd.DataFrame) -> List[Dict[str, Any]]:
    reviewed = clean_df[clean_df["review_score"].notna() & clean_df["delivery_delay_vs_est_days"].notna()].copy()
    bins = [-1000, -15, -10, -5, -2, 0, 2, 5, 10, 20, 1000]
    labels = [
        "<= -15d early",
        "-15 to -10d",
        "-10 to -5d",
        "-5 to -2d",
        "-2 to 0d",
        "0 to +2d late",
        "+2 to +5d late",
        "+5 to +10d late",
        "+10 to +20d late",
        "> +20d late",
    ]
    reviewed["delay_bin"] = pd.cut(reviewed["delivery_delay_vs_est_days"], bins=bins, labels=labels, right=True)
    rows: List[Dict[str, Any]] = []
    for label in labels:
        sub = reviewed[reviewed["delay_bin"] == label]
        n = len(sub)
        rows.append(
            {
                "bin": label,
                "orders": int(n),
                "is_late_bin": ("late" in label),
                "one_star_rate": _safe_float(sub["is_one_star"].mean(), 4) if n > 0 else 0.0,
                "mean_review_score": _safe_float(sub["review_score"].mean(), 3) if n > 0 else None,
            }
        )
    return rows


def _compute_swimlane_metrics(df: pd.DataFrame, clean_df: pd.DataFrame, active_days: float) -> Dict[str, Any]:
    h1_stats = _dist_stats(clean_df["h1_payment_days"], 4)
    h2_stats = _dist_stats(clean_df["h2_seller_days"], 4)
    h3_stats = _dist_stats(clean_df["h3_carrier_days"], 4)
    tot_stats = _dist_stats(clean_df["total_cycle_days"], 4)

    mean_tot = float(clean_df["total_cycle_days"].mean())
    mean_h1 = float(clean_df["h1_payment_days"].mean())
    mean_h2 = float(clean_df["h2_seller_days"].mean())
    mean_h3 = float(clean_df["h3_carrier_days"].mean())

    # NVA Decomposition benchmarks
    cc_median_days = float(
        clean_df.loc[clean_df["primary_payment_type"] == "credit_card", "h1_payment_days"].median()
    )
    intra_state_p50_days = float(
        clean_df.loc[clean_df["is_interstate"] == False, "h3_carrier_days"].median()  # noqa: E712
    )

    nva_h1 = np.maximum(0.0, clean_df["h1_payment_days"] - cc_median_days)
    nva_h2 = np.minimum(
        clean_df["h2_seller_days"],
        np.maximum(0.0, clean_df["seller_delay_vs_limit_days"].fillna(0.0)),
    )
    nva_h3 = np.maximum(0.0, clean_df["h3_carrier_days"] - intra_state_p50_days)

    mean_nva_h1 = float(nva_h1.mean())
    mean_nva_h2 = float(nva_h2.mean())
    mean_nva_h3 = float(nva_h3.mean())
    mean_nva_total = mean_nva_h1 + mean_nva_h2 + mean_nva_h3

    # Little's Law daily arrival rate over active operational window
    active_deliv = df[
        df["is_delivered"]
        & (df["order_delivered_customer_date"] >= ACTIVE_WEEK_START)
        & (df["order_delivered_customer_date"] <= ACTIVE_WEEK_END + pd.Timedelta(days=1))
    ]
    daily_lambda = float(len(active_deliv) / active_days)

    # Lane volume flow counts (all 99,441 orders)
    entered_l1 = int(len(df))
    approved_l2 = int(df["order_approved_at"].notna().sum())
    dropped_before_l2 = entered_l1 - approved_l2
    handed_l3 = int(df["order_delivered_carrier_date"].notna().sum())
    dropped_l2_to_l3 = int(df[(df["order_approved_at"].notna()) & (df["order_delivered_carrier_date"].isna())].shape[0])
    delivered_l4 = int(df["is_delivered"].sum())
    not_delivered_after_ship = int(
        df[(df["order_delivered_carrier_date"].notna()) & (~df["is_delivered"])].shape[0]
    )

    seller_late_valid = clean_df[clean_df["seller_delay_vs_limit_days"].notna()]
    seller_late_rate = float((seller_late_valid["seller_delay_vs_limit_days"] > 0).mean())
    seller_late_count = int((seller_late_valid["seller_delay_vs_limit_days"] > 0).sum())
    seller_avg_excess = float(
        seller_late_valid.loc[seller_late_valid["seller_delay_vs_limit_days"] > 0, "seller_delay_vs_limit_days"].mean()
    )

    carrier_late_valid = clean_df[clean_df["delivery_delay_vs_est_days"].notna()]
    carrier_late_rate = float((carrier_late_valid["delivery_delay_vs_est_days"] > 0).mean())
    carrier_late_count = int((carrier_late_valid["delivery_delay_vs_est_days"] > 0).sum())
    carrier_avg_excess = float(
        carrier_late_valid.loc[
            carrier_late_valid["delivery_delay_vs_est_days"] > 0, "delivery_delay_vs_est_days"
        ].mean()
    )

    return {
        "benchmarks": {
            "credit_card_median_hours": _safe_float(cc_median_days * 24.0, 2),
            "credit_card_median_days": _safe_float(cc_median_days, 4),
            "intra_state_carrier_p50_days": _safe_float(intra_state_p50_days, 3),
            "active_window_days": _safe_float(active_days, 1),
            "daily_throughput_lambda": _safe_float(daily_lambda, 2),
        },
        "handoffs": {
            "h1_payment": {
                **h1_stats,
                "mean_hours": _safe_float(mean_h1 * 24.0, 2),
                "median_hours": _safe_float(clean_df["h1_payment_hours"].median(), 2),
                "p90_hours": _safe_float(clean_df["h1_payment_hours"].quantile(0.90), 2),
                "share_of_total": _safe_float(mean_h1 / mean_tot, 4),
                "nva_mean_days": _safe_float(mean_nva_h1, 4),
                "nva_mean_hours": _safe_float(mean_nva_h1 * 24.0, 2),
                "va_mean_days": _safe_float(max(0.0, mean_h1 - mean_nva_h1), 4),
                "littles_law_wip": _safe_float(daily_lambda * mean_h1, 1),
            },
            "h2_seller": {
                **h2_stats,
                "mean_hours": _safe_float(mean_h2 * 24.0, 2),
                "median_hours": _safe_float(clean_df["h2_seller_hours"].median(), 2),
                "p90_hours": _safe_float(clean_df["h2_seller_hours"].quantile(0.90), 2),
                "share_of_total": _safe_float(mean_h2 / mean_tot, 4),
                "nva_mean_days": _safe_float(mean_nva_h2, 4),
                "va_mean_days": _safe_float(max(0.0, mean_h2 - mean_nva_h2), 4),
                "sla_breach_rate": _safe_float(seller_late_rate, 4),
                "sla_breach_count": seller_late_count,
                "avg_excess_when_late_days": _safe_float(seller_avg_excess, 2),
                "littles_law_wip": _safe_float(daily_lambda * mean_h2, 1),
            },
            "h3_carrier": {
                **h3_stats,
                "mean_hours": _safe_float(mean_h3 * 24.0, 2),
                "median_hours": _safe_float(clean_df["h3_carrier_hours"].median(), 2),
                "p90_hours": _safe_float(clean_df["h3_carrier_hours"].quantile(0.90), 2),
                "share_of_total": _safe_float(mean_h3 / mean_tot, 4),
                "nva_mean_days": _safe_float(mean_nva_h3, 4),
                "va_mean_days": _safe_float(max(0.0, mean_h3 - mean_nva_h3), 4),
                "sla_breach_rate": _safe_float(carrier_late_rate, 4),
                "sla_breach_count": carrier_late_count,
                "avg_excess_when_late_days": _safe_float(carrier_avg_excess, 2),
                "littles_law_wip": _safe_float(daily_lambda * mean_h3, 1),
            },
            "total": {
                **tot_stats,
                "nva_total_mean_days": _safe_float(mean_nva_total, 3),
                "nva_share_of_total": _safe_float(mean_nva_total / mean_tot, 4),
                "va_total_mean_days": _safe_float(max(0.0, mean_tot - mean_nva_total), 3),
                "littles_law_total_wip": _safe_float(daily_lambda * mean_tot, 1),
                "mean_promised_lead_days": _safe_float(clean_df["promised_lead_days"].mean(), 2),
                "mean_buffer_days": _safe_float(
                    (clean_df["order_estimated_delivery_date"] - clean_df["order_delivered_customer_date"])
                    .dt.total_seconds()
                    .div(86400.0)
                    .mean(),
                    2,
                ),
            },
        },
        "lanes": [
            {
                "id": "customer",
                "name": "Customer",
                "timestamp": "order_purchase_timestamp",
                "entered_orders": entered_l1,
                "completed_orders": entered_l1,
                "dropoff_orders": 0,
                "role": "Places marketplace order, chooses payment method, and receives final parcel.",
                "bottleneck_tag": "Order Entry & Review Feedback",
                "sla_gate": None,
                "primary_metric_label": "Avg Promised Lead Time",
                "primary_metric_value": f"{clean_df['promised_lead_days'].mean():.1f} days",
            },
            {
                "id": "payment",
                "name": "Payment Gateway",
                "timestamp": "order_approved_at",
                "entered_orders": entered_l1,
                "completed_orders": approved_l2,
                "dropoff_orders": dropped_before_l2,
                "role": "Authorizes credit/debit cards, vouchers, or awaits asynchronous boleto bank settlement.",
                "bottleneck_tag": "Boleto Settlement Wait (NVA)",
                "sla_gate": "Payment Cleared",
                "primary_metric_label": "H1 Mean Approval",
                "primary_metric_value": f"{mean_h1 * 24.0:.1f} hrs ({mean_h1 / mean_tot * 100:.1f}%)",
            },
            {
                "id": "seller",
                "name": "Seller / Warehouse",
                "timestamp": "order_delivered_carrier_date",
                "entered_orders": approved_l2,
                "completed_orders": handed_l3,
                "dropoff_orders": dropped_l2_to_l3,
                "role": "Picks, packs, prints label, and tenders parcel to carrier prior to shipping_limit_date.",
                "bottleneck_tag": f"{seller_late_rate * 100:.1f}% Past shipping_limit_date",
                "sla_gate": "shipping_limit_date",
                "primary_metric_label": "H2 Mean Fulfillment",
                "primary_metric_value": f"{mean_h2:.2f} days ({mean_h2 / mean_tot * 100:.1f}%)",
            },
            {
                "id": "carrier",
                "name": "Logistics Carrier",
                "timestamp": "order_delivered_customer_date",
                "entered_orders": handed_l3,
                "completed_orders": delivered_l4,
                "dropoff_orders": not_delivered_after_ship,
                "role": "Executes linehaul, regional sortation, and last-mile delivery vs order_estimated_delivery_date.",
                "bottleneck_tag": f"Dominant Delay ({mean_h3 / mean_tot * 100:.1f}% of cycle)",
                "sla_gate": "order_estimated_delivery_date",
                "primary_metric_label": "H3 Mean Transit",
                "primary_metric_value": f"{mean_h3:.2f} days ({mean_h3 / mean_tot * 100:.1f}%)",
            },
        ],
    }


def _compute_payment_bottlenecks(df: pd.DataFrame, clean_df: pd.DataFrame) -> List[Dict[str, Any]]:
    types = ["credit_card", "boleto", "voucher", "debit_card"]
    clean_total_wait_hours = float(clean_df["h1_payment_hours"].sum())
    rows: List[Dict[str, Any]] = []
    for ptype in types:
        sub_all = df[df["primary_payment_type"] == ptype]
        sub_clean = clean_df[clean_df["primary_payment_type"] == ptype]
        if len(sub_clean) == 0:
            continue
        wait_hrs = float(sub_clean["h1_payment_hours"].sum())
        rows.append(
            {
                "payment_type": ptype,
                "label": ptype.replace("_", " ").title(),
                "total_orders": int(len(sub_all)),
                "clean_orders": int(len(sub_clean)),
                "order_share": _safe_float(len(sub_clean) / len(clean_df), 4),
                "mean_hours": _safe_float(sub_clean["h1_payment_hours"].mean(), 2),
                "median_hours": _safe_float(sub_clean["h1_payment_hours"].median(), 2),
                "p90_hours": _safe_float(sub_clean["h1_payment_hours"].quantile(0.90), 2),
                "mean_days": _safe_float(sub_clean["h1_payment_days"].mean(), 3),
                "share_of_total_wait_hours": _safe_float(wait_hrs / max(clean_total_wait_hours, 1e-9), 4),
                "cancellation_rate": _safe_float(sub_all["is_canceled_or_unavailable"].mean(), 4),
                "late_delivery_rate": _safe_float(sub_clean["is_delivery_late"].mean(), 4),
                "mean_cycle_days": _safe_float(sub_clean["total_cycle_days"].mean(), 2),
            }
        )
    return rows


def _compute_seller_bottlenecks(clean_df: pd.DataFrame) -> Dict[str, Any]:
    s_df = clean_df[clean_df["seller_delay_vs_limit_days"].notna()].copy()

    # Bucketed seller SLA variance
    bins = [-1000, -3, -1, 0, 2, 5, 10, 1000]
    labels = [
        "<= -3d early",
        "-3 to -1d early",
        "-1 to 0d on-time",
        "0 to +2d late",
        "+2 to +5d late",
        "+5 to +10d late",
        "> +10d late",
    ]
    s_df["sla_bucket"] = pd.cut(s_df["seller_delay_vs_limit_days"], bins=bins, labels=labels, right=True)
    buckets: List[Dict[str, Any]] = []
    for lbl in labels:
        sub = s_df[s_df["sla_bucket"] == lbl]
        n = len(sub)
        buckets.append(
            {
                "bucket": lbl,
                "orders": int(n),
                "share": _safe_float(n / len(s_df), 4),
                "is_late": ("late" in lbl),
                "late_delivery_rate": _safe_float(sub["is_delivery_late"].mean(), 4) if n > 0 else 0.0,
                "one_star_rate": _safe_float(sub[sub["review_score"].notna()]["is_one_star"].mean(), 4)
                if sub["review_score"].notna().sum() > 0
                else 0.0,
                "mean_cycle_days": _safe_float(sub["total_cycle_days"].mean(), 2) if n > 0 else None,
            }
        )

    # Conditional risk: On-Time vs Late Seller Handoff
    conditional_risk: List[Dict[str, Any]] = []
    for flag, label in [(False, "Seller On-Time"), (True, "Seller Late (> shipping_limit_date)")]:
        sub = s_df[s_df["is_seller_late"] == flag]
        rev = sub[sub["review_score"].notna()]
        conditional_risk.append(
            {
                "group": label,
                "is_late": flag,
                "orders": int(len(sub)),
                "share": _safe_float(len(sub) / len(s_df), 4),
                "mean_h2_days": _safe_float(sub["h2_seller_days"].mean(), 2),
                "mean_h3_days": _safe_float(sub["h3_carrier_days"].mean(), 2),
                "mean_total_cycle_days": _safe_float(sub["total_cycle_days"].mean(), 2),
                "late_delivery_rate": _safe_float(sub["is_delivery_late"].mean(), 4),
                "one_star_rate": _safe_float(rev["is_one_star"].mean(), 4),
                "mean_review_score": _safe_float(rev["review_score"].mean(), 3),
            }
        )

    # Seller concentration Pareto (sellers with >= 10 orders)
    seller_agg = (
        s_df.groupby(["primary_seller_id", "seller_state"], as_index=False)
        .agg(
            orders=("order_id", "count"),
            late_handoffs=("is_seller_late", "sum"),
            mean_h2=("h2_seller_days", "mean"),
        )
    )
    seller_agg["late_handoffs"] = seller_agg["late_handoffs"].astype(int)
    seller_10 = seller_agg[seller_agg["orders"] >= 10].sort_values("late_handoffs", ascending=False).reset_index(drop=True)
    total_late_10 = max(int(seller_10["late_handoffs"].sum()), 1)
    n_s10 = len(seller_10)

    def _top_pct_share(pct: float) -> float:
        k = max(1, int(np.ceil(n_s10 * pct)))
        return round(float(seller_10.head(k)["late_handoffs"].sum() / total_late_10), 4)

    concentration = {
        "sellers_with_10plus_orders": int(n_s10),
        "total_late_handoffs_10plus": int(total_late_10),
        "top_5pct_share": _top_pct_share(0.05),
        "top_10pct_share": _top_pct_share(0.10),
        "top_20pct_share": _top_pct_share(0.20),
    }

    # Worst seller states (>= 100 orders)
    sst = (
        s_df.groupby("seller_state", as_index=False)
        .agg(
            orders=("order_id", "count"),
            late_handoffs=("is_seller_late", "sum"),
            late_rate=("is_seller_late", "mean"),
            mean_h2_days=("h2_seller_days", "mean"),
            delivery_late_rate=("is_delivery_late", "mean"),
        )
    )
    sst = sst[sst["orders"] >= 100].sort_values("late_rate", ascending=False)
    seller_states = [
        {
            "state": r["seller_state"],
            "orders": int(r["orders"]),
            "late_handoffs": int(r["late_handoffs"]),
            "seller_late_rate": _safe_float(r["late_rate"], 4),
            "mean_h2_days": _safe_float(r["mean_h2_days"], 2),
            "delivery_late_rate": _safe_float(r["delivery_late_rate"], 4),
        }
        for _, r in sst.iterrows()
    ]

    return {
        "sla_buckets": buckets,
        "conditional_risk": conditional_risk,
        "concentration": concentration,
        "seller_states": seller_states,
    }


def _compute_regional_and_corridors(clean_df: pd.DataFrame) -> Dict[str, Any]:
    # Intra-state vs Interstate
    intra_inter = []
    for flag, label in [(False, "Intra-State"), (True, "Interstate")]:
        sub = clean_df[clean_df["is_interstate"] == flag]
        rev = sub[sub["review_score"].notna()]
        intra_inter.append(
            {
                "type": label,
                "orders": int(len(sub)),
                "share": _safe_float(len(sub) / len(clean_df), 4),
                "mean_carrier_days": _safe_float(sub["h3_carrier_days"].mean(), 2),
                "median_carrier_days": _safe_float(sub["h3_carrier_days"].median(), 2),
                "p90_carrier_days": _safe_float(sub["h3_carrier_days"].quantile(0.90), 2),
                "late_delivery_rate": _safe_float(sub["is_delivery_late"].mean(), 4),
                "one_star_rate": _safe_float(rev["is_one_star"].mean(), 4),
            }
        )

    # 5x5 macro-region origin -> destination matrix
    matrix_rows: List[Dict[str, Any]] = []
    for orig in IBGE_REGIONS:
        for dest in IBGE_REGIONS:
            sub = clean_df[(clean_df["seller_region"] == orig) & (clean_df["customer_region"] == dest)]
            if len(sub) == 0:
                matrix_rows.append(
                    {
                        "origin": orig,
                        "destination": dest,
                        "orders": 0,
                        "mean_carrier_days": None,
                        "median_carrier_days": None,
                        "late_delivery_rate": None,
                    }
                )
            else:
                matrix_rows.append(
                    {
                        "origin": orig,
                        "destination": dest,
                        "orders": int(len(sub)),
                        "mean_carrier_days": _safe_float(sub["h3_carrier_days"].mean(), 2),
                        "median_carrier_days": _safe_float(sub["h3_carrier_days"].median(), 2),
                        "late_delivery_rate": _safe_float(sub["is_delivery_late"].mean(), 4),
                    }
                )

    # Corridors aggregation
    corr_agg = (
        clean_df[clean_df["corridor"] != "Unknown"]
        .groupby(["corridor", "seller_state", "customer_state", "seller_region", "customer_region"], as_index=False)
        .agg(
            orders=("order_id", "count"),
            late_orders=("is_delivery_late", "sum"),
            late_rate=("is_delivery_late", "mean"),
            mean_carrier_days=("h3_carrier_days", "mean"),
            median_carrier_days=("h3_carrier_days", "median"),
            p90_carrier_days=("h3_carrier_days", lambda s: s.quantile(0.90)),
            mean_cycle_days=("total_cycle_days", "mean"),
            seller_late_rate=("is_seller_late", "mean"),
        )
    )
    corr_rev = (
        clean_df[(clean_df["corridor"] != "Unknown") & clean_df["review_score"].notna()]
        .groupby("corridor", as_index=False)
        .agg(one_star_rate=("is_one_star", "mean"))
    )
    corr_agg = corr_agg.merge(corr_rev, on="corridor", how="left")
    corr_agg["late_orders"] = corr_agg["late_orders"].astype(int)

    def _serialize_corr(df_in: pd.DataFrame, include_cum: bool = False, total_late: int = 1) -> List[Dict[str, Any]]:
        out = []
        cum = 0
        for _, r in df_in.iterrows():
            cum += int(r["late_orders"])
            item = {
                "corridor": str(r["corridor"]),
                "origin_state": str(r["seller_state"]),
                "dest_state": str(r["customer_state"]),
                "origin_region": str(r["seller_region"]),
                "dest_region": str(r["customer_region"]),
                "orders": int(r["orders"]),
                "late_orders": int(r["late_orders"]),
                "late_rate": _safe_float(r["late_rate"], 4),
                "mean_carrier_days": _safe_float(r["mean_carrier_days"], 2),
                "median_carrier_days": _safe_float(r["median_carrier_days"], 2),
                "p90_carrier_days": _safe_float(r["p90_carrier_days"], 2),
                "mean_cycle_days": _safe_float(r["mean_cycle_days"], 2),
                "seller_late_rate": _safe_float(r["seller_late_rate"], 4),
                "one_star_rate": _safe_float(r["one_star_rate"], 4),
            }
            if include_cum:
                item["cum_late_share"] = round(cum / max(total_late, 1), 5)
            out.append(item)
        return out

    top20_volume = corr_agg.sort_values("orders", ascending=False).head(20)
    total_corr_late = max(int(corr_agg["late_orders"].sum()), 1)
    corr_pareto_all = corr_agg.sort_values("late_orders", ascending=False)
    corridors_for_80pct = int(
        (corr_pareto_all["late_orders"].cumsum() / total_corr_late < 0.80).sum() + 1
    )

    return {
        "regions": IBGE_REGIONS,
        "intra_vs_interstate": intra_inter,
        "region_matrix": matrix_rows,
        "top20_by_volume": _serialize_corr(top20_volume),
        "top20_pareto_late": _serialize_corr(corr_pareto_all.head(20), include_cum=True, total_late=total_corr_late),
        "total_corridors": int(len(corr_agg)),
        "corridors_for_80pct_late": corridors_for_80pct,
    }


def _compute_pareto(clean_df: pd.DataFrame, corridors_data: Dict[str, Any]) -> Dict[str, Any]:
    # 1. Destination States Pareto (all 27 states)
    st_agg = (
        clean_df.groupby(["customer_state", "customer_state_name", "customer_region"], as_index=False)
        .agg(
            delivered_orders=("order_id", "count"),
            late_orders=("is_delivery_late", "sum"),
            late_rate=("is_delivery_late", "mean"),
            mean_cycle_days=("total_cycle_days", "mean"),
            mean_carrier_days=("h3_carrier_days", "mean"),
            seller_late_rate=("is_seller_late", "mean"),
        )
    )
    st_rev = (
        clean_df[clean_df["review_score"].notna()]
        .groupby("customer_state", as_index=False)
        .agg(one_star_rate=("is_one_star", "mean"))
    )
    st_agg = st_agg.merge(st_rev, on="customer_state", how="left")
    st_agg["late_orders"] = st_agg["late_orders"].astype(int)
    st_agg = st_agg.sort_values("late_orders", ascending=False).reset_index(drop=True)
    total_st_late = max(int(st_agg["late_orders"].sum()), 1)

    states_rows: List[Dict[str, Any]] = []
    cum = 0
    for _, r in st_agg.iterrows():
        cum += int(r["late_orders"])
        states_rows.append(
            {
                "state": str(r["customer_state"]),
                "state_name": str(r["customer_state_name"]),
                "region": str(r["customer_region"]),
                "delivered_orders": int(r["delivered_orders"]),
                "late_orders": int(r["late_orders"]),
                "late_share": round(int(r["late_orders"]) / total_st_late, 5),
                "cum_late_share": round(cum / total_st_late, 5),
                "late_rate": _safe_float(r["late_rate"], 4),
                "mean_cycle_days": _safe_float(r["mean_cycle_days"], 2),
                "mean_carrier_days": _safe_float(r["mean_carrier_days"], 2),
                "seller_late_rate": _safe_float(r["seller_late_rate"], 4),
                "one_star_rate": _safe_float(r["one_star_rate"], 4),
            }
        )
    states_for_80pct = int((st_agg["late_orders"].cumsum() / total_st_late < 0.80).sum() + 1)

    states_by_rate = sorted(
        [s for s in states_rows if s["delivered_orders"] >= 200],
        key=lambda x: x["late_rate"] or 0.0,
        reverse=True,
    )

    # 2. Product Categories Pareto (top 25; cum % across ALL categories)
    cat_agg = (
        clean_df.groupby("product_category", as_index=False)
        .agg(
            delivered_orders=("order_id", "count"),
            late_orders=("is_delivery_late", "sum"),
            late_rate=("is_delivery_late", "mean"),
            seller_late_rate=("is_seller_late", "mean"),
            mean_cycle_days=("total_cycle_days", "mean"),
            mean_h2_days=("h2_seller_days", "mean"),
            mean_h3_days=("h3_carrier_days", "mean"),
        )
    )
    cat_rev = (
        clean_df[clean_df["review_score"].notna()]
        .groupby("product_category", as_index=False)
        .agg(one_star_rate=("is_one_star", "mean"))
    )
    cat_agg = cat_agg.merge(cat_rev, on="product_category", how="left")
    cat_agg["late_orders"] = cat_agg["late_orders"].astype(int)
    cat_agg = cat_agg.sort_values("late_orders", ascending=False).reset_index(drop=True)
    total_cat_late = max(int(cat_agg["late_orders"].sum()), 1)
    cats_for_80pct = int((cat_agg["late_orders"].cumsum() / total_cat_late < 0.80).sum() + 1)

    cat_rows: List[Dict[str, Any]] = []
    cum_c = 0
    for _, r in cat_agg.head(25).iterrows():
        cum_c += int(r["late_orders"])
        cat_rows.append(
            {
                "category": str(r["product_category"]),
                "delivered_orders": int(r["delivered_orders"]),
                "late_orders": int(r["late_orders"]),
                "late_share": round(int(r["late_orders"]) / total_cat_late, 5),
                "cum_late_share": round(cum_c / total_cat_late, 5),
                "late_rate": _safe_float(r["late_rate"], 4),
                "seller_late_rate": _safe_float(r["seller_late_rate"], 4),
                "mean_cycle_days": _safe_float(r["mean_cycle_days"], 2),
                "mean_h2_days": _safe_float(r["mean_h2_days"], 2),
                "mean_h3_days": _safe_float(r["mean_h3_days"], 2),
                "one_star_rate": _safe_float(r["one_star_rate"], 4),
            }
        )

    return {
        "states": {
            "total_late_orders": int(total_st_late),
            "total_states": int(len(states_rows)),
            "states_for_80pct": states_for_80pct,
            "items": states_rows,
            "ranked_by_rate_200plus": states_by_rate,
        },
        "categories": {
            "total_late_orders": int(total_cat_late),
            "total_categories": int(len(cat_agg)),
            "categories_for_80pct": cats_for_80pct,
            "items": cat_rows,
        },
        "corridors": {
            "total_corridors": corridors_data["total_corridors"],
            "corridors_for_80pct": corridors_data["corridors_for_80pct_late"],
            "items": corridors_data["top20_pareto_late"],
        },
    }


def compute_all_analytics(df: pd.DataFrame, audit_meta: Dict[str, Any]) -> Dict[str, Any]:
    """Run all descriptive, diagnostic, Pareto, swimlane, and KPI calculations."""
    clean_df = df[df["is_clean_cycle"]].copy()
    weekly_kpis = _compute_weekly_kpis(df)
    active_days = float((ACTIVE_WEEK_END - ACTIVE_WEEK_START).days + 1)

    swimlane = _compute_swimlane_metrics(df, clean_df, active_days)
    payment_bottlenecks = _compute_payment_bottlenecks(df, clean_df)
    seller_bottlenecks = _compute_seller_bottlenecks(clean_df)
    regional_corridors = _compute_regional_and_corridors(clean_df)
    pareto = _compute_pareto(clean_df, regional_corridors)
    delay_cliff = _compute_delay_review_cliff(clean_df)

    # Headline 1-star review risk multiplier (Late vs On-Time)
    rev_clean = clean_df[clean_df["review_score"].notna()]
    rev_ontime = rev_clean[rev_clean["is_delivery_late"] == False]  # noqa: E712
    rev_late = rev_clean[rev_clean["is_delivery_late"] == True]  # noqa: E712
    os_overall = float(rev_clean["is_one_star"].mean())
    os_ontime = float(rev_ontime["is_one_star"].mean())
    os_late = float(rev_late["is_one_star"].mean())

    summary_kpis = {
        "total_orders": int(len(df)),
        "delivered_orders": int(df["is_delivered"].sum()),
        "clean_cycle_orders": int(len(clean_df)),
        "mean_cycle_days": _safe_float(clean_df["total_cycle_days"].mean(), 2),
        "median_cycle_days": _safe_float(clean_df["total_cycle_days"].median(), 2),
        "p90_cycle_days": _safe_float(clean_df["total_cycle_days"].quantile(0.90), 2),
        "mean_weekly_throughput": weekly_kpis["throughput"]["mean_weekly_delivered"],
        "peak_weekly_throughput": weekly_kpis["throughput"]["peak_weekly_delivered"],
        "mean_seller_utilization": weekly_kpis["utilization"]["mean_seller_util_peak"],
        "mean_carrier_utilization": weekly_kpis["utilization"]["mean_carrier_util_peak"],
        "mean_unshipped_backlog_ratio": weekly_kpis["utilization"]["mean_unshipped_backlog_ratio"],
        "peak_unshipped_backlog_ratio": weekly_kpis["utilization"]["peak_unshipped_backlog_ratio"],
        "late_delivery_rate": _safe_float(clean_df["is_delivery_late"].mean(), 4),
        "late_delivery_count": int(clean_df["is_delivery_late"].sum()),
        "seller_late_rate": _safe_float(
            clean_df[clean_df["is_seller_late"].notna()]["is_seller_late"].mean(), 4
        ),
        "cancellation_rate": _safe_float(df["is_canceled_or_unavailable"].mean(), 4),
        "canceled_or_unavailable_count": int(df["is_canceled_or_unavailable"].sum()),
        "canceled_count": int((df["order_status"] == "canceled").sum()),
        "unavailable_count": int((df["order_status"] == "unavailable").sum()),
        "one_star_rate_overall": _safe_float(os_overall, 4),
        "one_star_rate_ontime": _safe_float(os_ontime, 4),
        "one_star_rate_late": _safe_float(os_late, 4),
        "one_star_risk_multiplier": _safe_float(os_late / max(os_ontime, 1e-9), 2),
        "mean_review_score_overall": _safe_float(rev_clean["review_score"].mean(), 3),
    }

    return {
        "audit": audit_meta,
        "summary_kpis": summary_kpis,
        "swimlane": swimlane,
        "bottlenecks": {
            "payment": payment_bottlenecks,
            "seller": seller_bottlenecks,
            "corridors": regional_corridors,
        },
        "pareto": pareto,
        "weekly_kpis": weekly_kpis,
        "delay_review_cliff": delay_cliff,
    }
