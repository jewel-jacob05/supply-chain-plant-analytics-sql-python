"""
Generate SIMULATED plant data for a two-plant cereal network and load it into SQLite.

All data is synthetic. It is created with a fixed random seed so results are
reproducible. Some realistic issues are deliberately built in (a deteriorating
filler on one line, a weaker night shift, scattered changeovers, over-forecasting in
promotion weeks) so the analysis has something to find. None of it is real company data.
"""
import os
import sqlite3
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
# works from the project's src/ folder, or when the scripts sit in the same folder as sql/ and data/
ROOT = os.path.dirname(HERE) if os.path.basename(HERE) == "src" else HERE
DATA = os.path.join(ROOT, "data")
os.makedirs(DATA, exist_ok=True)

rng = np.random.default_rng(2026)

START = pd.Timestamp("2026-06-01")          # a Monday
WEEKS = 26
SHIFTS = ["Day", "Evening", "Night"]
SHIFT_MIN = 480
DAYS_PER_WEEK = 5                           # Mon-Fri, 3 shifts a day = 15 shifts a week

# ---------------------------------------------------------------- reference tables
lines = pd.DataFrame([
    ("L1", "Plant A", "Line 1"), ("L2", "Plant A", "Line 2"), ("L3", "Plant A", "Line 3"),
    ("L4", "Plant B", "Line 4"), ("L5", "Plant B", "Line 5"),
], columns=["line_id", "plant", "line_name"])

plants = pd.DataFrame([
    ("Plant A", 4200.0),     # conversion cost (labour + overhead) per scheduled hour, USD
    ("Plant B", 3700.0),
], columns=["plant", "conversion_cost_per_sched_hr"])

# stage rated speeds, cases per minute
stage_rows = {
    "L1": [110, 95, 78, 70, 120],
    "L2": [105, 100, 72, 85, 115],
    "L3": [112, 96, 68, 88, 118],
    "L4": [100, 92, 82, 76, 110],
    "L5": [98, 90, 70, 79, 108],
}
stage_names = ["Mixing and cooking", "Forming and toasting", "Filling", "Packing", "Palletising"]
stages = pd.DataFrame([(l, s, r) for l, rs in stage_rows.items() for s, r in zip(stage_names, rs)],
                      columns=["line_id", "stage", "rated_cases_per_min"])

skus = pd.DataFrame([
    # sku, name, family, contains_nuts, rate_mult, materials $/case, price $/case, base weight
    ("S01", "Honey Oats",        "Oats",    0, 1.00, 14.2, 27.0, 14),
    ("S02", "Cinnamon Crunch",   "Corn",    0, 0.98, 13.5, 26.0, 13),
    ("S03", "Choco Puffs",       "Corn",    0, 0.95, 15.0, 28.0, 11),
    ("S04", "Plain Corn Flakes", "Corn",    0, 1.05, 11.0, 21.0, 16),
    ("S05", "Rice Crisps",       "Rice",    0, 1.02, 11.8, 22.0,  8),
    ("S06", "Multigrain Clusters","Oats",   0, 0.92, 15.5, 29.0,  7),
    ("S07", "Almond Granola",    "Granola", 1, 0.85, 19.5, 36.0,  6),
    ("S08", "Berry Granola",     "Granola", 1, 0.85, 18.0, 34.0,  5),
    ("S09", "Oat Bran Flakes",   "Oats",    0, 1.00, 12.8, 24.0,  9),
    ("S10", "Honey Rice Pops",   "Rice",    0, 1.00, 12.5, 23.0,  6),
], columns=["sku_id", "sku_name", "family", "contains_nuts", "rate_mult",
            "materials_cost_per_case", "price_per_case", "base_weight"])

eligibility = {
    "S01": ["L1", "L2", "L4"], "S02": ["L1", "L3", "L5"], "S03": ["L2", "L3", "L5"],
    "S04": ["L1", "L2", "L3", "L4", "L5"], "S05": ["L4", "L5"], "S06": ["L1", "L4"],
    "S07": ["L2", "L5"], "S08": ["L2", "L5"], "S09": ["L1", "L4"], "S10": ["L3", "L5"],
}
elig = pd.DataFrame([(s, l) for s, ls in eligibility.items() for l in ls], columns=["sku_id", "line_id"])

bott_rate = stages.groupby("line_id")["rated_cases_per_min"].min().to_dict()
sku_idx = skus.set_index("sku_id")

# changeover minutes (deterministic so the analysis can recompute them exactly)
def changeover_min(prev_sku, sku):
    if prev_sku is None or prev_sku == sku:
        return 0
    a, b = sku_idx.loc[prev_sku], sku_idx.loc[sku]
    if a.contains_nuts != b.contains_nuts:
        return 110                      # allergen clean-down
    if a.family == b.family:
        return 25                       # same family
    return 55                           # different family

# ---------------------------------------------------------------- demand and forecast shape
weeks = pd.DataFrame({"week": range(1, WEEKS + 1)})
weeks["week_start"] = [START + pd.Timedelta(weeks=int(w) - 1) for w in weeks["week"]]
season = np.where(weeks["week"] >= 21, 1.08, 1.0)        # slightly higher autumn demand

# two promotion weeks per SKU
promo = {}
for s in skus.sku_id:
    pw = rng.choice(np.arange(3, WEEKS - 1), size=2, replace=False)
    promo[s] = set(int(x) for x in pw)

shape_rows = []
for s in skus.sku_id:
    w_ = float(sku_idx.loc[s, "base_weight"])
    for w in range(1, WEEKS + 1):
        is_p = w in promo[s]
        true_lift = 1.30 if is_p else 1.0
        fc_lift = 1.50 if is_p else 1.0                   # planners over-forecast the lift
        d0 = w_ * season[w - 1] * true_lift * rng.normal(1, 0.06)
        f0 = w_ * season[w - 1] * fc_lift * rng.normal(1, 0.05)
        shape_rows.append((s, w, int(is_p), d0, f0))
shape = pd.DataFrame(shape_rows, columns=["sku_id", "week", "promo_flag", "d0", "f0"])

# ---------------------------------------------------------------- production schedule and log
def unplanned_events(line, shift, week):
    """Return list of (reason, minutes) for one line-shift."""
    night = 1.35 if shift == "Night" else 1.0
    base = {
        "Mechanical breakdown": 0.55, "Product jam or blockage": 0.9,
        "Packaging material shortage": 0.25, "Quality hold": 0.25,
        "Staffing shortage": 0.2, "Utilities or power": 0.08,
    }
    mean_min = {
        "Mechanical breakdown": 38, "Product jam or blockage": 11,
        "Packaging material shortage": 26, "Quality hold": 30,
        "Staffing shortage": 20, "Utilities or power": 18,
    }
    ev = []
    for reason, lam in base.items():
        m = night
        if reason == "Staffing shortage" and shift == "Night":
            m = 2.2
        if reason == "Mechanical breakdown" and line == "L3" and week > 13:
            m = night * (1.0 + 1.3 * (week - 13) / 13)      # filler on Line 3 deteriorates
        if reason == "Packaging material shortage" and line in ("L4", "L5"):
            m = night * 2.0                                   # weaker supplier at Plant B
        k = rng.poisson(lam * m)
        for _ in range(k):
            ev.append((reason, max(3, int(rng.exponential(mean_min[reason])))))
    return ev

perf_base = {"Day": 0.93, "Evening": 0.91, "Night": 0.87}
log_rows, event_rows = [], []
log_id = 0
event_id = 0
prev_sku = {l: None for l in lines.line_id}

f_share = shape.pivot(index="week", columns="sku_id", values="f0")
for w in range(1, WEEKS + 1):
    ws = START + pd.Timedelta(weeks=w - 1)
    for l in lines.line_id:
        elig_s = [s for s in skus.sku_id if l in eligibility[s]]
        weights = np.array([f_share.loc[w, s] / len(eligibility[s]) for s in elig_s])
        probs = weights / weights.sum()
        counts = rng.multinomial(DAYS_PER_WEEK * 3, probs)
        # planners schedule in runs of 1-3 shifts and interleave them (poor sequencing)
        runs = []
        for s, c in zip(elig_s, counts):
            left = int(c)
            while left > 0:
                r = int(min(left, rng.integers(1, 4)))
                runs.append((s, r)); left -= r
        order = rng.permutation(len(runs))
        seq = [s for i in order for s, r in [runs[i]] for _ in range(r)]
        for idx, s in enumerate(seq):
            day = idx // 3
            shift = SHIFTS[idx % 3]
            date = ws + pd.Timedelta(days=day)
            log_id += 1
            planned_stop = 0
            events = []
            events.append(("Planned stop", "Breaks and meetings", 30))
            events.append(("Planned stop", "Cleaning and sanitation", 20))
            if rng.random() < 0.08:
                events.append(("Planned stop", "Planned maintenance", 60))
            co = changeover_min(prev_sku[l], s)
            if co:
                kind = ("Allergen changeover" if co == 110 else
                        "Cross-family changeover" if co == 55 else "Same-family changeover")
                events.append(("Changeover", kind, co))
            prev_sku[l] = s
            for reason, mins in unplanned_events(l, shift, w):
                events.append(("Unplanned stop", reason, mins))
            # cap total losses
            tot = sum(e[2] for e in events)
            if tot > 400:
                scale = 400 / tot
                events = [(c, r, max(1, int(m * scale))) if c == "Unplanned stop" else (c, r, m)
                          for c, r, m in events]
            sums = {"Planned stop": 0, "Changeover": 0, "Unplanned stop": 0}
            for c, r, m in events:
                event_id += 1
                sums[c] += m
                event_rows.append((event_id, log_id, date.date().isoformat(), shift, l, c, r, m))
            run_min = SHIFT_MIN - sum(sums.values())
            std_rate = bott_rate[l] * float(sku_idx.loc[s, "rate_mult"])
            perf = perf_base[shift] + rng.normal(0, 0.02)
            if l == "L3" and w > 13:
                perf -= 0.02
            produced = run_min * std_rate * perf
            scrap = 0.012 + (0.015 if co else 0) + (0.003 if shift == "Night" else 0)
            scrap += 0.008 if sku_idx.loc[s, "contains_nuts"] else 0
            scrap = max(0.004, scrap + rng.normal(0, 0.003))
            good = produced * (1 - scrap)
            log_rows.append((log_id, date.date().isoformat(), w, shift, l, s, SHIFT_MIN,
                             sums["Planned stop"], sums["Changeover"], sums["Unplanned stop"],
                             run_min, round(std_rate, 2), round(produced), round(good)))

log = pd.DataFrame(log_rows, columns=[
    "log_id", "date", "week", "shift", "line_id", "sku_id", "scheduled_min",
    "planned_stop_min", "changeover_min", "unplanned_min", "run_min",
    "std_rate_cases_per_min", "cases_produced", "cases_good"])
events = pd.DataFrame(event_rows, columns=[
    "event_id", "log_id", "date", "shift", "line_id", "category", "reason", "minutes"])

# ---------------------------------------------------------------- demand, forecast, inventory
prod_sku_total = log.groupby("sku_id")["cases_good"].sum()
shape["scale"] = shape["sku_id"].map(lambda s: 0.97 * prod_sku_total[s] / shape.loc[shape.sku_id == s, "d0"].sum())
shape["demand_cases"] = (shape["d0"] * shape["scale"]).round()
shape["forecast_cases"] = (shape["f0"] * shape["scale"]).round()
prod_week = log.groupby(["week", "sku_id"])["cases_good"].sum().rename("production_cases").reset_index()
dem = shape.merge(prod_week, on=["week", "sku_id"], how="left").fillna({"production_cases": 0})
dem["week_start"] = dem["week"].map(lambda w: (START + pd.Timedelta(weeks=int(w) - 1)).date().isoformat())

inv_rows = []
for s, g in dem.sort_values("week").groupby("sku_id"):
    inv = g["demand_cases"].iloc[:4].mean() * 1.2           # opening stock about 1.2 weeks
    for _, r in g.iterrows():
        avail = inv + r.production_cases
        shipped = min(r.demand_cases, avail)
        inv = avail - shipped
        inv_rows.append((s, int(r.week), r.week_start, int(r.promo_flag), int(r.forecast_cases),
                         int(r.demand_cases), int(r.production_cases), int(shipped), int(round(inv))))
weekly = pd.DataFrame(inv_rows, columns=[
    "sku_id", "week", "week_start", "promo_flag", "forecast_cases", "demand_cases",
    "production_cases", "shipped_cases", "ending_inventory_cases"])

price_index = pd.DataFrame({
    "month": ["2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11"],
    "materials_price_index": [1.00, 1.01, 1.03, 1.06, 1.09, 1.12]})

# ---------------------------------------------------------------- save
tables = {"plants": plants, "lines": lines, "stages": stages, "skus": skus, "sku_line_eligibility": elig,
          "production_log": log, "downtime_events": events, "weekly_sku": weekly,
          "materials_price_index": price_index}
db_path = os.path.join(DATA, "plant.db")
if os.path.exists(db_path):
    os.remove(db_path)
con = sqlite3.connect(db_path)
for name, df in tables.items():
    df.to_csv(os.path.join(DATA, f"{name}.csv"), index=False)
    df.to_sql(name, con, index=False)
con.close()
print("rows:", {k: len(v) for k, v in tables.items()})
