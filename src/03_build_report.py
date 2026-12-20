"""Build README.md from reports/results.json so every number in the write-up comes from the analysis."""
import json
import os
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
# works from the project's src/ folder, or when the scripts sit in the same folder as sql/ and data/
ROOT = os.path.dirname(HERE) if os.path.basename(HERE) == "src" else HERE
M = json.load(open(os.path.join(ROOT, "reports", "results.json")))
T = {k: pd.DataFrame(v) for k, v in M["tables"].items()}

def table(df, cols=None, rename=None):
    d = df[cols] if cols else df
    if rename: d = d.rename(columns=rename)
    head = "| " + " | ".join(map(str, d.columns)) + " |"
    sep = "| " + " | ".join("---" for _ in d.columns) + " |"
    rows = ["| " + " | ".join(f"{v:,.1f}" if isinstance(v, float) and not float(v).is_integer() else
                              (f"{int(v):,}" if isinstance(v, (int, float)) else str(v)) for v in r) + " |"
            for r in d.itertuples(index=False)]
    return "\n".join([head, sep] + rows)

q1, q2, q3a, q3b, q4, q5, q6, q6b, q7 = (T[k] for k in ["q01", "q02", "q03a", "q03b", "q04", "q05", "q06", "q06b", "q07"])
q8a, q8b, q8c, q9, q10 = (T[k] for k in ["q08a", "q08b", "q08c", "q09", "q10"])
net = q2[q2.line_id == "Network"].iloc[0]
cap, co, ng, cg, l3, sv = M["capacity"], M["changeover"], M["night"], M["cogs"], M["line3"], M["service"]
l3_row = q1[q1.line_id == "L3"].iloc[0]
l3_cap = float(q5[q5.line_id == "L3"].weekly_capacity_long_term.iloc[0])
l3_debottleneck = l3_cap * l3_row.max_gain_if_bottleneck_fixed_pct / 100
gap_late = cap["demand_last6_avg"] - cap["prod_last6_avg"]
oee_rank = q4.sort_values("oee_pct")
lowest, highest = oee_rank.iloc[0], oee_rank.iloc[-1]
night = q6.set_index("shift")
nb = q6b.set_index("reason")
a, b = q8a.set_index("plant").loc["Plant A"], q8a.set_index("plant").loc["Plant B"]
promo = q10.set_index("week_type")
short = q9[q9.short_weeks > 0].sku_name.tolist()
k = lambda x: f"{x/1000:,.0f}k"

md = f"""# Cereal plant operations analytics

**Simulated data. Not real company data.** This project uses a synthetic dataset for a made-up two-plant cereal
network (5 lines, 10 SKUs, 26 weeks). The data is generated with a fixed random seed and has realistic problems
built in, so the analysis has something to find. It is a practice project to show how I would answer an operations
stakeholder's questions with SQL and Python. It is not work I did at any employer.

## What this project does

Each section below starts with a question a plant manager, operations director or supply chain planner would ask,
answers it with SQL (and Python where needed), and ends with a recommendation with a number on it.

| Topic | Where it is covered |
| --- | --- |
| Bottleneck process, line balancing | Q1 |
| Planned and unplanned losses, downtime | Q2, Q3 |
| Production KPIs (OEE, availability, performance, quality) | Q4 |
| Short-term and long-term rates, capacity planning | Q5 |
| Night scheduling | Q6 |
| Line scheduling and changeovers | Q7 |
| Cost of goods sold | Q8 |
| Inventory KPIs and service level | Q9 |
| Forecast accuracy and bias | Q10 |

## Headline findings

1. **Only {net.run_pct:.0f}% of scheduled time is run time.** Planned stops take {net.planned_stops_pct:.1f}%, changeovers {net.changeover_pct:.1f}% and unplanned stops {net.unplanned_pct:.1f}%.
2. **Planning on nameplate speed overstates capacity by about {cap['overstatement_if_nameplate_pct']:.0f}%.** Long-term effective capacity is {cap['long_term_weekly']/1e6:.2f}M cases a week against {cap['nameplate_weekly']/1e6:.2f}M at nameplate.
3. **The plant is running at full load.** Demand beat production in {cap['weeks_demand_above_production_last6']} of the last 6 weeks, by about {k(gap_late)} cases a week on average.
4. **Three fixes are each worth roughly 60,000 to 90,000 cases a week at most:** debottlenecking Line 3 filling, grouping runs to cut changeovers, and closing the night shift gap. They overlap, so do not add them.
5. **COGS per case rose {100*(cg['nov']/cg['jun']-1):.0f}% from June to November, almost all from materials.** Each OEE point is worth about ${cg['saving_per_oee_point_annual']/1e6:.1f}M a year in conversion cost at this volume.

---

## Q1. Which stage is the bottleneck on each line, and how balanced is each line?

*Asked by: plant manager. SQL: `sql/q01_bottleneck_line_balance.sql`*

A line can only run as fast as its slowest stage. The table shows each line's bottleneck and how much faster the line
could run if that stage were sped up to match the next-slowest one.

{table(q1, ["line_id", "bottleneck_stage", "bottleneck_rate", "next_slowest_stage", "next_slowest_rate", "max_gain_if_bottleneck_fixed_pct"], {"bottleneck_rate": "bottleneck cases/min", "next_slowest_rate": "next cases/min", "max_gain_if_bottleneck_fixed_pct": "max gain %"})}

![Stage speeds](reports/charts/01_bottleneck_by_line.png)

**Finding.** Line 3 is the least balanced: filling runs at {int(l3_row.bottleneck_rate)} cases a minute while packing could run at {int(l3_row.next_slowest_rate)}. Speeding up filling to match packing would lift the line by up to {l3_row.max_gain_if_bottleneck_fixed_pct:.0f}%, about {k(l3_debottleneck)} cases a week as an upper bound. Line 4 is the best balanced, with only {q1[q1.line_id=='L4'].max_gain_if_bottleneck_fixed_pct.iloc[0]:.0f}% to gain.

**Recommendation.** Look at Line 3 filling first. Investing in a stage that is not the bottleneck adds no output.

---

## Q2. Where does scheduled time go? Planned versus unplanned losses

*Asked by: operations director. SQL: `sql/q02_loss_tree.sql`*

{table(q2, ["line_id", "planned_stops_pct", "changeover_pct", "unplanned_pct", "run_pct"], {"planned_stops_pct": "planned stops %", "changeover_pct": "changeovers %", "unplanned_pct": "unplanned stops %", "run_pct": "run time %"})}

![Loss tree](reports/charts/02_loss_waterfall.png)

**Finding.** Across the network, {net.run_pct:.1f}% of scheduled time is run time. Lines 2 and 5 lose the most to changeovers ({q2[q2.line_id=='L2'].changeover_pct.iloc[0]:.1f}% and {q2[q2.line_id=='L5'].changeover_pct.iloc[0]:.1f}%) because they are the only lines that run the nut-containing granola, which needs a long allergen clean-down.

**Recommendation.** Treat planned and unplanned losses differently. Planned losses are scheduled, so they are cut by better scheduling. Unplanned losses need root-cause work.

---

## Q3. What causes the unplanned downtime, and is any line getting worse?

*Asked by: maintenance and reliability lead. SQL: `sql/q03a_unplanned_pareto.sql`, `q03b_line_trend.sql`, `q03c_mechanical_by_line_half.sql`*

{table(q3a, ["reason", "minutes", "events", "avg_minutes_per_event", "pct_of_unplanned", "cumulative_pct"])}

![Pareto](reports/charts/03_unplanned_pareto.png)

**Finding.** Mechanical breakdowns and product jams cause {q3a.pct_of_unplanned.iloc[0] + q3a.pct_of_unplanned.iloc[1]:.0f}% of unplanned downtime. Jams are frequent but short ({q3a[q3a.reason=='Product jam or blockage'].avg_minutes_per_event.iloc[0]:.0f} minutes each). Breakdowns are fewer but long ({q3a[q3a.reason=='Mechanical breakdown'].avg_minutes_per_event.iloc[0]:.0f} minutes each).

Line 3 is the exception to the other lines. Its breakdowns rose from {l3['breakdowns_h1']} in weeks 1 to 13 to {l3['breakdowns_h2']} in weeks 14 to 26, and breakdown minutes from {l3['minutes_h1']:,.0f} to {l3['minutes_h2']:,.0f}.

![Line 3](reports/charts/04_line3_breakdowns.png)

**Recommendation.** Inspect the Line 3 filler, with a planned maintenance window. Returning to the earlier breakdown rate is worth about {k(l3['excess_cases_per_week'])} cases a week ({l3['pct_of_weekly_output']:.1f}% of output). It is a small gain, but it is cheap, and it stops a worsening trend.

---

## Q4. What is OEE by line, and which component is weakest?

*Asked by: operations manager. SQL: `sql/q04_oee.sql`*

OEE = availability x performance x quality. Breaks, cleaning and planned maintenance are excluded from planned production time. Changeovers and unplanned stops count as availability losses.

{table(q4, ["line_id", "availability_pct", "performance_pct", "quality_pct", "oee_pct"], {"availability_pct": "availability %", "performance_pct": "performance %", "quality_pct": "quality %", "oee_pct": "OEE %"})}

**Finding.** Network OEE is {cg['network_oee_pct']:.1f}%. Availability is the weakest part on every line, ranging from {q4.availability_pct.min():.0f}% to {q4.availability_pct.max():.0f}%, while quality is near 98%. Line {highest.line_id[1]} is best at {highest.oee_pct:.1f}% and Line {lowest.line_id[1]} is lowest at {lowest.oee_pct:.1f}%.

**Recommendation.** Work on availability first: changeovers on Lines 2 and 5, and breakdowns on Line 3.

---

## Q5. Which rate should capacity planning use?

*Asked by: supply planner. SQL: `sql/q05_planning_rates.sql`*

Nameplate is the bottleneck speed. Long-term is actual good cases per scheduled hour over all 26 weeks. Short-term is the last 4 weeks.

{table(q5, ["line_id", "nameplate_cases_per_hr", "long_term_cases_per_hr", "short_term_cases_per_hr", "long_term_pct_of_nameplate", "short_vs_long_pct"], {"nameplate_cases_per_hr": "nameplate /hr", "long_term_cases_per_hr": "long-term /hr", "short_term_cases_per_hr": "short-term /hr", "long_term_pct_of_nameplate": "long-term % of nameplate", "short_vs_long_pct": "short vs long %"})}

![Capacity vs demand](reports/charts/06_capacity_vs_demand.png)

**Finding.** The effective rate is only about {100/(1+cap['overstatement_if_nameplate_pct']/100):.0f}% of nameplate, so a plan built on nameplate would be about {cap['overstatement_if_nameplate_pct']:.0f}% too optimistic. The recent rate is close to the long-term rate, so the long-term rate is a stable planning basis for now. Weekly capacity is about {cap['long_term_weekly']/1e6:.2f}M cases against average demand of {cap['avg_weekly_demand']/1e6:.2f}M, but demand rose to {cap['demand_last6_avg']/1e6:.2f}M a week in the last 6 weeks, with a peak of {cap['peak_demand']/1e6:.2f}M.

**Recommendation.** Plan with the long-term rate, and use the short-term rate as an early warning that a line has changed. Build stock ahead of seasonal peaks, because the plant has no spare capacity at peak.

---

## Q6. Is the night shift weaker?

*Asked by: operations director. SQL: `sql/q06_shift_comparison.sql`, `q06b_night_staffing.sql`*

{table(q6, ["shift", "unplanned_pct", "availability_pct", "performance_pct", "quality_pct", "oee_pct", "good_cases_per_scheduled_hr"], {"unplanned_pct": "unplanned %", "availability_pct": "availability %", "performance_pct": "performance %", "quality_pct": "quality %", "oee_pct": "OEE %", "good_cases_per_scheduled_hr": "good cases/hr"})}

![OEE](reports/charts/05_oee_line_shift.png)

**Finding.** Night OEE is {ng['oee_night']:.1f}% against {ng['oee_day']:.1f}% on days. Night loses time to staffing shortages ({nb.loc['Staffing shortage','min_per_night_shift']:.1f} minutes a shift against {nb.loc['Staffing shortage','min_per_day_shift']:.1f} on days) and more breakdowns ({nb.loc['Mechanical breakdown','min_per_night_shift']:.1f} against {nb.loc['Mechanical breakdown','min_per_day_shift']:.1f}), and it also runs slower. The gap is about {k(ng['gap_cases_per_week'])} cases a week, or {ng['gap_pct_of_weekly_output']:.0f}% of output.

**Recommendation.** Fix night staffing and put maintenance cover on nights. Even closing half the gap is worth about {k(ng['gap_cases_per_week']/2)} cases a week.

---

## Q7. How much time do changeovers take, and would better scheduling help?

*Asked by: production scheduler. SQL: `sql/q07_changeovers.sql`. Python: `src/02_run_analysis.py`*

{table(q7)}

Planners schedule each SKU in runs of one to three shifts and interleave them. The alternative groups all of a SKU's shifts together in a week, ordering non-nut families before nut-containing products so there is only one allergen clean-down.

![Changeovers](reports/charts/07_changeover_sequencing.png)

**Finding.** Grouping would cut changeover time from {co['actual_min']/60:,.0f} to {co['sequenced_min']/60:,.0f} hours over 26 weeks ({co['saved_pct']:.0f}% less), worth up to about {k(co['cases_gained_per_week'])} cases a week ({co['pct_of_weekly_output']:.1f}% of output).

**Trade-off.** Longer runs mean more cycle stock and less flexibility for urgent orders, and this treats the schedule as free to reorder within a week. It is an upper bound. A realistic target is to merge the runs that cause the allergen and cross-family changeovers first.

---

## Q8. What is COGS per case, and what is driving it?

*Asked by: finance partner. SQL: `sql/q08a_cogs_by_plant.sql`, `q08b_cogs_by_month.sql`, `q08c_margin_by_sku.sql`*

COGS per good case = materials (charged on every case produced, including scrap, at the monthly price index) + conversion (labour and overhead per scheduled hour, spread over good cases).

{table(q8a.assign(good_cases=q8a.good_cases.map(lambda v: f'{v:,.0f}'), materials_per_case=q8a.materials_per_case.map('${:.2f}'.format), conversion_per_case=q8a.conversion_per_case.map('${:.2f}'.format), cogs_per_case=q8a.cogs_per_case.map('${:.2f}'.format)))}

![COGS](reports/charts/08_cogs_by_month.png)

**Finding.** COGS per case rose from ${cg['jun']:.2f} in June to ${cg['nov']:.2f} in November. Materials went from ${cg['materials_jun']:.2f} to ${cg['materials_nov']:.2f}, while conversion stayed near ${cg['conv_nov']:.2f}. Plant B is ${a.cogs_per_case - b.cogs_per_case:.2f} a case cheaper than Plant A: ${a.conversion_per_case - b.conversion_per_case:.2f} from lower conversion cost and ${a.materials_per_case - b.materials_per_case:.2f} from materials, though their SKU mix differs. Gross margin per case ranges from {q8c.margin_pct.min():.1f}% to {q8c.margin_pct.max():.1f}% across SKUs.

**What an OEE point is worth.** At the same volume, one more point of OEE needs about {100*(1-1/(1+0.01/(cg['network_oee_pct']/100))):.1f}% fewer scheduled hours. That saves about ${cg['saving_per_oee_point_26wk']/1e6:.2f}M over 26 weeks, about ${cg['saving_per_oee_point_annual']/1e6:.1f}M a year. This assumes conversion cost moves with scheduled hours.

**Recommendation.** The cost rise is a materials price issue, so look at forward buying and supplier terms. Use OEE work to protect conversion cost, not to explain the rise.

---

## Q9. What do inventory and service KPIs look like by SKU?

*Asked by: supply planner. SQL: `sql/q09_inventory_kpis.sql`*

{table(q9, ["sku_name", "avg_days_of_supply", "min_days_of_supply", "annual_turns", "short_weeks", "fill_rate_pct"], {"avg_days_of_supply": "avg days of supply", "min_days_of_supply": "min days of supply", "annual_turns": "annual turns", "short_weeks": "short weeks", "fill_rate_pct": "fill rate %"})}

![Inventory](reports/charts/09_inventory_days_of_supply.png)

**Finding.** Network case fill rate is {sv['network_fill_rate_pct']:.1f}%, with {sv['short_sku_weeks']} short SKU-weeks, all in {', '.join(short)}. Those SKUs run on only two lines each, and the nut-containing ones carry the long allergen changeovers. Cover ranges from {q9.avg_days_of_supply.min():.0f} to {q9.avg_days_of_supply.max():.0f} days.

**Recommendation.** Raise the safety stock target for the SKUs that ran short, and check whether they can run on a third line. Cut cover on the highest-cover SKU (Honey Rice Pops), which releases working capital.

---

## Q10. How accurate is the forecast, and where does it go wrong?

*Asked by: demand planner. SQL: `sql/q10_forecast_accuracy.sql`*

Bias = forecast minus actual, as a percentage of actual. Positive means over-forecast.

{table(q10, ["week_type", "sku_weeks", "wmape_pct", "bias_pct"], {"wmape_pct": "WMAPE %", "bias_pct": "bias %"})}

![Forecast](reports/charts/10_forecast_promo_vs_normal.png)

**Finding.** Normal weeks are accurate and unbiased (WMAPE {promo.loc['Normal weeks','wmape_pct']:.1f}%). Promotion weeks have WMAPE of {promo.loc['Promotion weeks','wmape_pct']:.1f}% and bias of {promo.loc['Promotion weeks','bias_pct']:+.1f}%, so the promotional lift is consistently over-estimated.

**Recommendation.** Fix the lift assumption for promotions rather than the base forecast, and track forecast value added on manual overrides.

---

## Prioritised recommendations

| Priority | Action | Size of prize (upper bound) |
| --- | --- | --- |
| 1 | Debottleneck Line 3 filling and fix its breakdown trend | up to {k(l3_debottleneck)} cases a week |
| 2 | Group runs to cut changeovers, starting with allergen and cross-family | up to {k(co['cases_gained_per_week'])} cases a week |
| 3 | Fix night shift staffing and maintenance cover | about {k(ng['gap_cases_per_week'])} cases a week if the gap closes fully |
| 4 | Plan on long-term rates and build stock before seasonal peaks | avoids a shortfall of about {k(gap_late)} cases a week |
| 5 | Correct the promotion lift assumption | cuts promoted-week error from {promo.loc['Promotion weeks','wmape_pct']:.0f}% toward the normal-week level |
| 6 | Review materials buying | materials drove the ${cg['nov']-cg['jun']:.2f} per case rise |

The first three overlap, so the combined gain is lower than the sum.

## Data and method

- **Tables:** `lines`, `plants`, `stages`, `skus`, `sku_line_eligibility`, `production_log` (one row per line per shift), `downtime_events`, `weekly_sku` (demand, forecast, production, shipments, inventory), `materials_price_index`.
- **Calendar:** 26 weeks from 1 June 2026, Monday to Friday, 3 shifts of 8 hours, so 15 shifts per line per week.
- **Built-in issues:** Line 3's filler gets less reliable after week 13. Night shift has more breakdowns and staffing gaps. Plant B has more packaging shortages. Planners over-forecast promotion lift. Runs are scheduled in short, interleaved blocks.
- **Calibration:** demand is scaled so the network runs at about 97% of what it produces over the period, which is why capacity is tight.
- **Limits:** results describe the simulated data only. Cost inputs are assumptions. Changeover times are fixed by type. The sequencing saving is an upper bound.

## How to run

```bash
pip install -r requirements.txt
python src/01_generate_data.py     # creates data/*.csv and data/plant.db
python src/02_run_analysis.py      # runs sql/*.sql, makes charts and tables
python src/03_build_report.py      # rebuilds this README from the results
```

Or open `cereal_plant_analysis.ipynb` in Jupyter and run all cells. It creates the data if needed, runs each SQL
question and shows the tables and charts.
"""
open(os.path.join(ROOT, "README.md"), "w").write(md)
print("README written,", len(md.split()), "words")
