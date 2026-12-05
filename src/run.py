"""Spread every cached filer, write results/ CSVs and a summary."""
import csv, glob, json, os, sys
from collections import Counter
sys.path.insert(0, os.path.dirname(__file__))
from spread import spread, tieouts, ratios, covenant_breaches, v, total_debt, COVENANTS
from tags import FLOW, INSTANT
from fetch import sample

HERE = os.path.dirname(__file__)
RAW = os.path.join(HERE, "..", "data", "raw")
OUT = os.path.join(HERE, "..", "results")
MIN_FY_END = "2025-01-01"   # drop stale filers
MIN_REVENUE = 10e6           # drop shells and pre-revenue companies

def load():
    names = {c: (tk, n) for c, tk, n in sample(100000)}
    for p in sorted(glob.glob(os.path.join(RAW, "*.json"))):
        cik = int(os.path.basename(p)[:10])
        try:
            f = json.load(open(p))
        except Exception:
            continue
        yield cik, names.get(cik, ("", f.get("entityName", ""))), f

def main():
    os.makedirs(OUT, exist_ok=True)
    rows, n_raw, dropped = [], 0, Counter()
    lines_all = list(FLOW) + list(INSTANT)
    for cik, (tk, name), f in load():
        n_raw += 1
        sp = spread(f)
        if sp is None:
            dropped["no 10-K balance sheet"] += 1; continue
        if sp["fy_end"] < MIN_FY_END:
            dropped["stale (last 10-K before 2025)"] += 1; continue
        rev = v(sp, "revenue")
        if rev is None or rev < MIN_REVENUE:
            dropped["no revenue tag or under $10M"] += 1; continue
        r, t = ratios(sp), tieouts(sp)
        row = {"cik": cik, "ticker": tk, "name": name, "fy_end": sp["fy_end"], "revenue": rev}
        for l in lines_all:
            x = sp["lines"].get(l)
            row[f"{l}__tag"] = x["tag"] if x else ""
            row[f"{l}__fallback"] = int(x["fallback"]) if x else ""
            row[l] = x["value"] if x else ""
        row.update({k: ("" if val is None else val) for k, val in r.items()})
        row.update({"tie_" + k: ("" if val is None else int(val)) for k, val in t.items()})
        b = covenant_breaches(r)
        row["breaches"] = "|".join(b)
        # sensitivity: naive debt = only the noncurrent debt tag
        nc, e = v(sp, "debt_noncurrent"), r["ebitda"]
        row["naive_debt_to_ebitda"] = "" if nc is None or e is None or e <= 0 else nc / e
        rows.append(row)
    cols = list(rows[0].keys())
    with open(os.path.join(OUT, "spreads.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols); w.writeheader(); w.writerows(rows)
    summarize(rows, n_raw, dropped)

def pct(a, b): return f"{100*a/b:.0f}%" if b else "n/a"

def summarize(rows, n_raw, dropped):
    N = len(rows)
    out = [f"Filers fetched: {n_raw}. Kept: {N}. Dropped: {dict(dropped)}", ""]
    out.append("Line coverage (share of kept filers with a value for the fiscal year), and share a single best tag would catch")
    cov = []
    for l in list(FLOW) + list(INSTANT):
        have = [r for r in rows if r[l] != ""]
        fb = [r for r in have if r[f"{l}__fallback"] == 1]
        tagc = Counter(r[f"{l}__tag"] for r in have)
        best_tag, best_n = tagc.most_common(1)[0] if tagc else ("", 0)
        cov.append({"line": l, "have": len(have), "coverage": round(len(have)/N, 3), "distinct_tags_used": len(tagc),
                    "best_single_tag": best_tag, "best_single_tag_coverage": round(best_n/N, 3)})
        out.append(f"  {l:22s} {pct(len(have),N):>5s} have via any tag, {pct(best_n,N):>5s} via the best single tag ({len(tagc)} tags used)")
    with open(os.path.join(OUT, "line_coverage.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(cov[0])); w.writeheader(); w.writerows(cov)
    out.append("")
    out.append("Revenue tags used: " + str(Counter(r["revenue__tag"] for r in rows).most_common()))
    out.append("Tie-outs (pass / testable)")
    for k in [c for c in rows[0] if c.startswith("tie_")]:
        test = [r for r in rows if r[k] != ""]
        ok = [r for r in test if r[k] == 1]
        out.append(f"  {k:42s} {len(ok)}/{len(test)} ({pct(len(ok),len(test))})")
    out.append("")
    out.append("Debt basis: " + str(Counter(r["debt_basis"] for r in rows).most_common()))
    testable = [r for r in rows if r["debt_to_ebitda"] != ""]
    out.append(f"EBITDA computable and positive for {len(testable)} of {N}")
    br = Counter()
    for r in rows:
        for b in r["breaches"].split("|"):
            if b: br[b] += 1
    out.append("Illustrative covenant breaches: " + str(dict(br)))
    thr = COVENANTS["max_debt_to_ebitda"]
    flips = [r for r in rows if r["naive_debt_to_ebitda"] != "" and r["debt_to_ebitda"] != ""
             and (r["naive_debt_to_ebitda"] > thr) != (r["debt_to_ebitda"] > thr)]
    out.append(f"Leverage test flips between 'noncurrent debt tag only' and 'noncurrent+current': {len(flips)} of {len([r for r in rows if r['naive_debt_to_ebitda']!=''])}")
    anyb = [r for r in rows if r["breaches"]]
    out.append(f"Filers with at least one illustrative breach: {len(anyb)} of {N}")
    clean = [r for r in rows if r["revenue"] != "" and r["ebitda"] != "" and r["interest_expense"] != "" and r["current_assets"] != "" and r["capex"] != ""]
    out.append(f"Filers where all four covenant ratios can be computed: {len(clean)} of {N}")
    txt = "\n".join(out)
    open(os.path.join(OUT, "summary.txt"), "w").write(txt + "\n")
    print(txt)

if __name__ == "__main__":
    main()
