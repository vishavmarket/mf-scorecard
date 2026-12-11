"""All the rules and judgement calls in one place. Change a number, re-run, done."""

# Rule 2 and 3: points come from where the fund ranks among category peers in that period.
# Position = (rank from the bottom - 0.5) / number of peers x 100, so 100 is best and 0 is worst.
# Read each pair as (position at least, points); the first pair that fits is used.
POINT_BANDS = ((80, 2), (60, 1), (40, 0), (20, -1), (0, -2))

N_QUARTERS = 20
N_YEARS = 5
N_QUARTILE_YEARS = 10

# Rule 4: weight of each yes/no question. (5) scores when the answer is NO.
QUARTILE_WEIGHTS = {"q1_all10": 4, "q1_7": 3, "q1_5": 2, "no_q4": 3,
                    "never_q1": 1, "top_half_80": 3, "top_half_70": 2}
# Quartile score: avoiding Q4 counts most, then how often the fund reaches Q1 (shares add to 1)
QUARTILE_SCORE = {"no_q4": 0.35, "q1": 0.30, "checklist": 0.25, "top_half": 0.10}
Q_FULL_SHARE = 0.5          # Q1 in half the years = full Q1 marks; Q4 in half the years = zero Q4 marks
NEVER_Q1_PENALTY = 10       # extra points off a fund that has never been in Q1

# SIP test on the top 6 (and on all peers, to rate them)
SIP_AMOUNT = 3000
SIP_YEARS = (3, 5)

# Rule 5: composite used to pick the top 6
COMPOSITE = {"quarterly": 0.35, "yearly": 0.35, "quartile": 0.30}
MIN_HISTORY_YEARS = 7             # for the top-6 shortlist (so 5Y rolling means something)
FALLBACK_HISTORY_YEARS = 5        # used only if fewer than 6 funds have 7 years
TOP_N = 6
FINALISTS = 5

# Rule 8: weights (percent). Morningstar / ET Money are typed in on the website.
FINAL_WEIGHTS = {"alpha": 25, "sharpe": 20, "sortino": 20, "stdev": 10,
                 "beta": 5, "r2": 5, "ter": 15}
# Final score = risk measures + consistency (rules 2-4) + 3-year rolling + 5-year rolling + SIP test (shares add to 1)
FINAL_BLEND = {"measures": 0.40, "consistency": 0.30, "roll3": 0.10, "roll5": 0.10, "sip": 0.10}
HISTORY_QUARTERS = 12

# Benchmarks: index funds stand in for total-return indices (AMFI scheme codes)
N100, MID150, SMALL250, N500, LIQUID = 147666, 147622, 147623, 147625, 119091
BENCHMARKS = {
    "Large Cap": ("Nifty 100", {N100: 1}),
    "Large & Mid Cap": ("50% Nifty 100 + 50% Midcap 150", {N100: .5, MID150: .5}),
    "Mid Cap": ("Nifty Midcap 150", {MID150: 1}),
    "Small Cap": ("Nifty Smallcap 250", {SMALL250: 1}),
    "Aggressive Hybrid": ("65% Nifty 500 + 35% liquid", {N500: .65, LIQUID: .35}),
    "Balanced Hybrid": ("50% Nifty 500 + 50% liquid", {N500: .5, LIQUID: .5}),
    "Balanced Advantage": ("50% Nifty 500 + 50% liquid", {N500: .5, LIQUID: .5}),
    "Multi Asset Allocation": ("65% Nifty 500 + 35% liquid", {N500: .65, LIQUID: .35}),
    "Equity Savings": ("35% Nifty 500 + 65% liquid", {N500: .35, LIQUID: .65}),
    "Conservative Hybrid": ("25% Nifty 500 + 75% liquid", {N500: .25, LIQUID: .75}),
}
DEFAULT_BENCHMARK = ("Nifty 500", {N500: 1})
