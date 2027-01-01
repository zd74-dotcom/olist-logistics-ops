# Pickup pricing research

[Current decision](brief.md) · [Results](results.json) · [Study code](study.py) · [Open work](https://github.com/zd74-dotcom/olist-logistics-ops/issues) · [Merged changes](https://github.com/zd74-dotcom/olist-logistics-ops/pulls?q=is%3Apr+is%3Amerged)

## Review cadence and evidence

**Monthly** • Review when [IBGE](https://sidra.ibge.gov.br/tabela/1737) and [Banco Central do Brasil](https://api.bcb.gov.br/dados/serie/bcdata.sgs.433/dados?formato=json&dataInicial=01/01/2018) publish the same new end month. [First follow-up](https://github.com/zd74-dotcom/olist-logistics-ops/issues/4).

- Keep one national index level per month in hundredths and each monthly change in basis points. Retain August 2018 as the index anchor, then compound changes from September. Stop on a missing month or a discrepancy above one basis point.
- Treat the R$40 benefit, R$5 quote, time reductions and transit targets as scenarios. Preserve the unindexed control and show the change in the fee ceiling in whole centavos. This is a valuation sensitivity using historical order counts.
- The compact [cohort grid](cohorts.json) can be replayed offline. After the [order pipeline](../README.md) builds local data, run `python -m research.cohorts --check`. Rebuild with `python -m research.cohorts` only when intentionally changing the historical method. Keep price updates and method changes on separate branches.
- Finance and operations would need an actual quote and measured trial outcomes before authorizing expansion.
- Report how often each fee clears the hurdle in the 19-month comparison period. Omit every consecutive three-month block in turn. Check the new limits before extending a short pilot to an annual contract.

## Reproduce the published decision

From the repository root, use Python 3.12. The research check needs no API key, network or raw downloads. It checks the snapshot chain, revalidates observations and compares the result, note, dashboard and README with their stored versions.

```sh
python -m research check
```

Use `python -m research build` to render again after editing the model or the [page template](page.html). Rebuild the original project and run its full tests with the [project instructions](../README.md). Existing pull request CI runs the evidence tests after the rebuild and exercises the interactive view offline at four widths.

## Make the next update

**Review target** · On the 15th of each month at 16:37 UTC. The [review issue](https://github.com/zd74-dotcom/olist-logistics-ops/issues/4) tracks the next decision. Collection is manual. [GitHub Actions CI](../.github/workflows/ci.yml) runs on pull requests and pushes to main. The proposed schedule is not active.

Require identical IBGE and Banco Central end months. Compare the modeled fee limits in whole centavos while holding the shipment cohort fixed. A release delay leaves the earlier limits in place.

Start from a clean, current main. Save the receipt outside the checkout so it stays independent of the proposed change. Git, curl and Python 3.12 are sufficient for the research commands.

```sh
git switch main
git pull --ff-only origin main
base=$(git rev-parse HEAD)
branch="research/pickup-pricing-$(date -u +%Y%m%dT%H%M%SZ)"
git switch -c "$branch"
receipt=$(mktemp)
python -m research refresh --json > "$receipt"
cat "$receipt"
```

[The collector](source.py) accepts only the specified public endpoints. The receipt includes the UTC check time, Git base, response sizes and digests, coverage, before-and-after metrics, decisions and counts of new, revised and retired keys. It contains no raw response bodies. The [snapshot archive](snapshots/) preserves prior observations for replay.

| Outcome | Next step |
| --- | --- |
| `unchanged` | Log the check in the issue. Preserve the last evidence date and skip the commit and PR, even if response metadata changed. |
| `failed` or a nonzero exit | Stop. Record the failure and investigate the source or checkout. Keep the previous release and discard any partial output in the disposable checkout. |
| `changed` | Compare the decision, coverage and limitations with the prior review. Continue only after the checks below pass. |

Run the full project tests, inspect the diff and stage only the evidence and its four generated outputs. Some outputs can remain byte-identical. The [verifier](review.py) reads the proposed Git objects from the trusted base and recomputes the files. It checks one direct child commit, one new snapshot, the receipt, parent digest, previous history, file modes and the entire README. Do not take the receipt from the candidate branch.

```sh
python -m research check
git status --short
git diff -- README.md research/brief.md
git add -- research/snapshots research/results.json research/brief.md dashboard/research.html README.md
git diff --cached --check
git diff --cached --stat
git commit -m "Refresh pickup price evidence and review the decision"
head=$(git rev-parse HEAD)
git switch --detach "$base"
python -m research verify-update "$head" "$receipt"
```

If verification succeeds, return to the branch with `git switch "$branch"` and push with `git push -u origin HEAD`. A model change or correction to historical data needs a separate review.

## Merge and publish

1. Open a PR to `main`. Link the review issue and include the original receipt, what changed, limitations and next test. Distinguish observed evidence, modeled estimates and impact that still requires a pilot.
2. From trusted code, run `python -m research.ci PR_NUMBER "$base" "$head"` with the actual PR number. This read-only [GitHub check](ci.py) requires a clean PR from this repository, one tied CI run, the latest successful verify job and all expected tests. If GitHub is unavailable, ambiguous or still running, stop and check again. If either commit changes, repeat the review. Merge the checked head with a merge commit, then compare the merge parents and tree with the reviewed commits and link the CI run in the issue.
3. Publish the tested static files from the merged tree to the existing `gh-pages` branch using a regular commit. Preserve `.nojekyll`, `LICENSE`, the landing page, `dashboard/`. Confirm the [live study](https://zd74-dotcom.github.io/olist-logistics-ops/dashboard/research.html) matches the merged file.
4. Record the decision and next review in Issues. If a release needs correction, publish a reviewed follow-up or revert through a new branch. Leave source evidence and revision history available.
