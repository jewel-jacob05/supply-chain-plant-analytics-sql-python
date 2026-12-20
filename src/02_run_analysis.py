"""
Run every SQL question, add the Python analysis that SQL does not do well, draw the charts,
and write reports/results.json. Run 01_generate_data.py first.
"""
import glob
import json
import os
import sqlite3
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
# works from the project's src/ folder, or when the scripts sit in the same folder as sql/ and data/
ROOT = os.path.dirname(HERE) if os.path.basename(HERE) == "src" else HERE
con = sqlite3.connect(os.path.join(ROOT, "data", "plant.db"))
CH = os.path.join(ROOT, "reports", "charts")
TB = os.path.join(ROOT, "reports", "tables")
os.makedirs(CH, exist_ok=True); os.makedirs(TB, exist_ok=True)

# colours: validated default palette (slots 1, 2, 3) plus neutrals
BLUE, ORANGE, AQUA, GREY = "#257de0", "#f47230", "#00b894", "#9c9c9c"
INK, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": MUTED,
    "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False,
    "axes.titleweight": "bold", "axes.titlesize": 12, "axes.titlecolor": INK, "axes.titlelocation": "left",
    "figure.facecolor": "white", "axes.facecolor": "white", "savefig.dpi": 160,
})

def save(fig, name):
    fig.tight_layout()
    fig.savefig(os.path.join(CH, name), bbox_inches="tight")
    plt.close(fig)

# ---------------------------------------------------------------- run all SQL files
R = {}
if not glob.glob(os.path.join(ROOT, "sql", "*.sql")):
    raise SystemExit(f"No SQL files found in {os.path.join(ROOT, 'sql')}. Put the sql folder next to this script.")
for f in sorted(glob.glob(os.path.join(ROOT, "sql", "*.sql"))):
    key = os.path.basename(f).split("_")[0]
    df = pd.read_sql_query(open(f).read(), con)
    R[key] = df
    df.to_csv(os.path.join(TB, os.path.basename(f).replace(".sql", ".csv")), index=False)
    print("\n=====", os.path.basename(f)); print(df.to_string(index=False))

log = pd.read_sql_query("SELECT * FROM production_log", con)
wk = pd.read_sql_query("SELECT * FROM weekly_sku", con)
skus = pd.read_sql_query("SELECT * FROM skus", con).set_index("sku_id")
M = {}  # key metrics for the report

# ---------------------------------------------------------------- chart 1: bottleneck by line
st = pd.read_sql_query("SELECT * FROM stages", con)
fig, axes = plt.subplots(1, 5, figsize=(13, 3.2), sharex=True)
for ax, (lid, g) in zip(axes, st.groupby("line_id")):
    g = g.iloc[::-1]
    mn = g.rated_cases_per_min.min()
    ax.barh(g.stage, g.rated_cases_per_min, color=[ORANGE if v == mn else BLUE for v in g.rated_cases_per_min], height=0.6)
    for y, v in enumerate(g.rated_cases_per_min):
        ax.text(v + 2, y, str(v), va="center", fontsize=8, color=INK)
    ax.set_title(f"Line {lid[1]}", fontsize=10); ax.set_xlim(0, 140)
    if lid != "L1": ax.set_yticklabels([])
    ax.tick_params(axis="y", length=0)
fig.suptitle("Stage speeds (cases per minute): the slowest stage, in orange, sets each line's speed", x=0.01, ha="left",
             fontsize=12, fontweight="bold", color=INK, y=1.04)
save(fig, "01_bottleneck_by_line.png")

# ---------------------------------------------------------------- chart 2: loss waterfall (network)
net = R["q02"].query("line_id == 'Network'").iloc[0]
steps = [("Scheduled", 100.0), ("Breaks, cleaning,\nplanned maintenance", -net.planned_stops_pct),
         ("Changeovers", -net.changeover_pct), ("Unplanned\nstops", -net.unplanned_pct), ("Run time", net.run_pct)]
fig, ax = plt.subplots(figsize=(8.5, 3.8))
level = 100.0
for i, (lab, v) in enumerate(steps):
    if i == 0 or i == len(steps) - 1:
        ax.bar(i, v, color=BLUE, width=0.6); ax.text(i, v + 1.5, f"{v:.1f}%", ha="center", color=INK, fontsize=10)
    else:
        ax.bar(i, -v, bottom=level + v, color=ORANGE if "Unplanned" in lab else GREY, width=0.6)
        ax.text(i, level + 1.5, f"-{abs(v):.1f}", ha="center", color=INK, fontsize=10)
        level += v
ax.set_xticks(range(len(steps))); ax.set_xticklabels([s[0] for s in steps], fontsize=9)
ax.set_ylim(0, 112); ax.set_ylabel("% of scheduled time"); ax.yaxis.grid(True, color=GRID); ax.set_axisbelow(True)
ax.set_title("Only about 70% of scheduled time is run time (network, 26 weeks)")
save(fig, "02_loss_waterfall.png")

# ---------------------------------------------------------------- chart 3: unplanned Pareto
p = R["q03a"].iloc[::-1]
fig, ax = plt.subplots(figsize=(8.5, 3.6))
ax.barh(p.reason, p.minutes / 1000, color=[ORANGE if r == "Mechanical breakdown" else BLUE for r in p.reason], height=0.6)
for y, (m, pc, cp) in enumerate(zip(p.minutes, p.pct_of_unplanned, p.cumulative_pct)):
    ax.text(m / 1000 + 0.6, y, f"{pc:.0f}%  (cumulative {cp:.0f}%)", va="center", fontsize=9, color=INK)
ax.set_xlim(0, 75); ax.set_xlabel("Unplanned downtime, thousand minutes"); ax.tick_params(axis="y", length=0)
ax.set_title("Mechanical breakdowns and jams cause 60% of unplanned downtime")
save(fig, "03_unplanned_pareto.png")

# ---------------------------------------------------------------- chart 4: Line 3 weekly trend
wkl = log.groupby(["week", "line_id"]).agg(u=("unplanned_min", "sum"), s=("scheduled_min", "sum")).reset_index()
mech = pd.read_sql_query("""SELECT p.week, d.line_id, SUM(d.minutes) AS m FROM downtime_events d
                            JOIN production_log p ON p.log_id = d.log_id
                            WHERE d.reason = 'Mechanical breakdown' GROUP BY p.week, d.line_id""", con)
mech = mech.merge(wkl, on=["week", "line_id"]); mech["pct"] = 100 * mech.m / mech.s
l3 = mech[mech.line_id == "L3"].set_index("week").pct
oth = mech[mech.line_id != "L3"].groupby("week").apply(lambda g: 100 * g.m.sum() / g.s.sum(), include_groups=False)
fig, ax = plt.subplots(figsize=(8.5, 3.6))
oth_s = oth.rolling(3, min_periods=1).mean(); l3_s = l3.rolling(3, min_periods=1).mean()
ax.plot(oth_s.index, oth_s.values, color=BLUE, lw=2); ax.plot(l3_s.index, l3_s.values, color=ORANGE, lw=2)
ax.text(26.3, oth_s.values[-1], "Other lines", color=INK, va="center", fontsize=9)
ax.text(26.3, l3_s.values[-1], "Line 3", color=INK, va="center", fontsize=9)
ax.set_xlim(1, 31); ax.set_ylim(0, None); ax.set_xlabel("Week"); ax.set_ylabel("Breakdown minutes, % of scheduled time")
ax.yaxis.grid(True, color=GRID); ax.set_axisbelow(True)
ax.set_title("Line 3 breakdowns rise after week 13 while other lines stay flat (3-week averages)")
save(fig, "04_line3_breakdowns.png")

# ---------------------------------------------------------------- chart 5: OEE by line and by shift
o = R["q04"]; sh = R["q06"]
fig, axes = plt.subplots(1, 2, figsize=(10, 3.6), gridspec_kw={"width_ratios": [5, 3]})
ax = axes[0]; ax.bar(o.line_id, o.oee_pct, color=BLUE, width=0.6)
for x, v in zip(o.line_id, o.oee_pct): ax.text(x, v + 1, f"{v:.1f}%", ha="center", fontsize=9, color=INK)
ax.set_ylim(0, 100); ax.set_title("OEE by line"); ax.yaxis.grid(True, color=GRID); ax.set_axisbelow(True)
ax = axes[1]; ax.bar(sh["shift"], sh.oee_pct, color=[BLUE, BLUE, ORANGE], width=0.6)
for x, v in zip(sh["shift"], sh.oee_pct): ax.text(x, v + 1, f"{v:.1f}%", ha="center", fontsize=9, color=INK)
ax.set_ylim(0, 100); ax.set_title("OEE by shift"); ax.yaxis.grid(True, color=GRID); ax.set_axisbelow(True)
save(fig, "05_oee_line_shift.png")

# ---------------------------------------------------------------- capacity vs demand
rates = R["q05"]
nameplate_wk = rates.nameplate_cases_per_hr.sum() * 120
lt_wk = rates.weekly_capacity_long_term.sum()
st_wk = rates.weekly_capacity_short_term.sum()
w = wk.groupby("week").agg(demand=("demand_cases", "sum"), produced=("production_cases", "sum"),
                           inv=("ending_inventory_cases", "sum"), shipped=("shipped_cases", "sum")).reset_index()
M["capacity"] = dict(nameplate_weekly=float(nameplate_wk), long_term_weekly=float(lt_wk), short_term_weekly=float(st_wk),
                     avg_weekly_demand=float(w.demand.mean()), peak_demand=float(w.demand.max()),
                     avg_weekly_production=float(w.produced.mean()),
                     overstatement_if_nameplate_pct=float(100 * (nameplate_wk / lt_wk - 1)),
                     demand_last6_avg=float(w[w.week >= 21].demand.mean()),
                     prod_last6_avg=float(w[w.week >= 21].produced.mean()))
fig, ax = plt.subplots(figsize=(8.5, 3.8))
ax.plot(w.week, w.demand / 1e6, color=ORANGE, lw=2); ax.plot(w.week, w.produced / 1e6, color=BLUE, lw=2)
ax.axhline(st_wk / 1e6, color=GREY, lw=1.2, ls="--")
ax.text(26.3, w.demand.iloc[-1] / 1e6, "Demand", color=INK, fontsize=9, va="center")
ax.text(26.3, w.produced.iloc[-1] / 1e6 - 0.02, "Good production", color=INK, fontsize=9, va="center")
ax.text(1.2, 1.765, "Dashed line: capacity at the recent (4-week) rate", color=MUTED, fontsize=8.5)
ax.set_xlim(1, 31); ax.set_ylim(1.3, 1.8); ax.set_xlabel("Week"); ax.set_ylabel("Million cases per week")
ax.yaxis.grid(True, color=GRID); ax.set_axisbelow(True)
late = w[w.week >= 21]
n_over = int((late.demand > late.produced).sum())
M["capacity"]["weeks_demand_above_production_last6"] = n_over
ax.set_title(f"Demand beat production in {n_over} of the last 6 weeks (autumn demand)")
save(fig, "06_capacity_vs_demand.png")

# ---------------------------------------------------------------- changeover sequencing
def co_min(prev, cur):
    if prev == cur: return 0
    a, b = skus.loc[prev], skus.loc[cur]
    if a.contains_nuts != b.contains_nuts: return 110
    return 25 if a.family == b.family else 55

rows = []
for (l, w_), g in log.sort_values("log_id").groupby(["line_id", "week"]):
    seq = list(g.sku_id)
    actual = sum(co_min(a, b) for a, b in zip(seq, seq[1:]))
    best_seq = sorted(seq, key=lambda s: (skus.loc[s, "contains_nuts"], skus.loc[s, "family"], s))
    best = sum(co_min(a, b) for a, b in zip(best_seq, best_seq[1:]))
    rows.append((l, w_, actual, best))
co = pd.DataFrame(rows, columns=["line_id", "week", "actual_min", "sequenced_min"])
cl = co.groupby("line_id")[["actual_min", "sequenced_min"]].sum()
cl["saved_min"] = cl.actual_min - cl.sequenced_min
eff_cases_per_run_min = (log.groupby("line_id").cases_good.sum() / log.groupby("line_id").run_min.sum())
cl["cases_gained"] = cl.saved_min * eff_cases_per_run_min
cl.to_csv(os.path.join(TB, "q07b_changeover_sequencing.csv"))
M["changeover"] = dict(actual_min=float(cl.actual_min.sum()), sequenced_min=float(cl.sequenced_min.sum()),
                       saved_min=float(cl.saved_min.sum()), saved_pct=float(100 * cl.saved_min.sum() / cl.actual_min.sum()),
                       cases_gained_26wk=float(cl.cases_gained.sum()),
                       cases_gained_per_week=float(cl.cases_gained.sum() / 26),
                       pct_of_weekly_output=float(100 * cl.cases_gained.sum() / 26 / w.produced.mean()))
print("\nchangeover sequencing\n", cl.round(0))
fig, ax = plt.subplots(figsize=(8.5, 3.6)); x = np.arange(len(cl)); bw = 0.36
ax.bar(x - bw / 2, cl.actual_min / 60, bw, color=BLUE, label="Actual order"); ax.bar(x + bw / 2, cl.sequenced_min / 60, bw, color=ORANGE, label="Grouped by SKU and family")
ax.set_xticks(x); ax.set_xticklabels(cl.index); ax.set_ylabel("Changeover hours over 26 weeks")
ax.legend(frameon=False, loc="upper right"); ax.yaxis.grid(True, color=GRID); ax.set_axisbelow(True)
ax.set_title("Grouping each week's runs would cut changeover time by about 60%")
save(fig, "07_changeover_sequencing.png")

# ---------------------------------------------------------------- night shift gap
ns = R["q06"].set_index("shift")
night_sched_hr = log[log["shift"] == "Night"].scheduled_min.sum() / 60
gap_cases = (ns.loc["Day", "good_cases_per_scheduled_hr"] - ns.loc["Night", "good_cases_per_scheduled_hr"]) * night_sched_hr
M["night"] = dict(oee_day=float(ns.loc["Day", "oee_pct"]), oee_night=float(ns.loc["Night", "oee_pct"]),
                  gap_cases_26wk=float(gap_cases), gap_cases_per_week=float(gap_cases / 26),
                  gap_pct_of_weekly_output=float(100 * gap_cases / 26 / w.produced.mean()))

# ---------------------------------------------------------------- COGS sensitivity to OEE
conv_total = (log.merge(pd.read_sql_query("SELECT line_id, plant FROM lines", con), on="line_id")
                 .merge(pd.read_sql_query("SELECT * FROM plants", con), on="plant")
                 .assign(c=lambda d: d.scheduled_min / 60 * d.conversion_cost_per_sched_hr).c.sum())
oee_net = (log.cases_good.sum() / ((log.scheduled_min - log.planned_stop_min) * log.std_rate_cases_per_min).sum())
good_total = log.cases_good.sum()
conv_per_case = conv_total / good_total
saving_pct_point = conv_total * (1 - 1 / (1 + 0.01 / oee_net))
M["cogs"] = dict(conv_per_case=float(conv_per_case), network_oee_pct=float(100 * oee_net),
                 saving_per_oee_point_26wk=float(saving_pct_point),
                 saving_per_oee_point_annual=float(2 * saving_pct_point))
m = R["q08b"]
M["cogs"].update(jun=float(m.cogs_per_case.iloc[0]), nov=float(m.cogs_per_case.iloc[-1]),
                 materials_jun=float(m.materials_per_case.iloc[0]), materials_nov=float(m.materials_per_case.iloc[-1]),
                 conv_jun=float(m.conversion_per_case.iloc[0]), conv_nov=float(m.conversion_per_case.iloc[-1]))
fig, ax = plt.subplots(figsize=(8.5, 3.8))
ax.bar(m.month, m.materials_per_case, color=BLUE, width=0.6, label="Materials")
ax.bar(m.month, m.conversion_per_case, bottom=m.materials_per_case, color=ORANGE, width=0.6, label="Conversion (labour and overhead)")
for x, t in zip(m.month, m.cogs_per_case): ax.text(x, t + 0.25, f"${t:.2f}", ha="center", fontsize=9, color=INK)
ax.set_ylim(0, 21.5); ax.set_ylabel("USD per good case"); ax.legend(frameon=False, loc="upper left", ncol=2, fontsize=8.5)
ax.set_title("COGS per case is up 12% since June, driven by materials, not conversion")
save(fig, "08_cogs_by_month.png")

# ---------------------------------------------------------------- inventory
inv = R["q09"]
fig, ax = plt.subplots(figsize=(8.5, 3.9))
col = [ORANGE if (r.short_weeks > 0) else BLUE for r in inv.itertuples()]
ax.barh(inv.sku_name[::-1], inv.avg_days_of_supply[::-1], color=col[::-1], height=0.6)
for y, (d, fr) in enumerate(zip(inv.avg_days_of_supply[::-1], inv.fill_rate_pct[::-1])):
    ax.text(d + 0.3, y, f"{d:.1f} days   fill rate {fr:.1f}%", va="center", fontsize=8.5, color=INK)
ax.set_xlim(0, 30); ax.set_xlabel("Average days of supply"); ax.tick_params(axis="y", length=0)
ax.set_title("Orange SKUs ran short in at least one week")
save(fig, "09_inventory_days_of_supply.png")

# ---------------------------------------------------------------- forecast chart (small)
fa = R["q10"]
fig, ax = plt.subplots(figsize=(5.2, 3.4))
ax.bar(fa.week_type, fa.wmape_pct, color=[BLUE, ORANGE], width=0.55)
for x, v, b in zip(fa.week_type, fa.wmape_pct, fa.bias_pct): ax.text(x, v + 0.3, f"WMAPE {v:.1f}%\nbias {b:+.1f}%", ha="center", fontsize=9, color=INK)
ax.set_ylim(0, 19); ax.set_ylabel("WMAPE, %"); ax.set_title("Forecast error doubles in promotion weeks")
save(fig, "10_forecast_promo_vs_normal.png")

# ---------------------------------------------------------------- extra metrics
mc = R["q03c"]
l3a = mc[(mc.line_id == "L3") & (mc.period == "weeks 1-13")].iloc[0]
l3b = mc[(mc.line_id == "L3") & (mc.period == "weeks 14-26")].iloc[0]
l3_cases_per_min = float(log[log.line_id == "L3"].cases_good.sum() / log[log.line_id == "L3"].run_min.sum())
excess_min = float(l3b.minutes - l3a.minutes)
M["line3"] = dict(breakdowns_h1=int(l3a.breakdowns), breakdowns_h2=int(l3b.breakdowns),
                  minutes_h1=float(l3a.minutes), minutes_h2=float(l3b.minutes),
                  excess_minutes_h2=excess_min, excess_cases_per_week=excess_min * l3_cases_per_min / 13,
                  pct_of_weekly_output=float(100 * excess_min * l3_cases_per_min / 13 / w.produced.mean()))
M["service"] = dict(network_fill_rate_pct=float(100 * wk.shipped_cases.sum() / wk.demand_cases.sum()),
                    short_sku_weeks=int((wk.shipped_cases < wk.demand_cases).sum()),
                    total_good_cases=float(log.cases_good.sum()))

# ---------------------------------------------------------------- save key numbers
M["tables"] = {k: v.to_dict(orient="records") for k, v in R.items()}
with open(os.path.join(ROOT, "reports", "results.json"), "w") as fh:
    json.dump(M, fh, indent=2, default=float)
print("\nKEY METRICS"); print(json.dumps({k: v for k, v in M.items() if k != "tables"}, indent=2, default=float))
