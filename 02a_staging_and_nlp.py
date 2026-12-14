import os
import re
import sqlite3
import pandas as pd

os.makedirs("data/analysis_ready", exist_ok=True)
conn = sqlite3.connect("data/analysis_ready/dan_research_db.sqlite")

# 1. Load all 5 raw hospital CSV exports into SQLite staging tables
raw_tables = [
    "obstetrics_deliveries",
    "neonatal_outcomes",
    "ultrasound_scans",
    "lab_results",
    "placental_pathology"
]

for table_name in raw_tables:
    df = pd.read_csv(f"data/raw/{table_name}.csv")
    df.to_sql(table_name, conn, if_exists="replace", index=False)

# 2. Rule-Based NLP Extraction on Free-Text Placental Pathology Notes
def extract_chorioamnionitis(report_text: str) -> int:
    if not isinstance(report_text, str):
        return 0
    # Scope strictly to FINAL DIAGNOSIS section so 'Rule out...' in CLINICAL HISTORY is ignored
    match = re.search(r"FINAL DIAGNOSIS:\s*(.*)", report_text, flags=re.IGNORECASE)
    diagnosis_section = match.group(1).lower() if match else report_text.lower()

    # Check explicit clinical negation patterns before positive keyword match
    negation_pattern = r"(no evidence of|negative for|ruled out|without|absence of)\s+[a-z\s]*chorioamnionitis"
    if re.search(negation_pattern, diagnosis_section):
        return 0
    if "chorioamnionitis" in diagnosis_section:
        return 1
    return 0

df_path = pd.read_sql("SELECT * FROM placental_pathology", conn)
df_path["chorioamnionitis_flag"] = df_path["pathology_text"].apply(extract_chorioamnionitis)
df_path[["pregnancy_id", "report_id", "chorioamnionitis_flag"]].to_sql(
    "staged_pathology", conn, if_exists="replace", index=False
)

# 3. Standardize Censored Lab Values ('<80.0' and 'N/A')
df_labs = pd.read_sql("SELECT * FROM lab_results", conn)
df_labs["below_detection_limit"] = df_labs["result_raw"].astype(str).str.startswith("<").astype(int)
df_labs["hemoglobin_clean"] = pd.to_numeric(
    df_labs["result_raw"].astype(str).str.replace("<", "", regex=False),
    errors="coerce"
)
df_labs.to_sql("staged_labs", conn, if_exists="replace", index=False)

conn.close()
print(f"Step 3 complete: Staged 5 tables into SQLite.")
print(f" -> Extracted {int(df_path['chorioamnionitis_flag'].sum())} confirmed chorioamnionitis cases (negated notes excluded).")
print(f" -> Standardized {len(df_labs)} lab rows ({int(df_labs['below_detection_limit'].sum())} below-detection-limit flags preserved).")
