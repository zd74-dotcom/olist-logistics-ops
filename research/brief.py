"""Generate the quote memo from the order sensitivities and the price vintage."""


def compose(r):
    base = r["focus"]["all"]
    indexed = r["indexed"]
    label = f"{r['month'][:4]}-{r['month'][4:]}"
    rows = "\n".join(
        f"| {name} | {row['orders']:,} | {row['gains']:,} | {row['lift_pp']:.2f} | "
        f"R${row['flat_cents']/100:.2f} | R${row['indexed_cents']/100:.2f} |"
        for name, row in r["focus"].items())
    grid = "\n".join(
        f"| {a['share']}% | {a['days']} | {a['rule']} | {a['gains']} | "
        f"R${a['flat_cents']/100:.2f} | R${a['indexed_cents']/100:.2f} |"
        for a in r["grid"] if a["period"] == "all")
    return f"""# What should the São Paulo → Rio pickup pilot pay?

**{r['decision']}** {r['headline']} The proposed R$5 fee is an example. No carrier has quoted it.

## The case for a small test

An additional on-time delivery is worth an assumed R$40 in one scenario. In the other, treat that amount as August 2018 purchasing power and carry it forward to {label}, yielding R${indexed:.2f}. With no setup charge, the R$5 example needs an on-time improvement of **{r['required_pp']['flat']:.2f} percentage points** at the flat value or **{r['required_pp']['indexed']:.2f} points** at the indexed value. Compare those hurdles with {base['lift_pp']:.2f} modeled points in the central case.

The base case cuts 60% of each shipment’s excess over 5.5 carrier days, holds promises fixed and counts arrival on the promised calendar day as on time. Every eligible order incurs the fee, including orders already on time. The sample comprises clean, delivered, single-seller orders on this corridor.

| Purchase cohort | Orders | Additional on time | Gain (pp) | Flat limit | Indexed limit |
|---|---:|---:|---:|---:|---:|
{rows}

The last two rows use matching calendar months. August 2018 is incomplete. The rows overlap the annual totals and must stay separate. The small 2016 group is included only to reconcile the pooled sample. Differences in order mix, promised windows and disruptions can explain changes between years.

## What moves the ceiling?

| Excess removed | Target days | Promise rule | Additional on time | Flat limit | Indexed limit |
|---|---:|---|---:|---:|---:|
{grid}

The timestamp check compares delivery with the exact promised instant. The calculator floors the maximum fee to a whole cent so rounding never authorizes an uneconomic price. At zero improvement, no positive fee can break even.

**Formula.** Maximum incremental fee per eligible shipment = (additional on-time deliveries × value per gain − fixed charges) ÷ eligible shipments. For a smaller trial, allocate setup cost over trial volume. As an example, R$500 over 500 shipments reduces the available fee by R$1 each. Negative headroom means setup costs alone exceed the modeled benefit.

## Pricing evidence

[IBGE IPCA](https://www.ibge.gov.br/explica/inflacao.php) [table 1737, variable 2266](https://sidra.ibge.gov.br/tabela/1737) moves from {r['base_index']:.2f} in August 2018 to {r['latest_index']:.2f} in {label}, a cumulative {r['cumulative_pct']:.2f}% over {r['periods']} months. Multiplying monthly factors from September 2018 in [Banco Central do Brasil series 433](https://api.bcb.gov.br/dados/serie/bcdata.sgs.433/dados?formato=json&dataInicial=01/01/2018) differs by {r['bcb_error_bp']:+.3f} basis points. Both publications describe the same index. The comparison checks units, month alignment and extraction.

IPCA represents national consumer prices. Applying it to an assumed benefit is a sensitivity test. It cannot establish a carrier rate, customer retention, incremental margin or present-day route performance.

## What would change the decision?

**Procurement** should obtain a current all-in price and a finance-approved value per recovered delivery. The planning screen requires a quote to fit the pooled flat case and both matched-month indexed cases. **Operations** should then use the [paired pickup trial](../reports/pickup_trial.md) with unchanged checkout promises and auditable scans. Estimate the lower bound of incremental on-time improvement, multiply by the agreed value and compare with all-in cost per assigned shipment. If that margin is nonpositive or the guardrails fail, hold expansion. Historical simulations cannot establish a causal benefit."""
