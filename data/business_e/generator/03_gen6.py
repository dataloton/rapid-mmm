"""Synthetic Canadian FMCG MMM data, v6: v5 plus messaging themes with their own carry-over, app adoption behind in-app
messaging, CRM holdout-group tests, trade spend (discount funding, flyer features, in-store displays, post-promotion dip)
and promotion fatigue on brand consideration. All v6 additions draw from a separate random stream (rng6), so with every
layer switched off the script reproduces v5 exactly.

v5: v4 plus geo experiments, a planted TV/video x search synergy, a consistent holiday peak,
organic search split into branded and generic clicks by population, CRM engagement by medium, and realistic search delivery.

Media is planned the way a brand would buy it: offline channels run in flights with dark
quarters, digital video and display run campaigns with gaps, search and social are always on,
there is a company-wide budget freeze in mid-2025, and rows exist only in weeks a vendor spent.
CRM is split into Email, Push Notification, SMS and In-App Message with their own audiences.
"""
import json
import numpy as np
import pandas as pd
import numpy.linalg as la

rng = np.random.default_rng(20261118)
rng6 = np.random.default_rng(6)          # v6 additions only
import os
LAYERS = {k: os.environ.get('V6_' + k.upper(), '1') == '1' for k in ['messaging', 'app', 'trade', 'fatigue']}
BASE = os.environ['BUSINESS_E_BASE'].rstrip('/') + '/'   # rapid-mmm copy: was the original workspace root
W0 = BASE + 'work/'
OUT = os.environ.get('V6_OUT', BASE + 'work6/')
m0 = pd.read_pickle(W0 + 'seed_m.pkl'); s0 = pd.read_pickle(W0 + 'seed_s.pkl'); E = pd.read_pickle(W0 + 'E.pkl')   # rapid-mmm copy: seed_ names
YEARS = {2024: pd.Timestamp('2024-01-08'), 2025: pd.Timestamp('2025-01-06'), 2026: pd.Timestamp('2026-01-05')}
NW = 156
REG = ['Ontario', 'Quebec', 'West', 'Atlantic']
ABBR = {'Ontario': 'ONT', 'Quebec': 'QUE', 'West': 'WES', 'Atlantic': 'ATL'}
POP = {'Ontario': 16.2e6, 'Quebec': 9.1e6, 'West': 13.35e6, 'Atlantic': 2.67e6}
PAID = ['TV', 'Connected TV', 'Video (OLV)', 'Programmatic Video', 'Paid Social', 'Paid Search', 'P-Max',
        'Display', 'Programmatic', 'Radio', 'Print', 'Out of Home', 'Digital Out of Home']
CRM = ['CRM - Email', 'CRM - Push Notification', 'CRM - SMS', 'CRM - In-App Message']
ALWAYS_ON = ['Paid Search', 'P-Max', 'Paid Social']
FLAT_IMP = ['Paid Search', 'P-Max', 'Organic Search', 'Referrals']
G = {2024: dict(zip(PAID, [1.08, .85, .93, .92, .90, .96, .82, 1.00, .95, 1.05, 1.12, 1.00, .92])),
     2025: dict(zip(PAID, [1.0] * 13)),
     2026: dict(zip(PAID, [.94, 1.15, 1.06, 1.07, 1.10, 1.03, 1.15, .97, 1.04, .96, .88, 1.02, 1.08]))}
# Planted demand-media returns (revenue per dollar) and carry-over
ROI = dict(zip(PAID, [1.6, 1.4, 1.5, 0.9, 2.2, 3.2, 2.6, 0.7, 0.9, 1.1, 0.5, 0.8, 0.9]))
DECAY = dict(zip(PAID, [.6, .5, .4, .4, .3, .1, .1, .2, .2, .4, .3, .6, .5]))
HALF_SAT = dict(zip(PAID, [1.0, 1.0, 1.0, 1.0, 1.1, 1.4, 1.3, 0.9, 0.9, 0.9, 0.8, 1.0, 0.9]))
CRM_SHARE = dict(zip(CRM, [0.015, 0.006, 0.009, 0.004]))       # planted share of sales
CRM_DECAY = dict(zip(CRM, [0.3, 0.1, 0.0, 0.2]))
GROUPS = {'brand_tv_ctv': ['TV', 'Connected TV'], 'brand_online_video': ['Video (OLV)', 'Programmatic Video'],
          'brand_social': ['Paid Social'], 'brand_digital': ['Paid Search', 'P-Max', 'Display', 'Programmatic'],
          'brand_audio_ooh_print': ['Radio', 'Print', 'Out of Home', 'Digital Out of Home']}
W_BRAND = {'brand_tv_ctv': .060, 'brand_online_video': .030, 'brand_social': .022, 'brand_digital': .012, 'brand_audio_ooh_print': .026}
BRAND_DECAY, CONS_ON_AW, SALES_ON_CONS = 0.90, 0.7, 0.5
DIRECT_BRAND_SHARE = {'brand_tv_ctv': .005, 'brand_online_video': .002, 'brand_social': .002, 'brand_digital': .001, 'brand_audio_ooh_print': .001}
t_all = np.arange(NW); yi_all = t_all // 52; woy_all = t_all % 52
SYNERGY = {('TV', 'Paid Search'): .012, ('Video (OLV)', 'Paid Search'): .008}   # planted share of sales from running both
MSG_CH = ['TV', 'Video (OLV)']                          # performance campaigns on these carry a message theme (always-on social is not separable)
THEMES = ['Brand story', 'Offer-led']
MSG_DECAY = {'TV': {'Brand story': .80, 'Offer-led': .05}, 'Video (OLV)': {'Brand story': .80, 'Offer-led': .05}}
MSG_ROI = {'Brand story': 1.0, 'Offer-led': 1.2}
W_STORY = .02                                            # brand-story performance media also builds consideration (offer-led does not)      # relative to the channel's planted return
APP_PEN = {'Ontario': .11, 'Quebec': .08, 'West': .12, 'Atlantic': .07}   # app users as a share of population by end of 2026
APP_MID = {'Ontario': 66, 'Quebec': 84, 'West': 58, 'Atlantic': 96}         # adoption takes off at different times by region
APP_EL = 0.9                                             # log sales per unit of app penetration (app users buy more)
FEAT_LIFT, DISP_LIFT = .10, .15                          # flyer feature and in-store display, log lift
DIP1, DIP2 = -.0035, -.0015                              # post-promotion dip per point of discount, 1 and 2 weeks after
FATIGUE = -0.25                                          # log consideration per unit of trailing 13-week promotion share
OFF_INVOICE = .03                                        # off-invoice allowance, share of gross sales
HOL_LIFT = {45: .06, 46: .10, 47: .12, 48: .14, 49: .12, 50: .08, 51: -.04}       # consistent holiday peak every year (week of year index)
FREEZE = (t_all >= 52 + 27) & (t_all <= 52 + 32)      # mid-2025 company-wide budget freeze

wk = m0[m0.data_quality_flag.isna()].groupby('week_number').spend_cad.sum()
SEASON = np.tile((wk / wk.mean()).values, 3)


def on(pace, start, length, level=1.0):
    pace[max(start, 0):min(start + length, NW)] = level


# National brand campaigns: two or three bursts a year, kept clear of the mid-2025 budget freeze
CAMPAIGNS = []
for y in range(3):
    k = rng.choice([1, 2], p=[.45, .55])          # one or two flights earlier in the year, plus a holiday flight every year
    while True:
        starts = sorted(rng.choice(np.arange(2, 30), k, replace=False)) + [41]
        lens = [int(rng.integers(6, 10)) for _ in starts]
        clash = any(FREEZE[52 * y + st:52 * y + st + L].any() for st, L in zip(starts, lens))
        lens[-1] = 7
        if (len(starts) < 2 or min(np.diff(starts)) >= 11) and not clash:
            break
    CAMPAIGNS += [(52 * y + st, L) for st, L in zip(starts, lens)]

CAMP_JOIN = {'TV': .85, 'Connected TV': .8, 'Video (OLV)': .9, 'Programmatic Video': .5, 'Display': .7, 'Programmatic': .5,
             'Radio': .4, 'Print': .3, 'Out of Home': .5, 'Digital Out of Home': .5}


def national_flights(c):
    """Company-level calendar for a channel: (start, length, is_brand_campaign). Brand campaigns come first;
    some channels add product-only flights of their own."""
    fl = []
    for s0_, L in CAMPAIGNS:
        if rng.random() < CAMP_JOIN[c]:
            if c == 'Out of Home': s0_, L = 4 * (s0_ // 4), 4 * int(np.ceil(L / 4))
            fl.append((s0_, L, True))
    for y in range(3):
        y0 = 52 * y
        extra = []
        if c == 'TV' and rng.random() < .3: extra = [(rng.integers(0, 46), rng.integers(4, 7))]
        elif c == 'Connected TV' and rng.random() < .5: extra = [(rng.integers(0, 46), rng.integers(3, 6))]
        elif c == 'Video (OLV)': extra = [(rng.integers(0, 46), rng.integers(4, 8)) for _ in range(rng.integers(0, 3))]
        elif c == 'Programmatic Video' and rng.random() < .6: extra = [(rng.integers(0, 46), rng.integers(3, 6))]
        elif c == 'Display': extra = [(rng.integers(0, 45), rng.integers(4, 9)) for _ in range(rng.integers(1, 4))]
        elif c == 'Programmatic': extra = [(rng.integers(0, 42), rng.integers(5, 10)) for _ in range(rng.integers(1, 3))]
        elif c == 'Radio':
            extra = [(13 * q + rng.integers(0, 9), rng.integers(3, 6)) for q in rng.choice([1, 3, 0, 2], rng.integers(1, 3), replace=False, p=[.35, .35, .15, .15])]
        elif c == 'Print': extra = [(w + rng.integers(0, 4), rng.integers(1, 3)) for w in rng.choice([10, 33, 46], rng.integers(0, 2), replace=False)]
        elif c == 'Out of Home': extra = [(4 * k, 4) for k in rng.choice(13, rng.integers(0, 2), replace=False)]
        elif c == 'Digital Out of Home': extra = [(4 * k, rng.integers(2, 4)) for k in rng.choice(12, rng.integers(1, 3), replace=False)]
        fl += [(y0 + st, L, False) for st, L in extra]
    return fl


PART = {'TV': .85, 'Connected TV': .7, 'Video (OLV)': .75, 'Programmatic Video': .6, 'Display': .7, 'Programmatic': .65,
        'Radio': .7, 'Print': .8, 'Out of Home': .6, 'Digital Out of Home': .6}
NAT = {c: national_flights(c) for c in PAID if c not in ALWAYS_ON}


def demand_plan(c, prod, reg, elig):
    """Weekly pace for one channel in one product-region: always-on, or opting into national flights."""
    p = np.zeros(NW)
    if not elig:
        return p
    if c == 'Paid Search':
        p[:] = 1.0
        for y in range(3):
            if rng.random() < .3: on(p, 52 * y + rng.integers(0, 49), rng.integers(2, 4), 0.0)
    elif c == 'P-Max':
        p[18 + rng.integers(0, 9):] = 1.0                  # P-Max rolled out from May 2024
    elif c == 'Paid Social':
        p[:] = .45
        for y in range(3):
            for _ in range(rng.integers(2, 5)): on(p, 52 * y + rng.integers(0, 47), rng.integers(3, 7), rng.uniform(1.6, 2.4))
            if rng.random() < .4: on(p, 52 * y + rng.integers(0, 45), rng.integers(3, 9), 0.0)
    else:
        for s, L, _ in NAT[c]:
            if rng.random() < PART[c]:
                jit = 0 if c == 'Out of Home' else rng.integers(-1, 2)
                on(p, s + jit, max(1, L + (0 if c == 'Out of Home' else rng.integers(-1, 2))), rng.uniform(.8, 1.2))
    return p


# ---------------- plan ----------------
prods = sorted(s0.product_id.unique())
TV_ELIG = {p: rng.random() < .75 for p in prods}
PRINT_ELIG = {p: rng.random() < .55 for p in prods}
COMPANY_Q = np.ones(12)
for y in range(3):
    hi, lo = rng.choice(4, 2, replace=False); COMPANY_Q[4 * y + hi] = rng.uniform(1.5, 1.8); COMPANY_Q[4 * y + lo] = rng.uniform(.4, .6)
QMULT = {(p, r): np.repeat(COMPANY_Q * rng.uniform(.85, 1.15, 12), 13) for p in prods for r in REG}
PLAN = {}
for c in PAID:
    for p in prods:
        for r in REG:
            elig = True
            if c == 'TV': elig = TV_ELIG[p]
            if c == 'Print': elig = PRINT_ELIG[p]
            if c in ('Programmatic Video', 'Digital Out of Home') and r == 'Atlantic': elig = False
            pace = demand_plan(c, p, r, elig) * QMULT[(p, r)]
            if c in ALWAYS_ON:
                pace = pace * SEASON
                pace[FREEZE] *= .5
            else:
                pace[FREEZE] = 0
            PLAN[(c, p, r)] = pace
    scale = np.mean([PLAN[(c, p, r)].mean() for p in prods for r in REG])
    for p in prods:
        for r in REG:
            PLAN[(c, p, r)] = PLAN[(c, p, r)] / scale

# ---------------- geo experiments (2026) ----------------
EXPERIMENTS = []
tv_on = np.mean([PLAN[('TV', p, 'Atlantic')] > 0 for p in prods], axis=0) > .3
best, cur = (0, 0), 0
for t in range(132, 142):
    cur = cur + 1 if tv_on[t] else 0
    if cur > best[1]: best = (t - cur + 1, cur)
tv_s, tv_L = best[0], min(best[1], 8)
if tv_L < 5:                                  # make sure a national TV flight exists to switch off
    tv_s, tv_L = 132, 8
    for p in prods:
        for r in REG:
            if TV_ELIG[p]: PLAN[('TV', p, r)][tv_s:tv_s + tv_L] = np.maximum(PLAN[('TV', p, r)][tv_s:tv_s + tv_L], np.mean([PLAN[('TV', q, r)][PLAN[('TV', q, r)] > 0].mean() for q in prods if TV_ELIG[q]]))
for p in prods: PLAN[('TV', p, 'Atlantic')][tv_s:tv_s + tv_L] = 0
EXPERIMENTS.append(dict(test='TV switched off', channel='TV', region='Atlantic', start=tv_s, weeks=tv_L, design='Regional TV paused in Atlantic while it ran in the other regions'))
for p in prods: PLAN[('Paid Social', p, 'Quebec')][104:111] *= 2
EXPERIMENTS.append(dict(test='Paid social doubled', channel='Paid Social', region='Quebec', start=104, weeks=7, design='Paid social budget doubled in Quebec only'))
for p in prods: PLAN[('Paid Search', p, 'West')][122:130] = 0
EXPERIMENTS.append(dict(test='Paid search paused', channel='Paid Search', region='West', start=122, weeks=8, design='Product and regional paid search paused in West; national brand search kept running'))
EXPERIMENTS.append(dict(test='Brand online video heavy-up', channel='Video (OLV)', region='Ontario', start=112, weeks=8, design='Extra brand online video in Ontario on top of the national plan'))
OLV_UP = (112, 8)

BPLAN = {}
for c in PAID:
    p = np.zeros(NW)
    if c in ('Paid Search', 'P-Max'):
        p[:] = .6 * SEASON
        if c == 'P-Max': p[:18] = 0
        for s_, L in CAMPAIGNS: p[s_:s_ + L] *= 1.8
    elif c == 'Paid Social':
        p[:] = .2
        for s_, L in CAMPAIGNS: p[s_:s_ + L] = rng.uniform(1.6, 2.3)
    else:
        for s_, L, is_c in NAT[c]:
            if is_c: p[s_:s_ + L] = rng.uniform(1.6, 2.3)
    p[FREEZE] = p[FREEZE] * .5 if c in ALWAYS_ON else 0
    BPLAN[c] = p / p.mean() if p.mean() > 0 else p

# ---------------- media rows ----------------
base = m0[(m0.data_quality_flag.isna()) | (m0.data_quality_flag != 'Potential duplicate row - duplicate record')]
base = base[base.channel != 'CRM']
st = base[base.data_quality_flag.isna()].groupby(['channel', 'vendor', 'funnel', 'campaign_id']).agg(
    mu=('spend_cad', 'mean'), imu=('impressions', 'mean'), isd=('impressions', 'std'))
meta = base.drop_duplicates(['channel', 'vendor', 'funnel', 'campaign_id']).set_index(['channel', 'vendor', 'funnel', 'campaign_id'])
cl = base[(base.data_quality_flag.isna()) & (base.impressions > 0)].copy()
cl['cpm'] = cl.spend_cad / cl.impressions * 1000; cl['ctr'] = cl.clicks / cl.impressions
chs = cl.groupby('channel').agg(cpm=('cpm', 'mean'), ctr=('ctr', 'mean'))
VEND_P = {'Display': .5, 'Programmatic': .6}
weeks = pd.DatetimeIndex([YEARS[2024 + i // 52] + pd.Timedelta(days=7 * (i % 52)) for i in range(NW)])
def theme_calendar():
    off = np.zeros(NW, bool)
    for y in range(3):
        for _ in range(rng6.integers(3, 5)):
            s_ = 52 * y + rng6.integers(2, 38); off[s_:s_ + rng6.integers(3, 7)] = True
        q4 = rng6.choice(3)                    # holiday messaging differs by year so it is not tied to the season
        if q4 == 1: off[52 * y + 44:52 * y + 50] = True
        if q4 == 2: off[52 * y + 46:52 * y + 51] = True
    return off
THEME_NAT = {c: theme_calendar() for c in MSG_CH}
THEME = {}
for c in MSG_CH:
    for p in sorted(s0.product_id.unique()):
        for r in REG:
            flip = rng6.random(NW) < .08         # a few product-region weeks run the other message
            THEME[(c, p, r)] = THEME_NAT[c] ^ flip
parts = []
for key, row in st.iterrows():
    c, v, f, cid = key; mt = meta.loc[key]
    if c in ('Organic Search', 'Referrals'):
        sp = np.zeros(NW)
        imp = np.clip(row.imu * np.array([.95, 1.0, 1.06])[yi_all] + row.isd * rng.standard_normal(NW), 1000, None)
    else:
        if f == 'Upper':
            pace = BPLAN[c]
        else:
            pace = PLAN[(c, mt.product_id, mt.region)]
        nv = st.loc[c].index.get_level_values(0).nunique()
        pv = VEND_P.get(c, .75) if nv > 2 else 1.0
        if pv < 1:   # vendor rotation: each flight uses a subset of vendors
            active = pace > 0
            flight = np.cumsum(np.r_[active[0], active[1:] & ~active[:-1]]) * active
            keep = {k: rng.random() < pv for k in np.unique(flight[flight > 0])}
            vm = np.array([keep.get(k, False) / pv if k > 0 else 0 for k in flight])
        else:
            vm = np.ones(NW)
        g = np.array([G[2024 + y][c] for y in yi_all])
        sp = row.mu * g * pace * vm * np.exp(.18 * rng.standard_normal(NW))
        if c in ('Paid Search', 'P-Max'):
            imp = sp / {'Paid Search': 35.0, 'P-Max': 12.0}[c] * 1000 * np.exp(.12 * rng.standard_normal(NW))
        elif c in FLAT_IMP:
            imp = row.imu * np.clip(pace * vm, 0, None) ** .6 * np.exp(.1 * rng.standard_normal(NW))
        else:
            cpm = chs.cpm[c] * rng.uniform(.84, 1.2, NW) * np.array([.975, 1.0, 1.025])[yi_all]
            imp = sp / cpm * 1000
    d = pd.DataFrame({'week_start': weeks, 'week_number': woy_all + 1, 'year': 2024 + yi_all, 'channel': c, 'vendor': v,
                      'funnel': f, 'campaign_id': cid, 'campaign_name': mt.campaign_name, 'product_id': mt.product_id,
                      'product_name': mt.product_name, 'region': mt.region, 'spend_cad': sp.round(2), 'impressions': imp.round().astype(int)})
    if c not in ('Organic Search', 'Referrals'):
        d = d[d.spend_cad > 0]
    d['message_theme'] = None
    if LAYERS['messaging'] and c in MSG_CH and f != 'Upper':
        off = THEME[(c, mt.product_id, mt.region)][(d.week_start.values - weeks[0].to_datetime64()).astype('timedelta64[D]').astype(int) // 7]
        d1, d2 = d[~off].copy(), d[off].copy()
        d1['message_theme'] = 'Brand story'; d2['message_theme'] = 'Offer-led'
        d1['campaign_id'] = d1.campaign_id + '_STORY'; d2['campaign_id'] = d2.campaign_id + '_OFFER'
        d1['campaign_name'] = d1.campaign_name + ' | Brand story'; d2['campaign_name'] = d2.campaign_name + ' | Offer-led'
        d = pd.concat([d1, d2])
    parts.append(d)
# Ontario heavy-up of brand online video: extra national-style rows booked for Ontario only
olv_up = [d for d in parts if (d.channel == 'Video (OLV)').all() and (d.funnel == 'Upper').all() and len(d)]
if olv_up:
    tmpl = olv_up[0]; wk_up = weeks[OLV_UP[0]:OLV_UP[0] + OLV_UP[1]]
    nat_w = pd.concat(olv_up).groupby('week_start').spend_cad.sum()
    lvl = nat_w[nat_w > 0].mean() * POP['Ontario'] / sum(POP.values()) * 2.0
    sp_up = lvl * np.exp(.1 * rng.standard_normal(len(wk_up)))
    cpm_up = chs.cpm['Video (OLV)'] * rng.uniform(.9, 1.1, len(wk_up))
    parts.append(pd.DataFrame({'week_start': wk_up, 'week_number': woy_all[OLV_UP[0]:OLV_UP[0] + OLV_UP[1]] + 1, 'year': 2026, 'channel': 'Video (OLV)',
        'vendor': tmpl.vendor.iloc[0], 'funnel': 'Upper', 'campaign_id': 'BRAND_ONT_TEST', 'campaign_name': 'Brand | Ontario | Online video heavy-up test',
        'product_id': 'ALL', 'product_name': 'All products', 'region': 'Ontario', 'spend_cad': sp_up.round(2), 'impressions': (sp_up / cpm_up * 1000).round().astype(int)}))
media = pd.concat(parts, ignore_index=True)
n = len(media)
media['clicks'] = (media.impressions * media.channel.map(chs.ctr).values * rng.uniform(.75, 1.25, n)).round().astype(int)
media.loc[media.channel.isin(['TV', 'Radio', 'Print', 'Out of Home', 'Digital Out of Home']), 'clicks'] = 0   # offline media cannot be clicked
media['opens'] = 0
vid = media.channel.isin(['TV', 'Connected TV', 'Video (OLV)', 'Programmatic Video']).values
media['video_views'] = np.where(vid, media.impressions * rng.uniform(.18, .48, n), 0).round().astype(int)
media['reach_estimate'] = (media.impressions * rng.uniform(.55, .85, n)).round().astype(int)
media['source_status'] = 'Reported'; media['data_quality_flag'] = None

# ---------------- promotions (needed by CRM and sales) ----------------
prate = s0.groupby('region').promotion_flag.mean()
s25 = s0.set_index(['product_id', 'region', 'week_number'])
PROMO = {}
for p in prods:
    for r in REG:
        arr = np.zeros(NW, int); prev = 0
        for t in range(NW):
            if yi_all[t] == 1:
                arr[t] = int(s25.promotion_depth_pct[(p, r, woy_all[t] + 1)])
            else:
                promo = rng.random() < (.45 if prev else prate[r] * (.82 if woy_all[t] < 44 else 1.15))
                arr[t] = int(rng.choice([10, 15, 20, 25], p=[.275, .286, .275, .164])) if promo else 0
                prev = promo
        PROMO[(p, r)] = arr

FEATURE, DISPLAY = {}, {}
for p in prods:
    for r in REG:
        pr_ = PROMO[(p, r)] > 0
        FEATURE[(p, r)] = (rng6.random(NW) < np.where(pr_, .50, .05)).astype(int) if LAYERS['trade'] else np.zeros(NW, int)
        DISPLAY[(p, r)] = (rng6.random(NW) < np.where(pr_, .30, .07)).astype(int) if LAYERS['trade'] else np.zeros(NW, int)

# ---------------- CRM by medium ----------------
names = s0.drop_duplicates('product_id').set_index('product_id').product_name
SEG = {p: rng.uniform(.2, .45) for p in prods}
APP_LAUNCH, SMS_LAUNCH = 19, 52       # app (push, in-app) from May 2024; SMS programme from January 2025
HOLIDAY = np.isin(woy_all, [46, 47, 48, 49, 50, 33, 34])
APP_USERS = {}
for r in REG:
    ramp = np.where(t_all >= APP_LAUNCH, 1 / (1 + np.exp(-(t_all - APP_MID[r]) / 12)), 0)
    ramp = np.where(t_all >= APP_LAUNCH, ramp - ramp[APP_LAUNCH], 0) / (ramp[-1] - ramp[APP_LAUNCH])
    APP_USERS[r] = POP[r] * APP_PEN[r] * ramp * np.exp(.03 * rng6.standard_normal(NW))
IAM_FREQ = {}
crm_rows = []; CRM_VOL = {}
for p in prods:
    for r in REG:
        pr = PROMO[(p, r)] > 0; deep = PROMO[(p, r)] >= 15; growth = 1 + .12 * t_all / NW
        aud = SEG[p] * growth
        n_email = (rng.random(NW) < .35).astype(int) + (pr & (rng.random(NW) < .7)) + (HOLIDAY & (rng.random(NW) < .3))
        n_push = np.where(t_all >= APP_LAUNCH, rng.poisson(.6, NW) + pr * rng.poisson(1.5, NW), 0)
        n_sms = np.where((t_all >= SMS_LAUNCH) & deep & (rng.random(NW) < .6), 1 + (rng.random(NW) < .3), 0)
        n_iam = np.where(t_all >= APP_LAUNCH, 3, 0) * np.clip((t_all - APP_LAUNCH) / 26, 0, 1)
        spec = {'CRM - Email': (POP[r] * .08, n_email, .97, .022, .0012, 'Salesforce Marketing Cloud'),
                'CRM - Push Notification': (POP[r] * .015, n_push, .90, 0.0, .0002, 'Braze'),
                'CRM - SMS': (POP[r] * .006, n_sms, .98, .07, .012, 'Twilio'),
                'CRM - In-App Message': (POP[r] * .02, n_iam, 1.0, .012, .0001, 'Braze')}
        OPEN = {'CRM - Email': .28, 'CRM - Push Notification': .052, 'CRM - SMS': 0.0, 'CRM - In-App Message': 0.0}
        for c, (lst, nsend, dlv, ctr, cps, vend) in spec.items():
            if c == 'CRM - In-App Message':
                aud_t = lst * aud * np.clip((t_all - APP_LAUNCH) / 26, 0, 1) * np.exp(.08 * rng.standard_normal(NW))
                if LAYERS['app']:      # in-app reaches app users; how often they are messaged varies by campaign
                    freq = rng6.choice([0, 1, 2, 3, 4, 5, 6], NW, p=[.08, .17, .2, .2, .15, .12, .08]) * (t_all >= APP_LAUNCH)
                    aud_t = APP_USERS[r] * SEG[p] * .5 * np.exp(.05 * rng6.standard_normal(NW)); nsend = freq
                    IAM_FREQ[(p, r)] = freq
                delivered = aud_t * nsend * (1 + .5 * pr)
                reach = aud_t * (nsend > 0)
            else:
                delivered = lst * aud * nsend * dlv * np.exp(.05 * rng.standard_normal(NW))
                reach = lst * aud * (nsend > 0) * dlv
            CRM_VOL[(c, p, r)] = delivered
            act = delivered > 0
            if not act.any():
                continue
            cid = f'{p}_{ABBR[r]}_CRM'
            crm_rows.append(pd.DataFrame({'week_start': weeks[act], 'week_number': woy_all[act] + 1, 'year': 2024 + yi_all[act],
                'channel': c, 'vendor': vend, 'funnel': 'Lower', 'campaign_id': cid, 'campaign_name': f'{names[p]} | {r} | CRM',
                'product_id': p, 'product_name': names[p], 'region': r, 'spend_cad': (delivered[act] * cps).round(2),
                'impressions': delivered[act].round().astype(int), 'clicks': (delivered[act] * ctr * rng.uniform(.8, 1.2, act.sum())).round().astype(int),
                'opens': (delivered[act] * OPEN[c] * rng.uniform(.85, 1.15, act.sum())).round().astype(int),
                'video_views': 0, 'reach_estimate': reach[act].round().astype(int), 'source_status': 'Reported', 'data_quality_flag': None}))
media = pd.concat([media] + crm_rows, ignore_index=True)


# ---------------- planted effects ----------------
def adstock(a, lam):
    out = np.empty_like(a, dtype=float); prev = a[..., :4].mean(-1) * 0
    for t in range(a.shape[-1]):
        prev = a[..., t] + lam * prev; out[..., t] = prev
    return out


def hill(x, k, s=1.3):
    x = np.clip(x, 0, None); return x ** s / (x ** s + k ** s)


ml = media[media.funnel != 'Upper']
own = ml.groupby(['channel', 'product_id', 'region', 'week_start']).spend_cad.sum()
paid_ml = ml[ml.channel.isin(PAID)].groupby('channel').spend_cad.sum(); ml_share = paid_ml / paid_ml.sum()
FEAT = {}; EFF = {(p, r): np.zeros(NW) for p in prods for r in REG}; key_out = {'demand': {}, 'crm': {}, 'brand_direct': {}}
key_out['messaging'] = {}
own_th = ml[ml.message_theme.notna()].groupby(['channel', 'message_theme', 'product_id', 'region', 'week_start']).spend_cad.sum()
for c in PAID:
    F = {}
    for p in prods:
        for r in REG:
            try:
                s = own.loc[(c, p, r)].reindex(weeks, fill_value=0).values
            except KeyError:
                s = np.zeros(NW)
            stock = adstock(s, DECAY[c]); ref = stock[s > 0].mean() if (s > 0).any() else 1
            F[(p, r)] = hill(stock / ref, HALF_SAT[c])
    FEAT[c] = F
    if LAYERS['messaging'] and c in MSG_CH:     # each message has its own carry-over and return
        key_out['messaging'][c] = {}
        for th in THEMES:
            Ft = {}
            for p in prods:
                for r in REG:
                    try:
                        s = own_th.loc[(c, th, p, r)].reindex(weeks, fill_value=0).values
                    except KeyError:
                        s = np.zeros(NW)
                    stock = adstock(s, MSG_DECAY[c][th]); ref = stock[s > 0].mean() if (s > 0).any() else 1
                    Ft[(p, r)] = hill(stock / ref, HALF_SAT[c])
            sh_t = own_th.loc[(c, th)].sum() / paid_ml.sum()
            share = ROI[c] * MSG_ROI[th] * .75 * sh_t / 12.0
            B = share / np.mean([Ft[k].mean() for k in Ft])
            for k in Ft: EFF[k] += B * Ft[k]
            key_out['messaging'][c][th] = {'planted_roi': ROI[c] * MSG_ROI[th], 'target_share_of_sales': round(share, 5), 'decay': MSG_DECAY[c][th], 'half_saturation': HALF_SAT[c], 'spend_share_of_channel': round(float(own_th.loc[(c, th)].sum() / own.loc[c].sum()), 3)}
        continue
    share = ROI[c] * .75 * ml_share[c] / 12.0
    B = share / np.mean([F[k].mean() for k in F])
    for k in F: EFF[k] += B * F[k]
    key_out['demand'][c] = {'planted_roi': ROI[c], 'target_share_of_sales': round(share, 5), 'decay': DECAY[c], 'half_saturation': HALF_SAT[c]}
key_out['synergy'] = {}
for (a, b_), sh in SYNERGY.items():
    prod = {k: FEAT[a][k] * FEAT[b_][k] for k in FEAT[a]}
    B = sh / np.mean([prod[k].mean() for k in prod])
    for k in prod: EFF[k] += B * prod[k]
    key_out['synergy'][a + ' x ' + b_] = {'target_share_of_sales': sh}
for c in CRM:
    F = {}
    for p in prods:
        for r in REG:
            v = CRM_VOL[(c, p, r)]; stock = adstock(v, CRM_DECAY[c]); ref = stock[v > 0].mean() if (v > 0).any() else 1
            F[(p, r)] = hill(stock / ref, 1.0)
    B = CRM_SHARE[c] / np.mean([F[k].mean() for k in F])
    for k in F: EFF[k] += B * F[k]
    key_out['crm'][c] = {'target_share_of_sales': CRM_SHARE[c], 'decay': CRM_DECAY[c]}
upm = media[(media.funnel == 'Upper') & (media.region == 'Canada')].groupby(['channel', 'week_start']).spend_cad.sum()
UPS = {c: upm.loc[c].reindex(weeks, fill_value=0).values if c in upm.index.get_level_values(0) else np.zeros(NW) for c in PAID}
upr = media[(media.funnel == 'Upper') & media.region.isin(REG)].groupby(['channel', 'region', 'week_start']).spend_cad.sum()
POPSH = {r: POP[r] / sum(POP.values()) for r in REG}
def ups_region(c, r):   # national-equivalent intensity in a region: national plan plus any regional extra, per head
    extra = upr.loc[(c, r)].reindex(weeks, fill_value=0).values if (c, r) in upr.index.droplevel(2) else np.zeros(NW)
    return UPS[c] + extra / POPSH[r]
for gname, chl in GROUPS.items():
    x = sum(UPS[c] for c in chl); stock = adstock(x, .5); ref = stock[x > 0].mean(); B = DIRECT_BRAND_SHARE[gname] / hill(stock / ref, 1.0).mean()
    for r in REG:
        fr = hill(adstock(sum(ups_region(c, r) for c in chl), .5) / ref, 1.0)
        for p in prods: EFF[(p, r)] = EFF[(p, r)] + B * fr
    key_out['brand_direct'][gname] = {'target_share_of_sales': DIRECT_BRAND_SHARE[gname]}

# ---------------- brand health ----------------
AW = {'Ontario': 62, 'Quebec': 55, 'West': 60, 'Atlantic': 66}; CO = {'Ontario': 38, 'Quebec': 33, 'West': 36, 'Atlantic': 41}
SENS = {'Ontario': 1.0, 'Quebec': 1.2, 'West': 0.9, 'Atlantic': 0.8}
DRIVE = {r: np.zeros(NW) for r in REG}
for gname, chl in GROUPS.items():
    x = sum(UPS[c] for c in chl); stock = adstock(x, BRAND_DECAY) * (1 - BRAND_DECAY); ref = stock[stock > 0].mean()
    for r in REG:
        sr = adstock(sum(ups_region(c, r) for c in chl), BRAND_DECAY) * (1 - BRAND_DECAY)
        DRIVE[r] += W_BRAND[gname] * 2 * hill(sr / ref, 1.0, 1.0)
if LAYERS['messaging']:
    stm = media[media.message_theme == 'Brand story'].groupby(['region', 'week_start']).spend_cad.sum()
    STORY = {r: stm.loc[r].reindex(weeks, fill_value=0).values / POPSH[r] for r in REG}
    sref = np.mean([adstock(STORY[r], BRAND_DECAY)[STORY[r] > 0].mean() for r in REG])
    for r in REG: DRIVE[r] += W_STORY * 2 * hill(adstock(STORY[r], BRAND_DECAY) / sref, 1.0, 1.0)
    key_out['story_weight_on_awareness'] = W_STORY
dmean_all = np.mean([DRIVE[r].mean() for r in REG]); rows = []; CONS = {}
PSHARE = {r: pd.Series(np.mean([PROMO[(p, r)] > 0 for p in prods], axis=0)).rolling(13, min_periods=1).mean().values for r in REG}
ps_mean = np.mean([PSHARE[r].mean() for r in REG])
for r in REG:
    drive = DRIVE[r] - dmean_all
    ar = np.zeros(NW); ar2 = np.zeros(NW)
    for t in range(1, NW):
        ar[t] = .5 * ar[t - 1] + .007 * rng.standard_normal(); ar2[t] = .5 * ar2[t - 1] + .008 * rng.standard_normal()
    law = SENS[r] * drive + ar; lco = CONS_ON_AW * law + ar2 + (FATIGUE * (PSHARE[r] - ps_mean) if LAYERS['fatigue'] else 0); CONS[r] = lco
    aw = AW[r] * np.exp(law); co = CO[r] * np.exp(lco)
    bs = POP[r] * .004 * np.exp(1.2 * lco + .05 * np.sin(2 * np.pi * (woy_all - 8) / 52) + .04 * rng.standard_normal(NW))
    for t in range(NW):
        rows.append((weeks[t], woy_all[t] + 1, 2024 + yi_all[t], r, round(aw[t], 2), round(co[t], 2), int(round(bs[t]))))
brand = pd.DataFrame(rows, columns=['week_start', 'week_number', 'year', 'region', 'brand_awareness_pct', 'brand_consideration_pct', 'branded_search_volume'])

# ---------------- sales ----------------
c25 = s0[s0.data_quality_flag.isna()].copy(); c25['lu'] = np.log(c25.units_sold); c25['key'] = c25.product_id + '|' + c25.region
X = pd.concat([pd.get_dummies(c25.key).astype(float), pd.get_dummies(c25.week_number, prefix='w', drop_first=True).astype(float),
               pd.get_dummies(c25.promotion_depth_pct, prefix='p', drop_first=True).astype(float), np.log(c25.osa_rate).rename('losa')], axis=1)
b = pd.Series(la.lstsq(X.values, c25.lu.values, rcond=None)[0], index=X.columns); resid_sd = (c25.lu - X.values @ b.values).std()
base_price = s0[s0.promotion_depth_pct == 0].groupby('product_id').average_selling_price_cad.first()
PRICE = {2024: dict(zip(prods, [4.79, 5.29, 6.79, 4.29, 5.79, 3.79, 7.29, 8.49])), 2025: base_price.to_dict(),
         2026: dict(zip(prods, [5.19, 5.69, 7.29, 4.69, 6.29, 4.19, 7.79, 9.49]))}
GROW = dict(zip(prods, [-.02, .02, .14, .08, .10, .04, .09, .07])); RTILT = {'Ontario': 0, 'Quebec': 0, 'West': .012, 'Atlantic': -.012}; PRICE_EL = -1.2
dmean = s0.groupby(['product_id', 'region']).distribution_points.mean(); med_osa = s0.groupby(['product_id', 'region']).osa_rate.median()
OSA_EVENT = lambda p, r, t: (p == 'P006' and 29 <= t <= 34) or (p == 'P002' and r in ('Quebec', 'Atlantic') and 112 <= t <= 115)
mean_eff = np.mean([EFF[k].mean() for k in EFF])
pen_mean = np.mean([(APP_USERS[r] / POP[r]).mean() for r in REG])
V6 = {}
for p in prods:
    for r in REG:
        d_ = PROMO[(p, r)].astype(float); l1 = np.r_[0, d_[:-1]]; l2 = np.r_[0, 0, d_[:-2]]
        v = np.zeros(NW)
        if LAYERS['app']: v += APP_EL * (APP_USERS[r] / POP[r] - pen_mean)
        if LAYERS['trade']: v += FEAT_LIFT * FEATURE[(p, r)] + DISP_LIFT * DISPLAY[(p, r)] + DIP1 * l1 + DIP2 * l2
        V6[(p, r)] = v
rows = []
for p in prods:
    for r in REG:
        for t in range(NW):
            y = 2024 + yi_all[t]; w = woy_all[t] + 1; depth = PROMO[(p, r)][t]
            if y == 2025:
                osa = s25.osa_rate[(p, r, w)]; osa = med_osa[(p, r)] if pd.isna(osa) else osa
            else:
                osa = min(1.0, .905 + .045 * rng.standard_normal()) if rng.random() > .09 else rng.uniform(.55, .82)
            if OSA_EVENT(p, r, t): osa = rng.uniform(.6, .78)
            bp = PRICE[y][p]
            lu = (b[p + '|' + r] + b.get(f'w_{w}', 0.0) + b.get(f'p_{depth}', 0.0) + b['losa'] * np.log(max(osa, .5))
                  + (t - 78) / 52 * (GROW[p] + RTILT[r]) + PRICE_EL * np.log(bp / base_price[p]) + EFF[(p, r)][t] - mean_eff
                  + SALES_ON_CONS * CONS[r][t] + HOL_LIFT.get(int(woy_all[t]), 0.0) + resid_sd * rng.standard_normal()
                  + V6[(p, r)][t])
            units = int(round(np.exp(lu)))
            rows.append((weeks[t], w, y, p, names[p], r, units, round(units * bp, 2), round(units * bp * (1 - depth / 100), 2),
                         np.floor(bp * (1 - depth / 100) * 100 + 1e-6) / 100, round(max(osa, .5), 3), int(depth > 0), depth,
                         int(round(dmean[(p, r)] * (1 + .015 * (yi_all[t] - 1)) * (1 + .034 * rng.standard_normal())))))
sales = pd.DataFrame(rows, columns=['week_start', 'week_number', 'year', 'product_id', 'product_name', 'region', 'units_sold', 'gross_sales_cad',
                                    'net_sales_cad', 'average_selling_price_cad', 'osa_rate', 'promotion_flag', 'promotion_depth_pct', 'distribution_points'])
sales['data_quality_flag'] = None
sales = sales[list(s0.columns)].sort_values(['week_start', 'product_id', 'region'], key=lambda x: x.map({r: i for i, r in enumerate(REG)}) if x.name == 'region' else x).reset_index(drop=True)

if LAYERS['trade']:
    ix = [(p, r, t) for p, r, t in zip(sales.product_id, sales.region, ((sales.week_start - weeks[0]).dt.days // 7).values)]
    sales['feature_flag'] = [FEATURE[(p, r)][t] for p, r, t in ix]; sales['display_flag'] = [DISPLAY[(p, r)][t] for p, r, t in ix]
    exp_gross = sales.groupby(['product_id', 'region']).gross_sales_cad.transform('median')
    sales['trade_discount_cad'] = (sales.gross_sales_cad - sales.net_sales_cad).round(2)
    sales['trade_off_invoice_cad'] = (sales.gross_sales_cad * OFF_INVOICE).round(2)
    sales['trade_feature_fee_cad'] = (sales.feature_flag * (300 + .03 * exp_gross)).round(2)
    sales['trade_display_fee_cad'] = (sales.display_flag * (200 + .02 * exp_gross)).round(2)
APPT = pd.DataFrame([(weeks[t], woy_all[t] + 1, 2024 + yi_all[t], r, int(round(APP_USERS[r][t]))) for r in REG for t in range(NW)],
                    columns=['week_start', 'week_number', 'year', 'region', 'app_active_users'])
# CRM holdout-group tests (2026 Q2): 10% of each audience held out; readout = share of sales the medium adds, with a 90% range
HOLD = []
for c in CRM:
    true = CRM_SHARE[c]; est = true * float(np.exp(.12 * rng6.standard_normal())); rel = .30
    HOLD.append(dict(medium=c, test_period='2026-04-06 to 2026-06-28', holdout_share_pct=10, share_of_sales_pct=round(est * 100, 3),
                     lo_pct=round(est * (1 - rel) * 100, 3), hi_pct=round(est * (1 + rel) * 100, 3),
                     design='10% of the eligible audience did not receive the medium for 12 weeks; purchases compared with recipients'))
key_out['crm_holdout_truth'] = {c: CRM_SHARE[c] for c in CRM}
key_out.update(app_penetration_end=APP_PEN, app_sales_elasticity=APP_EL, feature_lift=FEAT_LIFT, display_lift=DISP_LIFT,
               post_promo_dip=[DIP1, DIP2], promo_fatigue=FATIGUE, layers=LAYERS, message_decay=MSG_DECAY, message_roi_multiplier=MSG_ROI)

# organic search: branded clicks follow branded searches, generic clicks follow population and season; referrals follow consideration
bsv = brand.set_index(['week_start', 'region']).branded_search_volume
pause = np.zeros(NW); pause[122:130] = 1                     # West paid search pause: organic picks up part of the brand clicks
ORG = []
for r in REG:
    b_ = bsv.xs(r, level=1).reindex(weeks).values
    br_clicks = b_ * .55 * (1 + .25 * pause * (r == 'West')) * np.exp(.05 * rng.standard_normal(NW))
    gen_clicks = POP[r] * .0028 * (1 + .25 * np.sin(2 * np.pi * (woy_all - 2) / 52)) * (1 + .06 * yi_all) * np.exp(.06 * rng.standard_normal(NW))
    for t in range(NW): ORG.append((weeks[t], r, int(round(br_clicks[t])), int(round(gen_clicks[t]))))
ORG = pd.DataFrame(ORG, columns=['week_start', 'region', 'organic_branded_clicks', 'organic_generic_clicks'])
brand = brand.merge(ORG, on=['week_start', 'region'])
rev = s0.groupby(['product_id', 'region']).net_sales_cad.sum(); rsh = rev / rev.groupby(level=1).transform('sum')
org = (media.channel == 'Organic Search').values & media.region.isin(REG).values
tot = ORG.set_index(['week_start', 'region'])[['organic_branded_clicks', 'organic_generic_clicks']].sum(axis=1)
idx = pd.MultiIndex.from_arrays([media.week_start[org], media.region[org]])
newc = tot.reindex(idx).values * pd.MultiIndex.from_arrays([media.product_id[org], media.region[org]]).map(rsh).values
ratio_imp = (media.loc[org, 'impressions'] / media.loc[org, 'clicks'].clip(lower=1)).median()
media.loc[org, 'clicks'] = np.round(newc).astype(int); media.loc[org, 'impressions'] = np.round(newc * ratio_imp).astype(int); media.loc[org, 'reach_estimate'] = np.round(newc * ratio_imp * .7).astype(int)
ci = brand.set_index(['week_start', 'region']).brand_consideration_pct / brand.region.map(CO).values
ref = (media.channel == 'Referrals').values & media.region.isin(REG).values
f = pd.MultiIndex.from_arrays([media.week_start[ref], media.region[ref]]).map(ci).values ** 1.5
for col in ['impressions', 'clicks', 'reach_estimate']:
    media.loc[ref, col] = np.round(media.loc[ref, col].values * f).astype(int)

# ---------------- data challenges ----------------
ALIAS = {'Google Ads': 'GoogleAds', 'The Trade Desk': 'The TradeDesk', 'Meta': 'Meta Ads', 'YouTube': 'Youtube', 'DV360': 'DV 360',
         'TikTok': 'Tik Tok', 'PATTISON Onestop': 'Pattison Onestop', 'Bell Media': 'BellMedia', 'Salesforce Marketing Cloud': 'SFMC'}
media = media.reset_index(drop=True); dups = []; paidm = media.channel.isin(PAID + CRM).values


def pick(mask, k):
    idx = np.flatnonzero(mask & media.data_quality_flag.isna().values); return rng.choice(idx, min(k, len(idx)), replace=False)


for y in YEARS:
    ym = (media.year == y).values & paidm & (media.spend_cad > 200).values
    for i in pick(ym, 6): media.loc[i, ['spend_cad', 'data_quality_flag']] = [np.nan, 'Missing vendor spend']
    for i in pick(ym, 5):
        media.loc[i, 'data_quality_flag'] = 'Potential duplicate row'; rr = media.loc[i].copy(); rr['data_quality_flag'] = 'Potential duplicate row - duplicate record'; dups.append(rr)
    for v, a in ALIAS.items():
        for i in pick((media.year == y).values & (media.vendor == v).values, 4): media.loc[i, ['vendor', 'data_quality_flag']] = [a, 'Vendor naming inconsistency']
    for i in pick(ym, 6): media.loc[i, 'spend_cad'] = round(media.loc[i, 'spend_cad'] * .73, 2); media.loc[i, 'data_quality_flag'] = 'Currency mismatch - USD not converted'
    for i in pick(ym & ~media.channel.isin(FLAT_IMP + CRM).values, 5):
        media.loc[i, 'spend_cad'] = round(media.loc[i, 'spend_cad'] * rng.uniform(6, 10), 2); media.loc[i, 'data_quality_flag'] = 'Unusually high spend outlier'
    for i in pick(ym & ~media.channel.isin(FLAT_IMP).values, 6): media.loc[i, ['impressions', 'data_quality_flag']] = [0, 'Zero impressions with spend']
    for i in pick(ym, 8): media.loc[i, ['source_status', 'data_quality_flag']] = ['Provisional', 'Late vendor delivery - provisional impressions']
late = (media.year == 2026) & (media.week_number >= 49) & media.channel.isin(['Paid Social', 'P-Max']) & media.data_quality_flag.isna()
media.loc[late, ['source_status', 'data_quality_flag']] = ['Provisional', 'Late vendor delivery - provisional impressions']
media = media.sort_values(['channel', 'vendor', 'funnel', 'campaign_id', 'week_start'], kind='stable')
COLS = list(m0.columns); COLS.insert(COLS.index('clicks') + 1, 'opens'); COLS.insert(COLS.index('campaign_name') + 1, 'message_theme')
media = pd.concat([media, pd.DataFrame(dups).sort_values('week_start')], ignore_index=True)[COLS]


def spick(y, k):
    return rng.choice(np.flatnonzero((sales.year == y).values & sales.data_quality_flag.isna().values & (sales.units_sold > 300).values), k, replace=False)


for y in YEARS:
    for i in spick(y, 4): sales.loc[i, 'net_sales_cad'] = round(sales.loc[i, 'gross_sales_cad'] * rng.uniform(1.08, 1.15), 2); sales.loc[i, 'data_quality_flag'] = 'Sales restatement / late load'
    for i in spick(y, 6): sales.loc[i, ['osa_rate', 'data_quality_flag']] = [np.nan, 'Missing OSA week']
    for i in spick(y, 3): sales.loc[i, ['units_sold', 'data_quality_flag']] = [-int(rng.integers(20, 90)), 'Negative adjustment row']
    for i in spick(y, 4): sales.loc[i, ['units_sold', 'data_quality_flag']] = [int(round(sales.loc[i, 'units_sold'] / 12)), 'Potential unit-vs-case ambiguity']

media.to_pickle(OUT + 'M.pkl'); sales.to_pickle(OUT + 'S.pkl'); E.to_pickle(OUT + 'E.pkl'); brand.to_pickle(OUT + 'B.pkl')
APPT.to_pickle(OUT + 'APP.pkl'); json.dump(HOLD, open(OUT + 'crm_holdouts.json', 'w'), indent=1)
json.dump({'theme_national': {c: [int(v) for v in THEME_NAT[c]] for c in MSG_CH}, 'pshare': {r: [round(float(v), 4) for v in PSHARE[r]] for r in REG}}, open(OUT + 'v6_series.json', 'w'))
key_out.update(brand_weight_on_awareness=W_BRAND, brand_decay=BRAND_DECAY, consideration_on_awareness=CONS_ON_AW,
               sales_on_consideration=SALES_ON_CONS, region_sensitivity=SENS, price_elasticity=PRICE_EL, groups=GROUPS,
               budget_freeze='2025 weeks 28-33: flighted channels dark, always-on channels at half budget',
               app_launch_week=APP_LAUNCH + 1, sms_launch='2025 week 1', pmax_launch='2024 weeks 19-27 by product-region',
               brand_campaigns=[(str(weeks[s_].date()), int(L)) for s_, L in CAMPAIGNS],
               experiments=[{**e, 'start_week': str(weeks[e['start']].date())} for e in EXPERIMENTS], holiday_lift=HOL_LIFT)
json.dump([{**e, 'start_week': str(weeks[e['start']].date()), 'end_week': str(weeks[e['start'] + e['weeks'] - 1].date())} for e in EXPERIMENTS], open(OUT + 'experiments.json', 'w'), indent=1, default=int)
json.dump(key_out, open(OUT + 'answer_key.json', 'w'), indent=1, default=float)
P = media[media.channel.isin(PAID)]
print(media.shape, sales.shape, brand.shape)
act = P.groupby(['channel', 'week_start']).spend_cad.sum().unstack().reindex(columns=weeks).fillna(0)
print((act > 0).sum(axis=1).rename('national_active_weeks').to_dict())
print(media.groupby('channel').size().to_dict())
print(media[media.channel.isin(CRM)].groupby('channel')[['spend_cad', 'impressions']].sum().round(0))
