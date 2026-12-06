"""NutriNova Foods - reproducible model (fictional simulation data).

Run:  python model.py <data_dir> <out_dir>
      e.g. python model.py "C:/NutriNova/data" "C:/NutriNova/output"
Needs: Python 3.9+, pandas, numpy  (pip install pandas numpy)

Reads the 14 challenge CSV files, applies the data-quality rules (section 1),
rebuilds the P&L (2), analyses market, procurement and Kraljic (3-5), the Day-2 and
Day-3 events (6), the 2027-2032 scenarios (7) and the decision tables (8).
Section 9 writes the four files the Power BI report imports:
    scenarios_long.csv, scenario_facts.csv, risk_register.csv, price_scenarios.csv
Every number in the dossier, dashboard and slides is produced here.
"""
import sys, json
import numpy as np, pandas as pd

D = sys.argv[1] if len(sys.argv) > 1 else '../data'
O = sys.argv[2] if len(sys.argv) > 2 else '../out'
import os; os.makedirs(O, exist_ok=True)
rd = lambda f: pd.read_csv(f'{D}/{f}.csv')

mat, sup, con, pur, mp = rd('materials'), rd('suppliers'), rd('contracts'), rd('purchases'), rd('monthly_market_prices')
prod, bom, dem, inv = rd('products'), rd('bill_of_materials'), rd('demand'), rd('inventory')
fin, pl, req_given = rd('monthly_product_financials'), rd('income_statement_2025_2026'), rd('monthly_material_requirements')
evt, offers = rd('event_parameters'), rd('indicative_supplier_offers')

TODAY = pd.Timestamp('2026-11-28')
issues = []  # data-quality log
def log(file, key, field, issue, rule, impact):
    issues.append(dict(file=file, record=key, field=field, issue=issue, cleaning_rule=rule, impact=impact))

# ---------------------------------------------------------------- 1. CLEANING
# market prices
bad = (mp.material_id == 'MAT01') & (mp.price_eur_per_unit > 10)
for _, r in mp[bad].iterrows():
    log('monthly_market_prices', f"{r.month} {r.material_id}", 'price_eur_per_unit', f'{r.price_eur_per_unit} (EUR per 1000 L)',
        'divide by 1000 -> 0.490 EUR/L', 'High: inflates Jan-2025 milk cost x1000 if left')
mp.loc[bad, 'price_eur_per_unit'] /= 1000

# purchases
dups = pur[pur.duplicated(keep='first')]
for _, r in dups.iterrows():
    log('purchases', r.purchase_id, 'all', 'exact duplicate row', 'drop duplicate', 'Low')
pur = pur.drop_duplicates().copy()
for _, r in pur[~pur.supplier_id.isin(sup.supplier_id)].iterrows():
    log('purchases', r.purchase_id, 'supplier_id', f'{r.supplier_id} not in supplier master', 'exclude from supplier KPIs', 'Low (EUR %.0f)' % r.amount_eur)
pur['orphan'] = ~pur.supplier_id.isin(sup.supplier_id)
neg = pur.unit_price_eur < 0
for _, r in pur[neg].iterrows():
    log('purchases', r.purchase_id, 'unit_price_eur', f'negative price {r.unit_price_eur}', 'sign error -> absolute value (amount is positive)', 'Low')
pur.loc[neg, 'unit_price_eur'] = pur.loc[neg, 'unit_price_eur'].abs()
q0 = pur.quantity <= 0
for _, r in pur[q0].iterrows():
    log('purchases', r.purchase_id, 'quantity', 'quantity = 0 with positive amount', 'quantity = amount / unit price', 'Low')
pur.loc[q0, 'quantity'] = (pur.loc[q0, 'amount_eur'] / pur.loc[q0, 'unit_price_eur']).round()
calc = pur.quantity * pur.unit_price_eur
amt_bad = (pur.amount_eur - calc).abs() > 1
for _, r in pur[amt_bad].iterrows():
    log('purchases', r.purchase_id, 'amount_eur', f'amount {r.amount_eur} != qty x price {r.quantity*r.unit_price_eur:.2f}', 'amount = qty x price (x10 keying error)', 'Medium (EUR 112k overstatement)')
pur.loc[amt_bad, 'amount_eur'] = calc[amt_bad].round(2)
pur['order_date'] = pd.to_datetime(pur.order_date)
fut = pur.order_date > '2026-12-31'
for _, r in pur[fut].iterrows():
    log('purchases', r.purchase_id, 'order_date', f'{r.order_date.date()} outside 2025-2026 scope', 'exclude', 'Low')
pur = pur[~fut].copy()
fdel = (pur.order_date > TODAY) & (pur.status == 'Delivered')
log('purchases', f'{fdel.sum()} orders', 'status', 'dated after 28-Nov-2026 but status Delivered', 'keep as planned orders; exclude from OTD', 'Medium')
for _, r in pur[pur.delay_days < 0].iterrows():
    log('purchases', r.purchase_id, 'delay_days', f'negative delay {r.delay_days}', 'treated as early = on time', 'Low')
pur['late'] = pur.delay_days > 0
pur['otd_eligible'] = ~pur.orphan & ~fdel.reindex(pur.index, fill_value=False)

# suppliers
for _, r in sup[sup.otd_pct > 100].iterrows():
    log('suppliers', r.supplier_id, 'otd_pct', f'{r.otd_pct}% > 100%', 'cap at 100 and cross-check with order log OTD', 'Medium')
sup['otd_pct_clean'] = sup.otd_pct.clip(upper=100)
for _, r in sup[sup.lead_time_days < 0].iterrows():
    log('suppliers', r.supplier_id, 'lead_time_days', f'{r.lead_time_days} days', 'sign error -> absolute value', 'Medium')
sup['lead_time_clean'] = sup.lead_time_days.abs()
dsum = sup.groupby('material_id').dependency_pct.sum()
log('suppliers', 'all materials', 'dependency_pct', 'shares per material sum to 53-102%, not 100%',
    'normalise to 100% within material for share; raw value kept', 'Medium')
sup['share_norm'] = sup.dependency_pct / sup.material_id.map(dsum)
log('suppliers', 'all materials', 'country', 'the 3 suppliers of each material are all in the same country',
    'kept; treated as 100% country concentration', 'High (structural risk)')

# contracts
con['start_date'] = pd.to_datetime(con.start_date); con['end_date'] = pd.to_datetime(con.end_date)
r = con[con.contract_id == 'CTR001'].iloc[0]
log('contracts', 'CTR001', 'contract_price_eur', f'{r.contract_price_eur} for raw milk (EUR per 100 L)', 'divide by 100 -> 0.4489 EUR/L', 'High')
con.loc[con.contract_id == 'CTR001', 'contract_price_eur'] /= 100
for _, r in con[con.end_date < con.start_date].iterrows():
    log('contracts', r.contract_id, 'end_date', f'end {r.end_date.date()} before start {r.start_date.date()}', 'assume year typo -> 2027-02-28 (to confirm with Legal)', 'High: expires in <90 days')
con.loc[con.end_date < con.start_date, 'end_date'] = pd.Timestamp('2027-02-28')
con['days_to_expiry'] = (con.end_date - TODAY).dt.days

# inventory
for _, r in inv[inv.available_stock < 0].iterrows():
    log('inventory', r.material_id, 'available_stock', f'negative stock {r.available_stock}', 'treated as 0 available + backlog (stock-out)', 'High: raw milk is a strategic input')
log('materials/inventory/purchases/contracts', 'scale', 'units', 'volumes on 4 different scales (BOM need vs inventory consumption vs order log vs capacity)',
    'each file used only in its own lens; P&L impacts always on BOM volumes', 'High (flagged as data gap)')
log('materials', 'MAT03, MAT11', 'bill_of_materials', 'Butter and Plastic film are bought and stocked but in no BOM', 'excluded from P&L; kept in procurement', 'Medium')
log('materials', 'MAT09, MAT10', 'unit', "unit written 'unite' (French)", 'read as pieces', 'Low')
log('income statement (PDF brief)', 'Manufacturing margin', 'value', 'brief shows 6.415 / 6.625 EURm; CSV and recalculation give 5.994 / 6.141',
    'use CSV (EBITDA ties out either way)', 'Medium')
dq = pd.DataFrame(issues); dq.to_csv(f'{O}/data_quality_log.csv', index=False)

# ------------------------------------------------- 2. P&L REBUILD + BRIDGE
mp['year'] = mp.month.str[:4]
req = dem.merge(bom, on='product_id').merge(mp[['month', 'material_id', 'price_eur_per_unit']], on=['month', 'material_id'])
req['qty'] = req.unit_volume * req.quantity_per_product_unit
req['cost'] = req.qty * req.price_eur_per_unit
req['year'] = req.month.str[:4]
mc = req.groupby(['month', 'product_id']).cost.sum().rename('mc')
f = dem.merge(prod, on='product_id').join(mc, on=['month', 'product_id'])
f['revenue'] = f.unit_volume * f.selling_price_eur_per_unit
f['proc'] = f.unit_volume * f.processing_cost_eur_per_unit
f['logi'] = 0.05 * f.revenue
f['cm'] = f.revenue - f.mc - f.proc - f.logi
f['year'] = f.month.str[:4]
chk = f.merge(fin, on=['month', 'product_id', 'market'])
recon = dict(max_abs_diff_material=float((chk.mc - chk.material_cost_eur).abs().max()),
             max_abs_diff_cm=float((chk.cm - chk.contribution_margin_eur).abs().max()), rows=len(chk))

def pnl(df):
    rev, m, p, l = df.revenue.sum(), df.mc.sum(), df.proc.sum(), df.logi.sum()
    im = rev - m - p - l; oh, sm, da, fc = .08 * rev, .04 * rev, .02 * rev, .008 * rev
    ebitda = im - oh - sm; op = ebitda - da; pbt = op - fc; tax = max(pbt, 0) * .25
    return dict(revenue=rev, material=m, processing=p, logistics=l, industrial_margin=im, overhead=oh, sales_mkt=sm,
                ebitda=ebitda, da=da, op=op, fin=fc, pbt=pbt, tax=tax, net=pbt - tax, ebitda_pct=ebitda / rev, mat_pct=m / rev)
PL = {y: pnl(f[f.year == y]) for y in ['2025', '2026']}

byprod = f.groupby(['year', 'product_id']).agg(vol=('unit_volume', 'sum'), rev=('revenue', 'sum'), mc=('mc', 'sum'),
                                               proc=('proc', 'sum'), logi=('logi', 'sum'), cm=('cm', 'sum')).reset_index()
byprod['unit_mc'] = byprod.mc / byprod.vol; byprod['cm_pct'] = byprod.cm / byprod.rev; byprod['mc_pct'] = byprod.mc / byprod.rev
byprod = byprod.merge(prod[['product_id', 'product']], on='product_id')
byprod.to_csv(f'{O}/product_margins.csv', index=False)

# Bridge material cost 2025 -> 2026: volume / mix / price (price split by material)
b5, b6 = byprod[byprod.year == '2025'].set_index('product_id'), byprod[byprod.year == '2026'].set_index('product_id')
V5, V6 = b5.vol.sum(), b6.vol.sum()
u5, u6 = b5.unit_mc, b6.unit_mc
vol_eff = (V6 - V5) * (b5.mc.sum() / V5)
mix_eff = V6 * ((b6.vol / V6 - b5.vol / V5) * u5).sum()
price_eff = (b6.vol * (u6 - u5)).sum()
# price effect by material: 2026 quantities x (2026 - 2025 weighted price), timing residual separate
qm = req.groupby(['year', 'material_id']).agg(q=('qty', 'sum'), c=('cost', 'sum')).reset_index(); qm['p'] = qm.c / qm.q
q5, q6 = qm[qm.year == '2025'].set_index('material_id'), qm[qm.year == '2026'].set_index('material_id')
price_by_mat = (q6.q * (q6.p - q5.p)).rename('price_effect')
bridge = dict(mc2025=b5.mc.sum(), mc2026=b6.mc.sum(), volume=vol_eff, mix=mix_eff, price=price_eff,
              check=b5.mc.sum() + vol_eff + mix_eff + price_eff - b6.mc.sum())
# EBITDA-margin bridge in percentage points
ebitda_bridge = dict(material=-(PL['2026']['mat_pct'] - PL['2025']['mat_pct']),
                     processing=-(PL['2026']['processing'] / PL['2026']['revenue'] - PL['2025']['processing'] / PL['2025']['revenue']))

# ------------------------------------------------- 3. MARKET
w = mp.pivot(index='month', columns='material_id', values='price_eur_per_unit')
ret = np.log(w).diff()
mk = pd.DataFrame({'avg2025': w.loc['2025-01':'2025-12'].mean(), 'avg2026': w.loc['2026-01':'2026-12'].mean(),
                   'dec2026': w.loc['2026-12'], 'min': w.min(), 'max': w.max(),
                   'vol_monthly': ret.std(), 'vol_annual': ret.std() * np.sqrt(12)})
mk['yoy'] = mk.avg2026 / mk.avg2025 - 1
mk['range_pct'] = mk['max'] / mk['min'] - 1
x = np.arange(24)
mk['trend_pct_per_yr'] = [np.polyfit(x, np.log(w[c].values), 1)[0] * 12 for c in w.columns]
spend_bom = q6.c.rename('bom_spend_2026')
mk = mk.join(spend_bom).join(mat.set_index('material_id')[['material', 'unit', 'category', 'reference_price_eur']])
mk['bom_spend_2026'] = mk.bom_spend_2026.fillna(0)
mk['var95_1m_eur'] = mk.bom_spend_2026 / 12 * 1.645 * mk.vol_monthly  # 1-month 95% cost-at-risk
mk['exposure_1sd_yr'] = mk.bom_spend_2026 * mk.vol_annual
mk.to_csv(f'{O}/market_prices_summary.csv')
w.to_csv(f'{O}/market_prices_clean_wide.csv')

# ------------------------------------------------- 4. PROCUREMENT
pc = pur[~pur.orphan].copy(); pc['year'] = pc.order_date.dt.year.astype(str)
spend = pc.groupby(['material_id']).amount_eur.sum().rename('po_spend_2y')
sp_sup = pc.groupby(['material_id', 'supplier_id']).amount_eur.sum().reset_index()
sp_sup['share'] = sp_sup.amount_eur / sp_sup.material_id.map(spend)
hhi = (sp_sup.assign(s2=lambda d: (d.share * 100) ** 2).groupby('material_id').s2.sum()).rename('hhi_spend')
top1 = sp_sup.groupby('material_id').share.max().rename('top1_share')
ot = pc[pc.otd_eligible]
otd_sup = ot.groupby('supplier_id').agg(orders=('late', 'size'), late_rate=('late', 'mean'),
                                        avg_delay_late=('delay_days', lambda s: s[s > 0].mean() if (s > 0).any() else 0)).reset_index()
otd_sup['otd_log'] = 1 - otd_sup.late_rate
supx = sup.merge(otd_sup, on='supplier_id', how='left').merge(sp_sup[['supplier_id', 'amount_eur', 'share']], on='supplier_id', how='left')
supx = supx.merge(con[['supplier_id', 'contract_id', 'contract_price_eur', 'pricing_type', 'monthly_capacity', 'end_date', 'days_to_expiry']], on='supplier_id')
supx = supx.merge(mat[['material_id', 'material']], on='material_id')
# supplier risk score 0-100 (higher = riskier); weights are explicit assumptions
def mm(s): return (s - s.min()) / (s.max() - s.min())
# weights: lead time 20%, late-delivery rate (order log) 25%, country risk 20%, actual purchase share (order log, not the file's dependency field) 15%, CSR gap 20%
supx['risk_score'] = 100 * (0.20 * mm(supx.lead_time_clean) + 0.25 * mm(1 - supx.otd_log.fillna(supx.otd_log.mean()))
                            + 0.20 * mm(supx.country_risk_1_5) + 0.15 * mm(supx.share.fillna(0)) + 0.20 * mm(100 - supx.sustainability_score_100))
supx.to_csv(f'{O}/supplier_scorecard.csv', index=False)
otd_mat = ot.groupby('material_id').late.mean().rename('late_rate')
otd_overall = 1 - ot.late.mean()

# stock coverage (inventory lens, 30-day basis)
inv['avail_clean'] = inv.available_stock.clip(lower=0)
inv['coverage_days'] = inv.avail_clean / inv.estimated_monthly_consumption * 30
inv['ss_days'] = inv.safety_stock / inv.estimated_monthly_consumption * 30
inv['below_ss'] = inv.avail_clean < inv.safety_stock
inv['gap_to_ss'] = (inv.safety_stock - inv.avail_clean).clip(lower=0)
inv = inv.merge(mat[['material_id', 'material']], on='material_id')
inv['avg_lead_time'] = inv.material_id.map(sup.groupby('material_id').lead_time_clean.mean())
inv['min_lead_time'] = inv.material_id.map(sup.groupby('material_id').lead_time_clean.min())
inv['cover_minus_leadtime'] = inv.coverage_days - inv.min_lead_time
inv.to_csv(f'{O}/stock_coverage.csv', index=False)

# contract exposure
con = con.merge(mat[['material_id', 'material']], on='material_id')
con['expires_90d'] = con.days_to_expiry <= 92
con['expires_6m'] = con.days_to_expiry <= 183
con.to_csv(f'{O}/contracts_clean.csv', index=False)
idx_share = con.groupby('material_id').pricing_type.apply(lambda s: (s == 'Indexed').mean())

# ------------------------------------------------- 5. KRALJIC
# Revenue at stake = 2026 revenue of products whose BOM contains the material
rev26 = b6.rev
rev_at_stake = bom.groupby('material_id').product_id.apply(lambda s: rev26.reindex(s).sum() / rev26.sum())
# Market-structure / substitutability score 1-5: ANALYST ASSUMPTION informed by external monitoring (see dossier sources)
MARKET_RISK = {'MAT01': 3, 'MAT02': 2, 'MAT03': 3, 'MAT04': 2, 'MAT05': 5, 'MAT06': 4, 'MAT07': 3, 'MAT08': 4,
               'MAT09': 3, 'MAT10': 1, 'MAT11': 2, 'MAT12': 3}
k = mk[['material', 'category', 'bom_spend_2026', 'vol_annual', 'yoy']].join(spend).join(hhi).join(top1).join(otd_mat).join(idx_share.rename('indexed_share'))
k = k.join(sup.groupby('material_id').agg(country_risk=('country_risk_1_5', 'mean'), lead=('lead_time_clean', 'mean'), min_lead=('lead_time_clean', 'min'), csr=('sustainability_score_100', 'mean')))
k = k.join(inv.set_index('material_id')[['coverage_days', 'below_ss', 'cover_minus_leadtime']])
k['rev_at_stake'] = rev_at_stake.reindex(k.index).fillna(0)
k['po_share'] = k.po_spend_2y / k.po_spend_2y.sum()
k['bom_share'] = k.bom_spend_2026 / k.bom_spend_2026.sum()
k['market_risk'] = pd.Series(MARKET_RISK)
def sc(s, lo, hi):  # linear 1-5 score on fixed, documented bounds
    return (1 + 4 * (s.clip(lo, hi) - lo) / (hi - lo))
# PROFIT IMPACT (1-5): 40% share of P&L material cost, 20% share of purchasing spend, 25% revenue at stake, 15% volatility
k['pi_spend'] = sc(k.bom_share, 0, 0.20); k['pi_po'] = sc(k.po_share, 0, 0.20)
k['pi_rev'] = sc(k.rev_at_stake, 0, 1); k['pi_vol'] = sc(k.vol_annual, 0.13, 0.19)
k['profit_impact'] = 0.40 * k.pi_spend + 0.20 * k.pi_po + 0.25 * k.pi_rev + 0.15 * k.pi_vol
# SUPPLY RISK (1-5): 30% market structure, 20% late rate, 15% country risk, 15% lead time vs stock cover, 10% stock below SS, 10% single-country
k['sr_late'] = sc(k.late_rate, 0.15, 0.35); k['sr_cty'] = sc(k.country_risk, 1, 5)
k['sr_cover'] = sc(-k.cover_minus_leadtime, -60, 20); k['sr_ss'] = np.where(k.below_ss, 5, 1)
k['profit_impact'] = k.profit_impact
k['supply_risk'] = 0.30 * k.market_risk + 0.20 * k.sr_late + 0.15 * k.sr_cty + 0.15 * k.sr_cover + 0.10 * k.sr_ss + 0.10 * 5
pi_cut, sr_cut = 2.5, 3.0
def quad(r):
    hi_p, hi_r = r.profit_impact >= pi_cut, r.supply_risk >= sr_cut
    return 'Strategic' if hi_p and hi_r else 'Leverage' if hi_p else 'Bottleneck' if hi_r else 'Non-critical'
k['kraljic'] = k.apply(quad, axis=1)
k.to_csv(f'{O}/kraljic.csv')

# indicative offers: landed cost vs current contract price (all 12 offers)
ofa = offers.copy()
ofa['landed'] = ofa.offered_price_eur_per_unit + ofa.assumed_transport_eur_per_unit
ofa['saving_per_unit'] = ofa.base_price_eur_per_unit - ofa.landed
ofa['saving_pct'] = ofa.saving_per_unit / ofa.base_price_eur_per_unit
ofa['headline_discount_pct'] = 1 - ofa.offered_price_eur_per_unit / ofa.base_price_eur_per_unit
need26 = q6.q
ofa['bom_need_yr'] = ofa.material_id.map(need26)
ofa['po_qty_yr'] = ofa.supplier_id.map(pc.groupby('supplier_id').quantity.sum() / 2)
ofa['annual_saving_po_lens'] = ofa.saving_per_unit * ofa.po_qty_yr
ofa['payback_months_po'] = np.where(ofa.annual_saving_po_lens > 0, ofa.assumed_fixed_qualification_eur / (ofa.annual_saving_po_lens / 12), np.nan)
ofa = ofa.merge(sup[['supplier_id', 'lead_time_clean', 'otd_pct_clean', 'country_risk_1_5', 'sustainability_score_100']], on='supplier_id').merge(otd_sup[['supplier_id', 'otd_log']], on='supplier_id').merge(mat[['material_id', 'material']], on='material_id')
ofa.to_csv(f'{O}/offers_analysis.csv', index=False)

# purchase price variance vs monthly market
pc['month'] = pc.order_date.dt.strftime('%Y-%m')
pc = pc.merge(mp[['month', 'material_id', 'price_eur_per_unit']], on=['month', 'material_id'], how='left')
pc['ppv'] = (pc.unit_price_eur - pc.price_eur_per_unit) * pc.quantity
ppv_mat = pc.groupby('material_id').apply(lambda d: d.ppv.sum() / (d.price_eur_per_unit * d.quantity).sum()).rename('ppv_pct')
ppv_sup = pc.groupby('supplier_id').apply(lambda d: d.ppv.sum() / (d.price_eur_per_unit * d.quantity).sum()).rename('ppv_pct')
pd.DataFrame({'ppv_pct': ppv_mat}).to_csv(f'{O}/ppv_by_material.csv')
po_spend_year = pc.groupby([pc.order_date.dt.year, 'material_id']).amount_eur.sum().unstack(0)
po_spend_year.to_csv(f'{O}/po_spend_by_year.csv')
po_month = pc.groupby(['month', 'material_id']).amount_eur.sum().unstack().fillna(0)
po_month.to_csv(f'{O}/po_spend_by_month.csv')

# ------------------------------------------------- 6. EVENTS (Day 2 & Day 3)
cocoa_need_m = q6.loc['MAT05', 'q'] / 12                # kg per month, BOM lens
cocoa_p = w.loc['2026-12', 'MAT05']
pr03 = b6.loc['PR03']
# Day 2: +35% for 12 weeks (~2.77 months)
months_12w = 12 * 7 / 30.4
d2_cost = cocoa_need_m * months_12w * cocoa_p * 0.35
d2_ann = cocoa_need_m * 12 * cocoa_p * 0.35  # if persistent 12 months
unit_hit = 0.018 * cocoa_p * 0.35
pr03_price_up_needed = unit_hit / 1.95
# Day 3: FOU005 out 100% for 8 weeks
coc = supx[supx.material_id == 'MAT05'][['supplier_id', 'lead_time_clean', 'otd_log', 'otd_pct_clean', 'country_risk_1_5', 'sustainability_score_100', 'share_norm', 'share', 'monthly_capacity', 'contract_price_eur', 'pricing_type', 'end_date']]
of = offers[offers.material_id == 'MAT05'].copy()
inv_c = inv.set_index('material_id').loc['MAT05']
weeks = 8
inv_need_8w = inv_c.estimated_monthly_consumption * weeks * 7 / 30.4       # inventory lens
po_m = pc[pc.material_id == 'MAT05'].groupby(pc.order_date.dt.to_period('M')).quantity.sum().mean()
f5_share_po = sp_sup.set_index('supplier_id').loc['FOU005', 'share']
lost_vol_inv = inv_c.estimated_monthly_consumption * f5_share_po * weeks * 7 / 30.4
# replacement option costs (per kg landed) and fixed qualification
of['landed'] = of.offered_price_eur_per_unit + of.assumed_transport_eur_per_unit
of = of.merge(sup[['supplier_id', 'lead_time_clean', 'otd_pct_clean', 'country_risk_1_5', 'sustainability_score_100']], on='supplier_id')
of = of.merge(otd_sup[['supplier_id', 'otd_log']], on='supplier_id')
of.to_csv(f'{O}/cocoa_offers.csv', index=False)
# cost of disruption: PR03 contribution lost if cocoa runs out
pr03_cm_week = pr03.cm / 52
pr03_rev_week = pr03.rev / 52
# stock runway: days of stock vs need with FOU005 gone
runway_days = inv_c.avail_clean / inv_c.estimated_monthly_consumption * 30
runway_above_ss = (inv_c.avail_clean - inv_c.safety_stock) / inv_c.estimated_monthly_consumption * 30

# ------------------------------------------------- 7. FORECAST + SCENARIOS
# Price scenarios (annual average vs 2026 average). Central: half the fitted 24-month log trend (mean reversion), capped +/-4%/yr.
# High: central + 1 annual sigma in 2027 that persists; cocoa +35% (Day-2 event made persistent). Low: central - 0.5 sigma.
yrs = list(range(2027, 2033))
cent_g = (mk.trend_pct_per_yr * 0.5).clip(-0.04, 0.04)
scen_price = {}
for name, shock in [('Central', 0.0), ('High', 1.0), ('Low', -0.5)]:
    tab = {}
    for m in mk.index:
        s = shock * mk.loc[m, 'vol_annual']
        if name == 'High' and m == 'MAT05': s = max(s, 0.35)
        tab[m] = [mk.loc[m, 'avg2026'] * (1 + cent_g[m]) ** (i + 1) * (1 + s) for i in range(len(yrs))]
    scen_price[name] = pd.DataFrame(tab, index=yrs)
pd.concat(scen_price).to_csv(f'{O}/price_scenarios.csv')
vol2026 = b6.vol
qty_per_prod = bom.pivot(index='product_id', columns='material_id', values='quantity_per_product_unit').fillna(0)
BOMM = list(qty_per_prod.columns)
def need(vol): return qty_per_prod.mul(vol, axis=0).sum()
def mc_year(prices, vol): return float((need(vol) * prices.reindex(BOMM)).sum())
mc_check_2026 = mc_year(mk.avg2026, vol2026)

VOL_G = 0.03      # volume growth / yr (2026 vs 2025: +5.1%; prudence)
CARRY = 0.10      # stock carrying cost / yr (8% cost of capital + 2% storage & obsolescence)
SP = prod.set_index('product_id').selling_price_eur_per_unit; PCOST = prod.set_index('product_id').processing_cost_eur_per_unit
cm_week = b6.cm / 52
# Disruption risk register (annual probability, weeks of stop if unmitigated, products affected) - ASSUMPTIONS
RISKS = {
  'Cocoa supplier failure (Day-3 type)':    dict(mat='MAT05', p=0.20, weeks=8, prods=['PR03']),
  'Raw milk shortage (stock negative, 1 country)': dict(mat='MAT01', p=0.20, weeks=3, prods=['PR01', 'PR02', 'PR03', 'PR05']),
  'Plant protein disruption (62-day lead time)':   dict(mat='MAT08', p=0.15, weeks=4, prods=['PR04', 'PR06']),
  'PET cup disruption (all products, Morocco)':    dict(mat='MAT09', p=0.10, weeks=2, prods=['PR01', 'PR02', 'PR03', 'PR04', 'PR05', 'PR06']),
  'Milk powder shortage (stock below safety)':     dict(mat='MAT02', p=0.15, weeks=3, prods=['PR04']),
}
for r in RISKS.values(): r['loss_unmitigated'] = r['weeks'] * cm_week.reindex(r['prods']).sum()
risk_df = pd.DataFrame(RISKS).T; risk_df['expected_loss'] = risk_df.p * risk_df.loss_unmitigated
risk_df.to_csv(f'{O}/risk_register.csv')
STRAT = ['MAT05', 'MAT01', 'MAT08', 'MAT09', 'MAT02']   # materials behind the risk register
# offer savings usable in C/R (only offers with positive landed saving)
pos_off = ofa[ofa.saving_per_unit > 0].groupby('material_id').saving_pct.max()

SCN = {
 'A': dict(name='A. Status quo', cover=0.0, prem=0.0, neg_save=0.0, offers=False, ss_days={}, qual=0, audits=0,
           mitig=0.0, impl='0 months', cond='None - but leaves milk and milk powder below safety stock'),
 'B': dict(name='B. Priority supply security', cover=0.70, cover_mats=BOMM, prem=0.03, neg_save=0.0, offers=False,
           ss_days={m: 30 for m in BOMM}, qual=5 * 30000, audits=40000, mitig=0.80, impl='6-9 months',
           cond='Cash available for stock; suppliers accept fixed price; second-country suppliers qualified'),
 'C': dict(name='C. Economic optimisation', cover=0.0, prem=0.0, neg_save=0.03, offers=True, ss_days={m: -10 for m in BOMM},
           qual=0, audits=0, mitig=-0.30, impl='3-4 months', cond='Volume consolidation accepted by suppliers; stable markets'),
 'R': dict(name='Recommended. Targeted security', cover=0.60, cover_mats=['MAT05', 'MAT08', 'MAT01'], prem=0.03, neg_save=0.03, offers=True,
           neg_mats=['MAT04', 'MAT07', 'MAT10', 'MAT12', 'MAT06'], ss_days={'MAT05': 20, 'MAT01': 15, 'MAT08': 20, 'MAT02': 15, 'MAT09': 10},
           qual=3 * 30000, audits=20000, mitig=0.65, impl='3-6 months',
           cond='Legal confirms CTR002/CTR029 terms; R&D qualifies 2nd-origin cocoa & plant protein; CFO funds ~EUR 60k of stock'),
}
def run(code, case):
    a = SCN[code]; out = []
    for i, y in enumerate(yrs):
        vol = vol2026 * (1 + VOL_G) ** (i + 1); q = need(vol)
        pr = scen_price[case].loc[y].reindex(BOMM)
        # forward price at which cover is locked: 2027 = central (shock not yet known); later years = last year's realised x central drift
        pc_ = scen_price['Central'].loc[y].reindex(BOMM) if i == 0 else scen_price[case].loc[y - 1].reindex(BOMM) * (1 + cent_g.reindex(BOMM))
        spend = q * pr
        mc = spend.sum()
        # fixed-price cover agreed at the start of each year at central forward + premium
        cov = 0.0
        for m in a.get('cover_mats', []):
            cov += a['cover'] * q[m] * (pc_[m] * (1 + a['prem']) - pr[m])
        # negotiation / consolidation saving
        neg_mats = a.get('neg_mats', BOMM)
        neg = a['neg_save'] * sum(spend[m] for m in neg_mats)
        offs = 0.0
        if a['offers']:
            offs = sum(spend.get(m, 0) * s for m, s in pos_off.items() if m in BOMM)
        mc_net = mc + cov - neg - offs
        rev = float((vol * SP).sum()); proc = float((vol * PCOST).sum())
        ebitda = rev - mc_net - proc - 0.05 * rev - 0.12 * rev
        stock_val = sum(spend[m] / 365 * d for m, d in a['ss_days'].items())
        carry = CARRY * stock_val
        one_off = a['qual'] if i == 0 else 0
        growth = (1 + VOL_G) ** (i + 1)
        exp_loss = float(risk_df.expected_loss.sum()) * growth * (1 - a['mitig'])
        out.append(dict(year=y, revenue=rev, material=mc_net, ebitda=ebitda - carry - a['audits'] - one_off,
                        exp_disruption=exp_loss, ebitda_risk_adj=ebitda - carry - a['audits'] - one_off - exp_loss,
                        cover_effect=cov, negotiation=neg + offs, carry=carry, one_off=one_off, recurring=a['audits'] + carry,
                        cash_tied=stock_val))
    return pd.DataFrame(out)
S = {(c, p): run(c, p) for c in SCN for p in ['Central', 'High', 'Low']}
summary = []
for c, a in SCN.items():
    row = dict(code=c, scenario=a['name'], impl=a['impl'], conditions=a['cond'])
    for p in ['Central', 'High', 'Low']:
        d = S[(c, p)]
        row[f'ebitda27_{p}'] = d.loc[0, 'ebitda']; row[f'ebitda27_riskadj_{p}'] = d.loc[0, 'ebitda_risk_adj']
        row[f'margin27_{p}'] = d.loc[0, 'ebitda_risk_adj'] / d.loc[0, 'revenue']
        row[f'cum_riskadj_{p}'] = d.ebitda_risk_adj.sum()
    d = S[(c, 'Central')]
    row.update(cash_tied=d.loc[0, 'cash_tied'], one_off=a['qual'], recurring=d.loc[0, 'recurring'], negotiation27=d.loc[0, 'negotiation'],
               exp_disruption27=d.loc[0, 'exp_disruption'], high_vs_central=row['ebitda27_High'] - row['ebitda27_Central'])
    summary.append(row)
summary = pd.DataFrame(summary); summary.to_csv(f'{O}/scenarios_summary.csv', index=False)
pd.concat({f'{c}|{p}': d for (c, p), d in S.items()}).to_csv(f'{O}/scenarios_detail.csv')
# break-even: probability multiplier on the risk register at which B (or R) equals A on risk-adjusted EBITDA (Central 2027)
def be(code):
    dA, dX = S[('A', 'Central')].loc[0], S[(code, 'Central')].loc[0]
    cost = dA.ebitda - dX.ebitda; avoided_per_unit = dA.exp_disruption * SCN[code]['mitig']
    return cost / avoided_per_unit if avoided_per_unit else np.nan
breakeven = {c: be(c) for c in ['B', 'R']}
# sensitivity of recommendation to risk probabilities x0.5 / x1 / x2 and to cocoa shock
sens_p = []
for mult in [0.25, 0.5, 1.0, 1.5, 2.0]:
    row = {'prob_multiplier': mult}
    for c in SCN:
        d = S[(c, 'Central')].loc[0]
        row[c] = d.ebitda - d.exp_disruption * mult
    sens_p.append(row)
pd.DataFrame(sens_p).to_csv(f'{O}/sensitivity_risk_prob.csv', index=False)
all_shock = float((need(vol2026) * mk.avg2026.reindex(BOMM) * mk.vol_annual.reindex(BOMM)).sum())

# sensitivity: price pass-through on PR03 under elasticity
sens = []
for el in [-0.5, -1.0, -1.5]:
    for up in [0.0, 0.02, 0.04, 0.06]:
        v = pr03.vol * (1 + el * up); price = 1.95 * (1 + up)
        unit_mc = pr03.unit_mc * (1 + 0.35 * (0.018 * cocoa_p) / pr03.unit_mc)  # cocoa +35% persistent
        cm = v * (price - unit_mc - 0.73 - 0.05 * price)
        sens.append(dict(elasticity=el, price_up=up, volume=v, cm=cm, cm_vs_base=cm - pr03.cm))
sens = pd.DataFrame(sens); sens.to_csv(f'{O}/pr03_pricing_sensitivity.csv', index=False)

# cocoa shock sensitivity (EBITDA impact for +20..+100%)
shock_sens = [dict(shock=s, annual_cost=cocoa_need_m * 12 * cocoa_p * s, pct_ebitda=cocoa_need_m * 12 * cocoa_p * s / PL['2026']['ebitda']) for s in [0.2, 0.35, 0.5, 0.75, 1.0]]
pd.DataFrame(shock_sens).to_csv(f'{O}/cocoa_shock_sensitivity.csv', index=False)


R = dict(recon=recon, PL=PL, bridge=bridge, ebitda_bridge=ebitda_bridge, price_by_mat=price_by_mat.to_dict(),
         otd_overall=otd_overall, cocoa=dict(need_kg_month_bom=cocoa_need_m, price_dec26=cocoa_p, d2_cost_12w=d2_cost, d2_cost_annual=d2_ann,
         unit_hit=unit_hit, pr03_price_up_needed=pr03_price_up_needed, pr03_cm=pr03.cm, pr03_rev=pr03.rev, pr03_cm_week=pr03_cm_week,
         runway_days=runway_days, runway_above_ss=runway_above_ss, f5_share_po=f5_share_po, need_8w_inv=inv_need_8w, lost_vol_inv=lost_vol_inv,
         po_month=po_m), mc_check_2026=mc_check_2026, all_shock_1sd=all_shock, 
         n_issues=len(dq), breakeven=breakeven, risk_total=float(risk_df.expected_loss.sum()))
json.dump(R, open(f'{O}/results.json', 'w'), indent=1, default=float)
if __name__ == '__main__':
    pd.set_option('display.width', 250); pd.set_option('display.max_columns', 40)
    print(json.dumps(R, indent=1, default=lambda v: round(float(v), 4)))
    print(mk.round(4)); print(k.round(3)); print(inv.round(1)); print(summary.round(0).T)
    print(supx[['supplier_id', 'material', 'lead_time_clean', 'otd_pct_clean', 'otd_log', 'country', 'country_risk_1_5', 'sustainability_score_100', 'share', 'pricing_type', 'days_to_expiry', 'risk_score']].round(2).to_string())
    print(con[con.expires_6m][['contract_id', 'supplier_id', 'material', 'pricing_type', 'end_date', 'days_to_expiry']])
    print(ofa.round(4).T); print(sens.round(0).to_string()); print(risk_df); print(pd.DataFrame(sens_p).round(0)); print(ppv_mat.round(4))

# ------------------------------------------------- 8. DECISION TABLES (target prices, supplier allocation)
cp = con.set_index('supplier_id')
dec = []
for m in mk.index:
    ss = supx[supx.material_id == m].copy()
    ss['landed_offer'] = ss.supplier_id.map(ofa.set_index('supplier_id').landed)
    ss['eff_price'] = np.fmin(ss.contract_price_eur, ss.landed_offer.fillna(np.inf))
    # composite: 50% risk score, 50% price rank (lower better)
    ss['price_idx'] = ss.eff_price / ss.eff_price.min()
    ss['rank_score'] = 0.5 * ss.risk_score / 100 + 0.5 * (ss.price_idx - 1) * 10
    ss = ss.sort_values('rank_score')
    c27 = scen_price['Central'].loc[2027, m]; h27 = scen_price['High'].loc[2027, m]
    dec.append(dict(material_id=m, material=mk.loc[m, 'material'], kraljic=k.loc[m, 'kraljic'],
        mkt_avg2026=mk.loc[m, 'avg2026'], central2027=c27, high2027=h27,
        target_price=min(c27, ss.eff_price.min()), walk_away=h27,
        primary=ss.supplier_id.iloc[0], secondary=ss.supplier_id.iloc[1], third=ss.supplier_id.iloc[2],
        primary_risk=ss.risk_score.iloc[0], primary_price=ss.eff_price.iloc[0],
        ppv_pct=ppv_mat.get(m, np.nan), next_expiry=con[con.material_id == m].days_to_expiry.min()))
dec = pd.DataFrame(dec); dec.to_csv(f'{O}/decision_table.csv', index=False)

# ------------------------------------------------- 9. POWER BI EXPORTS (files imported by the report)
# Scenario results in long format: one row per scenario x price case
long_rows = []
for _, r in summary.iterrows():
    for case in ['Central', 'High', 'Low']:
        long_rows.append(dict(code=r.code, scenario=r.scenario, case=case,
                              ebitda_2027=round(r[f'ebitda27_riskadj_{case}']),
                              cum_2027_2032=round(r[f'cum_riskadj_{case}'])))
pd.DataFrame(long_rows).to_csv(f'{O}/scenarios_long.csv', index=False)
# Cash, costs, savings, disruption cost and implementation time per scenario (2027, central prices)
summary[['code', 'scenario', 'cash_tied', 'one_off', 'recurring', 'negotiation27', 'exp_disruption27', 'impl']] \
    .round(0).to_csv(f'{O}/scenario_facts.csv', index=False)
# Risk register (probabilities and weeks are ASSUMPTIONS; loss = weeks x weekly CM of affected products)
rr = risk_df.rename_axis('risk').reset_index()
rr['prods'] = rr.prods.apply(', '.join)
for col in ['p', 'weeks', 'loss_unmitigated', 'expected_loss']:
    rr[col] = pd.to_numeric(rr[col]).round(2)
rr.to_csv(f'{O}/risk_register.csv', index=False)
# Price paths 2027-2032 per case and material
ps = pd.concat(scen_price).rename_axis(['case', 'year']).reset_index()
ps.round(4).to_csv(f'{O}/price_scenarios.csv', index=False)

if __name__ == '__main__':
    print(dec.round(4).to_string())
    print('Power BI files written to', O)
