import pandas as pd, numpy as np, numpy.linalg as la, json
import os; BASE=os.environ['BUSINESS_E_BASE'].rstrip('/')+'/'   # rapid-mmm copy: was the original workspace root
d=pd.read_csv('colab/mmm_model_data.csv'); B=pd.read_pickle(BASE+'work2/B.pkl'); B['time']=B.week_start.dt.strftime('%Y-%m-%d')
d=d.merge(B[['time','region','brand_awareness_pct','brand_consideration_pct','branded_search_volume']],on=['time','region']); assert len(d)==4992 and d.isna().sum().sum()==0
d.to_csv('colab/mmm_model_data.csv',index=False)
POP={'Ontario':16.2e6,'Quebec':9.1e6,'West':13.35e6,'Atlantic':2.67e6}
bc=[c for c in d.columns if c.startswith('brand_') and c.endswith(('_spend','_exposure'))]; dc=[c for c in d.columns if c.startswith('demand_') and c.endswith('_spend')]
r=d.groupby(['region','time'])[bc+dc].sum().reset_index(); sc=[c for c in dc if c.endswith('_brand_story_spend')]; assert len(sc)==2, sc
r['demand_story_media_spend']=r[sc].sum(axis=1); r['demand_other_media_spend']=r[[c for c in dc if c not in sc]].sum(axis=1); r=r.drop(columns=dc)
Sq=pd.read_pickle('out/Sc.pkl'); Sq['time']=Sq.week_start.dt.strftime('%Y-%m-%d'); ps=(Sq.assign(p=Sq.promotion_depth_pct>0).groupby(['region','time']).p.mean().groupby(level=0).transform(lambda x:x.rolling(13,min_periods=1).mean())).rename('promo_share_13wk').reset_index()
r=r.merge(ps,on=['region','time']); r['promo_share_13wk']=(r.promo_share_13wk*100).round(3)
r=r.merge(B[['time','region','brand_awareness_pct','brand_consideration_pct','branded_search_volume']],on=['time','region']); r['geo']=r.region; r['population']=r.region.map(POP)
r.round(4).to_csv('colab/mmm_brand_data.csv',index=False); print(d.shape,r.shape,list(r.columns))
