import json, sys, pandas as pd, numpy as np
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter as L
from openpyxl.comments import Comment

D, O = (sys.argv[1], sys.argv[2]) if len(sys.argv) > 2 else ('../data', '../out')  # usage: python build_xlsx.py <data_dir> <out_dir>
R = json.load(open(f'{O}/results.json'))
F = 'Arial'
H = Font(name=F, bold=True, color='FFFFFF'); HF = PatternFill('solid', fgColor='1F3864')
BLUE = Font(name=F, color='0000FF'); BLK = Font(name=F); GRN = Font(name=F, color='008000'); B = Font(name=F, bold=True)
YEL = PatternFill('solid', fgColor='FFFF00'); TITLE = Font(name=F, bold=True, size=14, color='1F3864')
EUR = '#,##0;(#,##0);-'; EUR2 = '#,##0.00;(#,##0.00);-'; EUR4 = '0.0000'; PCT = '0.0%;(0.0%);-'
wb = Workbook()

def sheet(name, title, note=None):
    ws = wb.create_sheet(name); ws['A1'] = title; ws['A1'].font = TITLE
    ws['A2'] = note or 'NutriNova Foods - FICTIONAL simulation data (educational case). Blue = input, black = formula, green = link to another sheet.'
    ws['A2'].font = Font(name=F, italic=True, color='666666'); return ws

def table(ws, df, r0=4, c0=1, fmts=None, font=BLK):
    for j, c in enumerate(df.columns):
        x = ws.cell(r0, c0 + j, str(c)); x.font = H; x.fill = HF; x.alignment = Alignment(wrap_text=True, vertical='top')
    for i, row in enumerate(df.itertuples(index=False)):
        for j, v in enumerate(row):
            if isinstance(v, (np.floating, float)) and np.isnan(v): v = None
            if isinstance(v, (np.integer,)): v = int(v)
            if isinstance(v, (np.floating,)): v = float(v)
            if isinstance(v, (pd.Timestamp,)): v = v.date()
            cl = ws.cell(r0 + 1 + i, c0 + j, v); cl.font = font
            if fmts and df.columns[j] in fmts: cl.number_format = fmts[df.columns[j]]
    return r0 + 1, r0 + len(df)

def widths(ws, w):
    for i, x in enumerate(w): ws.column_dimensions[L(i + 1)].width = x

# ---------------- README
ws = wb.active; ws.title = 'README'
ws['A1'] = 'NutriNova Foods - Reproducible model 2027-2032'; ws['A1'].font = TITLE
lines = [
 'FICTIONAL CASE: all company figures are an educational simulation, not real data. External market facts are cited separately in the dossier.',
 'Source of truth: model.py (Python) reads the 14 CSV files, applies the cleaning rules in Data_Quality and writes every output CSV. This workbook mirrors it.',
 'Reproduce: python3 model.py <data_dir> <out_dir>  then  python3 build_xlsx.py',
 '', 'Sheet map:',
 'Assumptions - every rate, weight and scenario lever (blue inputs, yellow = key judgement calls).',
 'Data_Dictionary - files, keys, units and how each file is used.',
 'Data_Quality - 20 issues found, cleaning rule applied, impact.',
 'Prices_Clean, BOM, Products, Demand_Calc - clean inputs; Demand_Calc computes material quantities and cost row by row with formulas.',
 'PnL - income statement and product margins rebuilt with formulas; reconciles to income_statement_2025_2026.csv.',
 'Bridge - material-cost increase 2025->2026 split into volume / mix / price (formulas).',
 'Market - price trend, YoY, volatility, cost-at-risk per material.',
 'Suppliers, Stock, Contracts, Offers - procurement KPIs.',
 'Kraljic - scoring grid and segmentation.',
 'Events - live calculator for Day-2 (cocoa +35%) and Day-3 (FOU005 shutdown): change the blue cells.',
 'Scenarios - A/B/C + Recommended, 3 price cases, 2027 and 2027-2032; break-even formulas.',
 'Decisions - target price, walk-away price and supplier order per material.',
 '', 'Units: EUR; milk in litres, PET cup and cardboard in pieces, other materials in kg. Today = 28-Nov-2026; Nov-Dec 2026 are forecasts.']
for i, t in enumerate(lines): ws.cell(3 + i, 1, t).font = BLK
ws.column_dimensions['A'].width = 140

# ---------------- Assumptions
ws = sheet('Assumptions', 'Assumptions and levers')
A = [('logistics_pct', 0.05, 'Logistics % revenue (brief)'), ('overhead_pct', 0.08, 'Overhead % revenue (brief)'), ('sales_mkt_pct', 0.04, 'Marketing & sales % revenue (brief)'),
     ('da_pct', 0.02, 'D&A % revenue (brief)'), ('fin_pct', 0.008, 'Finance costs % revenue (brief)'), ('tax_pct', 0.25, 'Tax on positive PBT (brief)'),
     ('cocoa_shock', 0.35, 'Day-2 cocoa price shock (event_parameters EVT02)'), ('shock_weeks', 12, 'Day-2 duration, weeks'),
     ('outage_weeks', 8, 'Day-3 FOU005 shutdown, weeks (EVT03)'), ('outage_capacity_loss', 1.0, 'Day-3 capacity reduction at FOU005'),
     ('vol_growth', 0.03, 'Volume growth per year 2027-2032 (ASSUMPTION; 2026 was +5.1%)'), ('carry_cost', 0.10, 'Stock carrying cost per year (ASSUMPTION: 8% capital + 2% storage)'),
     ('hedge_premium', 0.03, 'Premium for fixed-price cover vs forward (ASSUMPTION)'), ('elasticity', -1.0, 'PR03 price elasticity (ASSUMPTION; tested -0.5 to -2)'),
     ('weeks_per_month', 30.4 / 7, 'Weeks per month')]
r = 4
for c, t in enumerate(['Key', 'Value', 'Description / source']): x = ws.cell(r, c + 1, t); x.font = H; x.fill = HF
AREF = {}
for i, (k_, v, d) in enumerate(A):
    rr = r + 1 + i; ws.cell(rr, 1, k_).font = B; x = ws.cell(rr, 2, v); x.font = BLUE
    x.number_format = PCT if (isinstance(v, float) and abs(v) < 1 and k_ not in ('elasticity',)) else '0.00'
    if 'ASSUMPTION' in d or k_ in ('cocoa_shock',): x.fill = YEL
    ws.cell(rr, 3, d).font = BLK; AREF[k_] = f"Assumptions!$B${rr}"
rr += 2; ws.cell(rr, 1, 'Scoring weights (judgement, documented):').font = B
W = ['Supplier risk score: lead time 20%, late-delivery rate 25%, country risk 20%, dependency 15%, CSR gap 20%',
     'Kraljic profit impact (1-5): 40% P&L material share, 20% purchasing spend share, 25% revenue at stake, 15% volatility',
     'Kraljic supply risk (1-5): 30% market structure (analyst score), 20% late rate, 15% country risk, 15% cover vs lead time, 10% stock below safety, 10% single-country base',
     'Market structure scores: milk 3, milk powder 2, butter 3, sugar 2, cocoa 5, coffee 4, fruit 3, plant proteins 4, PET cup 3, cardboard 1, film 2, alu lid 3',
     'Price scenarios: Central = half the fitted 24-month trend (capped +/-4%/yr); High = +1 annual sigma persisting, cocoa +35%; Low = -0.5 sigma',
     'Disruption register: see Scenarios sheet (probabilities and weeks are assumptions, tested x0.25 to x2)']
for i, t in enumerate(W): ws.cell(rr + 1 + i, 1, t).font = BLK
widths(ws, [24, 12, 90])

# ---------------- Data dictionary
ws = sheet('Data_Dictionary', 'Data dictionary')
dd = pd.DataFrame([
 ('materials.csv', 'material_id', '12 raw materials, unit, reference price', 'Reference data; units L / kg / piece'),
 ('suppliers.csv', 'supplier_id', '36 suppliers, 3 per material, lead time, OTD, CSR, country risk, dependency', 'Risk scoring (cleaned OTD/lead time)'),
 ('contracts.csv', 'contract_id (1 per supplier)', 'Price, pricing type, capacity, dates', 'Expiry calendar, indexation exposure, target prices'),
 ('purchases.csv', 'purchase_id', 'Order log 2025-2026 (721 rows incl. 1 duplicate)', 'Spend, concentration, OTD, price variance. NOT added to P&L'),
 ('monthly_market_prices.csv', 'month + material_id', '24 months x 12 materials', 'P&L material cost, volatility, forecasts'),
 ('products.csv', 'product_id', 'Selling price, processing cost', 'P&L'),
 ('bill_of_materials.csv', 'product_id + material_id', 'Quantity per unit (10 materials; butter and film absent)', 'Material requirement'),
 ('demand.csv', 'month + product_id', 'Units by month (one market per row)', 'Volumes'),
 ('inventory.csv', 'material_id', 'Stock, safety stock, monthly consumption (own scale)', 'Coverage days (30-day basis)'),
 ('monthly_product_financials.csv', 'month + product_id', 'Given contribution margins', 'Reconciliation check (max diff EUR 0.01)'),
 ('income_statement_2025_2026.csv', 'year', 'Given P&L', 'Reconciliation check'),
 ('monthly_material_requirements.csv', 'month + material_id', 'Given BOM requirements', 'Reconciliation check (exact)'),
 ('event_parameters.csv', 'event_id', 'Day-2 and Day-3 events', 'Events sheet'),
 ('indicative_supplier_offers.csv', 'supplier_id', '12 non-binding offers', 'Landed-cost comparison')], columns=['File', 'Key', 'Content', 'Use in model'])
table(ws, dd); widths(ws, [34, 26, 70, 60])

# ---------------- Data quality
ws = sheet('Data_Quality', 'Data audit - issues and cleaning rules')
table(ws, pd.read_csv(f'{O}/data_quality_log.csv')); widths(ws, [30, 20, 20, 70, 60, 40])

# ---------------- Prices clean
wp = pd.read_csv(f'{O}/market_prices_clean_wide.csv')
ws = sheet('Prices_Clean', 'Monthly market prices (cleaned: Jan-2025 raw milk 490 -> 0.490 EUR/L)')
table(ws, wp, fmts={c: EUR4 for c in wp.columns[1:]}); widths(ws, [10] + [9] * 12)
PR_ROWS = (5, 4 + len(wp))  # month in A, MAT01..MAT12 in B..M
MATS = list(wp.columns[1:])

ws = sheet('BOM', 'Bill of materials (quantity per product unit)')
bom = pd.read_csv(f'{D}/bill_of_materials.csv').pivot(index='product_id', columns='material_id', values='quantity_per_product_unit').reindex(columns=MATS).fillna(0).reset_index()
table(ws, bom, font=BLUE); widths(ws, [12] + [9] * 12)
ws = sheet('Products', 'Products')
prod = pd.read_csv(f'{D}/products.csv'); table(ws, prod, font=BLUE); widths(ws, [12, 24, 14, 14, 14])

# ---------------- Demand_Calc with formulas
dem = pd.read_csv(f'{D}/demand.csv')
ws = sheet('Demand_Calc', 'Row-level calculation: volume x BOM x monthly price (formulas)')
hdr = ['month', 'year', 'product_id', 'market', 'units', 'price_eur', 'revenue', 'processing', 'logistics'] + [f'cost_{m}' for m in MATS] + ['material_cost', 'contribution']
for j, h in enumerate(hdr): x = ws.cell(4, j + 1, h); x.font = H; x.fill = HF
for i, row in enumerate(dem.itertuples(index=False)):
    rr = 5 + i
    ws.cell(rr, 1, row.month).font = BLUE; ws.cell(rr, 2, f'=LEFT(A{rr},4)'); ws.cell(rr, 3, row.product_id).font = BLUE
    ws.cell(rr, 4, row.market).font = BLUE; ws.cell(rr, 5, int(row.unit_volume)).font = BLUE
    ws.cell(rr, 6, f'=INDEX(Products!$E$5:$E$10,MATCH(C{rr},Products!$A$5:$A$10,0))').font = GRN
    ws.cell(rr, 7, f'=E{rr}*F{rr}').number_format = EUR
    ws.cell(rr, 8, f'=E{rr}*INDEX(Products!$D$5:$D$10,MATCH(C{rr},Products!$A$5:$A$10,0))').number_format = EUR
    ws.cell(rr, 9, f'=G{rr}*{AREF["logistics_pct"]}').number_format = EUR
    for j, m in enumerate(MATS):
        col = L(2 + j)  # column in BOM / Prices sheets
        c = ws.cell(rr, 10 + j, f'=E{rr}*INDEX(BOM!${col}$5:${col}$10,MATCH(C{rr},BOM!$A$5:$A$10,0))*INDEX(Prices_Clean!${col}${PR_ROWS[0]}:${col}${PR_ROWS[1]},MATCH(A{rr},Prices_Clean!$A${PR_ROWS[0]}:$A${PR_ROWS[1]},0))')
        c.number_format = EUR
    mc = 10 + len(MATS)
    ws.cell(rr, mc, f'=SUM({L(10)}{rr}:{L(mc-1)}{rr})').number_format = EUR
    ws.cell(rr, mc + 1, f'=G{rr}-{L(mc)}{rr}-H{rr}-I{rr}').number_format = EUR
DL = 4 + len(dem); MCc = L(10 + len(MATS)); CMc = L(11 + len(MATS))
widths(ws, [9, 6, 8, 9, 10, 8] + [11] * 17)
ws.freeze_panes = 'E5'

# ---------------- PnL
ws = sheet('PnL', 'Income statement rebuilt from source files (formulas)')
rows = [('Revenue', 'G'), ('Raw material consumption', MCc), ('Industrial processing', 'H'), ('Logistics', 'I')]
for j, h in enumerate(['EUR', '2025', '2026', 'Given CSV 2026', 'Diff']): x = ws.cell(4, j + 1, h); x.font = H; x.fill = HF
pl = pd.read_csv(f'{D}/income_statement_2025_2026.csv').set_index('year')
for i, (lab, col) in enumerate(rows):
    rr = 5 + i; ws.cell(rr, 1, lab).font = B
    for j, y in enumerate(['2025', '2026']):
        ws.cell(rr, 2 + j, f'=SUMIFS(Demand_Calc!${col}$5:${col}${DL},Demand_Calc!$B$5:$B${DL},"{y}")').number_format = EUR
lines2 = [('Manufacturing margin', '={c}5-{c}6-{c}7-{c}8'), ('Overhead', '={c}5*'+AREF["overhead_pct"]), ('Marketing and sales', '={c}5*'+AREF["sales_mkt_pct"]),
          ('EBITDA', '={c}9-{c}10-{c}11'), ('Depreciation & amortisation', '={c}5*'+AREF["da_pct"]), ('Operating income', '={c}12-{c}13'),
          ('Finance costs', '={c}5*'+AREF["fin_pct"]), ('Pre-tax income', '={c}14-{c}15'), ('Tax', '=MAX({c}16,0)*'+AREF["tax_pct"]), ('Net income', '={c}16-{c}17'),
          ('EBITDA margin', '={c}12/{c}5'), ('Material cost % revenue', '={c}6/{c}5')]
for i, (lab, fml) in enumerate(lines2):
    rr = 9 + i; ws.cell(rr, 1, lab).font = B
    for j, c in enumerate(['B', 'C']):
        x = ws.cell(rr, 2 + j, fml.replace('{c}', c)); x.number_format = PCT if 'margin' in lab.lower() and 'Manufacturing' not in lab or '%' in lab else EUR
given = ['revenue_eur', 'material_cost_eur', 'processing_cost_eur', 'logistics_cost_eur', 'industrial_margin_eur', 'overhead_eur', 'sales_marketing_eur', 'ebitda_eur',
         'depreciation_eur', 'operating_profit_eur', 'finance_costs_eur', 'profit_before_tax_eur', 'tax_eur', 'net_profit_eur']
for i, g in enumerate(given):
    rr = 5 + i; ws.cell(rr, 4, float(pl.loc[2026, g])).font = BLUE; ws.cell(rr, 4).number_format = EUR
    ws.cell(rr, 5, f'=C{rr}-D{rr}').number_format = EUR2
ws.cell(21, 1, 'Note: the brief (PDF p.9) prints manufacturing margin 6.415 / 6.625 EURm; the CSV and this rebuild give 5.994 / 6.141. EBITDA agrees.').font = Font(name=F, italic=True)
# product margins
r0 = 24; ws.cell(r0 - 1, 1, 'Contribution margin by product').font = B
ph = ['product', 'vol 2025', 'vol 2026', 'rev 2026', 'material 2026', 'CM 2025', 'CM 2026', 'CM % 2025', 'CM % 2026', 'unit mat. cost 2025', 'unit mat. cost 2026']
for j, h in enumerate(ph): x = ws.cell(r0, j + 1, h); x.font = H; x.fill = HF
def sif(col, p, y): return f'SUMIFS(Demand_Calc!${col}$5:${col}${DL},Demand_Calc!$C$5:$C${DL},"{p}",Demand_Calc!$B$5:$B${DL},"{y}")'
for i, p in enumerate(prod.product_id):
    rr = r0 + 1 + i; ws.cell(rr, 1, p + ' ' + prod['product'][i]).font = B
    f = [f'={sif("E", p, "2025")}', f'={sif("E", p, "2026")}', f'={sif("G", p, "2026")}', f'={sif(MCc, p, "2026")}', f'={sif(CMc, p, "2025")}', f'={sif(CMc, p, "2026")}',
         f'=F{rr}/{sif("G", p, "2025")}', f'=G{rr}/D{rr}', f'={sif(MCc, p, "2025")}/B{rr}', f'=E{rr}/C{rr}']
    for j, x in enumerate(f):
        c = ws.cell(rr, 2 + j, x); c.number_format = PCT if j in (6, 7) else ('0.000' if j >= 8 else EUR)
widths(ws, [32, 14, 14, 14, 14, 12, 12, 10, 10, 12, 12])

# ---------------- Bridge
ws = sheet('Bridge', 'Why did material cost rise EUR 271k? Volume / mix / price (formulas linked to PnL)')
labels = [('Material cost 2025', '=PnL!B6'), ('Total units 2025', '=SUM(PnL!B25:B30)'), ('Total units 2026', '=SUM(PnL!C25:C30)'),
          ('Avg material cost per unit 2025', '=B5/B6'), ('Volume effect', '=(B7-B6)*B8'),
          ('Mix effect', '=B7*SUMPRODUCT(PnL!C25:C30/B7-PnL!B25:B30/B6,PnL!J25:J30)'),
          ('Price effect', '=SUMPRODUCT(PnL!C25:C30,PnL!K25:K30-PnL!J25:J30)'), ('Material cost 2026 (bridge)', '=B5+B9+B10+B11'),
          ('Material cost 2026 (PnL check)', '=PnL!C6'), ('Volume share of increase', '=B9/(B12-B5)'), ('Mix share', '=B10/(B12-B5)'), ('Price share', '=B11/(B12-B5)'),
          ('EBITDA margin change (pp)', '=PnL!C19-PnL!B19'), ('of which material share of revenue (pp)', '=-(PnL!C20-PnL!B20)')]
for i, (lab, fml) in enumerate(labels):
    rr = 5 + i; ws.cell(rr, 1, lab).font = B; c = ws.cell(rr, 2, fml).font = GRN
    ws.cell(rr, 2).number_format = PCT if ('share' in lab or 'pp' in lab) else EUR
ws.cell(20, 1, 'Price effect by material (2026 quantity x change in volume-weighted price), EUR').font = B
pbm = pd.Series(R['price_by_mat']).sort_values(ascending=False)
mname = pd.read_csv(f'{D}/materials.csv').set_index('material_id').material
for i, (m, v) in enumerate(pbm.items()):
    ws.cell(21 + i, 1, f'{m} {mname[m]}'); c = ws.cell(21 + i, 2, round(v, 0)); c.number_format = EUR; c.font = BLUE
widths(ws, [44, 16])

# ---------------- Market, Suppliers, Stock, Contracts, Offers, Kraljic, Decisions (model.py values)
mk = pd.read_csv(f'{O}/market_prices_summary.csv')
ws = sheet('Market', 'Market price analysis (values from model.py; volatility = st.dev. of monthly log returns)')
cols = ['material_id', 'material', 'category', 'unit', 'avg2025', 'avg2026', 'dec2026', 'yoy', 'trend_pct_per_yr', 'vol_annual', 'range_pct', 'bom_spend_2026', 'exposure_1sd_yr', 'var95_1m_eur']
table(ws, mk[cols], fmts={'avg2025': EUR4, 'avg2026': EUR4, 'dec2026': EUR4, 'yoy': PCT, 'trend_pct_per_yr': PCT, 'vol_annual': PCT, 'range_pct': PCT,
                          'bom_spend_2026': EUR, 'exposure_1sd_yr': EUR, 'var95_1m_eur': EUR}); widths(ws, [10, 18, 11, 7] + [11] * 10)
s = pd.read_csv(f'{O}/supplier_scorecard.csv')
ws = sheet('Suppliers', 'Supplier scorecard (OTD from order log; risk score 0-100, higher = riskier)')
cols = ['supplier_id', 'material', 'country', 'lead_time_days', 'lead_time_clean', 'otd_pct', 'otd_log', 'orders', 'country_risk_1_5', 'sustainability_score_100', 'dependency_pct',
        'amount_eur', 'share', 'contract_id', 'pricing_type', 'contract_price_eur', 'monthly_capacity', 'end_date', 'days_to_expiry', 'risk_score']
table(ws, s[cols].sort_values(['material', 'risk_score']), fmts={'otd_log': PCT, 'share': PCT, 'amount_eur': EUR, 'risk_score': '0.0', 'contract_price_eur': EUR4})
widths(ws, [10, 18, 12] + [10] * 17)
st = pd.read_csv(f'{O}/stock_coverage.csv')
ws = sheet('Stock', 'Stock coverage (inventory lens, 30-day basis) - formulas')
hd = ['material_id', 'material', 'available_stock', 'safety_stock', 'monthly_consumption', 'min_lead_time_days', 'coverage_days', 'safety_days', 'below_safety', 'gap_to_safety', 'cover_minus_lead']
for j, h in enumerate(hd): x = ws.cell(4, j + 1, h); x.font = H; x.fill = HF
for i, r_ in st.iterrows():
    rr = 5 + i
    for j, v in enumerate([r_.material_id, r_.material, int(r_.available_stock), int(r_.safety_stock), int(r_.estimated_monthly_consumption), float(r_.min_lead_time)]):
        ws.cell(rr, j + 1, v).font = BLUE
    ws.cell(rr, 7, f'=MAX(C{rr},0)/E{rr}*30').number_format = '0.0'; ws.cell(rr, 8, f'=D{rr}/E{rr}*30').number_format = '0.0'
    ws.cell(rr, 9, f'=IF(MAX(C{rr},0)<D{rr},"YES","no")'); ws.cell(rr, 10, f'=MAX(D{rr}-MAX(C{rr},0),0)').number_format = EUR
    ws.cell(rr, 11, f'=G{rr}-F{rr}').number_format = '0.0'
ws.cell(18, 1, 'Raw milk stock is negative (-62,070): treated as 0 + backlog. Inventory consumption is on its own scale (see Data_Quality).').font = Font(name=F, italic=True)
widths(ws, [10, 18] + [13] * 9)
c = pd.read_csv(f'{O}/contracts_clean.csv')
ws = sheet('Contracts', 'Contracts - expiry calendar and pricing type (CTR001 /100, CTR002 end date corrected)')
table(ws, c[['contract_id', 'supplier_id', 'material', 'pricing_type', 'contract_price_eur', 'monthly_capacity', 'start_date', 'end_date', 'days_to_expiry', 'expires_90d', 'expires_6m']].sort_values('days_to_expiry'),
      fmts={'contract_price_eur': EUR4}); widths(ws, [10, 10, 18, 10, 12, 12, 12, 12, 10, 10, 10])
o = pd.read_csv(f'{O}/offers_analysis.csv')
ws = sheet('Offers', 'Indicative supplier offers - headline discount vs landed saving (formulas)')
hd = ['supplier_id', 'material', 'base_price', 'offered_price', 'transport', 'qualification_eur', 'flexibility_pct', 'payment_days', 'extra_capacity', 'lead_time', 'otd_log',
      'landed', 'headline_discount', 'landed_saving_pct', 'verdict']
for j, h in enumerate(hd): x = ws.cell(4, j + 1, h); x.font = H; x.fill = HF
for i, r_ in o.iterrows():
    rr = 5 + i
    vals = [r_.supplier_id, r_.material, r_.base_price_eur_per_unit, r_.offered_price_eur_per_unit, r_.assumed_transport_eur_per_unit, r_.assumed_fixed_qualification_eur,
            r_.assumed_flexibility_pct / 100, int(r_.assumed_payment_days), r_.assumed_additional_capacity, int(r_.lead_time_clean), r_.otd_log]
    for j, v in enumerate(vals):
        x = ws.cell(rr, j + 1, float(v) if isinstance(v, (float, np.floating)) else v); x.font = BLUE
        if j in (6, 10): x.number_format = PCT
    ws.cell(rr, 12, f'=D{rr}+E{rr}').number_format = EUR4; ws.cell(rr, 13, f'=1-D{rr}/C{rr}').number_format = PCT
    ws.cell(rr, 14, f'=(C{rr}-L{rr})/C{rr}').number_format = PCT
    ws.cell(rr, 15, f'=IF(N{rr}>0.01,"Accept / negotiate",IF(N{rr}>0,"Marginal","Reject - dearer landed"))')
widths(ws, [10, 14] + [11] * 12 + [22])
k = pd.read_csv(f'{O}/kraljic.csv')
ws = sheet('Kraljic', 'Kraljic segmentation (scores 1-5; cut-offs: profit impact 2.5, supply risk 3.0)')
table(ws, k[['material_id', 'material', 'bom_share', 'po_share', 'rev_at_stake', 'vol_annual', 'profit_impact', 'market_risk', 'late_rate', 'country_risk', 'coverage_days', 'cover_minus_leadtime', 'supply_risk', 'kraljic']],
      fmts={'bom_share': PCT, 'po_share': PCT, 'rev_at_stake': PCT, 'vol_annual': PCT, 'late_rate': PCT, 'profit_impact': '0.00', 'supply_risk': '0.00', 'coverage_days': '0.0', 'cover_minus_leadtime': '0.0', 'country_risk': '0.0'})
widths(ws, [10, 18] + [11] * 12)
dec = pd.read_csv(f'{O}/decision_table.csv')
ws = sheet('Decisions', 'What to buy, at what target price, from whom (2027 contracts)')
table(ws, dec, fmts={c_: EUR4 for c_ in ['mkt_avg2026', 'central2027', 'high2027', 'target_price', 'walk_away', 'primary_price']} | {'ppv_pct': PCT, 'primary_risk': '0.0'})
ws.cell(20, 1, 'Target = lower of 2027 central forecast and best landed contract/offer. Walk-away = High-case 2027 price. Supplier order = 50% risk score + 50% price (1% price = 10 risk points).').font = Font(name=F, italic=True)
ws.cell(21, 1, 'Cocoa: FOU005 is primary in normal operation but is shut for 8 weeks (Day 3) -> FOU017 bridges; renew CTR029 (FOU029) before 28-Jan-2027.').font = Font(name=F, italic=True)
widths(ws, [10, 18, 12] + [11] * 13)

# ---------------- Events calculator (formulas)
ws = sheet('Events', 'Day-2 and Day-3 event calculator (change blue cells)')
cc = R['cocoa']; pr03 = pd.read_csv(f'{O}/product_margins.csv').query('year==2026 and product_id=="PR03"').iloc[0]
inv = st.set_index('material_id').loc['MAT05']
ev = [('Cocoa need, kg/month (BOM lens, 2026 avg)', round(cc['need_kg_month_bom'], 1), 'in'), ('Cocoa price Dec-2026, EUR/kg', cc['price_dec26'], 'in'),
      ('Shock %', f'={AREF["cocoa_shock"]}', 'link'), ('Shock weeks', f'={AREF["shock_weeks"]}', 'link'),
      ('Extra cost over shock period, EUR', f'=B5*B8/{AREF["weeks_per_month"]}*B6*B7', 'f'), ('Extra cost if persistent 12 months, EUR', '=B5*12*B6*B7', 'f'),
      ('% of 2026 EBITDA (persistent)', '=B10/PnL!C12', 'pct'), ('PR03 cocoa per unit, kg', 0.018, 'in'), ('Cost hit per PR03 unit, EUR', '=B12*B6*B7', 'f4'),
      ('PR03 price rise for zero-elasticity offset', '=B13/(1.95*(1-Assumptions!$B$5))', 'pct'),
      ('PR03 contribution margin 2026, EUR', float(pr03.cm), 'in'), ('PR03 CM per week, EUR', '=B15/52', 'f'),
      ('--- Day 3: FOU005 shutdown ---', None, 'h'), ('Cocoa stock available, kg (inventory lens)', int(inv.available_stock), 'in'), ('Safety stock, kg', int(inv.safety_stock), 'in'),
      ('Monthly consumption, kg (inventory lens)', int(inv.estimated_monthly_consumption), 'in'), ('FOU005 share of cocoa purchases', cc['f5_share_po'], 'inp'),
      ('Outage weeks', f'={AREF["outage_weeks"]}', 'link'), ('Supply lost during outage, kg', f'=B20*B21*{AREF["outage_capacity_loss"]}*B22/{AREF["weeks_per_month"]}', 'f'),
      ('FOU017 extra capacity per month, kg (offer)', 6525.15, 'in'), ('FOU017 lead time, days', 16, 'in'),
      ('FOU017 volume arriving inside outage, kg', '=B24*MAX(B22*7-B25,0)/30.4', 'f'), ('FOU029 lead time, days (62 > outage: no help)', 62, 'in'),
      ('Net draw on stock, kg', '=B23-B26', 'f'), ('Stock at end of outage, kg', '=B18-B28', 'f'), ('Headroom above safety stock, kg', '=B29-B19', 'f'),
      ('Stock-out?', '=IF(B29<=0,"YES - STOCK-OUT",IF(B30<0,"Safety stock breached","No - absorbed"))', 'txt'),
      ('Extra landed cost FOU017 vs FOU005 offer, EUR/kg', '=7.7626-7.4624', 'f4'),
      ('Cost of inaction if PR03 stops for the outage, EUR', '=B16*B22', 'f')]
for i, (lab, v, t) in enumerate(ev):
    rr = 5 + i; ws.cell(rr, 1, lab).font = B
    if v is None: continue
    x = ws.cell(rr, 2, v); x.font = BLUE if t in ('in', 'inp') else (GRN if t == 'link' else BLK)
    x.number_format = {'pct': PCT, 'inp': PCT, 'f4': EUR4, 'f': EUR, 'in': '#,##0.00', 'link': '0.00'}.get(t, 'General')
ws['B7'].number_format = PCT
widths(ws, [52, 18])

# ---------------- Scenarios
sm = pd.read_csv(f'{O}/scenarios_summary.csv')
ws = sheet('Scenarios', 'Scenarios A / B / C / Recommended - EBITDA 2027 and cumulative 2027-2032 (EUR, risk-adjusted)')
cols = ['code', 'scenario', 'ebitda27_Central', 'ebitda27_riskadj_Central', 'ebitda27_riskadj_High', 'ebitda27_riskadj_Low', 'cum_riskadj_Central', 'cum_riskadj_High', 'cum_riskadj_Low',
        'exp_disruption27', 'cash_tied', 'one_off', 'recurring', 'negotiation27', 'impl', 'conditions']
table(ws, sm[cols], fmts={c_: EUR for c_ in cols[2:14]}, font=BLUE)
rr = 10; ws.cell(rr, 1, 'Regret analysis (cumulative 2027-2032): best in each case minus scenario').font = B
for j, h in enumerate(['code', 'Central', 'High', 'Low', 'Max regret']): x = ws.cell(rr + 1, 1 + j, h); x.font = H; x.fill = HF
for i in range(4):
    r2 = rr + 2 + i; ws.cell(r2, 1, f'=A{5+i}')
    for j, col in enumerate(['G', 'H', 'I']):
        ws.cell(r2, 2 + j, f'=MAX(${col}$5:${col}$8)-{col}{5+i}').number_format = EUR
    ws.cell(r2, 5, f'=MAX(B{r2}:D{r2})').number_format = EUR
rr = 18; ws.cell(rr, 1, 'Break-even: how much riskier than assumed must the world be for the scenario to beat A in 2027?').font = B
ws.cell(rr + 1, 1, 'B: cost vs A / disruption loss avoided'); ws.cell(rr + 1, 2, '=(C5-C6)/(J5-J6)').number_format = '0.00"x"'
ws.cell(rr + 2, 1, 'Recommended: cost vs A / loss avoided'); ws.cell(rr + 2, 2, '=(C5-C8)/(J5-J8)').number_format = '0.00"x"'
rk = pd.read_csv(f'{O}/risk_register.csv').rename(columns={'Unnamed: 0': 'risk'})
ws.cell(23, 1, 'Disruption risk register (ASSUMPTIONS: probability, weeks of stop if unmitigated; loss = weeks x weekly CM of affected products)').font = B
for j, h in enumerate(['risk', 'material', 'annual probability', 'weeks', 'products', 'loss if it happens', 'expected loss']): x = ws.cell(24, 1 + j, h); x.font = H; x.fill = HF
for i, r_ in rk.iterrows():
    r2 = 25 + i
    for j, v in enumerate([r_.risk, r_.mat, float(r_.p), int(r_.weeks), r_.prods, float(r_.loss_unmitigated)]):
        x = ws.cell(r2, 1 + j, v); x.font = BLUE
    ws.cell(r2, 3).number_format = PCT; ws.cell(r2, 3).fill = YEL; ws.cell(r2, 6).number_format = EUR
    ws.cell(r2, 7, f'=C{r2}*F{r2}').number_format = EUR
ws.cell(30, 1, 'Total expected loss, unmitigated'); ws.cell(30, 7, '=SUM(G25:G29)').number_format = EUR
ws.cell(31, 1, 'Mitigation assumed: A 0%, B 80%, C -30% (less stock), Recommended 65%.').font = Font(name=F, italic=True)
widths(ws, [44, 30] + [13] * 12 + [12, 60])

wb.save(f'{O}/NutriNova_model.xlsx'); print('saved')
