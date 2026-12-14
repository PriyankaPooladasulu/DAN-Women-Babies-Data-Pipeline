import json
import sqlite3
import pandas as pd

conn = sqlite3.connect("data/analysis_ready/dan_research_db.sqlite")

# 1. Multi-Source SQL Linkage Query (CTEs + Window Functions + Tiered Linkage + QA Flags)
linkage_sql = """
WITH latest_pre_delivery_hb AS (
    SELECT
        o.pregnancy_id,
        l.hemoglobin_clean AS pre_delivery_hb,
        l.below_detection_limit AS hb_censored_flag,
        ROW_NUMBER() OVER (
            PARTITION BY o.pregnancy_id
            ORDER BY l.lab_date DESC
        ) AS rn
    FROM obstetrics_deliveries o
    JOIN staged_labs l
      ON o.maternal_mrn = l.maternal_mrn
     AND date(l.lab_date) BETWEEN date(o.delivery_timestamp, '-30 days') AND date(o.delivery_timestamp)
    WHERE l.hemoglobin_clean IS NOT NULL
),
latest_ultrasound AS (
    SELECT
        o.pregnancy_id,
        u.us_estimated_ga_weeks,
        u.scan_date,
        CASE WHEN date(u.scan_date) > date(o.delivery_timestamp) THEN 1 ELSE 0 END AS temporal_error_flag,
        ROW_NUMBER() OVER (
            PARTITION BY o.pregnancy_id
            ORDER BY u.scan_date DESC
        ) AS rn
    FROM obstetrics_deliveries o
    JOIN ultrasound_scans u
      ON o.maternal_mrn = u.maternal_mrn
)
SELECT
    o.pregnancy_id,
    o.maternal_mrn,
    n.infant_id,
    CASE
        WHEN n.infant_ohip IS NOT NULL THEN 'Tier 1: Exact MRN + OHIP'
        WHEN ABS(julianday(n.birth_timestamp) - julianday(o.delivery_timestamp)) <= 0.5 THEN 'Tier 2: MRN + 12hr Window Fallback'
        ELSE 'Tier 3: Unlinked Manual Review'
    END AS linkage_tier,
    o.maternal_age,
    o.maternal_bmi,
    o.delivery_mode_code,
    o.obs_ga_weeks,
    u.us_estimated_ga_weeks,
    CASE
        WHEN ABS(o.obs_ga_weeks - u.us_estimated_ga_weeks) > 1.5 THEN 1
        ELSE 0
    END AS ga_source_conflict_flag,
    COALESCE(u.temporal_error_flag, 0) AS us_temporal_error_flag,
    CASE WHEN o.obs_ga_weeks < 37.0 THEN 1 ELSE 0 END AS preterm_birth,
    h.pre_delivery_hb,
    COALESCE(h.hb_censored_flag, 0) AS hb_censored_flag,
    p.chorioamnionitis_flag,
    n.birth_weight_g,
    n.nicu_admission,
    n.nicu_los_days,
    n.discharged_alive
FROM obstetrics_deliveries o
LEFT JOIN neonatal_outcomes n
  ON o.maternal_mrn = n.maternal_mrn
 AND ABS(julianday(n.birth_timestamp) - julianday(o.delivery_timestamp)) <= 1.0
LEFT JOIN latest_pre_delivery_hb h
  ON o.pregnancy_id = h.pregnancy_id AND h.rn = 1
LEFT JOIN latest_ultrasound u
  ON o.pregnancy_id = u.pregnancy_id AND u.rn = 1
LEFT JOIN staged_pathology p
  ON o.pregnancy_id = p.pregnancy_id;
"""

df_linked = pd.read_sql(linkage_sql, conn)

# 2. Decode REDCap Numeric Codes Using redcap_data_dictionary.csv
dd = pd.read_csv("redcap_data_dictionary.csv")
mode_choices_str = dd.loc[
    dd["Variable / Field Name"] == "delivery_mode",
    "Choices, Calculations, OR Slider Labels"
].values[0]

choice_map = {
    int(k.strip()): v.strip()
    for k, v in (pair.split(",") for pair in mode_choices_str.split("|"))
}
df_linked["delivery_mode_label"] = df_linked["delivery_mode_code"].map(choice_map)

# 3. Save Unified Analysis-Ready Cohort Table (both SQLite & CSV)
df_linked.to_sql("analysis_cohort", conn, if_exists="replace", index=False)
df_linked.to_csv("data/analysis_ready/analysis_cohort.csv", index=False)

# 4. Generate Automated Clinical QA & Integrity Audit Log
raw_obs_count = int(pd.read_sql("SELECT COUNT(*) AS c FROM obstetrics_deliveries", conn)["c"].iloc[0])
qa_report = {
    "raw_obstetrics_rows": raw_obs_count,
    "linked_cohort_rows": int(len(df_linked)),
    "cartesian_duplication_check": "PASS" if raw_obs_count == len(df_linked) else "FAIL",
    "linkage_tier_breakdown": df_linked["linkage_tier"].value_counts().to_dict(),
    "ga_source_conflicts_flagged": int(df_linked["ga_source_conflict_flag"].sum()),
    "ultrasound_temporal_errors_flagged": int(df_linked["us_temporal_error_flag"].sum()),
    "chorioamnionitis_positive_cases": int(df_linked["chorioamnionitis_flag"].sum()),
    "preterm_deliveries_count": int(df_linked["preterm_birth"].sum()),
    "missing_maternal_bmi_percent": round(float(df_linked["maternal_bmi"].isna().mean() * 100), 1)
}

with open("data/analysis_ready/qa_audit_summary.json", "w") as f:
    json.dump(qa_report, f, indent=2)

conn.close()
print("Step 4 complete: Linked cohort & QA audit summary generated!")
print(json.dumps(qa_report, indent=2))
