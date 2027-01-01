# SP → RJ pickup trial

**Proposed owner** · Logistics operations, with carrier partners and marketplace finance. The historical Olist file has no experimental pickup arm. Use this protocol with new observations only.

## Assignment and measurement

1. Select São Paulo to Rio de Janeiro single-seller orders before shipment, regardless of their eventual arrival time. Block by seller, scheduled ship week, original promised lead time and parcel-size band. Choose one order per pair at random for dedicated pickup. Use normal pickup for the other. Log the assignment before dispatch. If pickup changes spill across orders, redesign the trial around seller-week clusters.
2. Freeze the checkout date. Keep every assigned order in its original arm, including missed handoffs and cancellations. Use the same follow-up window. Close enrollment after 30 days, then allow deliveries to mature before review. Determine enrollment size from expected improvement, seller clustering and the required precision before launch.
3. Compare delivery by the end of the original promised calendar day. Record the time from carrier acceptance through delivery, P90 transit, freight per shipment, missing scans and cancellations. Review late or out-of-sequence events against carrier records.
4. Review operations weekly. Pause for promise changes, rising cancellations or deteriorating scan capture. At the final review, require a positive lower confidence bound on the on-time difference, complete follow-up and controlled costs. The example ceiling is R$40 per additional on-time shipment. Finance must replace that assumption with a contribution-based threshold before enrollment.

## Input contract

Run `python -m src.pilot /path/to/paired_orders.csv --ceiling 40`. Keep the file outside version control and use pseudonymous identifiers. The evaluator prints aggregate JSON only.

| Column | Meaning |
|---|---|
| `pair_id`, `order_id` | Two distinct orders per pair. Each order appears once. |
| `arm` | One `pickup` and one `usual` per pair. |
| `seller_id`, `ship_week`, `promised_days`, `size_band` | Matching variables recorded before assignment. Use planned ship week. |
| `promised_date`, `final_promise` | Original checkout date and latest promised date. Use local ISO dates. |
| `carrier_scan`, `delivered_at` | Local ISO timestamps in a common time zone. Leave unavailable observations blank. |
| `freight_brl` | Total cost paid for the order, including the dedicated pickup charge if applicable. |
| `cancelled` | 1 for a cancellation and 0 otherwise. |

The numerator is total pickup freight minus total usual-service freight for equal-sized arms. The denominator is the difference in on-time counts. If the gain is nonpositive, the cost ratio is undefined. Missing delivery outcomes count as unsuccessful and block expansion until resolved. P90 excludes missing transit times. Missing scans are measured separately. The evaluator resamples whole sellers 2,000 times to preserve within-seller dependence. The interval can be unstable with few sellers. No interval is reported for a single seller.

The dashboard calculator is a planning sensitivity. The evaluator uses actual trial records and its output is a review recommendation. Neither can establish that an order was intentionally scanned early.
