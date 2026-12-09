import pandas as pd, numpy as np
import os; BASE=os.environ['BUSINESS_E_BASE'].rstrip('/')+'/'   # rapid-mmm copy: was the original workspace root
M=pd.read_pickle(BASE+'work6/M.pkl'); S=pd.read_pickle(BASE+'work6/S.pkl'); E=pd.read_pickle(BASE+'work6/E.pkl')
POP={'Ontario':16.2e6,'Quebec':9.1e6,'West':13.35e6,'Atlantic':2.67e6}; IDX={'Ontario':1.00,'Quebec':0.96,'West':1.02,'Atlantic':1.04}
# ---- region factors: sales per head roughly equal across regions
S['lp']=(S.gross_sales_cad/S.units_sold.where(S.units_sold>0)).round(2); S['lp']=S.groupby(['product_id','year']).lp.transform(lambda x:x.mode().iloc[0])
S['true']=(S.gross_sales_cad/S.lp).round().astype(int)
cur=S.groupby('region').true.sum(); cur=cur/cur.sum()
tgt=pd.Series({r:POP[r]*IDX[r] for r in POP}); tgt=tgt/tgt.sum(); F=(tgt/cur).to_dict(); print('region factors',{k:round(v,3) for k,v in F.items()})
UNIT_SCALE=30
f=S.region.map(F).values*UNIT_SCALE
new_true=np.round(S.true.values*f).astype(int)
ratio=(S.net_sales_cad/S.gross_sales_cad).values
is_case=(S.true/ S.units_sold.where(S.units_sold>0)).between(8,16).values; is_neg=(S.units_sold<0).values
S['units_sold']=np.where(is_neg,np.round(S.units_sold.values*f),np.where(is_case,np.round(new_true/12),new_true)).astype(int)
S['gross_sales_cad']=(new_true*S.lp.values).round(2); S['net_sales_cad']=(S.gross_sales_cad.values*ratio).round(2)
S['distribution_points']=np.round(S.distribution_points.values*S.region.map(F).values).astype(int)
S['trade_discount_cad']=(S.gross_sales_cad*S.promotion_depth_pct/100).round(2)      # discount funding = list-price revenue given up
S['trade_off_invoice_cad']=(S.gross_sales_cad*0.03).round(2)
for c in ['trade_feature_fee_cad','trade_display_fee_cad']: S[c]=(S[c].values*f).round(2)
S=S.drop(columns=['lp','true'])
# ---- media: upper funnel to 25% of budget, total about 1/12 of net sales
net=S.net_sales_cad.sum(); target=net/12.0
reg=M.region.map(F).fillna(1.0).values
crm=M.channel.str.startswith('CRM').values; paid=~M.channel.isin(['Organic Search','Referrals']).values&~crm; up=(M.funnel=='Upper').values
target=target-np.nansum(M.spend_cad.values[crm])   # CRM keeps its real per-message cost
base_u=np.nansum(M.spend_cad.values[up&paid]); base_ml=np.nansum((M.spend_cad.values*reg)[~up&paid])
aU=0.25*target/base_u; aML=0.75*target/base_ml; print('spend factors upper %.4f mid/lower %.5f'%(aU,aML))
sf=np.where(up,aU,aML*reg)
M['spend_cad']=np.where(paid,(M.spend_cad.values*sf).round(2),M.spend_cad.values)
search=M.channel.isin(['Paid Search','P-Max']).values
df=np.where(paid,sf,1.0)       # delivery follows spend; search-type volumes kept higher; organic follows region size
for c in ['impressions','clicks','opens','video_views','reach_estimate']:
    old=M[c].values; new=np.round(old*df).astype(int); M[c]=np.where((c in('impressions','reach_estimate'))&(old>0),np.maximum(new,1),new)
E['competitor_media_spend_cad']=(E.competitor_media_spend_cad.values*E.region.map(F).values).round(2)
OUT=BASE+'work6/final/'; import os; os.makedirs(OUT,exist_ok=True); M.to_pickle(OUT+'M.pkl'); S.to_pickle(OUT+'S.pkl'); E.to_pickle(OUT+'E.pkl')
print('net sales %.1fM | media %.1fM | ratio %.1f'%(net/1e6,np.nansum(M.spend_cad)/1e6,net/np.nansum(M.spend_cad)))
print(S.groupby('year').net_sales_cad.sum().div(1e6).round(1).to_dict(), M.groupby('year').spend_cad.sum().div(1e6).round(1).to_dict())
r=pd.DataFrame({'pop_share':pd.Series(POP)/sum(POP.values()),'sales_share':S.groupby('region').net_sales_cad.sum()/net,'spend_share':M[~up].groupby('region').spend_cad.sum()/M[~up].spend_cad.sum(),'dist':S.groupby('region').distribution_points.mean()})
r['sales_per_head']=S.groupby('region').net_sales_cad.sum()/3/pd.Series(POP); r['spend_per_head']=M[~up].groupby('region').spend_cad.sum()/3/pd.Series(POP); print(r.round(3))
print(M.groupby('funnel').spend_cad.sum().div(1e6).round(2).to_dict())
P=M[paid|crm]; print((P.groupby('channel').spend_cad.sum()/P.groupby('channel').impressions.sum()*1000).round(2).to_dict()); print((P.groupby('channel').spend_cad.sum()/P.groupby('channel').clicks.sum()).round(2).to_dict())
print('weekly impressions per head', round(P.impressions.sum()/156/sum(POP.values()),2), 'competitor weekly', round(E.groupby('week_start').competitor_media_spend_cad.sum().mean()), 'our weekly', round(np.nansum(M.spend_cad)/156))
print(M[['spend_cad','impressions','clicks']].describe().round(1).T, (M[paid].impressions==0).sum(), pd.read_pickle(BASE+'work6/M.pkl').pipe(lambda d:(d[paid].impressions==0).sum()))
