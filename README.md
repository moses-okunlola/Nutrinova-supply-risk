# NutriNova Foods: Cocoa Shock & Supply-Risk Decision Model

**Role:** Project lead in a four-person team (Group 5). I led the project and built the Python model and the Power BI dashboard
**Tools:** Python (pandas, numpy, openpyxl) · Power BI · Excel
**Scope:** 12 raw materials · 36 suppliers · 36 contracts · 720 purchase orders · 2025–2026 actuals, 2027–2032 scenarios *(fictional company, educational simulation dataset)*

MSc Economic Intelligence (Behavioural & Digital Economics), Université Marie et Louis Pasteur · supervised business challenge · December 2026

---

## The business question

NutriNova Foods makes chilled desserts, yogurts and drinks, with €15M of revenue. Its 2026 margin was slipping, and then two shocks hit in the simulation: cocoa spot prices jumped 35% (Day 2), and the main cocoa supplier shut down for eight weeks (Day 3).

The Executive Committee needed answers to three questions: **Why is the margin falling, how exposed are we to supply shocks, and which sourcing strategy should we commit to for 2027–2032?**

---

## Approach

We cleaned the 14 raw challenge files in Python. Then we rebuilt the P&L and checked it against the company's own income statement before doing any analysis. On top of that, the model:

- splits the material-cost increase into price, volume and mix;
- segments the 12 materials with a Kraljic matrix and scores every supplier;
- stress-tests the two cocoa events against the real contract terms and stock levels;
- compares four sourcing strategies across central, high and low price paths for 2027–2032.

Power BI turns the model's outputs into a six-page dashboard. Each page answers one question, and the title says which one. Every number in the dossier, the dashboard and the slides comes from the same reproducible script.

---

## Methodology & data preparation

- **Data quality:** 20 issues found and fixed by explicit rules, all logged in [`docs/data_quality_log.csv`](docs/data_quality_log.csv). Examples:
  - a raw-milk price recorded per 1,000 L instead of per litre;
  - a contract that ends before it starts;
  - negative stock;
  - a duplicate order;
  - an order dated 2028;
  - a supplier with 134% on-time delivery.
- **Reconciliation:** after cleaning, the rebuilt P&L matches the supplied income statement and product financials to within **€0.01**.
- **Four volume scales, kept apart:** recipe needs, inventory consumption, the order log and supplier capacity measure volume differently (cocoa: 2.3 t, 72 t, 32 t and 298 t a month). Each file is used only for its own purpose, and P&L impacts always use recipe volumes.
- **Explicit assumptions:** where the brief left data out (indexation terms, real capacity, qualification cost, price elasticity), each gap is replaced by a stated assumption and tested in a sensitivity analysis.

---

## What we found

![Overview: revenue, EBITDA margin and the material-cost bridge](images/1-overview.png)

**1. The margin is being squeezed by raw materials.**
Revenue rises **5.1% to €15.05M** in 2026, but the EBITDA margin falls from **29.8% to 28.8%**. Almost all of the drop comes from raw materials rising from 16.4% to 17.4% of revenue, because selling prices were held flat. Of the **€271k** increase in material cost, 50% is price, 47% volume and 3% mix.

![Market: input price index and spend by material](images/2-market-prices.png)

**2. NutriNova pays above market on its leverage items.**
On sugar, fruit, coffee, cardboard and lid foil, NutriNova paid 2–3.5% above market over 2025–2026. Supplier offers that look cheaper on price alone can turn out more expensive: the PET-cup offers cost about 8% more once transport is added.

![Procurement: spend, late deliveries and supplier scorecard](images/3-procurement.png)

**3. The real exposure is continuity, not price.**
The +35% cocoa shock would cost **€53k** in 2027 if nothing is done. That is limited because current contracts expose only **35%** of cocoa volume to the spot price. The bigger danger is running out: one week without cocoa stops the chocolate dessert and loses **€22k** of contribution margin.

![Day-2 cocoa shock: exposure by contract and total cost of ownership](images/6-cocoa-shock.png)

**4. Concentration risk is structural.**
For every material, all three suppliers are in the same country. Raw-milk stock is negative, milk powder is below safety stock, and **19 of 36 contracts** expire within six months.

![Risk: Kraljic matrix, stock coverage and disruption risk register](images/4-risk.png)

**5. Only one strategy has zero regret.**
"Targeted supply security" costs about €19k of risk-adjusted EBITDA in 2027 compared with doing nothing. Over 2027–2032 it adds **€374k** in the central case and **€505k** if prices rise further. It is the only strategy that never loses against the others in any of the three price cases.

![Scenarios: risk-adjusted EBITDA by strategy and price case](images/5-scenarios.png)

---

## Recommendations

| # | Decision | What it involves | Effect |
| --- | --- | --- | --- |
| 1 | **Secure strategic stocks and contracts** (0–90 days) | Rebuild raw milk and milk powder to safety stock. Renew cocoa contract CTR029 before 28 Jan 2027. Use the second cocoa supplier's surge capacity during the shutdown. | €85k of cash tied up; the Day-3 outage is absorbed with no stock-out |
| 2 | **Fix prices on 60% of 2027 strategic volume** | Lock cocoa, plant protein and raw milk at target prices with walk-away limits. Ask for −3% on leverage items. Reject the PET-cup offers. | Cuts the high-case 2027 EBITDA loss by €139k; saves €24k a year on leverage items |
| 3 | **Qualify a second origin** (3–18 months) | One new supplier in another country for each of cocoa, plant protein and raw milk | €90k one-off; expected disruption cost falls from €147k to €51k a year |

---

## Assumptions and limits

All figures come from a **simulated dataset**, and real markets and suppliers can behave differently. Where the brief left data out, we made an assumption, stated it, and tested how much the result depends on it. For example, the share of mixed-price contracts that follow the spot price is assumed to be 50%. The decision dossier's Appendix A lists every limit and explains how AI tools were used in the work.

---

## Repository structure

| Folder | Contents |
| --- | --- |
| [`data/raw/`](data/raw) | The 14 challenge input files (simulated, uncleaned) |
| [`scripts/`](scripts) | `model.py` (audit, P&L, Kraljic, scenarios, risk register) · `cocoa_shock.py` (Day-2 shock) · `build_xlsx.py` (Excel model) |
| [`outputs/`](outputs) | Model outputs, including `NutriNova_model.xlsx` and the four CSVs the dashboard imports |
| [`dashboard/`](dashboard) | Power BI report (`.pbix`) and a PDF export |
| [`reports/`](reports) | Decision dossier 2027–2032 and Executive Committee presentation |
| [`docs/`](docs) | Data dictionary and data-quality log |
| [`images/`](images) | Dashboard screenshots used in this README |

## Reproduce the results

Requires Python 3.9+.

```bash
pip install -r requirements.txt
python scripts/model.py data/raw outputs/day1_model
python scripts/cocoa_shock.py data/raw outputs/day2_cocoa_shock
python scripts/build_xlsx.py data/raw outputs/day1_model
```

Running these on `data/raw` reproduces the files in `outputs/` exactly. To refresh the dashboard, open the `.pbix` in Power BI Desktop and point it at `outputs/day1_model/`.

---

## What this project demonstrates

End-to-end decision support under uncertainty. The project audits messy data and reconciles it, models price shocks and supply disruptions against real contract terms, and compares strategies across scenarios instead of a single forecast. It then turns the result into three decisions an Executive Committee can act on, each with a clear cost.

## Team (Group 5)

Moses Okunlola · Aliane Mukantwari · Dihya Mesbahi · Awatif Khiyari
