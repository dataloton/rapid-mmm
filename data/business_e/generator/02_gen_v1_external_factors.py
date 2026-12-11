import pandas as pd, numpy as np, numpy.linalg as la
rng=np.random.default_rng(20261116)
m0=pd.read_pickle('seed_m.pkl'); s0=pd.read_pickle('seed_s.pkl'); e0=pd.read_pickle('seed_e.pkl')   # rapid-mmm copy: seed_ names
YEARS={2024:pd.Timestamp('2024-01-08'),2026:pd.Timestamp('2026-01-05')}
CH=['TV','Connected TV','Video (OLV)','Programmatic Video','Paid Social','Paid Search','P-Max','Display','Programmatic','Radio','Print','Out of Home','Digital Out of Home','CRM']
G={2024:dict(zip(CH,[1.08,.85,.93,.92,.90,.96,.82,1.00,.95,1.05,1.12,1.00,.92,.95])),
   2026:dict(zip(CH,[.94,1.15,1.06,1.07,1.10,1.03,1.15,.97,1.04,.96,.88,1.02,1.08,1.05]))}
B_OWN=dict(zip(CH,np.array([.020,.015,.012,.008,.020,.030,.030,.006,.008,.008,.003,.006,.006,.010])*1.3))
B_UP =dict(zip(CH,np.array([.030,.015,.010,.006,.012,.004,.004,.004,.004,.008,.003,.008,.006,.004])*1.3))
DECAY=dict(zip(CH,[.6,.5,.4,.4,.3,.1,.1,.2,.2,.4,.3,.6,.5,.2]))
FLIGHTED=['TV','Radio','Print','Out of Home','Digital Out of Home','Connected TV','Video (OLV)','Paid Social']
FLAT_IMP=['Paid Search','P-Max','Organic Search','Referrals']

# ---------- MEDIA ----------
dup0=m0[m0.data_quality_flag=='Potential duplicate row - duplicate record']
base=m0.drop(dup0.index).reset_index(drop=True)
base['sid']=base.groupby(['channel','vendor','funnel','campaign_id'],sort=False).ngroup()
clean=base[base.data_quality_flag.isna()]
st=clean.groupby('sid').agg(mu=('spend_cad','mean'),sd=('spend_cad','std'),imu=('impressions','mean'),isd=('impressions','std'))
cl=clean[clean.impressions>0].copy()
cl['cpm']=cl.spend_cad/cl.impressions*1000; cl['ctr']=cl.clicks/cl.impressions
chs=cl.groupby('channel').agg(cpm=('cpm','mean'),ctr=('ctr','mean'))
wk=clean.groupby('week_number').spend_cad.sum(); season=(wk/wk.mean())
def pacing(year):
    """channel x week multiplier: quarterly pacing + flights (bursts / light weeks)"""
    out={}
    for c in CH:
        q=np.repeat(rng.uniform(.85,1.15,4),13)
        f=np.ones(52)
        if c in FLIGHTED:
            for _ in range(3):
                a=rng.integers(0,47); f[a:a+rng.integers(3,6)]*=rng.uniform(1.3,1.6)
            for _ in range(2):
                a=rng.integers(0,47); f[a:a+rng.integers(3,6)]*=rng.uniform(.45,.7)
        p=q*f; out[c]=p/p.mean()
    return out
newm=[]
for y,start in YEARS.items():
    d=base.copy(); n=len(d)
    d['week_start']=start+pd.to_timedelta((d.week_number-1)*7,unit='D'); d['year']=y
    d['source_status']='Reported'; d['data_quality_flag']=None
    pc=pacing(y)
    g=d.channel.map(G[y]).fillna(1.0).values
    pace=np.array([pc[c][w-1] if c in pc else 1.0 for c,w in zip(d.channel.values,d.week_number.values)])
    mu=d.sid.map(st.mu).values; sd=d.sid.map(st.sd).fillna(0).values
    sp=np.clip(mu*g*pace*d.week_number.map(season).values+sd*g*rng.standard_normal(n),0,None)
    sp=np.where(mu==0,0,sp).round(2)
    cpm=d.channel.map(chs.cpm).values*rng.uniform(.84,1.2,n)*(1.025 if y==2026 else .975)
    imp=np.where(cpm>0,sp/np.where(cpm>0,cpm,1)*1000,0)
    flat=d.channel.isin(FLAT_IMP).values
    og=np.where(d.channel.isin(['Organic Search','Referrals']),{2024:.95,2026:1.06}[y],1.0)
    impf=np.clip(d.sid.map(st.imu).values*og+d.sid.map(st.isd).values*rng.standard_normal(n),1000,None)
    imp=np.where(flat,impf,imp).round().astype(int)
    d['spend_cad']=sp; d['impressions']=imp
    d['clicks']=(imp*d.channel.map(chs.ctr).values*rng.uniform(.75,1.25,n)).round().astype(int)
    vid=d.channel.isin(['TV','Connected TV','Video (OLV)','Programmatic Video']).values
    d['video_views']=np.where(vid,imp*rng.uniform(.18,.48,n),0).round().astype(int)
    d['reach_estimate']=(imp*rng.uniform(.55,.85,n)).round().astype(int)
    newm.append(d)
media=pd.concat([newm[0],base,newm[1]],ignore_index=True)

# ---------- media indices for sales response ----------
weeks=np.sort(media.week_start.unique()); W=len(weeks); assert W==156
prods=sorted(s0.product_id.unique()); regs=['Ontario','Quebec','West','Atlantic']
mm=media[media.channel.isin(CH)]
own=mm[mm.funnel!='Upper'].groupby(['channel','product_id','region','week_start']).spend_cad.sum().unstack('week_start').fillna(0)
upp=mm[mm.funnel=='Upper'].groupby(['channel','week_start']).spend_cad.sum().unstack('week_start').fillna(0)
def adstock(a,lam):
    out=np.empty_like(a,dtype=float); prev=a[...,:8].mean(-1)/(1-lam)
    for t in range(a.shape[-1]):
        prev=a[...,t]+lam*prev; out[...,t]=prev
    return out
i25=slice(52,104)
own_eff={}; 
eff=pd.DataFrame(0.0,index=pd.MultiIndex.from_product([prods,regs],names=['product_id','region']),columns=weeks)
for c in CH:
    a=adstock(own.loc[c].values,DECAY[c]); idx=a/a[:,i25].mean(1,keepdims=True)
    eff=eff.add(pd.DataFrame(B_OWN[c]*np.log(np.clip(idx,.05,None)),index=own.loc[c].index,columns=weeks))
    u=adstock(upp.loc[c].values,DECAY[c]); ui=u/u[i25].mean()
    eff=eff+B_UP[c]*np.log(ui)[None,:]
effl=eff.stack().rename('meff').rename_axis(['product_id','region','week_start']).reset_index()

# ---------- SALES ----------
c=s0[s0.data_quality_flag.isna()].copy(); c['lu']=np.log(c.units_sold); c['key']=c.product_id+'|'+c.region
X=pd.concat([pd.get_dummies(c.key).astype(float),pd.get_dummies(c.week_number,prefix='w',drop_first=True).astype(float),
             pd.get_dummies(c.promotion_depth_pct,prefix='p',drop_first=True).astype(float),np.log(c.osa_rate).rename('losa')],axis=1)
b=pd.Series(la.lstsq(X.values,c.lu.values,rcond=None)[0],index=X.columns)
resid_sd=(c.lu-X.values@b.values).std()
print('fit', b[['p_10','p_15','p_20','p_25','losa']].round(3).to_dict(), 'resid', round(resid_sd,4))
base_price=s0[s0.promotion_depth_pct==0].groupby('product_id').average_selling_price_cad.first()
PRICE={2024:dict(zip(prods,[4.79,5.29,6.79,4.29,5.79,3.79,7.29,8.49])),2026:dict(zip(prods,[5.19,5.69,7.29,4.69,6.29,4.19,7.79,9.49]))}
GROW=dict(zip(prods,[-.02,.02,.14,.08,.10,.04,.09,.07])); RTILT={'Ontario':0,'Quebec':0,'West':.012,'Atlantic':-.012}
prate=s0.groupby('region').promotion_flag.mean(); dmean=s0.groupby(['product_id','region']).distribution_points.mean()
names=s0.drop_duplicates('product_id').set_index('product_id').product_name
OSA_EVENT={2024:(lambda p,r,w: p=='P006' and 30<=w<=35),2026:(lambda p,r,w: p=='P002' and r in('Quebec','Atlantic') and 9<=w<=12)}
news=[]
for y,start in YEARS.items():
    rows=[]
    for p in prods:
        for r in regs:
            prev=0
            for w in range(1,53):
                promo= rng.random() < (.45 if prev else prate[r]*.82)
                depth=int(rng.choice([10,15,20,25],p=[.275,.286,.275,.164])) if promo else 0; prev=promo
                osa=min(1.0,.905+.045*rng.standard_normal()) if rng.random()>.09 else rng.uniform(.55,.82)
                if OSA_EVENT[y](p,r,w): osa=rng.uniform(.6,.78)
                ramp=(w-52.5)/52 if y==2024 else (w-.5)/52
                rows.append((start+pd.Timedelta(days=7*(w-1)),w,y,p,names[p],r,depth,round(max(osa,.5),3),ramp))
    d=pd.DataFrame(rows,columns=['week_start','week_number','year','product_id','product_name','region','promotion_depth_pct','osa_rate','ramp'])
    d=d.merge(effl,on=['product_id','region','week_start'])
    key=d.product_id+'|'+d.region
    lu=(key.map(b).values + d.week_number.map(lambda w: b.get(f'w_{w}',0.0)).values + d.promotion_depth_pct.map(lambda x: b.get(f'p_{x}',0.0)).values
        + b['losa']*np.log(d.osa_rate.values) + d.ramp.values*(d.product_id.map(GROW).values+d.region.map(RTILT).values)
        - 1.2*np.log(d.product_id.map(PRICE[y]).values/d.product_id.map(base_price).values) + d.meff.values + resid_sd*rng.standard_normal(len(d)))
    d['units_sold']=np.exp(lu).round().astype(int)
    bp=d.product_id.map(PRICE[y]).values
    d['gross_sales_cad']=(d.units_sold*bp).round(2)
    d['net_sales_cad']=(d.gross_sales_cad*(1-d.promotion_depth_pct/100)).round(2)
    d['average_selling_price_cad']=np.floor(bp*(1-d.promotion_depth_pct/100)*100+1e-6)/100
    d['promotion_flag']=(d.promotion_depth_pct>0).astype(int)
    dm=pd.MultiIndex.from_arrays([d.product_id,d.region]).map(dmean).values
    d['distribution_points']=(dm*(1+.015*({2024:-1,2026:1}[y]))*(1+.034*rng.standard_normal(len(d)))).round().astype(int)
    d['data_quality_flag']=None
    news.append(d[s0.columns].sort_values(['week_start','product_id','region'],key=lambda x: x.map({r:i for i,r in enumerate(regs)}) if x.name=='region' else x).reset_index(drop=True))
sales=pd.concat([news[0],s0,news[1]],ignore_index=True)

# ---------- EXTERNAL ----------
cmean=e0.groupby('region').competitor_media_spend_cad.mean(); csd=e0.groupby('region').competitor_media_spend_cad.std()
HOL={2024:{'02-19':'OWA','03-25':'OQWA','04-01':'Q','05-20':'OQWA','06-24':'Q','07-01':'OQWA','08-05':'OWA','09-02':'OQWA','09-30':'WA','10-14':'OQWA','11-11':'WA','12-23':'OQWA','12-30':'OQWA'},
     2026:{'02-16':'OWA','03-30':'OQWA','04-06':'Q','05-18':'OQWA','06-22':'Q','06-29':'OQWA','08-03':'OWA','09-07':'OQWA','09-28':'WA','10-12':'OQWA','11-09':'WA','12-21':'OQWA','12-28':'OQWA'}}
WX={'Ontario':(9,13,203),'Quebec':(6.5,15,203),'West':(8,10,205),'Atlantic':(7.5,11.5,213)}
infl={2024:np.interp(np.arange(52),[0,20,51],[3.15,2.75,2.36]),2026:np.interp(np.arange(52),[0,15,35,51],[3.18,2.95,2.55,2.35])}
cpi={2024:157.82/(1.027)**((52-np.arange(52))/52),2026:169.4*(1.027)**((np.arange(52)+1)/52)}
newe=[]
for y,start in YEARS.items():
    rows=[]; ar={r:0.0 for r in regs}
    for w in range(1,53):
        ws=start+pd.Timedelta(days=7*(w-1))
        for r in regs:
            ar[r]=.5*ar[r]+2.4*rng.standard_normal(); mu,amp,pk=WX[r]
            rows.append((ws,w,y,r,round(max(cmean[r]*{2024:.95,2026:1.04}[y]+csd[r]*rng.standard_normal(),cmean[r]*.6),2),round(rng.uniform(5,28),1),
                         round(infl[y][w-1]+.056*rng.standard_normal(),2),round(cpi[y][w-1]+.11*rng.standard_normal(),2),round(rng.uniform(5.23,7.38),2),
                         round(mu+amp*np.cos(2*np.pi*((ws+pd.Timedelta(days=3)).dayofyear-pk)/365.25)+ar[r],1),int(r[0] in HOL[y].get(ws.strftime('%m-%d'),''))))
    newe.append(pd.DataFrame(rows,columns=e0.columns))
ext=pd.concat([newe[0],e0,newe[1]],ignore_index=True)

# ---------- DATA CHALLENGES (2024 & 2026) ----------
ALIAS={'Google Ads':'GoogleAds','The Trade Desk':'The TradeDesk','Meta':'Meta Ads','YouTube':'Youtube','DV360':'DV 360','TikTok':'Tik Tok','PATTISON Onestop':'Pattison Onestop','Bell Media':'BellMedia'}
dups=[]
paid=media.channel.isin(CH).values; mid_reg=(media.region!='Atlantic').values
def pick(mask,k): return rng.choice(np.flatnonzero(mask & media.data_quality_flag.isna().values),k,replace=False)
for y in YEARS:
    ym=(media.year==y).values & paid & (media.spend_cad>200).values
    for i in pick(ym,6): media.loc[i,['spend_cad','data_quality_flag']]=[np.nan,'Missing vendor spend']
    for i in pick(ym,5):
        media.loc[i,'data_quality_flag']='Potential duplicate row'; r=media.loc[i].copy(); r['data_quality_flag']='Potential duplicate row - duplicate record'; dups.append(r)
    for v,a in ALIAS.items():
        for i in pick(ym & (media.vendor==v).values,4): media.loc[i,['vendor','data_quality_flag']]=[a,'Vendor naming inconsistency']
    for i in pick(ym,6): media.loc[i,'spend_cad']=round(media.loc[i,'spend_cad']*.73,2); media.loc[i,'data_quality_flag']='Currency mismatch - USD not converted'
    for i in pick(ym,5): media.loc[i,'spend_cad']=round(media.loc[i,'spend_cad']*rng.uniform(6,10),2); media.loc[i,'data_quality_flag']='Unusually high spend outlier'
    for i in pick(ym & ~media.channel.isin(FLAT_IMP).values,6): media.loc[i,['impressions','data_quality_flag']]=[0,'Zero impressions with spend']
    for i in pick(ym,8): media.loc[i,['source_status','data_quality_flag']]=['Provisional','Late vendor delivery - provisional impressions']
late=(media.year==2026)&(media.week_number>=49)&(media.channel=='TV')&media.data_quality_flag.isna()
media.loc[late,['source_status','data_quality_flag']]=['Provisional','Late vendor delivery - provisional impressions']
media=media.sort_values(['sid','week_start'],kind='stable')
media=pd.concat([media,pd.DataFrame(dups).sort_values('week_start'),dup0],ignore_index=True)[m0.columns]
def spick(y,k): return rng.choice(np.flatnonzero((sales.year==y).values & sales.data_quality_flag.isna().values & (sales.units_sold>300).values),k,replace=False)
for y in YEARS:
    for i in spick(y,4): sales.loc[i,'net_sales_cad']=round(sales.loc[i,'gross_sales_cad']*rng.uniform(1.08,1.15),2); sales.loc[i,'data_quality_flag']='Sales restatement / late load'
    for i in spick(y,6): sales.loc[i,['osa_rate','data_quality_flag']]=[np.nan,'Missing OSA week']
    for i in spick(y,3): sales.loc[i,['units_sold','data_quality_flag']]=[-int(rng.integers(20,90)),'Negative adjustment row']
    for i in spick(y,4): sales.loc[i,['units_sold','data_quality_flag']]=[int(round(sales.loc[i,'units_sold']/12)),'Potential unit-vs-case ambiguity']
media.to_pickle('M.pkl'); sales.to_pickle('S.pkl'); ext.to_pickle('E.pkl')
print(media.shape,sales.shape,ext.shape)
