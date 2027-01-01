# Why do deliveries arrive late after an on-time handoff?

<!-- results:start -->
I traced **95,082 delivered orders** through payment, seller handoff and carrier transit. On São Paulo → Rio de Janeiro, **910 of 1,149** orders delivered after the promised day met the seller deadline (79.20%). The share was 79.29% under the stricter timestamp rule. I recommend a dedicated pickup trial with checkout promises held fixed.
<!-- results:end -->

[Explore the dashboard](https://zd74-dotcom.github.io/olist-logistics-ops/) · [Read the decision report](reports/olist_operations_report.md) · [Review the pickup trial](reports/pickup_trial.md)

<!-- research:start -->
## What can the pickup pilot afford?

For 7,955 historical single-seller shipments, the modeled break-even fee is R$4.35 per shipment at a flat R$40 benefit or R$6.66 with an IPCA adjustment. **Hold off on the illustrative R$5 fee. Test the benefit before contracting.**

[Explore the evidence](https://zd74-dotcom.github.io/olist-logistics-ops/dashboard/research.html) · [Read the research note](research/brief.md) · [Reproduce the analysis](research/README.md) · Retrieved 2027-01-01
<!-- research:end -->

![São Paulo to Rio handoff breakdown and delivery-promise sensitivity](reports/figures/dashboard.png)

## What I built

I joined eight public Olist tables at one row per order, reconstructed payment, seller and carrier time, and tested whether the result survived a different interpretation of the delivery promise. I built an offline dashboard with an adjustable freight budget, a national scenario model and a separate evaluator for a future paired trial.

- **Trace the evidence.** The [order builder](src/data_prep.py) aggregates payments and items before the join. The highest-priced item determines the primary seller, with item number breaking ties. The latest item deadline defines the seller cutoff. The [route analysis](src/route_analysis.py) repeats the comparison on single-seller orders and by purchase year.
- **Interpret the finding.** On-time handoff narrows the investigation. Transit, promise design and scan quality are still competing explanations. The data contains no randomized pickup change.
- **Test the economics.** The pilot calculator charges added freight to every eligible shipment. The [four-hub comparison](reports/olist_operations_report.md#what-can-each-regional-hub-afford) shows how much fixed cost each route could support at three transit assumptions. The dashboard also lets you enter site quotes and change the value of an on-time delivery. A dedicated pickup merits further review only if measured on-time improvement justifies its cost without extending the promise or worsening scan coverage.

## Run locally

[Download the project](https://github.com/zd74-dotcom/olist-logistics-ops/archive/refs/heads/main.zip), extract it and open `dashboard/index.html`. The included charts and data work offline. To rebuild the analysis with Python 3.11 or 3.12, run the following from the project root.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python src/run_pipeline.py
OLIST_REQUIRE_RAW_DATA=1 python -m unittest discover -s tests -v
```

The downloader tries the public Kaggle dataset and falls back to public mirrors. If necessary, place the eight required CSVs in `data/raw/` and run `python src/run_pipeline.py --skip-download`. The pipeline regenerates order-level data locally, aggregate JSON, offline chart assets, scenario results, figures, the summary and the report.

The [browser checks](tests/browser.cjs) exercise each tab, both promise definitions, all presets, input changes and keyboard navigation on four screen sizes. With Node and Chrome installed, run `npm install --no-save --no-package-lock playwright-core@1.52.0` followed by `CHROME_PATH="/path/to/chrome" CAPTURE=1 node tests/browser.cjs`.

## Data and limitations

[Olist’s Brazilian E-Commerce Public Dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) covers historical purchases from 2016–2018. Olist provides the data under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). The derived aggregates and charts transform those data. Project code is [MIT licensed](LICENSE). Raw order and review records stay out of the repository.

Delivery estimates are business assumptions. No measured savings, causal review improvement or present-day service levels are claimed.
