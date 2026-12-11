import pandas as pd, numpy as np
import os; BASE=os.environ['BUSINESS_E_BASE'].rstrip('/')+'/'   # rapid-mmm copy: was the original workspace root
Mc=pd.read_pickle('out/Mc.pkl'); Sc=pd.read_pickle('out/Sc.pkl'); E=pd.read_pickle(BASE+'work2/E.pkl')
POP={'Ontario':16.2e6,'Quebec':9.1e6,'West':13.35e6,'Atlantic':2.67e6}; TOT=sum(POP.values())
slug=lambda s: s.lower().replace('(','').replace(')','').replace('-','').replace(' ','_')
DEMAND=['TV','Connected TV','Video (OLV)','Programmatic Video','Paid Social','Paid Search','P-Max','Display','Programmatic','Radio','Print','Out of Home','Digital Out of Home']
CRM=['CRM - Email','CRM - Push Notification','CRM - SMS','CRM - In-App Message']
SPEND_EXPOSURE={'Paid Search','P-Max'}
BRAND={'brand_tv_ctv':['TV','Connected TV'],'brand_online_video':['Video (OLV)','Programmatic Video'],'brand_social':['Paid Social'],'brand_digital':['Paid Search','P-Max','Display','Programmatic'],'brand_audio_ooh_print':['Radio','Print','Out of Home','Digital Out of Home']}
S=Sc.copy(); S['geo']=S.product_id+'_'+S.region
S=S.sort_values(['geo','week_start']); g_=S.groupby('geo').promotion_depth_pct
S['post_promo_depth']=((g_.shift(1).fillna(0)+g_.shift(2).fillna(0))/2).round(2)      # average discount of the previous two weeks
d=S[['geo','week_start','product_id','product_name','region','units_sold','net_sales_cad','osa_rate','promotion_depth_pct','feature_flag','display_flag','post_promo_depth','list_price','distribution_points']].rename(columns={'week_start':'time'})
d['kpi']=d.units_sold; d['revenue_per_kpi']=(d.net_sales_cad/d.units_sold).round(4); d['population']=d.region.map(POP)
P=Mc[Mc.channel.isin(DEMAND)]
dm=P[P.funnel!='Upper'].assign(geo=lambda x:x.product_id+'_'+x.region)
g=dm.groupby(['geo','week_start','channel']).agg(spend=('spend_cad','sum'),imp=('impressions','sum')).reset_index()
MSG={'TV','Video (OLV)'}
g=dm.assign(channel=np.where(dm.channel.isin(MSG)&dm.message_theme.notna(),dm.channel+'|'+dm.message_theme.fillna(''),dm.channel)).groupby(['geo','week_start','channel']).agg(spend=('spend_cad','sum'),imp=('impressions','sum')).reset_index()
LINES=[c for c in DEMAND if c not in MSG]+[c+'|'+t for c in DEMAND if c in MSG for t in ['Brand story','Offer-led']]
assert set(g.channel)<=set(LINES), set(g.channel)-set(LINES)
for c in LINES:
    x=g[g.channel==c].set_index(['geo','week_start']); k='demand_'+slug(c.replace('|',' ').replace('Offer-led','Offer led'))
    c=c.split('|')[0]
    d=d.join(x.spend.rename(k+'_spend'),on=['geo','time']); d=d.join((x.spend if c in SPEND_EXPOSURE else x.imp).rename(k+'_exposure'),on=['geo','time'])
    d[[k+'_spend',k+'_exposure']]=d[[k+'_spend',k+'_exposure']].fillna(0)   # dark weeks
# CRM is owned media: modelled on messages delivered, with its cost kept for reference
cr=Mc[Mc.channel.isin(CRM)].assign(geo=lambda x:x.product_id+'_'+x.region).groupby(['geo','week_start','channel']).agg(vol=('impressions','sum'),cost=('spend_cad','sum')).reset_index()
for c in CRM:
    x=cr[cr.channel==c].set_index(['geo','week_start']); k='crm_'+slug(c.replace('CRM - ',''))
    d=d.join(x.vol.rename(k+'_volume'),on=['geo','time']).join(x.cost.rename(k+'_cost'),on=['geo','time']); d[[k+'_volume',k+'_cost']]=d[[k+'_volume',k+'_cost']].fillna(0)
up=P[P.funnel=='Upper']
for k,chs in BRAND.items():
    u=up[up.channel.isin(chs)&(up.region=='Canada')].groupby('week_start').agg(spend=('spend_cad','sum'),imp=('impressions','sum'))
    share=d.population/TOT/8
    d[k+'_spend']=d.time.map(u.spend).fillna(0)*share; d[k+'_exposure']=d.time.map(u.spend if k=='brand_digital' else u.imp).fillna(0)*share
    ur=up[up.channel.isin(chs)&(up.region!='Canada')].groupby(['region','week_start']).agg(spend=('spend_cad','sum'),imp=('impressions','sum'))   # regional brand flights (e.g. Ontario test)
    if len(ur):
        ix=pd.MultiIndex.from_arrays([d.region,d.time]); xs=ur.spend.reindex(ix).fillna(0).values/8; xi=(ur.spend if k=='brand_digital' else ur.imp).reindex(ix).fillna(0).values/8
        d[k+'_spend']+=xs; d[k+'_exposure']+=xi
A=pd.read_pickle(BASE+'work2/APP.pkl'); A['app_penetration_pct']=(A.app_active_users/A.region.map(POP)*100).round(4)
d=d.merge(A.rename(columns={'week_start':'time'})[['time','region','app_penetration_pct']],on=['time','region'])
e=E.rename(columns={'week_start':'time','competitor_media_spend_cad':'competitor_spend','competitor_promo_intensity_pct':'competitor_promo','weather_temperature_avg_c':'temperature','inflation_yoy_pct':'inflation','holiday_week_flag':'holiday'})
d=d.merge(e[['time','region','competitor_spend','competitor_promo','temperature','inflation','holiday']],on=['time','region'])
# organic / referral for stage 2 (not in Meridian)
o=Mc[Mc.channel.isin(['Organic Search','Referrals'])&(Mc.funnel!='Upper')].assign(geo=lambda x:x.product_id+'_'+x.region).groupby(['geo','week_start','channel']).clicks.sum().unstack().rename(columns={'Organic Search':'organic_search_clicks','Referrals':'referral_clicks'})
d=d.join(o,on=['geo','time'])
d=d.sort_values(['geo','time']).reset_index(drop=True); d['time']=d.time.dt.strftime('%Y-%m-%d')
num=d.select_dtypes('number').columns; d[num]=d[num].round(4)
assert d.isna().sum().sum()==0 and len(d)==4992, (d.isna().sum()[lambda x:x>0], len(d))
d.to_csv('colab/mmm_model_data.csv',index=False)
sp=[c for c in d.columns if c.endswith('_spend') and c!='competitor_spend']; cc=[c for c in d.columns if c.endswith('_cost')]
print(d.shape, len(sp), round(d[sp].sum().sum()/1e6,1), round((d[sp].sum().sum()+d[cc].sum().sum())/1e6,1), round(Mc.spend_cad.sum()/1e6,1), round((d.kpi*d.revenue_per_kpi).sum()/1e6,2)); print(list(d.columns))
