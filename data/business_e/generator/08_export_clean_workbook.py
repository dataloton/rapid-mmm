import pandas as pd
import os; BASE=os.environ['BUSINESS_E_BASE'].rstrip('/')+'/'   # rapid-mmm copy: was the original workspace root
Mc=pd.read_pickle('out/Mc.pkl').drop(columns=['row_id']); Sc=pd.read_pickle('out/Sc.pkl').drop(columns=['row_id']); E=pd.read_pickle(BASE+'work2/E.pkl')
L=pd.read_pickle('out/log.pkl'); C=pd.read_pickle('out/changes.pkl').drop(columns=['row_id'],errors='ignore')
C['before']=C.before.astype(str).replace({'None':'','nan':''}); C['after']=C.after.astype(str)
with pd.ExcelWriter('out/Canadian_FMCG_MMM_Clean_2024-2026.xlsx',engine='xlsxwriter',datetime_format='YYYY-MM-DD',date_format='YYYY-MM-DD') as xw:
    for n,d in [('Media_Clean',Mc),('Sales_Clean',Sc),('External_Factors',E),('Brand_Health',pd.read_pickle(BASE+'work2/B.pkl')),('Cleaning_Rules',L),('Change_Log',C.drop(columns=['year'],errors='ignore'))]: d.to_excel(xw,sheet_name=n,index=False)
print(len(Mc),len(Sc),len(E),len(L),len(C), list(Mc.columns)[-3:], list(Sc.columns)[-3:])
