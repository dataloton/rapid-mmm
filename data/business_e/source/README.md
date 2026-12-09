# rapid-mmm: business E v6 data

The synthetic Canadian FMCG dataset behind business E (v6): 156 weeks (2024-01-08 to 2026-12-28), 8 products, 4 regions, 13 paid media channels, 4 CRM mediums, plus organic search and referrals. All values are synthetic and do not describe a real advertiser.

## Contents

| Path | What it is |
|---|---|
| `data/raw/Canadian_FMCG_MMM_Synthetic_Dataset_2024-2026_v6.xlsx` | Raw workbook with the planted data issues. Sheets: Media_Weekly, Sales_Internal, External_Factors, Brand_Health, Geo_Experiments, App_Users, CRM_Holdout_Tests, Data_Dictionary, Data_Quality_Issues, Dataset_Summary |
| `data/clean/Canadian_FMCG_MMM_Clean_2024-2026_v6.xlsx` | Cleaned workbook: Media_Clean, Sales_Clean, External_Factors, Brand_Health, Cleaning_Rules, Change_Log (243 logged changes) |
| `data/model_ready/mmm_model_data.csv` | Meridian sales-model input (geo x week) |
| `data/model_ready/mmm_brand_data.csv` | Brand-model input (region x week) |
| `truth/planted_truth_v6.json` | Answer key (see below) |
| `truth/planted_issue_rows.json` | Every row that carries a planted issue (1,273 media, 51 sales) |
| `truth/answer_key_raw.json` | The key exactly as the generator wrote it |
| `truth/experiments.json`, `experiment_results.json`, `crm_holdouts.json` | Geo test design, measured test results (difference in differences), and the reported CRM holdout tests |
| `generator/` | Scripts that rebuild everything from the seed workbook |

## Answer key (`truth/planted_truth_v6.json`)

- **`channels`**: for each paid channel:
  - planted ROI per dollar of performance (Mid + Lower funnel) spend;
  - adstock decay and Hill half-saturation;
  - target share of sales and implied incremental revenue;
  - an implied ROI check against the cleaned spend.

  TV and online video are split by message theme (Brand story vs Offer-led), each with its own carry-over and return.
- **`crm`**: share of sales and decay per CRM medium, plus the holdout truth.
- **`synergy`**: TV x Paid Search and Video (OLV) x Paid Search.
- **`brand_pathway`**: upper-funnel spend → awareness → consideration → sales. It includes:
  - group weights and brand decay;
  - region sensitivity;
  - the consideration and sales coefficients;
  - promotion fatigue;
  - the brand campaign calendar.
- **`other_drivers`**:
  - price elasticity and the holiday lift;
  - trade (feature, display, post-promotion dip);
  - app adoption, product trends and OSA supply events.
- **`events`**: the budget freeze, launches (P-Max, app, SMS), and the geo experiments with their measured results.
- **`planted_data_issues`**: for each issue (DQ001 to DQ014):
  - how it was planted and the count per year;
  - how to recover the true value;
  - the vendor alias map.

Planted issue rows are also flagged in `data_quality_flag` in the raw workbook. For a blind cleaning test, drop that column first.

Effects enter sales in log units, so `target_share_of_sales` and ROI are design values. The `implied_roi_check` fields show they hold on the cleaned data within about 5% (TV and OLV within about 10%).

## Rebuilding from the seed

The generator re-run was verified to reproduce v6 exactly. The scripts still carry the absolute paths of the original workspace (`/home/claude/work`, `/home/claude/work6`, `/home/claude/work2`, `/home/claude/mmm`), so edit those paths before running. `pipeline6_original.sh` shows the original call order.

1. `01_extract_seed.py seed/Canadian_FMCG_MMM_Synthetic_Dataset_seed.xlsx`: extracts m.pkl, s.pkl and e.pkl from the seed.
2. `02_gen_v1_external_factors.py`: the v1 generator; v6 uses its E.pkl (external factors).
3. `03_gen6.py`: the v6 generator. It plants all effects, the experiments and the data issues, and writes answer_key.json. Fixed seeds: 20261118 and 6.
4. `04_rescale6.py`: sets regional scale and the media-to-sales ratio (about 1:12).
5. `05_did_experiments.py`: measures the geo experiments.
6. `06_build_raw_workbook.py <seed.xlsx> <out.xlsx>`: writes the raw workbook.
7. `07_clean.py`, then `08_export_clean_workbook.py`: applies the cleaning rules and writes the clean workbook.
8. `09_model_data.py`, then `10_brand_model_data.py`: writes the two model-ready CSVs.

Requirements: Python 3, pandas, numpy, openpyxl, xlsxwriter.
