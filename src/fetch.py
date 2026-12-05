"""Fetch SEC company facts for a random sample of filers. Public API, generic user agent, cached on disk."""
import json, os, random, subprocess, sys, time

UA = "research-bot admin@example.com"
RAW = os.path.join(os.path.dirname(__file__), "..", "data", "raw")

def get(url):
    # curl is used because the system Python on this Mac lacks CA certificates
    return subprocess.run(["curl", "-sf", "-m", "60", "-A", UA, url], check=True, capture_output=True).stdout

def tickers():
    d = json.loads(get("https://www.sec.gov/files/company_tickers.json"))
    return [(v["cik_str"], v["ticker"], v["title"]) for v in d.values()]

def facts(cik):
    path = os.path.join(RAW, f"{cik:010d}.json")
    if os.path.exists(path):
        return json.load(open(path))
    time.sleep(0.15)
    try:
        raw = get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json")
    except Exception as e:
        return None
    open(path, "wb").write(raw)
    return json.loads(raw)

def sample(n, seed=42):
    t = tickers()
    # one row per CIK
    seen, uniq = set(), []
    for c, tk, name in t:
        if c not in seen:
            seen.add(c); uniq.append((c, tk, name))
    random.Random(seed).shuffle(uniq)
    return uniq[:n]

if __name__ == "__main__":
    os.makedirs(RAW, exist_ok=True)
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 600
    ok = 0
    for i, (c, tk, name) in enumerate(sample(n)):
        f = facts(c)
        ok += f is not None
        if i % 50 == 0: print(i, ok, flush=True)
    print("fetched", ok, "of", n)
