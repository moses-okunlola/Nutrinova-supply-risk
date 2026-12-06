"""NutriNova Day-2 (Envelope B): cocoa +35% spot shock. Scenarios S0/S1/S2, monthly, Jan-Dec 2027.
Usage: python cocoa_shock.py <data_dir> <out_dir>"""
import sys, pandas as pd, numpy as np
D, O = sys.argv[1], sys.argv[2]
import os; os.makedirs(O, exist_ok=True)
SHOCK = 0.35
K_IDX = float(__import__('os').environ.get('K_IDX', 0.50))          # assumed indexed share of a Mixed contract (range 0.30-0.70)
PREMIUM = float(__import__('os').environ.get('PREMIUM', 0.05))        # assumed premium on an early fixed-price renewal after the shock (range 0-10%)
FIX_SHARE = 0.60      # target share of 2027 cocoa under fixed price (dossier Decision 2)
HOLD = float(__import__('os').environ.get('HOLD', 0.015))          # holding cost per month on extra stock (capital 8%/yr + storage/insurance), assumption
PULL_MONTHS = int(__import__('os').environ.get('PULL_MONTHS', 3))  # months (Feb-Apr) of still-exposed volume bought forward on fixed CTR029 before 28 Jan 2027
SHOCK_MONTHS = int(float(__import__('os').environ.get('SHOCK_MONTHS', 12)))     # persistence (also reported for 12 weeks ~ 2.77 months)

mp = pd.read_csv(f'{D}/monthly_market_prices.csv'); mp = mp[mp.material_id == 'MAT05']
spot = float(mp[mp.month == '2026-12'].price_eur_per_unit.iloc[0])          # 8.2415
req = pd.read_csv(f'{D}/monthly_material_requirements.csv'); req = req[req.material_id == 'MAT05']
r26 = req[req.month.str.startswith('2026')].copy()
fc = pd.DataFrame({'month': [f'2027-{m:02d}' for m in range(1, 13)], 'kg': r26.required_quantity.values})  # constant volume
c = pd.read_csv(f'{D}/contracts.csv'); c = c[c.material_id == 'MAT05'].set_index('supplier_id')
p = pd.read_csv(f'{D}/purchases.csv', parse_dates=['order_date']).drop_duplicates()
p = p[(p.material_id == 'MAT05') & (p.order_date.dt.year == 2026) & (p.order_date <= '2026-11-28')]
share = (p.groupby('supplier_id').quantity.sum() / p.quantity.sum())             # actual 2026 purchase shares
inv = pd.read_csv(f'{D}/inventory.csv').set_index('material_id').loc['MAT05']
cover_months = inv.available_stock / inv.estimated_monthly_consumption
fin = pd.read_csv(f'{D}/monthly_product_financials.csv')
pr03 = fin[(fin.product_id == 'PR03') & fin.month.str.startswith('2026')]

def exposed_frac(sup, m, s1):
    """fraction of this supplier's volume paying spot in month m (1..12 of 2027)"""
    ct = c.loc[sup]; end_m = int(ct.end_date[5:7]) if ct.end_date.startswith('2027') else 13
    if m > end_m:                      # contract expired -> renewal at market price
        return 1.0
    return K_IDX if ct.pricing_type == 'Mixed' else (1.0 if ct.pricing_type == 'Indexed' else 0.0)

rows = []
for i, r in fc.iterrows():
    m = i + 1
    for scen in ['S0', 'S1', 'S2']:
        s_price = spot * (1 + SHOCK) if (scen != 'S0' and m <= SHOCK_MONTHS) else spot
        cost = 0.0; exp_kg = 0.0
        for sup, sh in share.items():
            kg = r.kg * sh; ct = c.loc[sup]
            f = exposed_frac(sup, m, scen)
            cost += kg * ((1 - f) * ct.contract_price_eur + f * s_price); exp_kg += kg * f
        if scen == 'S2':
            # M1: 60% of monthly requirement locked fixed from Feb (CTR029 early renewal / extension), at pre-shock contract price + premium
            fixed_kg = r.kg * FIX_SHARE; fixed_price = c.loc['FOU029'].contract_price_eur * (1 + PREMIUM)
            # remaining 40% keeps S1 exposure profile proportionally
            s1_cost = cost; s1_exp = exp_kg
            if m >= 2:
                avg_s1 = s1_cost / r.kg
                cost = fixed_kg * fixed_price + (r.kg - fixed_kg) * avg_s1
                exp_kg = s1_exp * (1 - FIX_SHARE)
            # M2: one month of exposed volume bought forward on CTR029 (fixed) in January, consumed in February
            if 2 <= m <= 1 + PULL_MONTHS:
                pulled = exp_kg
                cost -= pulled * (s_price - c.loc['FOU029'].contract_price_eur)
                cost += pulled * c.loc['FOU029'].contract_price_eur * HOLD * (m - 1.5)   # held from end-Jan to use
                exp_kg -= pulled
        rows.append(dict(month=r.month, scenario=scen, req_kg=r.kg, exposed_kg=exp_kg, purchase_cost=cost,
                         pnl_cost_dataset=r.kg * s_price))
out = pd.DataFrame(rows)
base = out[out.scenario == 'S0'].set_index('month').purchase_cost
out['extra_vs_S0'] = out.apply(lambda x: x.purchase_cost - base[x.month], axis=1)
impl = c.loc['FOU029'].name and 3000   # offers file: assumed fixed qualification/legal cost for FOU029 renewal
out.round(2).to_csv(f'{O}/cocoa_shock_monthly.csv', index=False)

expo = pd.DataFrame({'contract_id': c.contract_id, 'pricing_type': c.pricing_type, 'contract_price': c.contract_price_eur,
                     'end_date': c.end_date, 'purchase_share_2026': share}).reset_index()
expo['indexed_share_assumed'] = expo.pricing_type.map({'Mixed': K_IDX, 'Fixed': 0.0, 'Indexed': 1.0})
expo.round(4).to_csv(f'{O}/cocoa_exposure_by_contract.csv', index=False)

tot = out.groupby('scenario')[['purchase_cost', 'extra_vs_S0', 'exposed_kg', 'req_kg']].sum()
print('spot', spot, 'cover months (inventory scale)', round(cover_months, 2))
print(expo.round(3).to_string())
print(tot.round(0))
print(out.pivot(index='month', columns='scenario', values='extra_vs_S0').round(0))
print('exposed share S1 Jan', (out[(out.scenario=='S1')&(out.month=='2027-01')].exposed_kg/out[(out.scenario=='S1')&(out.month=='2027-01')].req_kg).round(3).values)
cm = pr03.contribution_margin_eur.sum() if 'contribution_margin_eur' in pr03 else None
print(pr03.columns.tolist()); print('PR03 2026 rev', pr03.revenue_eur.sum() if 'revenue_eur' in pr03 else '')

# ---------- TCO per kg of cocoa, 2027 renewal options (12 months, 60% of requirement) ----------
CAPITAL = 0.08        # cost of capital per year (payment-terms credit), assumption
LATE_COST = 0.05      # cost of a late delivery as % of price (expediting, rescheduling), assumption 2-10%
o = pd.read_csv(f'{D}/indicative_supplier_offers.csv'); o = o[o.material_id == 'MAT05'].set_index('supplier_id')
s = pd.read_csv(f'{D}/suppliers.csv').set_index('supplier_id')
pa = pd.read_csv(f'{D}/purchases.csv', parse_dates=['order_date']).drop_duplicates()
pa = pa[(pa.material_id == 'MAT05') & (pa.order_date <= '2026-11-28')]
late = (pa.delay_days > 0).groupby(pa.supplier_id).mean()
vol = fc.kg.sum() * FIX_SHARE
tco = []
for case in ['Before shock (indicative offers)', 'After shock (+35% spot)']:
    for sup in o.index:
        ct = c.loc[sup]
        if case.startswith('Before'):
            price = o.loc[sup, 'offered_price_eur_per_unit']
        elif ct.pricing_type == 'Fixed':          # Decision 1: fixed renewal at old price + premium
            price = ct.contract_price_eur * (1 + PREMIUM)
        else:                                      # mixed terms: indexed part moves with spot
            price = o.loc[sup, 'offered_price_eur_per_unit'] * (1 + SHOCK * K_IDX)
        comp = {
            'Purchase price': price,
            'Transport': o.loc[sup, 'assumed_transport_eur_per_unit'],
            'Late-delivery cost': late[sup] * LATE_COST * price,
            'Lead-time stock holding': price * HOLD * s.loc[sup, 'lead_time_days'] / 30,
            'Contract set-up': o.loc[sup, 'assumed_fixed_qualification_eur'] / vol,
            'Payment-terms credit': -price * CAPITAL * o.loc[sup, 'assumed_payment_days'] / 365,
        }
        for k, v in comp.items():
            tco.append(dict(case=case, supplier_id=sup, component=k, eur_per_kg=round(v, 4)))
tco = pd.DataFrame(tco)
tco.to_csv(f'{O}/cocoa_tco.csv', index=False)
print(tco.groupby(['case', 'supplier_id']).eur_per_kg.sum().round(2))
