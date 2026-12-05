# loan-spread-check

Spreads the latest fiscal year of 132 public companies from SEC XBRL data, runs tie-out checks on each spread, and computes four covenant-style ratios. It then measures how often the automatic version of that work is incomplete.

It is an independent side project built as a small proxy for the problem [Proximitty](https://proximitty.ai) works on. It is not affiliated with Proximitty. It uses public data only: the SEC company facts API, no paid APIs, no logins.

## What Proximitty does

Proximitty (YC Winter 2026, San Francisco) describes itself as an "AI operating system for commercial loans." Its AI agents ingest and parse documents, spread financials, automate loan operations and track covenants, for FDIC-insured banks and fintechs that underwrite commercial loans. The founders listed on the YC page are Wye Yew Ho and Zi Zhang.

Sources: [ycombinator.com/companies/proximitty](https://www.ycombinator.com/companies/proximitty) and [proximitty.ai](https://proximitty.ai).

## The problem

A commercial lender spreads a borrower's financial statements into a standard template, then tests the numbers against covenants such as debt to EBITDA and interest coverage. Two things make this hard to trust. The source documents use different line names and different structure from borrower to borrower. And a spread that looks complete can still be wrong in a way only a tie-out check will catch.

Public companies file the same statements as structured XBRL, so they make a useful testbed. The questions are how much of a standard spread a rule-based reader gets from the tags alone, and which checks catch the rest. A document-reading agent faces the same gaps, plus the extra step of reading PDFs.

## What I built

A Python pipeline in `src/`.

1. **Fetch** (`fetch.py`). Company facts JSON from `data.sec.gov` for a random sample of SEC ticker-list filers (shuffled with seed 42, first 297 fetched). Cached in `data/raw/` (gitignored).
2. **Spread** (`spread.py`, `tags.py`). 23 lines for the latest fiscal year on a 10-K: revenue, COGS, gross profit, operating income, D&A, interest expense, cash flow totals, capex, current and total balance sheet lines, and debt. Each line has an ordered list of XBRL tags. Flows must cover 350 to 380 days. If a filing was restated, the latest filing wins. Each value keeps its tag and accession number.
3. **Tie-outs.** Assets equal liabilities plus equity. Assets equal the reported liabilities-and-equity total. Gross profit equals revenue less COGS. Operating, investing and financing cash flow plus the FX effect equals the change in cash. The tolerance is 1 percent.
4. **Covenant ratios** (also in `spread.py`). Debt to EBITDA, interest coverage (EBITDA over interest expense), current ratio, and a fixed-charge proxy ((EBITDA minus capex) over interest expense). EBITDA is operating income plus D&A. The thresholds (3.5x, 3.0x, 1.0x, 1.25x) are common textbook levels that I picked. They are not from any real credit agreement.
5. **Summary** (`run.py`). Writes `results/spreads.csv` (one row per filer with every value, tag and check), `results/line_coverage.csv` and `results/summary.txt`.

Kept filers: 132 of 297. I dropped 84 with no 10-K balance sheet (funds, trusts, foreign private issuers), 77 with no revenue tag or revenue under $10M, and 4 whose last 10-K was before 2025. Each dropped filer is counted once, by the first reason hit.

## How to run

```bash
python3 -m pytest -q tests     # 11 tests on synthetic XBRL
python3 src/fetch.py 400       # resumable, slow (large files, about 4 filers per minute)
python3 src/run.py             # needs the SEC ticker list, reads data/raw/, writes results/
```

`run.sh` does all three. My committed results use the first 297 filers of the shuffled sample.

## Results

All figures are for the 132 kept filers and the latest 10-K fiscal year.

### One tag does not make a spread

| Line | Filers with a value (any tag) | Caught by the single most common tag |
|---|---|---|
| Revenue | 100% | 51% |
| Interest expense | 64% | 36% |
| D&A | 97% | 64% |
| Capex | 80% | 70% |
| Total debt (noncurrent debt line) | 58% | 47% |
| Current debt line | 49% | 34% |
| Gross profit | 47% | 47% |

Revenue alone is split across four tags. 67 filers use the ASC 606 tag, 59 use `Revenues`, 5 use the including-assessed-tax variant and 1 uses a bank-style tag. A reader that knows one revenue tag spreads about half of this sample.

### Some covenants cannot be computed from the tags

Interest expense has no value in 47 of 132 filers (36%). Debt has no tag in 34 filers. I treated those 34 as zero debt, which is often right and sometimes wrong, and the CSV marks them as `no debt tag`. All four ratios can be computed for only 63 of 132 filers (48%).

### Tie-outs find real problems

| Check | Passed / testable |
|---|---|
| Assets = liabilities and equity (reported total) | 132 / 132 |
| Assets = liabilities + stockholders' equity | 89 / 114 (78%) |
| Gross profit = revenue less COGS | 54 / 56 (96%) |
| Cash flow sums to cash change (with FX effect) | 118 / 128 (92%) |

The 25 balance sheet failures are the best finding. In 24 of them assets exceed liabilities plus parent equity, with the gap between 1.2% and 46% of assets (median about 6%). That is what noncontrolling interests and redeemable or mezzanine equity look like when a reader takes only the stockholders' equity tag. Examples in the CSV: EQT (about $3.6B gap), DLR (about $1.9B), CRK (about $316M). The reported total ties for all 132, so a check against the total alone would have missed every one of them. A spread that books the parent equity tag as "equity" understates the capital base used for leverage tests.

### Covenants on this sample

With my illustrative thresholds, 55 of 132 filers (42%) fail at least one test they are testable on. By test: interest coverage 26, current ratio 21, fixed charge proxy 21, debt to EBITDA 19. These are public companies of mixed quality and size, so this says nothing about real borrowers. Real covenants also use negotiated EBITDA definitions with add-backs. The count is a tool check, not a credit view.

Leverage depends on how debt is summed. Using only the noncurrent debt tag instead of noncurrent plus current flips the 3.5x test for 1 of 53 filers where both can be computed. Small here, and cheap to check.

## Limits

- **Structured data is the easy case.** A bank's borrowers are mostly private and report in PDFs and spreadsheets. This shows the shape of the problem on clean structured data, which is the easy case.
- **Sample.** 132 filers from a random sample of the SEC ticker list. It skews to small and mid-size listed companies and excludes banks' typical borrowers. No stratification by industry.
- **Only my tag lists.** More tags would raise coverage. The point is the split, not the exact percentages.
- **Debt is approximate.** No lease debt, no revolver detail, no maturity schedule. Companies with no debt tag are treated as debt of zero.
- **EBITDA is operating income plus D&A.** No add-backs, no adjustments, and D&A from the cash flow statement.
- **Thresholds are mine.**
- **Cash flow tie tolerance.** 1 percent of the largest activity total. A few failures likely come from discontinued operations tags.
- **Fiscal year picking.** The latest 10-K by balance sheet date. Companies with a 10-K/A or a transition period could be mislabeled.
- **Not investment advice**, and no company here is being assessed for credit.

## How it could plug into Proximitty

- **Tie-out layer.** The same four checks work on any extracted spread, whatever the source. The equity check in particular would flag a missed noncontrolling interest.
- **Eval set.** For a public borrower, the XBRL value is a free label. An extractor reading the 10-K PDF could be scored against `spreads.csv` line by line, with the tag as the answer key.
- **Covenant tracker baseline.** The ratio code and the "cannot be computed" list show which covenants need a document read and which can come from structured data.
- **Coverage report.** A per-line coverage table like the one above is a quick way to show which lines an extractor still misses.

## Layout

```
src/fetch.py     SEC company facts client and sample
src/tags.py      ordered XBRL tag lists per line
src/spread.py    spreading, tie-outs, ratios, covenant tests
src/run.py       full run and summary
tests/           pytest on synthetic facts (11 tests)
results/         spreads.csv, line_coverage.csv, summary.txt
run.sh           full run
```

Data: SEC EDGAR company facts, public domain US government data. See https://www.sec.gov/os/accessing-edgar-data.
