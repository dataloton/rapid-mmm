import json
import pandas as pd, numpy as np, sys
src=sys.argv[1]; out=sys.argv[2]
M=pd.read_pickle('M.pkl'); S=pd.read_pickle('S.pkl'); E=pd.read_pickle('E.pkl')
DD=pd.read_excel(src,'Data_Dictionary'); DQ=pd.read_excel(src,'Data_Quality_Issues')
DD=pd.concat([DD,pd.DataFrame([
 ('Brand_Health','Week x region','week_start, region','brand_awareness_pct, brand_consideration_pct, branded_search_volume, organic_branded_clicks, organic_generic_clicks','Weekly brand tracker and organic search by region'),
 ('Field_Glossary','Field definition','brand_awareness_pct','Share of category buyers aware of the brand','percent'),
 ('Field_Glossary','Field definition','brand_consideration_pct','Share of category buyers who would consider the brand','percent'),
 ('Field_Glossary','Field definition','branded_search_volume','Weekly searches for the brand name in the region','searches'),
 ('Field_Glossary','Field definition','impressions (CRM)','For CRM mediums: messages delivered (in-app: messages shown)','count'),
 ('Field_Glossary','Field definition','opens','CRM only: email opens and push notification opens (taps); 0 for mediums without an open event','count'),
 ('Field_Glossary','Field definition','clicks (CRM)','Email: link clicks; SMS: link clicks; In-App: button taps; Push: 0 (the open is the click)','count'),
 ('Field_Glossary','Field definition','clicks (offline)','TV, Radio, Print, Out of Home and Digital Out of Home cannot be clicked and report 0','count'),
 ('Field_Glossary','Field definition','organic_branded_clicks','Organic search clicks on queries containing the brand name, region total','clicks'),
 ('Field_Glossary','Field definition','organic_generic_clicks','Organic search clicks on category queries without the brand name, region total','clicks'),
 ('Geo_Experiments','Test x region','test, region','channel, start_week, end_week, design','Controlled regional tests run in 2026'),
 ('Field_Glossary','Field definition','reach_estimate (CRM)','For CRM mediums: unique recipients that week','people'),
 ('Field_Glossary','Field definition','message_theme','TV and online video performance campaigns: Brand story (product and brand narrative) or Offer-led (price and promotion message); blank for other rows','text'),
 ('Field_Glossary','Field definition','feature_flag','1 if the product was in the retailer flyer in that region and week','0/1'),
 ('Field_Glossary','Field definition','display_flag','1 if the product had an in-store display (end-cap or secondary placement)','0/1'),
 ('Field_Glossary','Field definition','trade_discount_cad','Trade funding of the shelf discount: gross sales x promotion depth','CAD'),
 ('Field_Glossary','Field definition','trade_off_invoice_cad','Off-invoice allowance paid to the retailer on every case, not tied to an activity','CAD'),
 ('Field_Glossary','Field definition','trade_feature_fee_cad','Fee paid for a flyer feature','CAD'),
 ('Field_Glossary','Field definition','trade_display_fee_cad','Fee paid for an in-store display','CAD'),
 ('App_Users','Week x region','week_start, region','app_active_users','Weekly active users of the brand app'),
 ('CRM_Holdout_Tests','Medium','medium','share_of_sales_pct, lo_pct, hi_pct','2026 holdout-group tests: share of sales each CRM medium adds, with a 90% range'),
 ('Field_Glossary','Field definition','spend_cad (CRM)','For CRM mediums: per-message send cost; platform licence fees excluded','CAD')],columns=DD.columns)],ignore_index=True)
fm={'DQ001':['Missing vendor spend'],'DQ002':['Late vendor delivery - provisional impressions'],'DQ003':['Vendor naming inconsistency'],'DQ004':['Currency mismatch - USD not converted'],
    'DQ005':['Potential duplicate row','Potential duplicate row - duplicate record'],'DQ006':['Unusually high spend outlier'],'DQ007':['Zero impressions with spend'],
    'DQ008':['Missing OSA week'],'DQ009':['Sales restatement / late load'],'DQ010':['Potential unit-vs-case ambiguity'],'DQ011':['Negative adjustment row']}
for y in (2024,2025,2026):
    DQ[f'flagged_rows_{y}']=[ (int(((M if t=='Media_Weekly' else S).query('year==@y').data_quality_flag.isin(fm[i])).sum()) if i in fm else 'n/a (structural)') for i,t in zip(DQ.issue_id,DQ.table)]
DQ.loc[DQ.issue_id=='DQ003','description']='Vendor aliases appear as separate strings (e.g. Google Ads / GoogleAds, The Trade Desk / The TradeDesk, Meta / Meta Ads, YouTube / Youtube, DV360 / DV 360, TikTok / Tik Tok, Salesforce Marketing Cloud / SFMC).'
DQ.loc[DQ.issue_id=='DQ002','description']='Some impressions are provisional and may be revised in the next load; includes all Paid Social and P-Max rows for the last 4 weeks of 2026.'
aliases=set(M[M.data_quality_flag=='Vendor naming inconsistency'].vendor)-set(pd.read_pickle('seed_m.pkl').vendor)   # rapid-mmm copy: seed_ name
canon=M[~M.vendor.isin(aliases)]
summ=[('Historical period',f"{M.week_start.min():%Y-%m-%d} to {M.week_start.max():%Y-%m-%d} (week_start, Mondays)"),
 ('Weekly observations',M.week_start.nunique()),('Regions',S.region.nunique()),('Products',S.product_id.nunique()),('Media channels',M.channel.nunique()),
 ('Vendors (channel x vendor, canonical names)',canon.groupby(['channel','vendor']).ngroups),('Funnel levels',M.funnel.nunique()),
 ('Media records',len(M)),('Sales records',len(S)),('External factor records',len(E)),('Brand health records',624),('App user records',624),('Geo experiments',4),('CRM holdout tests',4),('',''),
 ('Generation notes',''),
 ('Structure','Vendors, campaigns, products, regions and series levels follow the original 2025 file. Media rows exist only in weeks a vendor spent.'),
 ('Week alignment','52 weeks per year starting 2024-01-08, 2025-01-06 and 2026-01-05; week_number runs 1-52 in each year.'),
 ('Media planning','Flights follow a company calendar: two or three national brand campaigns a year, which TV, CTV and online video join; product-level flights opt into them. TV, Radio, Print, Out of Home and Digital Out of Home have dark quarters. Search and social are always on. Out of Home is bought in 4-week periods. Each year has one heavy and one light quarter.'),
 ('Trade','Sales_Internal carries the trade calendar and trade spend: flyer features and in-store displays (mostly in promotion weeks, sometimes without a discount), discount funding, off-invoice allowances and feature and display fees. Sales dip for a week or two after a promotion as shoppers use up what they stocked.'),
 ('Messaging','TV and online video performance campaigns alternate between a Brand story message and an Offer-led message; the theme is in message_theme and in the campaign name. The calendar changes from year to year.'),
 ('App','App_Users holds weekly active users of the brand app by region, which grew at different speeds after the May 2024 launch. In-app messages reach app users.'),
 ('CRM holdout tests','In spring 2026, 10% of each CRM audience was held out for 12 weeks; CRM_Holdout_Tests reports the share of sales each medium adds, with a 90% range.'),
 ('Market events','P-Max rolled out from May 2024; the brand app (push and in-app messages) launched in May 2024; the SMS programme started in January 2025; a company-wide budget freeze ran in 2025 weeks 28-33 (flighted channels dark, always-on channels at half budget).'),
 ('CRM','CRM is split into Email, Push Notification, SMS and In-App Message. Volumes are messages delivered to opted-in audiences sized to each region; spend is the per-message send cost. SMS goes out only in promotion weeks.'),
 ('Brand health','Brand_Health holds weekly awareness, consideration and branded search volume by region. Brand media builds awareness with a long carry-over; consideration follows awareness; branded search and organic search follow consideration. Heavy promotion over the previous quarter weighs on consideration.'),
 ('Sales','Sales follow media, brand consideration, promotions, flyer features, in-store displays, app adoption, on-shelf availability and list price, with a November-December holiday peak each year and product trends.'),
 ('Scale','Sales are about 12 times media spend; regional sales, media and distribution follow population; national brand campaigns are about 25% of media spend.'),
 ('OSA events','Two supply disruptions: P006 all regions, weeks 30-35 of 2024; P002 Quebec and Atlantic, weeks 9-12 of 2026.'),
 ('Data challenges','Every challenge type appears in each year; counts per year are in Data_Quality_Issues.'),
 ('Limitation','All values are synthetic and do not represent a real advertiser.')]
import os; BASE=os.environ['BUSINESS_E_BASE'].rstrip('/')+'/'   # rapid-mmm copy: was the original workspace root
GX=pd.DataFrame(json.load(open('experiments.json')))[['test','channel','region','start_week','end_week','weeks','design']]
SM=pd.DataFrame(summ,columns=['item','value'])
with pd.ExcelWriter(out,engine='xlsxwriter',datetime_format='YYYY-MM-DD',date_format='YYYY-MM-DD') as xw:
    for name,df in [('Media_Weekly',M),('Sales_Internal',S),('External_Factors',E),('Brand_Health',pd.read_pickle(BASE+'work2/B.pkl')),('Geo_Experiments',GX),('App_Users',pd.read_pickle(BASE+'work2/APP.pkl')),('CRM_Holdout_Tests',pd.DataFrame(json.load(open('crm_holdouts.json')))),('Data_Dictionary',DD),('Data_Quality_Issues',DQ),('Dataset_Summary',SM)]:
        df.to_excel(xw,sheet_name=name,index=False)
    xw.sheets['Dataset_Summary'].set_column(0,0,42); xw.sheets['Dataset_Summary'].set_column(1,1,120)
