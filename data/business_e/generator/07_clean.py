import pandas as pd, numpy as np, json
import os; BASE=os.environ['BUSINESS_E_BASE'].rstrip('/')+'/'   # rapid-mmm copy: was the original workspace root
M=pd.read_pickle(BASE+'work2/M.pkl'); S=pd.read_pickle(BASE+'work2/S.pkl'); E=pd.read_pickle(BASE+'work2/E.pkl')
raw_M=M.copy(); raw_S=S.copy()
PAID_FREE=['Organic Search','Referrals']; FLAT=['Paid Search','P-Max','Organic Search','Referrals']
log=[]; changes=[]
def rec(rule,table,challenge,detect,action,idx,flagmask,before,after,col,df):
    idx=pd.Index(idx); fl=set(df.index[flagmask])
    log.append(dict(rule_id=rule,table=table,challenge=challenge,detection=detect,action=action,rows_fixed=len(idx),rows_flagged_in_source=len(fl),
                    flagged_rows_caught=len(fl&set(idx)),value_before=None if before is None else round(float(before),2),value_after=None if after is None else round(float(after),2),measure=col))
# ---- M1 vendor names
M['row_id']=np.arange(len(M))
vc=M.vendor.value_counts()
VENDOR_MASTER=set(pd.read_pickle(BASE+'work/seed_m.pkl').vendor)|{'Braze','Twilio'}   # agreed vendor list
canon=VENDOR_MASTER
norm=lambda s: s.lower().replace(' ','')
cmap={norm(v):v for v in canon}; EXPL={'Meta Ads':'Meta','SFMC':'Salesforce Marketing Cloud'}
fix={v:(EXPL.get(v) or cmap.get(norm(v))) for v in vc.index if v not in canon}
assert all(fix.values()), fix
m=M.vendor.isin(fix); idx=M.index[m]
for i in idx: changes.append(dict(rule_id='M1',row_id=int(M.row_id[i]),week_start=str(M.week_start[i].date()),series=f"{M.channel[i]} | {M.vendor[i]} | {M.campaign_id[i]}",field='vendor',before=M.vendor[i],after=fix[M.vendor[i]]))
rec('M1','Media_Weekly','Vendor naming inconsistencies','Vendor string not in the vendor master list (case/spacing-insensitive match plus alias table)','Map to canonical vendor name',idx,M.data_quality_flag.eq('Vendor naming inconsistency'),M.vendor.nunique(),M.vendor.nunique()-len(fix),'distinct vendor strings',M)
M['vendor']=M.vendor.replace(fix)
# ---- M2 duplicates
key=['week_start','channel','vendor','funnel','campaign_id']
d=M.duplicated(key,keep='first'); idx=M.index[d]
for i in idx: changes.append(dict(rule_id='M2',row_id=int(M.row_id[i]),week_start=str(M.week_start[i].date()),series=f"{M.channel[i]} | {M.vendor[i]} | {M.campaign_id[i]}",field='row',before=f"duplicate, spend {M.spend_cad[i]:.2f}",after='removed'))
rec('M2','Media_Weekly','Duplicate media records','More than one row for the same week x channel x vendor x funnel x campaign','Keep first record, drop the rest',idx,M.data_quality_flag.eq('Potential duplicate row - duplicate record'),M.spend_cad.sum(),M[~d].spend_cad.sum(),'total spend (CAD)',M)
M=M[~d].copy()
# ---- series stats
M['sid']=M.groupby(['channel','vendor','funnel','campaign_id'],sort=False).ngroup()
M=M.sort_values(['sid','week_start']).reset_index(drop=True)
paid=~M.channel.isin(PAID_FREE); flat=M.channel.isin(FLAT)
ok=paid&(M.spend_cad>0)&(M.impressions>0)
M['cpm']=np.where(ok,M.spend_cad/M.impressions.where(M.impressions>0)*1000,np.nan)
M['med_cpm']=M.groupby('sid').cpm.transform('median')
M['med_cpm']=M.med_cpm.fillna(M.groupby('channel').cpm.transform('median'))   # short flights: fall back to the channel's median CPM
M['roll_med']=M.groupby('sid').spend_cad.transform(lambda x:x.rolling(9,center=True,min_periods=4).median())
M['roll_med']=M.roll_med.fillna(M.groupby('sid').spend_cad.transform('median'))
M['ser_med']=M.groupby('sid').spend_cad.transform('median')
M['mad']=(M.spend_cad-M.roll_med).abs().groupby(M.sid).transform('median')*1.4826
def ser(i): return f"{M.channel[i]} | {M.vendor[i]} | {M.campaign_id[i]}"
def expected(i):  # delivery-based for CPM channels, neighbour-based for search-type
    return round(M.roll_med[i],2) if flat[i] else round(M.impressions[i]*M.med_cpm[i]/1000,2)
# ---- M3 currency (flag-driven)
FX=1.37
m=M.data_quality_flag.eq('Currency mismatch - USD not converted'); idx=M.index[m]; b=M.loc[idx,'spend_cad'].sum()
for i in idx: changes.append(dict(rule_id='M3',row_id=int(M.row_id[i]),week_start=str(M.week_start[i].date()),series=ser(i),field='spend_cad',before=float(M.spend_cad[i]),after=round(M.spend_cad[i]*FX,2)))
M.loc[idx,'spend_cad']=(M.loc[idx,'spend_cad']*FX).round(2)
rec('M3','Media_Weekly','Currency conversion problems','Source currency flag (a 27% understatement sits inside normal weekly variation, so it cannot be found statistically)',f'Convert USD to CAD at an assumed {FX} rate',idx,m,b,M.loc[idx,'spend_cad'].sum(),'spend on affected rows (CAD)',M)
# ---- M4 zero impressions with spend
m=paid&(M.spend_cad>0)&(M.impressions==0); idx=M.index[m]
for i in idx:
    new=int(round(M.spend_cad[i]/M.med_cpm[i]*1000)); changes.append(dict(rule_id='M4',row_id=int(M.row_id[i]),week_start=str(M.week_start[i].date()),series=ser(i),field='impressions',before=0,after=new)); M.loc[i,'impressions']=new
rec('M4','Media_Weekly','Zero impressions despite media spend','Paid row with spend > 0 and impressions = 0','Impute impressions from spend and the series median CPM',idx,M.data_quality_flag.eq('Zero impressions with spend'),0,M.loc[idx,'impressions'].sum(),'impressions on affected rows',M)
# ---- M5 missing spend
m=paid&M.spend_cad.isna(); idx=M.index[m]
for i in idx:
    new=expected(i); changes.append(dict(rule_id='M5',row_id=int(M.row_id[i]),week_start=str(M.week_start[i].date()),series=ser(i),field='spend_cad',before=None,after=new)); M.loc[i,'spend_cad']=new
rec('M5','Media_Weekly','Missing media spend','Paid row with null spend but delivery present','Impute spend from impressions x series median CPM (search-type channels: 9-week rolling median)',idx,M.data_quality_flag.eq('Missing vendor spend'),0,M.loc[idx,'spend_cad'].sum(),'spend on affected rows (CAD)',M)
# ---- M6 outliers
m=paid&(M.spend_cad>3.5*M.roll_med)&((M.spend_cad-M.roll_med)>6*M.mad)&(flat|(M.cpm>3*M.med_cpm))&(M.roll_med>0); idx=M.index[m]; b=M.loc[idx,'spend_cad'].sum()
for i in idx:
    new=expected(i); changes.append(dict(rule_id='M6',row_id=int(M.row_id[i]),week_start=str(M.week_start[i].date()),series=ser(i),field='spend_cad',before=float(M.spend_cad[i]),after=new)); M.loc[i,'spend_cad']=new
rec('M6','Media_Weekly','Unusually high spend','Spend > 3.5x the series 9-week rolling median, > 6 robust SDs above it, and implied CPM > 3x the series median','Replace with delivery-based expected spend',idx,M.data_quality_flag.eq('Unusually high spend outlier'),b,M.loc[idx,'spend_cad'].sum(),'spend on affected rows (CAD)',M)
# ---- M7 provisional
m=M.source_status.eq('Provisional'); M['is_provisional']=m.astype(int)
rec('M7','Media_Weekly','Provisional media reporting','source_status = Provisional','Keep values, carry an is_provisional marker; refresh after vendor close',M.index[m],m,M.loc[m,'spend_cad'].sum(),M.loc[m,'spend_cad'].sum(),'spend on provisional rows (CAD)',M)
# ---- M8 reach
POP={'Ontario':16.2e6,'Quebec':9.1e6,'West':13.35e6,'Atlantic':2.67e6}; POP['Canada']=sum(POP.values())
REG=['Ontario','Quebec','West','Atlantic']
pr=M[paid][['week_start','region','channel','vendor','reach_estimate']]
nat=pr[pr.region=='Canada']; parts=[pr[pr.region!='Canada']]+[nat.assign(region=g,reach_estimate=nat.reach_estimate*POP[g]/POP['Canada']) for g in REG]
r=pd.concat(parts).groupby(['week_start','region','channel','vendor']).reach_estimate.sum().reset_index()
r['p']=(r.reach_estimate/r.region.map(POP)).clip(upper=.95)
rr=r.groupby(['week_start','region']).agg(summed=('reach_estimate','sum'),dedup=('p',lambda p:1-np.prod(1-p))).reset_index()
rr['population']=rr.region.map(POP); rr['dedup']=(rr.dedup*rr.population).round()
ca=rr.groupby('week_start')[['summed','dedup','population']].sum().reset_index().assign(region='Canada'); rr=pd.concat([rr,ca],ignore_index=True)
rr['summed_pct_pop']=(rr.summed/rr.population*100).round(1); rr['dedup_pct_pop']=(rr.dedup/rr.population*100).round(1)
log.append(dict(rule_id='M8',table='Media_Weekly',challenge='Cross-vendor reach duplication',detection='Summed vendor reach is more than 20% above a deduplicated estimate',action='Never sum reach across vendors; use an independence-based deduplicated estimate for display and keep reach out of the model',
   rows_fixed=0,rows_flagged_in_source=0,flagged_rows_caught=0,value_before=round(float(rr.summed_pct_pop.mean()),1),value_after=round(float(rr.dedup_pct_pop.mean()),1),measure='avg weekly reach as % of population'))
Mc=M.drop(columns=['cpm','med_cpm','roll_med','ser_med','mad','sid'])
# ================= SALES
S['row_id']=np.arange(len(S)); S=S.reset_index(drop=True)
sane=(S.units_sold>0)
lp=(S.gross_sales_cad/S.units_sold.where(sane)).round(2)
S['list_price']=lp.groupby([S.product_id,S.year]).transform(lambda x:x.mode().iloc[0])
def sser(i): return f"{S.product_name[i]} | {S.region[i]}"
def srec(rule,i,field,b,a): changes.append(dict(rule_id=rule,row_id=int(S.row_id[i]),week_start=str(S.week_start[i].date()),series=sser(i),field=field,before=b,after=a))
ratio=S.gross_sales_cad/(S.units_sold.where(sane)*S.list_price)
m=ratio.between(8,16); idx=S.index[m]; b=S.loc[idx,'units_sold'].sum()
for i in idx: srec('S1',i,'units_sold',int(S.units_sold[i]),int(round(S.gross_sales_cad[i]/S.list_price[i]))); S.loc[i,'units_sold']=int(round(S.gross_sales_cad[i]/S.list_price[i]))
rec('S1','Sales_Internal','Units versus cases inconsistencies','Gross sales / (units x list price) is about 12, i.e. the row is in 12-unit cases','Convert cases to units using gross sales / list price',idx,S.data_quality_flag.eq('Potential unit-vs-case ambiguity'),b,S.loc[idx,'units_sold'].sum(),'units on affected rows',S)
m=S.units_sold<0; idx=S.index[m]; b=S.loc[idx,'units_sold'].sum()
for i in idx: srec('S2',i,'units_sold',int(S.units_sold[i]),int(round(S.gross_sales_cad[i]/S.list_price[i]))); S.loc[i,'units_sold']=int(round(S.gross_sales_cad[i]/S.list_price[i]))
rec('S2','Sales_Internal','Negative sales adjustments','units_sold < 0 while gross sales are positive','Restore units from gross sales / list price',idx,S.data_quality_flag.eq('Negative adjustment row'),b,S.loc[idx,'units_sold'].sum(),'units on affected rows',S)
m=S.net_sales_cad>S.gross_sales_cad+.01; idx=S.index[m]; b=S.loc[idx,'net_sales_cad'].sum()
for i in idx: new=round(S.gross_sales_cad[i]*(1-S.promotion_depth_pct[i]/100),2); srec('S3',i,'net_sales_cad',float(S.net_sales_cad[i]),new); S.loc[i,'net_sales_cad']=new
rec('S3','Sales_Internal','Sales restatements','Net sales greater than gross sales','Recompute net sales = gross x (1 - promotion depth)',idx,S.data_quality_flag.eq('Sales restatement / late load'),b,S.loc[idx,'net_sales_cad'].sum(),'net sales on affected rows (CAD)',S)
m=S.osa_rate.isna(); idx=S.index[m]
S['osa_rate']=S.sort_values('week_start').groupby(['product_id','region']).osa_rate.transform(lambda x:x.interpolate(limit_direction='both')).round(3)
for i in idx: srec('S4',i,'osa_rate',None,float(S.osa_rate[i]))
rec('S4','Sales_Internal','Missing OSA','osa_rate is null','Linear interpolation within the product x region series',idx,raw_S.data_quality_flag.eq('Missing OSA week').values,0,S.loc[idx,'osa_rate'].mean(),'mean OSA on affected rows',S)
Sc=S.copy()
L=pd.DataFrame(log); C=pd.DataFrame(changes)
print(L[['rule_id','rows_fixed','rows_flagged_in_source','flagged_rows_caught','value_before','value_after']].to_string())
print(C.groupby('rule_id').size()); print(C[C.rule_id=='M6'].to_string()); print(fix)
Mc.to_pickle('out/Mc.pkl'); Sc.to_pickle('out/Sc.pkl'); L.to_pickle('out/log.pkl'); C.to_pickle('out/changes.pkl'); rr.to_pickle('out/reach.pkl'); raw_M.to_pickle('out/Mraw.pkl')
print(len(Mc), Mc.spend_cad.isna().sum(), Mc.duplicated(key).sum(), Sc.units_sold.min(), Sc.osa_rate.isna().sum(), (Sc.net_sales_cad>Sc.gross_sales_cad+.01).sum())
