import sys, pandas as pd
pd.set_option('display.width',250); pd.set_option('display.max_columns',30); pd.set_option('display.max_rows',200); pd.set_option('display.max_colwidth',200)
f=sys.argv[1]
m=pd.read_excel(f,'Media_Weekly'); s=pd.read_excel(f,'Sales_Internal'); e=pd.read_excel(f,'External_Factors')
m.to_pickle('seed_m.pkl'); s.to_pickle('seed_s.pkl'); e.to_pickle('seed_e.pkl')   # rapid-mmm copy: was m/s/e.pkl, which clash with M/S/E.pkl on case-insensitive Windows
print(m.week_start.min(), m.week_start.max(), m.week_start.nunique())
print(m.groupby(['channel','vendor'],dropna=False).agg(n=('spend_cad','size'),spend=('spend_cad','sum'),imp=('impressions','sum'),clk=('clicks','sum'),vv=('video_views','sum')).to_string())
print(m.groupby(['channel','funnel']).size().unstack())
print(m.funnel.value_counts()); print(m.source_status.value_counts(dropna=False)); print(m.data_quality_flag.value_counts(dropna=False))
print(m[['campaign_id','campaign_name','product_id','region']].drop_duplicates().head(40)); print(m.campaign_id.nunique())
print(m.isna().sum())
print(m[m.data_quality_flag.notna()].to_string())
print(s.describe(include='all').T); print(s.data_quality_flag.value_counts(dropna=False)); print(s[s.data_quality_flag.notna()].to_string()); print(s.isna().sum())
print(s[['product_id','product_name']].drop_duplicates())
print(e.describe().T); print(e.head(12)); print(e[e.holiday_week_flag==1].week_start.unique())
for sh in ['Data_Dictionary','Data_Quality_Issues']:
    print(pd.read_excel(f,sh).to_string())
