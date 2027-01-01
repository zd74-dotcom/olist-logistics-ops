"""Produce the decision report and README findings from the published order replay."""
from __future__ import annotations

from pathlib import Path
from statistics import fmean


def generate_report(data: dict, output_path: Path) -> Path:
    audit, k = data["audit"], data["summary_kpis"]
    rd, flow = data["redesign"], data["swimlane"]["handoffs"]
    r, sc = rd["route"], rd["scenarios"]
    lane, strict = r["calendar"]["lane"], r["timestamp"]["lane"]
    single, annual = r["calendar"]["single"], r["calendar"]["year"]
    pilot, assignment = r["pilot"], r["assignment"]
    intro = (f"I traced **{r['orders']:,} delivered orders** through payment, seller handoff and carrier transit. "
             f"On São Paulo → Rio de Janeiro, **{lane['handoff_met']:,} of {lane['late']:,}** orders delivered after the promised day "
             f"met the seller deadline ({lane['met_share']:.2%}). The share was {strict['met_share']:.2%} under the stricter timestamp rule. "
             "I recommend a dedicated pickup trial with checkout promises held fixed.")
    readme = output_path.parent.parent / "README.md"
    opening, closing = "<!-- results:start -->", "<!-- results:end -->"
    before, old = readme.read_text(encoding="utf-8").split(opening)
    _, after = old.split(closing)
    readme.write_text(before + opening + "\n" + intro + "\n" + closing + after, encoding="utf-8")

    lines = [
        "# Test a dedicated pickup on São Paulo → Rio de Janeiro", "", intro, "",
        "![Route evidence and pilot economics](figures/dashboard.png)", "",
        "## Is the signal robust to the customer promise?", "",
        f"The stored promise is midnight in {r['midnight']:,} of {r['orders']:,} usable orders. "
        f"Deliveries later on that day account for all {r['changed']:,} classification changes. "
        "The source does not specify whether customers were promised an exact time. Use the calendar rule for the pilot and show both definitions in the historical analysis.",
        "", "| Late definition | Late nationwide | Late on route | Seller on time among late route orders |",
        "|---|---:|---:|---:|",
    ]
    for rule, label in [("calendar", "After the promised day"), ("timestamp", "After the stored timestamp")]:
        nat, route = r[rule]["national"], r[rule]["lane"]
        lines.append(f"| {label} | {nat['late']:,} / {nat['orders']:,} ({nat['late_rate']:.2%}) | "
                     f"{route['late']:,} / {route['orders']:,} ({route['late_rate']:.2%}) | "
                     f"{route['handoff_met']:,} ({route['met_share']:.2%}) |")
    lines += [
        "", f"Restricting the route to {single['orders']:,} single-seller orders gives {single['handoff_met']:,} of "
        f"{single['late']:,} calendar-late deliveries with an on-time handoff ({single['met_share']:.2%}). "
        "Using the highest-priced item as primary seller and the latest item deadline can otherwise hide an earlier deadline on a multi-seller order.",
        "", "### Season and order mix", "",
        "| Purchase year | Route orders | Calendar-late | Of those, seller on time |", "|---|---:|---:|---:|",
    ]
    for year, row in annual.items():
        share = f"{row['met_share']:.1%}" if row["late"] else "No late orders"
        lines.append(f"| {year} | {row['orders']:,} | {row['late']:,} | {row['handoff_met']:,} ({share}) |")
    lines += [
        "", "A changing mix of sellers, holidays and partial years could explain variation. Match within seller and ship week. A timely handoff points to the next stage to investigate. It cannot distinguish slow transit from an ambitious promise or a delayed scan.",
        "", "## What would the pickup test need to deliver?", "",
        f"Consider all {pilot['eligible']:,} single-seller route orders. Recorded mean freight was R${pilot['mean_freight_brl']:.2f} and "
        f"P90 carrier transit was {pilot['p90_days']:.2f} days. For planning, reduce {pilot['time_fraction']:.0%} of transit "
        f"above each target, with all other stages fixed. Charge an illustrative R${pilot['extra_per_order_brl']:.2f} extra for every eligible shipment. "
        "Divide total incremental freight by additional on-time deliveries. This replay uses historical outcomes for estimation only.",
        "", "| Transit target | Modeled P90 | Extra on time by date | R$ per extra on time | Extra on time by timestamp |",
        "|---:|---:|---:|---:|---:|",
    ]
    for case in pilot["cases"]:
        day = case["calendar"]
        cost = day["brl_per_recovered"]
        rate = f"{cost:.2f}" if cost is not None else "Undefined"
        lines.append(f"| {case['target_days']:.1f} d | {case['p90_days']:.2f} d | {day['incremental_on_time']:,} | "
                     f"{rate} | {case['timestamp']['incremental_on_time']:,} |")
    lines += [
        "", f"Use R${pilot['ceiling_brl']:.2f} per incremental on-time order as a decision example. Validate the ceiling with finance. "
        "The [trial protocol](pickup_trial.md) specifies pairing, randomization and stopping criteria. The [evaluator](../src/pilot.py) requires measured results. No live experiment is represented here.",
    ]
    model = r["hub_economics"]
    lines += [
        "", "## What can each regional hub afford?", "",
        "Start with the maximum fixed cost the modeled improvement could support. "
        "The following comparison covers all geographically eligible orders, including multi-seller shipments. Percentages show the fraction of transit time above the regional target removed on every eligible order. "
        "Payment, seller time and checkout promises stay unchanged. Each hub is considered separately.",
        "", f"Charge R${model['fee_brl']:.2f} on every eligible order and allow R${model['ceiling_brl']:.2f} for each additional "
        "delivery that meets the promised calendar day. Multiplying additional on-time deliveries by that ceiling "
        "and subtracting added freight gives the remaining budget for setup and operating costs across this historical sample. "
        "A negative budget means the fee alone exceeds the ceiling.",
        "", "| Region or lane | Eligible | Target | Extra on time at 60% | Freight (R$) | R$ per extra on time | Remaining fixed budget (R$) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for zone in model["areas"]:
        row = zone["cases"]["60"]["calendar"]
        rate = f"{row['unit_cost_brl']:,.2f}" if row["unit_cost_brl"] is not None else "—"
        lines.append(f"| {zone['label']} | {zone['orders']:,} | {zone['target_days']:.2f} d | {row['recovered']:,} | "
                     f"{zone['variable_brl']:,.0f} | {rate} | {row['fixed_budget_brl']:,.0f} |")
    lines += ["", "| Region or lane | Budget at 40% (R$) | Budget at 60% (R$) | Budget at 80% (R$) | Transit benchmark |",
              "|---|---:|---:|---:|---|"]
    for zone in model["areas"]:
        budgets = [zone["cases"][pct]["calendar"]["fixed_budget_brl"] for pct in ("40", "60", "80")]
        lines.append(f"| {zone['label']} | {budgets[0]:,.0f} | {budgets[1]:,.0f} | {budgets[2]:,.0f} | {zone['target_source']} |")
    supported = [z["label"].split(" (")[0] for z in model["areas"] if z["cases"]["40"]["calendar"]["fixed_budget_brl"] > 0]
    conclusion = (f"Options with a positive fixed budget at 40% include {', '.join(supported)}."
                  if supported else "No option supports positive fixed costs in the 40% case.")
    lines += [
        "", conclusion + " These are illustrative spending limits for this volume. They do not establish realized profit "
        "or justify opening a facility. Secure handling and site quotes, validate achievable transit, and start with a reversible pickup trial. "
        "The SP → RJ benchmark is especially optimistic. The trial above uses a slower range and only single-seller orders.",
        "", "## How much do the national model assumptions matter?", "",
        "All named presets use individual orders and the same original delivery promises. The payment setting removes a fraction of boleto approval time above the observed card median. The seller setting removes a fraction of overrun capped at the seller stage. The transit setting removes a fraction of the excess above its regional benchmark on each eligible order. Geography determines eligibility before shipment. An order below benchmark receives no reduction.",
        "", "| Scenario | Mean cycle | Change | Late by timestamp | Late by day | Fewer timestamp-late orders |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for key in rd["scenario_order"]:
        z = sc[key]
        lines.append(f"| {z['label']} | {z['mean_cycle_days']:.2f} d | {z['cycle_reduction_pct']:.1%} shorter | "
                     f"{z['late_delivery_rate']:.2%} | {z['calendar_late_rate']:.2%} | {z['late_orders_eliminated']:,} |")
    lines += [
        "", f"The combined preset uses {assignment['eligible']:,} geographically eligible shipments. "
        f"Removing {assignment['fraction']:.0%} of excess time on each gives **{assignment['partial_rate']:.2%}** late by timestamp. "
        f"Randomly giving {assignment['fraction']:.0%} of eligible orders the full modeled reduction yields **{assignment['random_rate']:.2%}** in expectation. "
        "The latter averages the no-transit-change and full-transit-change indicators for each order. Payment and seller assumptions stay fixed.",
        "", "### Cross-dock sensitivity", "",
        "The intra-Rio median is an optimistic reference for an interstate journey. These are national combined scenarios. Only the São Paulo → Rio target changes. The pickup test above covers a single lane with no other intervention.",
        "", "| SP → RJ benchmark | National mean cycle | Modeled reduction | Timestamp-late rate |",
        "|---:|---:|---:|---:|",
    ]
    for c in r["combined_sensitivity"]:
        lines.append(f"| {c['target_days']:.2f} d | {c['mean_cycle_days']:.2f} d | {c['cycle_reduction']:.1%} | {c['timestamp_late']:.2%} |")
    par = rd["simulator_parity"]
    wk = data["weekly_kpis"]
    rates = {year: fmean(n for w, n in zip(wk["weeks"], wk["throughput"]["delivered_total"]) if w.startswith(year))
             for year in ("2017", "2018")}
    lines += [
        "", f"Custom sliders use {par['micro_cohort_count']:,} groups. For the combined scenario their difference from the exact result is "
        f"{par['cycle_days_abs_diff']:.4f} days on mean cycle time and {par['late_rate_abs_diff_pp']:.3f} percentage points on lateness. "
        "This is one validation point. Other settings can have different errors.",
        "", "## National operations baseline", "",
        f"Payment averages {flow['h1_payment']['mean_hours']:.1f} hours, seller processing {flow['h2_seller']['mean']:.2f} days "
        f"and transit {flow['h3_carrier']['mean']:.2f} days. Mean order cycle is {k['mean_cycle_days']:.2f} days and P90 is {k['p90_cycle_days']:.2f} days. "
        f"Seller handoffs run late at a rate of {k['seller_late_rate']:.2%}. Among all placed orders {k['cancellation_rate']:.2%} were cancelled or unavailable.",
        "", f"Across {wk['active_window']['num_weeks']} active weeks from {wk['active_window']['start']} to {wk['active_window']['end']}, "
        f"weekly delivered volume averages {rates['2017']:,.1f} in 2017 and {rates['2018']:,.1f} in 2018. "
        f"Little’s Law uses an average {rd['daily_throughput_lambda']:.2f} deliveries per day. Multiplying that rate by a cycle change is a steady-state illustration. Throughput relative to a historical peak compares load with the busiest observed week. Physical capacity is unknown.",
        "", f"The share of one-star ratings among reviewed orders was {k['one_star_rate_ontime']:.1%} for on-time and {k['one_star_rate_late']:.1%} for timestamp-late deliveries, "
        f"using {audit['clean_orders_with_review']:,} linked reviews. Product quality, selection into review and other factors can affect both groups. The fitted curve describes association. It does not measure how many reviews a logistics program would prevent.",
        "", "### Payment and delivery mix", "",
        "| Payment | Clean orders | Mean approval | P90 approval | Late by timestamp |", "|---|---:|---:|---:|---:|",
    ]
    for p in data["bottlenecks"]["payment"]:
        lines.append(f"| {p['label']} | {p['clean_orders']:,} | {p['mean_hours']:.2f} h | {p['p90_hours']:.2f} h | {p['late_delivery_rate']:.2%} |")
    for key, name, label in [("states","state_name","Destination"),("categories","category","Category")]:
        lines += ["", f"| {label} | Orders | Late | Rate | Cumulative share of late volume |", "|---|---:|---:|---:|---:|"]
        for item in data["pareto"][key]["items"][:5]:
            lines.append(f"| {item[name]} | {item['delivered_orders']:,} | {item['late_orders']:,} | {item['late_rate']:.2%} | {item['cum_late_share']:.1%} |")
    lines += [
        "", "## Control plan", "",
        "| Owner | Check | Review and action |", "|---|---|---|",
        "| Logistics lead | Calendar-late share and P90 transit | Weekly against usual pickup, by seller and ship week. Investigate worsening tails before expanding. |",
        "| Marketplace finance | Freight per additional on-time order | Review actual bills when follow-up closes. Hold on a nonpositive gain or a ceiling breach. |",
        "| Data engineering | Timestamp order and missing scans | Daily. Check carrier confirmations before attributing any seller delay. Pause on a systematic feed error. |",
        "| Checkout owner | Original versus revised promises | Each release. Pause if the promise changes and retain all cancellations in the original arm. |",
        "| Customer operations | One-star share among reviewed orders | Weekly. Track response coverage and product mix alongside ratings. |",
        "", "## Input reconciliation", "",
        f"The eight raw tables resolve to {audit['total_orders']:,} unique orders. Of {audit['delivered_orders']:,} delivered orders, "
        f"{audit['excluded_delivered_orders']:,} lack complete, ordered timestamps. The exclusions include "
        f"{audit['delivered_anomalies']['negative_h2_preapproval_ship']:,} handoff scans recorded before approval. "
        "Investigate event semantics, clock alignment and delayed ingestion. The timestamps cannot establish intent.",
        "", "Item and payment rows are aggregated before joining. Order ID uniqueness and the sum of three nonnegative stage durations are tested. Weekly delivery metrics follow completion week. Cancellation rates follow purchase week. Raw order text is excluded from public dashboard assets.",
        "", "[Source data](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) · [Stage durations](figures/01_cycle_time_decomposition.png) · [Regional heatmap](figures/04_regional_corridors_heatmap.png) · [Weekly trends](figures/05_kpi_control_tower_trends.png) · [Model comparison](figures/06_redesign_before_after.png)",
    ]
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return output_path
