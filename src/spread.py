"""Spread the latest fiscal year of a filer from SEC XBRL company facts, with tie-out checks and covenant ratios."""
from datetime import date
from tags import FLOW, INSTANT

def _d(s):
    y, m, d = map(int, s.split("-"))
    return date(y, m, d)

def _entries(facts, tag):
    node = facts.get("facts", {}).get("us-gaap", {}).get(tag)
    if not node:
        return []
    out = []
    for unit, rows in node.get("units", {}).items():
        if unit != "USD":
            continue
        out += rows
    return out

def fiscal_year_end(facts):
    """Latest period end of total assets reported on a 10-K."""
    ends = [e["end"] for e in _entries(facts, "Assets") if e.get("form", "").startswith("10-K")]
    return max(ends) if ends else None

def pick(facts, tag, end, flow):
    """Value of tag for the fiscal year ending `end` (latest filing wins). Flows need a 350-380 day duration."""
    best = None
    for e in _entries(facts, tag):
        if not e.get("form", "").startswith("10-K") or e["end"] != end:
            continue
        if flow:
            if "start" not in e:
                continue
            days = (_d(e["end"]) - _d(e["start"])).days
            if not 350 <= days <= 380:
                continue
        if best is None or e["filed"] > best["filed"]:
            best = e
    return best

def spread(facts):
    end = fiscal_year_end(facts)
    if not end:
        return None
    lines = {}
    for flow, table in ((True, FLOW), (False, INSTANT)):
        for line, tags in table.items():
            for i, tag in enumerate(tags):
                e = pick(facts, tag, end, flow)
                if e is not None:
                    lines[line] = {"value": e["val"], "tag": tag, "fallback": i > 0, "accn": e["accn"]}
                    break
    return {"fy_end": end, "lines": lines}

def v(sp, line):
    x = sp["lines"].get(line)
    return None if x is None else x["value"]

def total_debt(sp):
    """Noncurrent plus current debt when both exist, else the single LongTermDebt line, else None."""
    nc, cur, tot = v(sp, "debt_noncurrent"), v(sp, "debt_current"), v(sp, "debt_total")
    if nc is not None and cur is not None:
        return nc + cur, "noncurrent+current"
    if tot is not None:
        return tot, "LongTermDebt"
    if nc is not None:
        return nc, "noncurrent only"
    if cur is not None:
        return cur, "current only"
    return 0.0, "no debt tag"

def ebitda(sp):
    oi, da = v(sp, "operating_income"), v(sp, "dna")
    if oi is None or da is None:
        return None
    return oi + da

REL = 0.01  # tie-out tolerance, 1 percent of the larger figure

def close(a, b, rel=REL):
    return abs(a - b) <= rel * max(abs(a), abs(b), 1.0)

def tieouts(sp):
    """Each check returns True, False or None (not testable because a line is missing)."""
    out = {}
    a, le, l, eq = v(sp, "total_assets"), v(sp, "liab_and_equity"), v(sp, "total_liabilities"), v(sp, "equity")
    out["assets_equal_liab_and_equity"] = None if a is None or le is None else close(a, le)
    out["assets_equal_liab_plus_equity"] = None if None in (a, l, eq) else close(a, l + eq)
    rev, cogs, gp = v(sp, "revenue"), v(sp, "cogs"), v(sp, "gross_profit")
    out["gross_profit_equals_rev_less_cogs"] = None if None in (rev, cogs, gp) else close(gp, rev - cogs)
    cfo, cfi, cff, ch = v(sp, "cfo"), v(sp, "cfi"), v(sp, "cff"), v(sp, "cash_change")
    if None in (cfo, cfi, cff, ch):
        out["cash_flow_sums_to_cash_change"] = None
    else:
        fx = v(sp, "fx_effect") or 0.0
        # tolerance is 1 percent of the largest of the three activity totals, to absorb rounding in thousands or millions
        out["cash_flow_sums_to_cash_change"] = abs((cfo + cfi + cff + fx) - ch) <= 0.01 * max(abs(cfo), abs(cfi), abs(cff), 1.0)
    return out

# Illustrative covenant tests. These are common textbook levels, not any real borrower's credit agreement.
COVENANTS = {
    "max_debt_to_ebitda": 3.5,
    "min_interest_coverage": 3.0,
    "min_current_ratio": 1.0,
    "min_fccr": 1.25,
}

def ratios(sp):
    r = {}
    debt, how = total_debt(sp)
    e = ebitda(sp)
    ie = v(sp, "interest_expense")
    ca, cl = v(sp, "current_assets"), v(sp, "current_liabilities")
    cfo, capex = v(sp, "cfo"), v(sp, "capex")
    r["debt"], r["debt_basis"] = debt, how
    r["ebitda"] = e
    r["debt_to_ebitda"] = None if e is None or e <= 0 else debt / e
    r["interest_coverage"] = None if e is None or ie is None or ie <= 0 else e / ie
    r["current_ratio"] = None if ca is None or cl is None or cl <= 0 else ca / cl
    # fixed charge proxy: (EBITDA - capex) / interest expense. Principal is not separable from XBRL tags alone.
    r["fccr_proxy"] = None if e is None or capex is None or ie is None or ie <= 0 else (e - capex) / ie
    return r

def covenant_breaches(r):
    b = []
    if r["debt_to_ebitda"] is not None and r["debt_to_ebitda"] > COVENANTS["max_debt_to_ebitda"]:
        b.append("debt_to_ebitda")
    if r["interest_coverage"] is not None and r["interest_coverage"] < COVENANTS["min_interest_coverage"]:
        b.append("interest_coverage")
    if r["current_ratio"] is not None and r["current_ratio"] < COVENANTS["min_current_ratio"]:
        b.append("current_ratio")
    if r["fccr_proxy"] is not None and r["fccr_proxy"] < COVENANTS["min_fccr"]:
        b.append("fccr_proxy")
    return b
