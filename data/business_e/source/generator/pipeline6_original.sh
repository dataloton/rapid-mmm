set -e
cd /home/claude/work6 && python3 gen6.py > gen6.log 2>&1 && python3 rescale6.py > rescale6.log && python3 did.py
cd /home/claude/work2 && cp ../work6/final/{M,S,E}.pkl . && cp ../work6/B.pkl ../work6/APP.pkl ../work6/answer_key.json ../work6/experiments.json ../work6/experiment_results.json ../work6/crm_holdouts.json ../work6/v6_series.json . && python3 build6.py /mnt/user-data/uploads/20594c51-Canadian_FMCG_MMM_Synthetic_Dataset.xlsx Canadian_FMCG_MMM_Synthetic_Dataset_2024-2026_v6.xlsx 2>&1 | tail -2
cd /home/claude/mmm && python3 clean.py > /tmp/clean6.log 2>&1 && tail -1 /tmp/clean6.log && python3 stats.py > /tmp/stats6.log 2>&1 && python3 dyn.py > /tmp/dyn6.log 2>&1 && echo pre-model ok
cd /home/claude/mmm && python3 model_data6.py | tail -1 | cut -c1-60 && python3 model_data3_6.py | tail -1 | cut -c1-60
cd /home/claude/mmm/colab && python3 mknb6.py && python3 holdout_nb6.py
