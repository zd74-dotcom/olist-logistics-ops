"""Export 6 publication-quality static PNG charts to reports/figures/."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List

os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib")

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

# Palette matching dashboard control tower
SLATE = "#0F172A"
MUTED = "#475569"
GRID = "#E2E8F0"
TEAL = "#0D9488"
BLUE = "#2563EB"
INDIGO = "#4F46E5"
AMBER = "#D97706"
RED = "#DC2626"


def _apply_style() -> None:
    plt.rcParams.update(
        {
            "figure.facecolor": "#FFFFFF",
            "axes.facecolor": "#FFFFFF",
            "axes.edgecolor": GRID,
            "axes.labelcolor": SLATE,
            "axes.titlecolor": SLATE,
            "axes.titlesize": 12.5,
            "axes.titleweight": "bold",
            "xtick.color": MUTED,
            "ytick.color": MUTED,
            "font.size": 9.5,
            "legend.frameon": False,
            "axes.grid": True,
            "grid.color": GRID,
            "grid.linewidth": 0.7,
            "grid.alpha": 0.85,
        }
    )


def _chart_01_cycle_decomposition(data: Dict[str, Any], out_path: Path) -> None:
    ho = data["swimlane"]["handoffs"]
    labels = ["H1: Payment\nApproval", "H2: Seller\nFulfillment", "H3: Carrier\nTransit", "Total Order-\nto-Delivery"]
    va = [
        ho["h1_payment"]["va_mean_days"],
        ho["h2_seller"]["va_mean_days"],
        ho["h3_carrier"]["va_mean_days"],
        ho["total"]["va_total_mean_days"],
    ]
    nva = [
        ho["h1_payment"]["nva_mean_days"],
        ho["h2_seller"]["nva_mean_days"],
        ho["h3_carrier"]["nva_mean_days"],
        ho["total"]["nva_total_mean_days"],
    ]
    p90 = [
        ho["h1_payment"]["p90"],
        ho["h2_seller"]["p90"],
        ho["h3_carrier"]["p90"],
        ho["total"]["p90"],
    ]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 5.0), gridspec_kw={"width_ratios": [1.35, 1]})

    x = np.arange(len(labels))
    ax1.bar(x, va, width=0.58, color=TEAL, label="Benchmark / Core Flow (days)")
    ax1.bar(x, nva, width=0.58, bottom=va, color=AMBER, label="Excess Wait / Overrun (NVA)")
    ax1.scatter(x, p90, color=RED, zorder=5, s=48, marker="D", label="P90 Duration (days)")
    for i in range(len(labels)):
        tot = va[i] + nva[i]
        ax1.text(i, tot + 0.5, f"{tot:.2f}d", ha="center", va="bottom", fontweight="bold", color=SLATE, fontsize=9)
        ax1.text(i, p90[i] + 0.65, f"P90 {p90[i]:.1f}d", ha="center", va="bottom", color=RED, fontsize=8)
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels)
    ax1.set_ylabel("Days")
    ax1.set_title("Cycle Time Decomposition: Mean (VA vs NVA) & P90 Tail")
    ax1.legend(loc="upper left", fontsize=8.5)
    ax1.set_ylim(0, max(p90) * 1.22)
    ax1.grid(axis="x", visible=False)

    # Right panel: share of total mean cycle time
    shares = [
        ho["h1_payment"]["share_of_total"] * 100,
        ho["h2_seller"]["share_of_total"] * 100,
        ho["h3_carrier"]["share_of_total"] * 100,
    ]
    h_names = ["H1 Payment", "H2 Seller", "H3 Carrier"]
    colors = [AMBER, BLUE, RED]
    bars = ax2.barh(h_names, shares, color=colors, height=0.55)
    ax2.invert_yaxis()
    ax2.set_xlabel("% Share of Mean Total Cycle Time")
    ax2.set_title("Where Order-to-Delivery Time Is Spent")
    ax2.set_xlim(0, 100)
    for bar, s_val, wip in zip(
        bars,
        shares,
        [ho["h1_payment"]["littles_law_wip"], ho["h2_seller"]["littles_law_wip"], ho["h3_carrier"]["littles_law_wip"]],
    ):
        ax2.text(
            s_val + 1.5,
            bar.get_y() + bar.get_height() / 2,
            f"{s_val:.1f}%  (WIP ≈ {wip:,.0f})",
            va="center",
            fontsize=8.8,
            color=SLATE,
            fontweight="bold",
        )
    ax2.grid(axis="y", visible=False)

    fig.suptitle(
        f"Olist E-Commerce: 3-Handoff Cycle Time & Little's Law WIP (n={data['audit']['clean_cycle_orders']:,} clean orders)",
        fontsize=13.5,
        fontweight="bold",
        color=SLATE,
        y=1.01,
    )
    plt.tight_layout()
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def _chart_02_payment_and_seller(data: Dict[str, Any], out_path: Path) -> None:
    pay = data["bottlenecks"]["payment"]
    sb = data["bottlenecks"]["seller"]["sla_buckets"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.6, 5.0))

    # Left: Payment mean vs P90 approval hours
    p_labels = [p["label"] for p in pay]
    p_mean = [p["mean_hours"] for p in pay]
    p_p90 = [p["p90_hours"] for p in pay]
    xp = np.arange(len(p_labels))
    w = 0.36
    ax1.bar(xp - w / 2, p_mean, width=w, color=BLUE, label="Mean Hours")
    ax1.bar(xp + w / 2, p_p90, width=w, color=AMBER, label="P90 Hours")
    for i, p in enumerate(pay):
        ax1.text(
            i - w / 2,
            p_mean[i] + 1.2,
            f"{p_mean[i]:.1f}h",
            ha="center",
            fontsize=8,
            color=SLATE,
            fontweight="bold",
        )
        ax1.text(
            i,
            max(p_mean[i], p_p90[i]) + 4.5,
            f"{p['share_of_total_wait_hours']*100:.0f}% wait",
            ha="center",
            fontsize=7.8,
            color=MUTED,
        )
    ax1.set_xticks(xp)
    ax1.set_xticklabels(p_labels)
    ax1.set_ylabel("Approval Latency (Hours)")
    ax1.set_title("Payment Gateway Delay by Method")
    ax1.set_ylim(0, max(p_p90) * 1.24)
    ax1.legend(loc="upper right", fontsize=8.5)
    ax1.grid(axis="x", visible=False)

    # Right: Seller delay vs shipping_limit_date + late delivery rate
    b_labels = [b["bucket"] for b in sb]
    b_orders = [b["orders"] for b in sb]
    b_late_rate = [b["late_delivery_rate"] * 100 for b in sb]
    b_colors = [RED if b["is_late"] else TEAL for b in sb]

    xb = np.arange(len(b_labels))
    ax2.bar(xb, b_orders, color=b_colors, width=0.62, alpha=0.88, label="Order Count")
    ax2.set_xticks(xb)
    ax2.set_xticklabels(b_labels, rotation=24, ha="right", fontsize=8.2)
    ax2.set_ylabel("Delivered Orders")
    ax2.set_title("Seller Handoff vs shipping_limit_date & Downstream Late %")
    ax2.grid(axis="x", visible=False)

    ax2_r = ax2.twinx()
    ax2_r.plot(xb, b_late_rate, color=SLATE, marker="o", linewidth=2.0, markersize=5, label="Late Delivery %")
    ax2_r.set_ylabel("Late Delivery Rate (%)")
    ax2_r.set_ylim(0, max(b_late_rate) * 1.22)
    ax2_r.grid(False)

    lines1, labels1 = ax2.get_legend_handles_labels()
    lines2, labels2 = ax2_r.get_legend_handles_labels()
    ax2.legend(lines1 + lines2, labels1 + labels2, loc="upper left", fontsize=8.2)

    fig.suptitle(
        "Upstream NVA Bottlenecks: Payment Settlement & Late Seller Handoffs",
        fontsize=13.5,
        fontweight="bold",
        color=SLATE,
        y=1.01,
    )
    plt.tight_layout()
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def _chart_03_pareto(data: Dict[str, Any], out_path: Path) -> None:
    st_items = data["pareto"]["states"]["items"][:15]
    cat_items = data["pareto"]["categories"]["items"][:15]
    st80 = data["pareto"]["states"]["states_for_80pct"]
    cat80 = data["pareto"]["categories"]["categories_for_80pct"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.2, 5.4))

    def _plot_pareto(ax, labels: List[str], vals: List[int], cum: List[float], title: str, badge: str) -> None:
        x = np.arange(len(labels))
        ax.bar(x, vals, color=BLUE, width=0.66, alpha=0.9, label="Late Deliveries")
        ax.set_xticks(x)
        ax.set_xticklabels(labels, rotation=38, ha="right", fontsize=8)
        ax.set_ylabel("Late Delivered Orders")
        ax.set_title(title)
        ax.grid(axis="x", visible=False)

        axr = ax.twinx()
        axr.plot(x, [c * 100 for c in cum], color=RED, marker="o", markersize=4, linewidth=2, label="Cumulative %")
        axr.axhline(80, color=AMBER, linestyle="--", linewidth=1.3, label="80% Threshold")
        axr.set_ylabel("Cumulative Share (%)")
        axr.set_ylim(0, 108)
        axr.grid(False)

        ax.text(
            0.97,
            0.12,
            badge,
            transform=ax.transAxes,
            ha="right",
            va="bottom",
            fontsize=8.6,
            fontweight="bold",
            color=SLATE,
            bbox={"boxstyle": "round,pad=0.35", "facecolor": "#FEF3C7", "edgecolor": AMBER},
        )
        l1, lb1 = ax.get_legend_handles_labels()
        l2, lb2 = axr.get_legend_handles_labels()
        ax.legend(l1 + l2, lb1 + lb2, loc="center right", bbox_to_anchor=(0.98, 0.56), fontsize=7.8)

    _plot_pareto(
        ax1,
        [s["state"] for s in st_items],
        [s["late_orders"] for s in st_items],
        [s["cum_late_share"] for s in st_items],
        "Top 15 Destination States by Late Deliveries",
        f"{st80} of 27 states = 80% of late orders",
    )
    _plot_pareto(
        ax2,
        [c["category"][:18] for c in cat_items],
        [c["late_orders"] for c in cat_items],
        [c["cum_late_share"] for c in cat_items],
        "Top 15 Product Categories by Late Deliveries",
        f"{cat80} of {data['pareto']['categories']['total_categories']} categories = 80%",
    )

    fig.suptitle(
        "80/20 Pareto Analysis: Concentration of Late Deliveries",
        fontsize=13.5,
        fontweight="bold",
        color=SLATE,
        y=1.01,
    )
    plt.tight_layout()
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def _chart_04_regional_heatmap(data: Dict[str, Any], out_path: Path) -> None:
    regions = data["bottlenecks"]["corridors"]["regions"]
    matrix = data["bottlenecks"]["corridors"]["region_matrix"]
    lookup = {(m["origin"], m["destination"]): m for m in matrix}

    days_mat = np.full((len(regions), len(regions)), np.nan)
    late_mat = np.full((len(regions), len(regions)), np.nan)
    vol_mat = np.zeros((len(regions), len(regions)), dtype=int)

    for i, orig in enumerate(regions):
        for j, dest in enumerate(regions):
            cell = lookup.get((orig, dest))
            if cell and cell["orders"] > 0:
                days_mat[i, j] = cell["mean_carrier_days"]
                late_mat[i, j] = cell["late_delivery_rate"] * 100.0
                vol_mat[i, j] = cell["orders"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.8, 5.1))

    im1 = ax1.imshow(days_mat, cmap="YlOrRd", vmin=4, vmax=24, aspect="auto")
    ax1.set_xticks(range(len(regions)))
    ax1.set_xticklabels(regions, rotation=22, ha="right")
    ax1.set_yticks(range(len(regions)))
    ax1.set_yticklabels(regions)
    ax1.set_xlabel("Destination Region (Customer)")
    ax1.set_ylabel("Origin Region (Seller)")
    ax1.set_title("Mean Carrier Transit Time (Days)")
    ax1.grid(False)
    for i in range(len(regions)):
        for j in range(len(regions)):
            if vol_mat[i, j] > 0:
                txt_col = "white" if days_mat[i, j] > 16 else SLATE
                ax1.text(
                    j,
                    i,
                    f"{days_mat[i, j]:.1f}d\n(n={vol_mat[i, j]:,})",
                    ha="center",
                    va="center",
                    fontsize=7.3,
                    color=txt_col,
                    fontweight="bold" if vol_mat[i, j] >= 2000 else "normal",
                )
    fig.colorbar(im1, ax=ax1, shrink=0.82, label="Days")

    im2 = ax2.imshow(late_mat, cmap="RdYlGn_r", vmin=0, vmax=25, aspect="auto")
    ax2.set_xticks(range(len(regions)))
    ax2.set_xticklabels(regions, rotation=22, ha="right")
    ax2.set_yticks(range(len(regions)))
    ax2.set_yticklabels(regions)
    ax2.set_xlabel("Destination Region (Customer)")
    ax2.set_ylabel("Origin Region (Seller)")
    ax2.set_title("Late Delivery Rate (%)")
    ax2.grid(False)
    for i in range(len(regions)):
        for j in range(len(regions)):
            if vol_mat[i, j] > 0:
                txt_col = "white" if late_mat[i, j] > 18 or late_mat[i, j] < 2.5 else SLATE
                ax2.text(
                    j,
                    i,
                    f"{late_mat[i, j]:.1f}%",
                    ha="center",
                    va="center",
                    fontsize=8.2,
                    color=txt_col,
                    fontweight="bold" if late_mat[i, j] >= 12 else "normal",
                )
    fig.colorbar(im2, ax=ax2, shrink=0.82, label="Late %")

    fig.suptitle(
        "Origin → Destination Macro-Region Carrier Performance Matrix",
        fontsize=13.5,
        fontweight="bold",
        color=SLATE,
        y=1.01,
    )
    plt.tight_layout()
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def _chart_05_kpi_trends(data: Dict[str, Any], out_path: Path) -> None:
    wk = data["weekly_kpis"]
    weeks = wk["weeks"]
    x = np.arange(len(weeks))
    tick_idx = np.arange(0, len(weeks), 8)
    tick_lbl = [weeks[i][:7] for i in tick_idx]

    fig, (ax1, ax2, ax3) = plt.subplots(3, 1, figsize=(12.2, 9.2), sharex=True)

    # Panel 1: Stacked regional throughput
    regions = ["Southeast", "South", "Northeast", "Central-West", "North"]
    r_colors = [BLUE, TEAL, AMBER, INDIGO, RED]
    bottom = np.zeros(len(weeks))
    for reg, col in zip(regions, r_colors):
        vals = np.array(wk["throughput"]["by_region"][reg], dtype=float)
        ax1.fill_between(x, bottom, bottom + vals, color=col, alpha=0.82, label=reg)
        bottom += vals
    ax1.set_ylabel("Orders / Week")
    ax1.set_title("1. Throughput: Weekly Fulfilled Orders by Destination Region")
    ax1.legend(loc="upper left", ncol=5, fontsize=8.3)

    # Panel 2: Utilization % & Unshipped Backlog Ratio
    s_util = [v * 100 for v in wk["utilization"]["seller_util_peak"]]
    c_util = [v * 100 for v in wk["utilization"]["carrier_util_peak"]]
    u_ratio = wk["utilization"]["unshipped_backlog_ratio"]
    ax2.plot(x, s_util, color=BLUE, linewidth=1.7, label="Seller Shipped Util % (of Peak)")
    ax2.plot(x, c_util, color=TEAL, linewidth=1.7, label="Carrier Delivered Util % (of Peak)")
    ax2.set_ylabel("Utilization (% of Peak)")
    ax2.set_ylim(0, 112)
    ax2.set_title("2. Utilization & Unshipped Seller Backlog Ratio (WIP / Weekly Shipped)")

    ax2_r = ax2.twinx()
    u_clean = [np.nan if v is None else v for v in u_ratio]
    ax2_r.plot(x, u_clean, color=AMBER, linewidth=1.8, linestyle="--", label="Unshipped Backlog Ratio (wks)")
    ax2_r.set_ylabel("Backlog Ratio (Weeks of WIP)")
    ax2_r.grid(False)
    l1, lb1 = ax2.get_legend_handles_labels()
    l2, lb2 = ax2_r.get_legend_handles_labels()
    ax2.legend(l1 + l2, lb1 + lb2, loc="upper left", ncol=3, fontsize=8.2)

    # Panel 3: Defect rates
    late_r = [np.nan if v is None else v * 100 for v in wk["defects"]["late_delivery_rate"]]
    canc_r = [np.nan if v is None else v * 100 for v in wk["defects"]["cancellation_rate"]]
    os_r = [np.nan if v is None else v * 100 for v in wk["defects"]["one_star_rate"]]
    ax3.plot(x, late_r, color=RED, linewidth=1.9, label="Late Delivery %")
    ax3.plot(x, os_r, color=INDIGO, linewidth=1.7, label="1-Star Review %")
    ax3.plot(x, canc_r, color=SLATE, linewidth=1.4, linestyle=":", label="Cancel / Unavailable %")
    ax3.set_ylabel("Defect Rate (%)")
    ax3.set_title("3. Quality & Defect Rates Over Time (Mar 2018 Strike/Peak Clearly Visible)")
    ax3.set_xticks(tick_idx)
    ax3.set_xticklabels(tick_lbl)
    ax3.set_xlabel("Week (Active Window: Jan 2017 – Aug 2018)")
    ax3.legend(loc="upper left", ncol=3, fontsize=8.3)

    fig.suptitle(
        "Operations Control Tower: Weekly KPIs (Throughput, Utilization/Backlog & Defects)",
        fontsize=13.5,
        fontweight="bold",
        color=SLATE,
        y=1.005,
    )
    plt.tight_layout()
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def _chart_06_redesign_before_after(data: Dict[str, Any], out_path: Path) -> None:
    rd = data["redesign"]
    order = rd["scenario_order"]
    scens = [rd["scenarios"][k] for k in order]
    short_labels = [
        "Baseline\n(As-Is)",
        "Lever A\nBoleto/Pix",
        "Lever B\nSeller SLA",
        "Lever C\nReg. Hubs",
        "Combined\n(A+B+C)",
    ]

    h1 = [s["mean_h1_days"] for s in scens]
    h2 = [s["mean_h2_days"] for s in scens]
    h3 = [s["mean_h3_days"] for s in scens]
    late_pct = [s["late_delivery_rate"] * 100 for s in scens]
    one_star_pct = [s["expected_one_star_rate"] * 100 for s in scens]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.8, 5.1))
    x = np.arange(len(scens))

    # Left: Stacked handoff cycle time
    ax1.bar(x, h1, width=0.58, color=AMBER, label="H1 Payment")
    ax1.bar(x, h2, width=0.58, bottom=h1, color=BLUE, label="H2 Seller")
    b3 = [h1[i] + h2[i] for i in range(len(scens))]
    ax1.bar(x, h3, width=0.58, bottom=b3, color=TEAL, label="H3 Carrier")
    for i, s in enumerate(scens):
        ax1.text(
            i,
            s["mean_cycle_days"] + 0.35,
            f"{s['mean_cycle_days']:.2f}d\n({-s['cycle_reduction_pct']*100:.1f}%)" if i > 0 else f"{s['mean_cycle_days']:.2f}d",
            ha="center",
            va="bottom",
            fontsize=8.1,
            fontweight="bold",
            color=SLATE,
        )
    ax1.set_xticks(x)
    ax1.set_xticklabels(short_labels, fontsize=8.4)
    ax1.set_ylabel("Mean Cycle Time (Days)")
    ax1.set_title("Counterfactual Cycle Time by Handoff")
    ax1.set_ylim(0, max(s["mean_cycle_days"] for s in scens) * 1.24)
    ax1.legend(loc="upper right", fontsize=8.3)
    ax1.grid(axis="x", visible=False)

    # Right: Late delivery rate & expected 1-star review rate
    w = 0.36
    ax2.bar(x - w / 2, late_pct, width=w, color=RED, label="Late Delivery Rate (%)")
    ax2.bar(x + w / 2, one_star_pct, width=w, color=INDIGO, label="Expected 1-Star Rate (%)")
    for i in range(len(scens)):
        ax2.text(
            i - w / 2,
            late_pct[i] + 0.25,
            f"{late_pct[i]:.1f}%",
            ha="center",
            fontsize=7.9,
            fontweight="bold",
            color=RED,
        )
        ax2.text(
            i + w / 2,
            one_star_pct[i] + 0.25,
            f"{one_star_pct[i]:.1f}%",
            ha="center",
            fontsize=7.9,
            fontweight="bold",
            color=INDIGO,
        )
    ax2.set_xticks(x)
    ax2.set_xticklabels(short_labels, fontsize=8.4)
    ax2.set_ylabel("Rate (%)")
    ax2.set_title("Projected Quality Gains: Late Deliveries & 1-Star Reviews")
    ax2.set_ylim(0, max(max(late_pct), max(one_star_pct)) * 1.26)
    ax2.legend(loc="upper right", fontsize=8.3)
    ax2.grid(axis="x", visible=False)

    comb = rd["scenarios"]["combined_target"]
    fig.suptitle(
        f"Process Redesign Model: {comb['late_orders_eliminated']:,} Late Orders Eliminated & ~{comb['expected_one_star_avoided']:,.0f} 1-Star Reviews Avoided",
        fontsize=12.8,
        fontweight="bold",
        color=SLATE,
        y=1.01,
    )
    plt.tight_layout()
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def generate_charts(dashboard_data: Dict[str, Any], figures_dir: Path) -> List[Path]:
    """Generate all 6 static PNG figures and return their paths."""
    _apply_style()
    figures_dir.mkdir(parents=True, exist_ok=True)
    outputs = [
        ("01_cycle_time_decomposition.png", _chart_01_cycle_decomposition),
        ("02_payment_and_seller_bottlenecks.png", _chart_02_payment_and_seller),
        ("03_pareto_states_categories.png", _chart_03_pareto),
        ("04_regional_corridors_heatmap.png", _chart_04_regional_heatmap),
        ("05_kpi_control_tower_trends.png", _chart_05_kpi_trends),
        ("06_redesign_before_after.png", _chart_06_redesign_before_after),
    ]
    paths: List[Path] = []
    for fname, fn in outputs:
        out_path = figures_dir / fname
        fn(dashboard_data, out_path)
        paths.append(out_path)
        print(f"[charts] Wrote {out_path.name} ({out_path.stat().st_size / 1024:.1f} KB)")
    return paths
