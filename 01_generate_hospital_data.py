import os
import random
from datetime import datetime, timedelta
import numpy as np
import pandas as pd

np.random.seed(42)
random.seed(42)

os.makedirs("data/raw", exist_ok=True)
N = 500
base_date = datetime(2025, 1, 1)

# 1. Obstetrics Deliveries Table (Primary Encounter Spine)
obs_rows = []
for i in range(1, N + 1):
    mrn = f"MRN{10000 + i}"
    preg_id = f"PREG_{2025}_{i:04d}"
    deliv_dt = base_date + timedelta(days=random.randint(0, 360), hours=random.randint(0, 23))
    ga_wks = round(float(np.clip(np.random.normal(38.5, 2.3), 24.0, 42.2)), 1)
    deliv_mode = random.choices([1, 2, 3, 4], weights=[0.55, 0.10, 0.18, 0.17])[0]
    maternal_age = int(np.clip(np.random.normal(32.5, 4.8), 19, 46))
    miss_prob = 0.28 if deliv_mode == 4 else 0.11
    bmi = np.nan if random.random() < miss_prob else round(float(np.random.normal(25.8, 5.1)), 1)

    obs_rows.append({
        "maternal_mrn": mrn,
        "pregnancy_id": preg_id,
        "delivery_timestamp": deliv_dt.strftime("%Y-%m-%d %H:%M:%S"),
        "obs_ga_weeks": ga_wks,
        "delivery_mode_code": deliv_mode,
        "maternal_age": maternal_age,
        "maternal_bmi": bmi
    })

df_obs = pd.DataFrame(obs_rows)
df_obs.to_csv("data/raw/obstetrics_deliveries.csv", index=False)

# 2. Neonatal Outcomes Table
neo_rows = []
for idx, row in df_obs.iterrows():
    birth_dt = datetime.strptime(row["delivery_timestamp"], "%Y-%m-%d %H:%M:%S") + timedelta(minutes=random.randint(0, 25))
    infant_ohip = None if random.random() < 0.10 else f"OHIP{800000 + idx}"
    bw = int(np.clip((row["obs_ga_weeks"] - 20) * 175 + np.random.normal(0, 320), 550, 5100))
    nicu = 1 if (row["obs_ga_weeks"] < 36.5 or bw < 2400 or random.random() < 0.06) else 0
    nicu_los = round(float(max(1.0, (38 - row["obs_ga_weeks"]) * 3.5 + np.random.exponential(4))), 1) if nicu == 1 else 0.0
    discharged = 0 if (nicu == 1 and nicu_los > 45) else 1

    neo_rows.append({
        "infant_id": f"INF_{idx+1:04d}",
        "maternal_mrn": row["maternal_mrn"],
        "infant_ohip": infant_ohip,
        "birth_timestamp": birth_dt.strftime("%Y-%m-%d %H:%M:%S"),
        "birth_weight_g": bw,
        "nicu_admission": nicu,
        "nicu_los_days": nicu_los,
        "discharged_alive": discharged
    })

pd.DataFrame(neo_rows).to_csv("data/raw/neonatal_outcomes.csv", index=False)

# 3. Ultrasound Scans Table
us_rows = []
for idx, row in df_obs.iterrows():
    deliv_dt = datetime.strptime(row["delivery_timestamp"], "%Y-%m-%d %H:%M:%S")
    for scan_num in range(random.randint(1, 3)):
        scan_dt = deliv_dt + timedelta(days=5) if random.random() < 0.01 else deliv_dt - timedelta(days=random.randint(7, 140))
        us_ga = row["obs_ga_weeks"] + (random.choice([-2.1, 2.2]) if random.random() < 0.04 else float(np.random.normal(0, 0.2)))
        us_rows.append({
            "scan_id": f"US_{idx+1:04d}_{scan_num+1}",
            "maternal_mrn": row["maternal_mrn"],
            "scan_date": scan_dt.strftime("%Y-%m-%d"),
            "us_estimated_ga_weeks": round(us_ga, 1)
        })

pd.DataFrame(us_rows).to_csv("data/raw/ultrasound_scans.csv", index=False)

# 4. Lab Results Table
lab_rows = []
for idx, row in df_obs.iterrows():
    deliv_dt = datetime.strptime(row["delivery_timestamp"], "%Y-%m-%d %H:%M:%S")
    for draw in range(random.randint(1, 3)):
        lab_dt = deliv_dt - timedelta(days=random.randint(1, 60))
        val = round(float(np.random.normal(116, 14)), 1)
        if val < 82:
            raw_val = "<80.0"
        elif random.random() < 0.02:
            raw_val = "N/A"
        else:
            raw_val = str(val)

        lab_rows.append({
            "lab_id": f"LAB_{idx+1:04d}_{draw+1}",
            "maternal_mrn": row["maternal_mrn"],
            "lab_date": lab_dt.strftime("%Y-%m-%d"),
            "test_name": "Hemoglobin",
            "result_raw": raw_val
        })

pd.DataFrame(lab_rows).to_csv("data/raw/lab_results.csv", index=False)

# 5. Free-Text Placental Pathology Reports
templates = [
    ("FINAL DIAGNOSIS: Acute histologic chorioamnionitis, maternal stage 2. Fetal membranes with neutrophilic infiltrate.", 1),
    ("CLINICAL HISTORY: Rule out chorioamnionitis. FINAL DIAGNOSIS: Mature third-trimester placenta. No evidence of chorioamnionitis or funisitis.", 0),
    ("FINAL DIAGNOSIS: Placental parenchyma with mild villous edema. Negative for chorioamnionitis.", 0),
    ("FINAL DIAGNOSIS: Ruled out acute chorioamnionitis. Normal trivascular umbilical cord.", 0),
    ("FINAL DIAGNOSIS: Severe acute chorioamnionitis and necrotizing funisitis.", 1),
    ("FINAL DIAGNOSIS: Unremarkable term placenta.", 0)
]

path_rows = []
for idx, row in df_obs.iterrows():
    weights = [0.22, 0.20, 0.18, 0.15, 0.15, 0.10] if row["obs_ga_weeks"] < 37 else [0.05, 0.25, 0.25, 0.20, 0.03, 0.22]
    chosen_text, _ = random.choices(templates, weights=weights)[0]
    path_rows.append({
        "report_id": f"PATH_{idx+1:04d}",
        "pregnancy_id": row["pregnancy_id"],
        "pathology_text": chosen_text
    })

pd.DataFrame(path_rows).to_csv("data/raw/placental_pathology.csv", index=False)
print("Step 2 complete: 5 synthetic hospital datasets generated in data/raw/.")
