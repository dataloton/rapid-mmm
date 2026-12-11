"""Business E's four geo experiments as registry records (fitting plan point 6).

The lift comes from source/truth/experiment_results.json (the dataset's own
readout). The spend changes are estimated from the clean media table
(campaign level), which scripts/business_e_generate.py rebuilds into
WORK_DIR/mmm/out/Mc.pkl; x comes from weekly.csv (what the models see).
Run from the repository root:

    python scripts/business_e_generate.py WORK_DIR
    python scripts/business_e_experiments.py WORK_DIR data/business_e/experiments
"""
import json
import sys
from pathlib import Path

import pandas as pd

repro, out = Path(sys.argv[1]), Path(sys.argv[2])
M = pd.read_pickle(repro / 'mmm/out/Mc.pkl')
M['week_start'] = pd.to_datetime(M.week_start)
W = pd.read_csv('data/business_e/weekly.csv', parse_dates=['date'])
res = {r['test']: r for r in json.load(open('data/business_e/source/truth/experiment_results.json', encoding='utf-8'))}
GEOS = ['atlantic', 'ontario', 'quebec', 'west']
Z = 1.6448536269514722

def weeks(a, b):
    return pd.date_range(a, b, freq='7D')

def regional(channel, region):
    m = M[(M.channel == channel) & (M.region == region)]
    return m.groupby('week_start').spend_cad.sum()

def share_counterfactual(channel, region, a, b, pre_weeks=26):
    """Weekly regional spend the test removed: the region's share of the other
    regions' regional spend over the pre_weeks before the test, applied to the
    other regions' regional spend in each test week."""
    t = weeks(a, b); pre = pd.date_range(end=pd.Timestamp(a) - pd.Timedelta(days=7), periods=pre_weeks, freq='7D')
    own = regional(channel, region).reindex(pre.union(t), fill_value=0)
    others = sum(regional(channel, r).reindex(pre.union(t), fill_value=0)
                 for r in ('Ontario', 'Quebec', 'West', 'Atlantic') if r != region)
    ratio = own[pre].sum() / others[pre].sum()
    assert own[t].sum() == 0, (channel, region, own[t].sum())
    return float((ratio * others[t]).mean()), float(ratio)

def x_weekly(col, geo, a, b):
    g = W[W.geo == geo].set_index('date')[col]
    return float(g[pd.Timestamp(a):pd.Timestamp(b)].mean())

def lift(r):
    per_pct = r['incremental_sales'] / r['lift_pct']          # currency per percentage point
    lo, hi = sorted((r['lo'] * per_pct, r['hi'] * per_pct))
    return {'estimate': float(r['incremental_sales']), 'se': round((hi - lo) / (2 * Z), 2),
            'ci': [round(lo, 2), round(hi, 2)], 'ci_level': 0.9,
            'method': "difference in differences (the dataset's own readout, source/truth/experiment_results.json)",
            'pct': {'estimate': r['lift_pct'], 'ci': [r['lo'], r['hi']], 'test_sales': r['test_sales']}}

READOUT_EXTRA_WEEKS = 2   # generator/05_did_experiments.py: post = start .. start + weeks + 2

def rec(id_, design, channel, test, geo, x, dx, notes):
    r = res[test]
    a, b = r['start_week'], r['end_week']
    notes = [*notes, f"The readout's post-period is the {r['weeks']} test weeks plus {READOUT_EXTRA_WEEKS} more "
                     "(generator/05_did_experiments.py), so measured_weeks is "
                     f"{r['weeks'] + READOUT_EXTRA_WEEKS}; its lift is over those weeks."]
    return {'schema_version': 1, 'id': id_, 'design_type': design, 'channel': channel,
            'outcome': 'revenue', 'currency': 'CAD', 'start_date': a, 'end_date': b, 'weeks': r['weeks'],
            'measured_weeks': r['weeks'] + READOUT_EXTRA_WEEKS,
            'geos': {'treatment': [geo], 'control': [g for g in GEOS if g != geo]},
            'spend': {'x': {geo: round(x, 2)}, 'delta_x': {geo: round(dx, 2)}},
            'lift': lift(r), 'source': 'simulated',
            'notes': [f"Business E test '{test}': {r['design']}.", *notes,
                      'Written 2026-12-09 from source/truth/experiment_results.json (plan point 6), before the calibrated fit.']}

out.mkdir(parents=True, exist_ok=True)
R = []
cf, ratio = share_counterfactual('TV', 'Atlantic', '2026-07-20', '2026-09-07')
x = x_weekly('tv_spend', 'atlantic', '2026-07-20', '2026-09-07') + cf
R.append(rec('e-tv-go-dark-atlantic', 'go_dark', 'tv', 'TV switched off', 'atlantic', x, -cf, [
    f"Only Atlantic's regional TV buy stopped; national TV allocated to the region kept running. The removed spend is estimated as Atlantic's share of the other regions' regional TV over the 26 weeks before ({ratio:.4f}) times their regional TV in each test week; x is the region's weekly TV in the data plus that.",
    'A go-dark measures the experiment (in window, with carryover continuing after), not switch-off ROI: calibrate against each model\'s prediction of this test.']))
cf, ratio = share_counterfactual('Paid Search', 'West', '2026-05-11', '2026-06-29')
x = x_weekly('search_spend', 'west', '2026-05-11', '2026-06-29') + cf
R.append(rec('e-search-pause-west', 'go_dark', 'search', 'Paid search paused', 'west', x, -cf, [
    f"Only product and regional search paused; national brand search kept running, so only the paused part is the treatment. Its spend is estimated as West's share of the other regions' regional search over the 26 weeks before ({ratio:.4f}) times their regional search in each test week."]))
R[-1]['exclude_from_calibration'] = (
    "the readout (-933,257, 5.8 per removed dollar) is about twice the generator's true lift for this exact "
    "test (-476,187 over the readout's 10 weeks, 2.9 per dollar; data/business_e/test_truth.json). The spend "
    "change matches the clean data; between the readout's pre weeks and the test, West moved against the "
    "other regions by about 2.6 log points for reasons other than search (app adoption -1.74, consideration "
    "-0.46, other media -0.38). Not used until the reviewer decides how to re-read it.")
reg = regional('Paid Social', 'Quebec').reindex(weeks('2026-01-05', '2026-02-16'), fill_value=0)
dx = float(reg.mean() / 2)
x = x_weekly('social_spend', 'quebec', '2026-01-05', '2026-02-16') - dx
R.append(rec('e-social-double-quebec', 'scale_up', 'social', 'Paid social doubled', 'quebec', x, dx, [
    "Quebec's regional paid social was doubled, so the added spend is half its regional paid social in the test weeks; x is the region's weekly social in the data less that."]))
R[-1]['exclude_from_calibration'] = (
    "the readout (+467,845, 19.1 per added dollar) is about 9 times the generator's true lift for this exact "
    "test (51,548 over the readout's 9 weeks, 2.1 per dollar; data/business_e/test_truth.json). The spend change "
    "matches the clean data; the readout compares Jan-Feb 2026 with Sep-Oct 2025, and over that gap Quebec moved "
    "against the other regions by about 3.9 log points for reasons other than social (consideration 2.35, other "
    "media 0.84, app adoption 0.69). Not used until the reviewer decides how to re-read it.")
up = M[M.campaign_id.astype(str) == 'BRAND_ONT_TEST'].groupby('week_start').spend_cad.sum()
dx = float(up.reindex(weeks('2026-03-02', '2026-04-20'), fill_value=0).mean())
x = x_weekly('olv_spend', 'ontario', '2026-03-02', '2026-04-20') - dx
R.append(rec('e-olv-heavy-up-ontario', 'scale_up', 'olv', 'Brand online video heavy-up', 'ontario', x, dx, [
    "The added spend is the booked test campaign (BRAND_ONT_TEST) in the clean media table; x is Ontario's weekly OLV in the data less that.",
    'The readout is negative for added spend and its interval covers zero.']))
R[-1]['exclude_from_calibration'] = (
    "the readout is negative for added spend (-723,002, -4.7 per dollar; 90% interval covers zero): no evidence "
    "of a positive effect from the heavy-up. It can't scale an ROI prior and isn't a lift to fit to "
    "(Youssef, 2026-12-09).")
sys.path.insert(0, 'src')
from rapid_mmm import registry
REGISTERED_AT = '2026-12-09T23:00:00Z'   # fixed so a rerun writes the same files
for r in R:
    v = registry.register(out, r, now=REGISTERED_AT)
    print(r['id'], 'revision', v['revision'], v['spend'], v['lift']['estimate'], v['lift']['se'],
          round(v['lift']['estimate'] / (v['spend']['delta_x'][list(v['spend']['delta_x'])[0]] * v['weeks']), 3))
