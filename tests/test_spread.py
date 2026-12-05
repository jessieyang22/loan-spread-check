import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from spread import spread, tieouts, ratios, covenant_breaches, close, total_debt

def row(val, end, start=None, form="10-K", filed="2026-02-01"):
    d = {"end": end, "val": val, "form": form, "filed": filed, "accn": "x", "fp": "FY"}
    if start: d["start"] = start
    return d

def facts(**tags):
    return {"facts": {"us-gaap": {k: {"units": {"USD": v}} for k, v in tags.items()}}}

END, START = "2025-12-31", "2025-01-01"

def test_primary_vs_fallback_tag():
    f = facts(Assets=[row(100, END)], SalesRevenueNet=[row(50, END, START)])
    sp = spread(f)
    assert sp["lines"]["revenue"]["tag"] == "SalesRevenueNet" and sp["lines"]["revenue"]["fallback"]

def test_flow_needs_annual_duration():
    f = facts(Assets=[row(100, END)], Revenues=[row(10, END, "2025-10-01"), row(40, END, START)])
    assert spread(f)["lines"]["revenue"]["value"] == 40

def test_ignores_10q_and_other_year():
    f = facts(Assets=[row(100, END), row(90, "2025-09-30", form="10-Q")],
              Revenues=[row(40, "2024-12-31", "2024-01-01")])
    sp = spread(f)
    assert sp["fy_end"] == END and "revenue" not in sp["lines"]

def test_latest_filing_wins_restatement():
    f = facts(Assets=[row(100, END, filed="2026-02-01"), row(105, END, filed="2026-08-01")])
    assert spread(f)["lines"]["total_assets"]["value"] == 105

def test_balance_check():
    f = facts(Assets=[row(100, END)], Liabilities=[row(60, END)], StockholdersEquity=[row(40, END)],
              LiabilitiesAndStockholdersEquity=[row(100, END)])
    t = tieouts(spread(f))
    assert t["assets_equal_liab_and_equity"] and t["assets_equal_liab_plus_equity"]

def test_balance_check_fails_on_noncontrolling_interest():
    f = facts(Assets=[row(100, END)], Liabilities=[row(60, END)], StockholdersEquity=[row(30, END)])
    assert tieouts(spread(f))["assets_equal_liab_plus_equity"] is False

def test_untestable_is_none():
    assert tieouts(spread(facts(Assets=[row(100, END)])))["gross_profit_equals_rev_less_cogs"] is None

def test_debt_basis_and_ratios():
    f = facts(Assets=[row(500, END)], LongTermDebtNoncurrent=[row(300, END)], LongTermDebtCurrent=[row(100, END)],
              OperatingIncomeLoss=[row(80, END, START)], DepreciationDepletionAndAmortization=[row(20, END, START)],
              InterestExpense=[row(25, END, START)], AssetsCurrent=[row(90, END)], LiabilitiesCurrent=[row(100, END)],
              PaymentsToAcquirePropertyPlantAndEquipment=[row(10, END, START)])
    sp = spread(f)
    assert total_debt(sp) == (400, "noncurrent+current")
    r = ratios(sp)
    assert r["ebitda"] == 100 and r["debt_to_ebitda"] == 4.0 and r["interest_coverage"] == 4.0
    assert abs(r["current_ratio"] - 0.9) < 1e-9 and r["fccr_proxy"] == 3.6
    assert covenant_breaches(r) == ["debt_to_ebitda", "current_ratio"]

def test_negative_ebitda_not_a_leverage_ratio():
    f = facts(Assets=[row(500, END)], OperatingIncomeLoss=[row(-5, END, START)],
              DepreciationDepletionAndAmortization=[row(2, END, START)])
    assert ratios(spread(f))["debt_to_ebitda"] is None

def test_close():
    assert close(100, 100.5) and not close(100, 110)

def test_cash_flow_tie_uses_fx_effect():
    f = facts(Assets=[row(1, END)], NetCashProvidedByUsedInOperatingActivities=[row(100, END, START)],
              NetCashProvidedByUsedInInvestingActivities=[row(-50, END, START)],
              NetCashProvidedByUsedInFinancingActivities=[row(-20, END, START)],
              EffectOfExchangeRateOnCashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents=[row(-5, END, START)],
              CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalentsPeriodIncreaseDecreaseIncludingExchangeRateEffect=[row(25, END, START)])
    assert tieouts(spread(f))["cash_flow_sums_to_cash_change"] is True
