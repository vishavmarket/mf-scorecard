"""Applies the 8 research rules to every category and writes data/results.json."""
import json, pathlib, re, sqlite3, sys
import numpy as np, pandas as pd

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import config as C

DATA = ROOT / "data"

# ---------------------------------------------------------------- universe
CATS = [(r"large & mid", "Large & Mid Cap"), (r"large cap", "Large Cap"), (r"mid cap", "Mid Cap"),
        (r"small cap", "Small Cap"), (r"multi cap", "Multi Cap"), (r"flexi cap", "Flexi Cap"),
        (r"focused", "Focused"), (r"value|contra", "Value & Contra"), (r"dividend yield", "Dividend Yield"),
        (r"elss", "ELSS (Tax Saver)"), (r"sectoral|thematic", "THEME"),
        (r"aggressive hybrid", "Aggressive Hybrid"), (r"balanced hybrid", "Balanced Hybrid"),
        (r"balanced advantage|dynamic asset", "Balanced Advantage"), (r"multi asset", "Multi Asset Allocation"),
        (r"equity savings", "Equity Savings"), (r"conservative hybrid", "Conservative Hybrid")]
THEMES = [(r"\bus\b|u\.s\.|global|international|world|nasdaq|china|japan|europe|asia|overseas|taiwan", "International"),
          (r"bank|financial|bfsi", "Banking & Financial Services"),
          (r"pharma|health", "Pharma & Healthcare"),
          (r"tech|digital|teck", "Technology"),
          (r"\bpsu\b", "PSU"),
          (r"infra|t\.i\.g\.e\.r|build india|power", "Infrastructure"),
          (r"consum|fmcg", "Consumption"),
          (r"manufactur|auto|transport|mobility", "Manufacturing & Auto"),
          (r"energy|resources|commodit", "Energy & Resources"),
          (r"\besg\b|responsible", "ESG"),
          (r"\bmnc\b", "MNC"),
          (r"business cycle|special|opportunit", "Business Cycle & Special Situations"),
          (r"quantitative|quant fund|quant model|quant equity", "Quant Strategy")]
NOT_GROWTH = r"idcw|idwc|dividend(?! yield)|bonus|payout|reinvest|income distribution|annual|monthly|quarterly|half yearly|weekly|daily"


def classify(cat, name):
    cat, name = str(cat).lower(), re.sub(r"bank of india", "boi", name.lower())
    if not re.search(r"equity scheme|elss|hybrid scheme", cat):
        return None, None
    for pat, label in CATS:
        if re.search(pat, cat):
            if label != "THEME":
                return label, "Hybrid" if "hybrid scheme" in cat else "Equity"
            for tp, tl in THEMES:
                if re.search(tp, name):
                    return "Theme: " + tl, "Thematic"
            return "Theme: Other", "Thematic"
    return None, None


# Funds whose scheme list still carries an old name (current names from the expense-ratio disclosure)
RENAMED = {
    "CANARA ROBECO EQUITY HYBRID FUND": "Canara Robeco Aggressive Hybrid Fund",
    "DSP Regular Savings Fund": "DSP Conservative Hybrid Fund",
    "HDFC Hybrid Equity Fund": "HDFC Aggressive Hybrid Fund",
    "HDFC Hybrid Debt Fund": "HDFC Conservative Hybrid Fund",
    "HDFC Multi-Asset Fund": "HDFC Multi Asset Allocation Fund",
    "SBI EQUITY HYBRID FUND": "SBI Aggressive Hybrid Fund",
    "Kotak Debt Hybrid": "Kotak Conservative Hybrid Fund",
    "ICICI Prudential Equity & Debt Fund": "ICICI Prudential Aggressive Hybrid Fund",
    "ICICI Prudential Multi-Asset Fund": "ICICI Prudential Multi Asset Allocation Fund",
    "Aditya Birla Sun Life Equity Hybrid'95 Fund": "Aditya Birla Sun Life Aggressive Hybrid Fund",
    "ICICI Prudential Regular Savings Fund": "ICICI Prudential Conservative Hybrid Fund",
    "Aditya Birla Sun Life Regular Savings Fund": "Aditya Birla Sun Life Conservative Hybrid Fund",
    "ICICI Prudential Focused Equity Fund": "ICICI Prudential Focused Fund",
    "ICICI Prudential Dividend Yield Equity Fund": "ICICI Prudential Dividend Yield Fund",
    "Tata ELSS Fund": "Tata ELSS - Tax Saver Fund",
    "BANK OF INDIA MID & SMALL CAP EQUITY & DEBT FUND": "Bank of India Aggressive Hybrid Fund",
    "ICICI Prudential Pharma Healthcare and Diagnostics (P.H.D) Fund": "ICICI Prudential Healthcare Fund",
    "Baroda BNP Paribas Multi Asset Fund": "Baroda BNP Paribas Multi Asset Allocation Fund",
    "WhiteOak Capital Pharma and Heathcare Fund": "WhiteOak Capital Pharma and Healthcare Fund",
    "Canara Robeco Banking and Financials Services Fund": "Canara Robeco Banking and Financial Services Fund",
}


def short_name(n):
    n = re.sub(r"\((?:formerly|erstwhile)[^)]*\)?", "", n, flags=re.I)
    n = re.split(r"\s*[-–(]+\s*(?:direct|growth)\b|\s+direct\b|\s+growth(?=\s*(?:option|plan|-|$))", n, flags=re.I)[0]
    return re.sub(r"\s+", " ", n).strip(" -–(")


KEEP_CAPS = {"SBI", "HDFC", "ICICI", "DSP", "UTI", "ITI", "LIC", "MF", "JM", "HSBC", "PGIM", "MNC", "ESG",
             "ELSS", "PSU", "BFSI", "BNP", "US", "COMMA", "NJ", "ONE", "IPO"}


def tidy(n):
    """Turn ALL-CAPS words in scheme names into normal capitals."""
    return " ".join(w.capitalize() if w.isupper() and w.isalpha() and len(w) > 1 and w not in KEEP_CAPS else w for w in n.split())


def load_nav(codes):
    """Merge the two NAV histories; the database wins where both have a day."""
    marks = ",".join(str(int(c)) for c in codes)
    db = pd.read_sql(f"select scheme_code as schemeCode, date, nav from nav where scheme_code in ({marks})",
                     sqlite3.connect(DATA / "funds.db"))
    db["date"] = pd.to_datetime(db.date)
    other = pd.concat([pd.read_parquet(DATA / f"nav_part_{i}.parquet", filters=[("schemeCode", "in", list(codes))])
                       for i in range(10)])
    nav = pd.concat([db, other[["schemeCode", "date", "nav"]]], ignore_index=True)
    nav = nav[nav.nav > 0].drop_duplicates(["schemeCode", "date"], keep="first")
    return nav.sort_values(["schemeCode", "date"])


def drop_spikes(s):
    """Remove one-day data errors: a jump of more than 20% that reverses on the next print."""
    prev, nxt = s.shift(1), s.shift(-1)
    bad = ((s / prev - 1).abs() > 0.2) & ((nxt / prev - 1).abs() < 0.1)
    return s[~bad], int(bad.sum())


def last_month_end(latest):
    return (latest + pd.Timedelta(days=1)) - pd.offsets.MonthEnd(1)


class Fund:
    def __init__(self, s, as_of):
        s = s[:as_of]
        self.trade = s.index
        self.first = s.index[0]
        self.daily = s.reindex(pd.date_range(s.index[0], as_of)).ffill()

    def at(self, d):
        """NAV on date d (last published on or before d); None before launch."""
        return float(self.daily[d]) if d >= self.first and d <= self.daily.index[-1] else None

    def ret(self, a, b):
        x, y = self.at(a), self.at(b)
        return (y / x - 1) * 100 if x and y else None

    def rolling(self, years):
        t = self.trade[self.trade >= self.first + pd.DateOffset(years=years)]
        if not len(t):
            return pd.Series(dtype=float)
        start = self.daily.reindex(t - pd.DateOffset(years=years)).values
        return pd.Series(((self.daily.reindex(t).values / start) ** (1 / years) - 1) * 100, index=t)


# ---------------------------------------------------------------- rules 2-4
def band_points(position):
    """Points for a fund's position among peers (0 = worst, 100 = best), from config.POINT_BANDS."""
    position = round(position, 6)
    for lo, pts in C.POINT_BANDS:
        if position >= lo:
            return pts
    return C.POINT_BANDS[-1][1]


def period_block(funds, periods):
    """periods = [(label, start, end)]. Each period, funds with a return are ranked against each other;
    the rank gives the points. Also returns the category average (shown, not used for points)."""
    rets = {c: [f.ret(a, b) for _, a, b in periods] for c, f in funds.items()}
    avg, peers = [], []
    pts = {c: [None] * len(periods) for c in funds}
    rk = {c: [None] * len(periods) for c in funds}
    for i in range(len(periods)):
        col = pd.Series({c: r[i] for c, r in rets.items() if r[i] is not None}, dtype=float).dropna()
        n = len(col)
        peers.append(n)
        avg.append(float(col.mean()) if n else None)
        if not n:
            continue
        asc = col.rank(method="average")                       # 1 = worst; ties share the average rank
        for c in col.index:
            pts[c][i] = band_points((asc[c] - 0.5) / n * 100)
            rk[c][i] = float(n - asc[c] + 1)                   # 1 = best
    out = {}
    for c, r in rets.items():
        have = [x for x in pts[c] if x is not None]
        out[c] = {"r": r, "p": pts[c], "rk": rk[c], "score": sum(have), "n": len(have),
                  "per": sum(have) / len(have) if have else None}
    return {"labels": [p[0] for p in periods], "avg": avg, "peers": peers, "funds": out}


def windows(end):
    """Quarters, calendar years (rule 3) and quartile years (rule 4) as they stand on `end`."""
    qends = pd.date_range(end=end, periods=C.N_QUARTERS + 1, freq="QE")
    quarters = [(f"{['Mar','Jun','Sep','Dec'][b.quarter-1]}-{b.year % 100}", a, b) for a, b in zip(qends[:-1], qends[1:])]
    last_year = end.year if (end.month, end.day) == (12, 31) else end.year - 1
    years5 = [(str(y), pd.Timestamp(y - 1, 12, 31), pd.Timestamp(y, 12, 31)) for y in range(last_year - C.N_YEARS + 1, last_year + 1)]
    years10 = list(range(last_year - C.N_QUARTILE_YEARS + 1, last_year + 1))
    return quarters, years5, years10


def consistency_total(q_per, y_per, q_score):
    """Rule 5 composite (0-100) from quarterly and yearly points per period and the quartile score."""
    a, b = (q_per + 2) / 4 * 100, (y_per + 2) / 4 * 100
    return {"quarterly": a, "yearly": b, "quartile": q_score,
            "total": C.COMPOSITE["quarterly"] * a + C.COMPOSITE["yearly"] * b + C.COMPOSITE["quartile"] * q_score}


def quartile_block(funds, years, ytd_end):
    periods = [(str(y), pd.Timestamp(y - 1, 12, 31), pd.Timestamp(y, 12, 31)) for y in years]
    has_ytd = (ytd_end.month, ytd_end.day) != (12, 31)     # a December run has no part-year
    if has_ytd:
        periods.append((f"{ytd_end.year} YTD", pd.Timestamp(ytd_end.year - 1, 12, 31), ytd_end))
    n_scored = len(years)
    rets = {c: [f.ret(a, b) for _, a, b in periods] for c, f in funds.items()}
    q = {c: [None] * len(periods) for c in funds}
    pct = {c: [None] * len(periods) for c in funds}
    for i in range(len(periods)):
        col = pd.Series({c: r[i] for c, r in rets.items() if r[i] is not None}, dtype=float)
        if len(col) < 4:
            continue
        rank = col.rank(ascending=False, method="min")
        for c in col.index:
            q[c][i] = int(np.ceil(rank[c] / len(col) * 4))
            pct[c][i] = float((len(col) - rank[c]) / (len(col) - 1) * 100)
    out = {}
    for c in funds:
        have = [x for x in q[c][:n_scored] if x is not None]    # YTD is shown, not scored
        n = len(have)
        q1, q4 = have.count(1), have.count(4)
        half = sum(x <= 2 for x in have) / n if n else 0
        flags = {"q1_all10": n >= 10 and q1 == n, "q1_7": q1 >= 7, "q1_5": q1 >= 5,
                 "no_q4": n >= 5 and q4 == 0, "never_q1": q1 == 0,
                 "top_half_80": n >= 5 and half >= .8, "top_half_70": n >= 5 and half >= .7}
        w = C.QUARTILE_WEIGHTS
        got = sum(w[k] for k, v in flags.items() if v and k != "never_q1")
        got += w["never_q1"] if (n and not flags["never_q1"]) else 0
        checklist = got / sum(w.values()) * 100
        ps = [x for x in pct[c][:n_scored] if x is not None]
        avgp = float(np.mean(ps)) if ps else 0.0
        q4_marks = max(0.0, 1 - (q4 / n) / C.Q_FULL_SHARE) * 100 if n else 0.0
        q1_marks = min((q1 / n) / C.Q_FULL_SHARE, 1.0) * 100 if n else 0.0
        S = C.QUARTILE_SCORE
        score = (S["no_q4"] * q4_marks + S["q1"] * q1_marks + S["checklist"] * checklist + S["top_half"] * half * 100)
        if n and q1 == 0:
            score = max(0.0, score - C.NEVER_Q1_PENALTY)
        out[c] = {"r": rets[c], "q": q[c], "n": n, "q1": q1, "q4": q4, "half": half * 100,
                  "q4marks": q4_marks, "q1marks": q1_marks,
                  "flags": flags, "checklist": checklist, "avgpct": avgp,
                  "score": score}
    return {"labels": [p[0] for p in periods], "funds": out}


# ---------------------------------------------------------------- rules 6-7
EDGES = [-np.inf, 0, 8, 10, 12, 15, 20, np.inf]


def distribution(x):
    if not len(x):
        return None
    v = x.values
    d = [float(((v >= lo) & (v < hi)).mean() * 100) for lo, hi in zip(EDGES[:-1], EDGES[1:])]
    return {"n": int(len(v)), "buckets": d, "gt10": float((v >= 10).mean() * 100),
            "gt12": float((v >= 12).mean() * 100), "gt15": float((v >= 15).mean() * 100),
            "avg": float(v.mean()), "min": float(v.min()), "max": float(v.max())}


def rolling_block(funds, top, years):
    series = {c: funds[c].rolling(years) for c in top}
    usable = [c for c in top if len(series[c]) >= 250]       # about a year of windows
    start = max((series[c].index[0] for c in usable), default=None)
    out = {c: {"common": distribution(series[c][start:]) if c in usable else None,
               "full": distribution(series[c])} for c in top}
    picks = {k: sorted(usable, key=lambda c: (-out[c]["common"][k], -out[c]["common"]["avg"]))[:3]
             for k in ("gt10", "gt12", "gt15")}
    return {"start": start.strftime("%d %b %Y") if start is not None else None, "funds": out, "picks": picks}


# ---------------------------------------------------------------- SIP test
def xirr(dates, flows):
    """Annual return that makes the dated cash flows net to zero (bisection)."""
    t = np.array([(d - dates[0]).days / 365.0 for d in dates])
    f = np.array(flows, dtype=float)
    lo, hi = -0.99, 5.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if np.sum(f / (1 + mid) ** t) > 0:
            lo = mid
        else:
            hi = mid
    return float(mid * 100)


def sip_run(fund, end, years):
    """SIP on the first trading day of each month for `years`, valued on `end`."""
    months = [end.replace(day=1) - pd.DateOffset(months=k) for k in range(years * 12 - 1, -1, -1)]
    if fund.first > months[0]:
        return None
    days = [fund.trade[fund.trade.searchsorted(m)] for m in months]
    units = sum(C.SIP_AMOUNT / fund.at(d) for d in days)
    value = units * fund.at(end)
    invested = C.SIP_AMOUNT * len(days)
    return {"invested": invested, "value": float(value),
            "xirr": xirr(days + [end], [-C.SIP_AMOUNT] * len(days) + [value])}


def sip_table(funds, codes, end):
    """For each SIP length: every peer's result with its percentile (0-100) on XIRR."""
    out = {}
    for y in C.SIP_YEARS:
        res = {c: r for c in codes if (r := sip_run(funds[c], end, y))}
        col = pd.Series({c: r["xirr"] for c, r in res.items()}, dtype=float)
        rank, n = col.rank(), len(col)
        for c in res:
            res[c]["pct"] = float((rank[c] - 1) / (n - 1) * 100) if n > 1 else 50.0
        out[y] = {"funds": res, "avg": float(col.mean()) if n else None, "n": n}
    return out


def sip_scores(table, finalists):
    """SIP score = mean percentile over the lengths that every finalist has."""
    years = [y for y in table if all(c in table[y]["funds"] for c in finalists)]
    if not years:
        return None
    return {c: float(np.mean([table[y]["funds"][c]["pct"] for y in years])) for c in finalists}


# ---------------------------------------------------------------- rule 8
def month_returns(fund, ends):
    v = np.array([fund.at(d) if fund.at(d) else np.nan for d in ends])
    return v[1:] / v[:-1] - 1


def risk_metrics(r, b, rf):
    ex, bx = r - rf, b - rf
    sd = r.std(ddof=1) * np.sqrt(12)
    down = np.sqrt(np.mean(np.minimum(ex, 0) ** 2)) * np.sqrt(12)
    beta = np.cov(ex, bx, ddof=1)[0, 1] / bx.var(ddof=1)
    return {"alpha": float((ex.mean() - beta * bx.mean()) * 12 * 100),
            "sharpe": float(ex.mean() * 12 / sd), "sortino": float(ex.mean() * 12 / down),
            "stdev": float(sd * 100), "beta": float(beta), "r2": float(np.corrcoef(ex, bx)[0, 1] ** 2)}


LOWER_IS_BETTER = {"stdev", "beta", "ter"}


def metric_scores(table):
    """table: {code: metrics}. Percentile (0-100) of every fund against category peers."""
    df = pd.DataFrame(table).T
    out = pd.DataFrame(index=df.index)
    for k in C.FINAL_WEIGHTS:
        col = pd.to_numeric(df[k], errors="coerce")
        n = col.count()
        rank = col.rank(ascending=k not in LOWER_IS_BETTER)
        out[k] = ((rank - 1) / (n - 1) * 100) if n > 1 else 50.0
        out[k] = out[k].fillna(50.0)       # unknown value = neutral
    out["total"] = sum(out[k] * w for k, w in C.FINAL_WEIGHTS.items()) / sum(C.FINAL_WEIGHTS.values())
    return out


NICE = {"alpha": "Alpha", "sharpe": "Sharpe", "sortino": "Sortino", "stdev": "Std dev",
        "beta": "Beta", "r2": "R²", "ter": "Expense ratio"}


def rolling_scores(series, finalists, end):
    """Rolling score (0-100) per finalist as known on `end`: average share of periods at >=10, >=12
    and >=15%. Same dates as the rolling tabs (common to the top 6). None if any finalist has under
    a year of periods, so that no fund is compared with one that lacks the figure."""
    cut = {c: v[:end] for c, v in series.items()}
    usable = [c for c, v in cut.items() if len(v) >= 250]
    if any(c not in usable for c in finalists):
        return None
    start = max(cut[c].index[0] for c in usable)
    return {c: float(np.mean([(cut[c][start:].values >= t).mean() * 100 for t in (10, 12, 15)])) for c in finalists}


def consistency_scores(funds, finalists, end):
    """Consistency score (rules 2-4, same formula as the top-6 composite) per finalist as known on `end`.
    Needs the same data the shortlist needs: 20 quarters and 5 calendar years. None if any finalist
    lacks it, so no fund is compared with one that has no figure."""
    quarters, years5, years10 = windows(end)
    Q, Y = period_block(funds, quarters), period_block(funds, years5)
    T = quartile_block(funds, years10, end)
    out = {}
    for c in finalists:
        if Q["funds"][c]["n"] < C.N_QUARTERS or Y["funds"][c]["n"] < C.N_YEARS:
            return None
        out[c] = consistency_total(Q["funds"][c]["per"], Y["funds"][c]["per"], T["funds"][c]["score"])["total"]
    return out


def final_totals(scores, rolls, finalists):
    """Blend risk-measure score with the other scores (consistency, rolling, SIP); unavailable parts are
    left out and the rest re-weighted."""
    out = {}
    for c in finalists:
        if c not in scores.index:
            continue
        parts = {"measures": float(scores.loc[c, "total"])}
        parts.update({k: v[c] for k, v in rolls.items() if v})
        used = sum(C.FINAL_BLEND[k] for k in parts)
        out[c] = {"parts": parts, "weights": {k: C.FINAL_BLEND[k] / used for k in parts},
                  "total": sum(v * C.FINAL_BLEND[k] for k, v in parts.items()) / used}
    return out


ROLL_NAME = {"consistency": "consistency score", "roll3": "3-year rolling score",
             "roll5": "5-year rolling score", "sip": "SIP score"}


def explain(c, k, hist, names, qret, qavg):
    """Why did fund c's rank change between quarter k-1 and k?"""
    prev, cur = hist[k - 1], hist[k]
    a, b = prev["rank"].get(c), cur["rank"].get(c)
    if a is None or b is None or a == b:
        return None
    up = b < a
    now, was = cur["blend"][c], prev["blend"][c]
    delta = {m: (cur["scores"].loc[c, m] - prev["scores"].loc[c, m]) * w / 100 * now["weights"]["measures"]
             for m, w in C.FINAL_WEIGHTS.items() if m != "ter"}
    for r in ROLL_NAME:
        if r in now["parts"] and r in was["parts"]:
            delta[r] = (now["parts"][r] - was["parts"][r]) * now["weights"][r]
    drivers = sorted(delta, key=lambda m: delta[m], reverse=up)
    drivers = [m for m in drivers if (delta[m] > 1) == up and abs(delta[m]) > 1][:2]
    parts = []
    for m in drivers:
        if m in ROLL_NAME:
            parts.append(f"{ROLL_NAME[m]} {was['parts'][m]:.0f} → {now['parts'][m]:.0f}")
            continue
        x, y = prev["metrics"][c][m], cur["metrics"][c][m]
        p, q = prev["scores"].loc[c, m], cur["scores"].loc[c, m]
        parts.append(f"{NICE[m]} now beats {q:.0f}% of peers, was {p:.0f}% (value {x:.2f} → {y:.2f})")
    if parts:
        why = ("Moved up: " if up else "Moved down: ") + "; ".join(parts)
    else:
        movers = [o for o in cur["rank"] if o != c and o in prev["rank"]
                  and ((prev["rank"][o] > a) != (cur["rank"][o] > b))]
        who = ", ".join(names[o] for o in movers[:2]) or "other funds"
        why = f"Own score was broadly steady; the change comes from {who} {'weakening' if up else 'improving'}"
    added = [ROLL_NAME[r] for r in ROLL_NAME if r in now["parts"] and r not in was["parts"]]
    if added:
        why += f". The {' and '.join(added)} started counting here"
    if qret.get(c) is not None and qavg is not None:
        why += f". Return since last quarter end {qret[c]:.1f}% vs category {qavg:.1f}%"
    return why + "."


# ---------------------------------------------------------------- expense ratio
STOP = r"\b(fund|plan|scheme|the|of|and|an|open|ended|option|india)\b"


def key(n):
    n = n.lower().replace("&", " and ")
    n = re.sub(r"\(.*?\)", " ", n)
    n = re.sub(STOP, " ", n)
    return re.sub(r"[^a-z0-9]", "", n)


def ter_lookup():
    t = pd.read_csv(DATA / "ter.csv")
    return {key(r["Scheme Name"]): r["Direct Plan - Total TER (%)"] for _, r in t.iterrows()
            if r["Direct Plan - Total TER (%)"] > 0}


# ---------------------------------------------------------------- main
def main():
    meta = pd.read_csv(DATA / "schemes.csv")
    universe = {}
    for r in meta.itertuples():
        name = str(r.Scheme_NAV_Name)
        low = name.lower()
        if "direct" not in low or re.search(NOT_GROWTH, low) or "close" in str(r.Scheme_Type).lower():
            continue
        cat, group = classify(r.Scheme_Category, name)
        if cat:
            nm = short_name(name)
            universe[int(r.Scheme_Code)] = {"name": tidy(RENAMED.get(nm, nm)), "cat": cat,
                                            "group": group, "amc": r.AMC}
    wanted = set(universe) | {C.N100, C.MID150, C.SMALL250, C.N500, C.LIQUID}
    nav = load_nav(wanted)
    latest = nav.date.max()
    as_of = last_month_end(latest) if len(sys.argv) < 2 else pd.Timestamp(sys.argv[1])
    print("latest NAV", latest.date(), "| research as of", as_of.date())
    series, spikes = {}, 0
    for c, g in nav.groupby("schemeCode"):
        series[int(c)], k = drop_spikes(g.set_index("date").nav)
        spikes += k

    funds, stale = {}, []
    for c in list(universe):
        s = series.get(c)
        if s is None or s.index.max() < latest - pd.Timedelta(days=12) or s.index.min() > as_of - pd.DateOffset(months=3):
            del universe[c]
            continue
        funds[c] = Fund(s, as_of)
        if (as_of - funds[c].trade[-1]).days > 4:
            stale.append(universe[c]["name"])
    bench = {c: Fund(series[c], as_of) for c in (C.N100, C.MID150, C.SMALL250, C.N500, C.LIQUID)}
    for code, f in bench.items():
        assert (as_of - f.trade[-1]).days <= 4, f"benchmark {code} has no NAV near {as_of.date()}"
    assert len(stale) < 0.02 * len(universe), f"{len(stale)} funds lack a NAV near quarter end - check data sources"
    print("funds:", len(universe), "| one-day spikes removed:", spikes, "| stale at quarter end:", stale)

    ters = ter_lookup()
    for c, u in universe.items():
        u["ter"] = ters.get(key(u["name"]))
    print("expense ratio matched:", sum(u["ter"] is not None for u in universe.values()))

    quarters, years5, years10 = windows(as_of)
    hist_ends = list(pd.date_range(end=as_of, periods=C.HISTORY_QUARTERS, freq="QE"))
    if hist_ends[-1] != as_of:
        hist_ends.append(as_of)          # latest month, on top of the 12 quarter ends

    categories = {}
    for cat in sorted({u["cat"] for u in universe.values()}):
        codes = [c for c, u in universe.items() if u["cat"] == cat]
        fs = {c: funds[c] for c in codes}
        names = {c: universe[c]["name"] for c in codes}
        group = universe[codes[0]]["group"]
        Q = period_block(fs, quarters)
        Y = period_block(fs, years5)
        T = quartile_block(fs, years10, as_of)

        # rule 5
        full = [c for c in codes if Q["funds"][c]["n"] == C.N_QUARTERS and Y["funds"][c]["n"] == C.N_YEARS]
        old = [c for c in full if funds[c].first <= as_of - pd.DateOffset(years=C.MIN_HISTORY_YEARS)]
        relaxed = len(old) < C.TOP_N
        eligible = full if relaxed else old
        comp = {}
        for c in eligible:
            comp[c] = consistency_total(Q["funds"][c]["per"], Y["funds"][c]["per"], T["funds"][c]["score"])
        order = sorted(comp, key=lambda c: (-round(comp[c]["total"], 4), -comp[c]["yearly"], -T["funds"][c]["avgpct"]))
        top = order[:C.TOP_N]

        entry = {"group": group, "relaxed": relaxed, "count": len(codes), "eligible": len(eligible),
                 "quarterly": Q, "yearly": Y, "quartile": T, "composite": comp, "order": order, "top": top}

        if len(top) >= 3:
            R3, R5 = rolling_block(fs, top, 3), rolling_block(fs, top, 5)

            def roll_score(c):
                v = [R["funds"][c]["common"][k] for R in (R3, R5) if R["funds"][c]["common"] for k in ("gt10", "gt12", "gt15")]
                return float(np.mean(v)) if v else 0.0

            rs = {c: roll_score(c) for c in top}
            picked = {c for R in (R3, R5) for lst in R["picks"].values() for c in lst}
            finalists = sorted(top, key=lambda c: (c not in picked, -rs[c], order.index(c)))[:C.FINALISTS]

            # rule 8, today and for each of the last 12 quarter-ends
            bname, weights = C.BENCHMARKS.get(cat, C.DEFAULT_BENCHMARK)
            hist = []
            series = {n: {c: funds[c].rolling(y) for c in top} for n, y in (("roll3", 3), ("roll5", 5))}
            for end in hist_ends:
                ends = pd.date_range(end=end, periods=37, freq="ME")
                rf = month_returns(bench[C.LIQUID], ends)
                b = sum(w * month_returns(bench[code], ends) for code, w in weights.items())
                table = {}
                for c in codes:
                    if funds[c].first <= ends[0]:
                        table[c] = {**risk_metrics(month_returns(funds[c], ends), b, rf), "ter": universe[c]["ter"]}
                scores = metric_scores(table)
                rolls = {n: rolling_scores(series[n], finalists, end) for n in series}
                sips = sip_table(funds, codes, end)
                rolls["sip"] = sip_scores(sips, finalists)
                rolls["consistency"] = consistency_scores(fs, finalists, end)
                blend = final_totals(scores, rolls, finalists)
                ranked = sorted(blend, key=lambda c: -blend[c]["total"])
                hist.append({"end": end, "metrics": table, "scores": scores, "blend": blend,
                             "rank": {c: i + 1 for i, c in enumerate(ranked)}})
            H = []
            for k, h in enumerate(hist):
                end = h["end"]
                start = end - pd.offsets.QuarterEnd(1)
                qr = {c: funds[c].ret(start, end) for c in codes}
                vals = [v for v in qr.values() if v is not None]
                qavg = float(np.mean(vals)) if vals else None
                H.append({"label": end.strftime("%b-%y"),
                          "rank": h["rank"],
                          "score": {c: h["blend"][c]["total"] for c in h["rank"]},
                          "why": {c: explain(c, k, hist, names, qr, qavg) for c in h["rank"]} if k else {}})
            now = hist[-1]
            final = {c: {**now["metrics"][c], "pct": {m: float(now["scores"].loc[c, m]) for m in C.FINAL_WEIGHTS},
                         "measures": float(now["scores"].loc[c, "total"]),
                         "roll3": now["blend"][c]["parts"].get("roll3"), "roll5": now["blend"][c]["parts"].get("roll5"),
                         "sip": now["blend"][c]["parts"].get("sip"),
                         "consistency": now["blend"][c]["parts"].get("consistency"),
                         "weights": {k: v * 100 for k, v in now["blend"][c]["weights"].items()},
                         "total": now["blend"][c]["total"]} for c in finalists}
            final_order = sorted(finalists, key=lambda c: -final[c]["total"])
            sips = sip_table(funds, codes, as_of)
            sip_out = {"years": {str(y): {"avg": sips[y]["avg"], "n": sips[y]["n"],
                                          "funds": {c: sips[y]["funds"].get(c) for c in top}} for y in sips},
                       "score": {c: (float(np.mean(v)) if (v := [sips[y]["funds"][c]["pct"] for y in sips
                                                                  if c in sips[y]["funds"]]) else None) for c in top}}
            entry["sip"] = sip_out
            entry.update({"roll3": R3, "roll5": R5, "rollScore": rs, "finalists": final_order,
                          "final": final, "history": H, "benchmark": bname, "peers": len(now["metrics"])})
        categories[cat] = entry

    used = {c: {**u, "since": funds[c].first.strftime("%b %Y")} for c, u in universe.items()}
    out = {"asOf": as_of.strftime("%d %b %Y"), "latestNav": latest.strftime("%d %b %Y"),
           "funds": used, "categories": categories,
           "config": {"pointBands": C.POINT_BANDS, "qw": C.QUARTILE_WEIGHTS,
                      "qScore": C.QUARTILE_SCORE, "qFull": C.Q_FULL_SHARE, "neverQ1": C.NEVER_Q1_PENALTY, "sipAmount": C.SIP_AMOUNT, "composite": C.COMPOSITE,
                      "minYears": C.MIN_HISTORY_YEARS, "finalW": C.FINAL_WEIGHTS, "blend": C.FINAL_BLEND}}

    def clean(o):
        if isinstance(o, dict): return {str(k): clean(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)): return [clean(v) for v in o]
        if isinstance(o, (bool, np.bool_)): return bool(o)
        if isinstance(o, (float, np.floating)): return None if not np.isfinite(o) else round(float(o), 2)
        if isinstance(o, np.integer): return int(o)
        return o

    (DATA / "results.json").write_text(json.dumps(clean(out), separators=(",", ":"), ensure_ascii=False))
    for cat, e in categories.items():
        win = used[e["finalists"][0]]["name"] if e.get("finalists") else "-"
        print(f"{cat:45s} funds={e['count']:3d} eligible={e['eligible']:3d} {'(5y)' if e['relaxed'] else '    '} #1 {win}")


if __name__ == "__main__":
    main()
