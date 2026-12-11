"""Regional test readouts: difference-in-differences on log net sales with unit and product-week fixed effects and promotion controls."""
import pandas as pd, numpy as np, json
S=pd.read_pickle('final/S.pkl'); S=S[S.data_quality_flag.isna()&(S.units_sold>0)].copy()
X=json.load(open('experiments.json')); wk=sorted(S.week_start.unique()); T={w:i for i,w in enumerate(wk)}; S['t']=S.week_start.map(T)
S['ly']=np.log(S.net_sales_cad); S['dep']=S.promotion_depth_pct.fillna(0)
S=S.sort_values(['product_id','region','t']); g=S.groupby(['product_id','region']).dep; S['l1']=g.shift(1).fillna(0).astype(float); S['l2']=g.shift(2).fillna(0).astype(float)
for c in ['feature_flag','display_flag']: S[c]=S[c].astype(float)
def demean(d, cols, groups, it=8):
    d=d.copy()
    for _ in range(it):
        for g in groups:
            for c in cols: d[c]=d[c]-d.groupby(g)[c].transform('mean')
    return d
rng=np.random.default_rng(7); out=[]
busy=lambda e: set(range(e['start'], e['start'] + e['weeks'] + 2))
for e in X:
    other=set().union(*[busy(o) for o in X if o is not e])
    s,L=e['start'],e['weeks']; post=list(range(s,s+L+2)); pre=[t for t in range(s-40,s) if 1<t%52<43 and t not in other][-8:]
    d=S[S.t.isin(pre+post)].copy(); d['D']=(d.t.isin(post)&(d.region==e['region'])).astype(float)
    d['u']=d.product_id+d.region; d['pw']=d.product_id+d.t.astype(str)
    for k in (10,20,30,40): d[f'p{k}']=(d.dep==k).astype(float)
    d['losa']=np.log(d.osa_rate.clip(lower=.5)); cols=['ly','D','p10','p20','p30','p40','losa','feature_flag','display_flag','l1','l2']; z=demean(d,cols,['u','pw'])
    def fit(z):
        A=z[['D','p10','p20','p30','p40','losa','feature_flag','display_flag','l1','l2']].values; return np.linalg.lstsq(A,z.ly.values,rcond=None)[0][0]
    b=fit(z); ts=sorted(d.t.unique()); bs=[]
    for i in range(400):   # resample products (clusters)
        ps=rng.choice(d.product_id.unique(), d.product_id.nunique()); zz=pd.concat([z[z.product_id==p] for p in ps]); bs.append(fit(zz))
    est=np.exp(b)-1; lo,hi=np.exp(np.percentile(bs,[5,95]))-1
    base=d[d.D==1].net_sales_cad.sum()/(1+est)
    out.append(dict(e,lift_pct=round(est*100,2),lo=round(lo*100,2),hi=round(hi*100,2),incremental_sales=round(base*est),test_sales=round(d[d.D==1].net_sales_cad.sum())))
    print(e['test'],e['region'],round(est*100,2),'%',round(lo*100,2),round(hi*100,2),round(base*est/1e3),'k')
json.dump(out,open('experiment_results.json','w'),indent=1,default=str)
