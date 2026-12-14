# Maternal-Neonatal Longitudinal Data Linkage, QA & Biostatistics Pipeline

An end-to-end clinical research data infrastructure prototype simulating fragmented maternal-neonatal hospital systems (**Obstetrics, Neonatal/NICU, Ultrasound, Laboratory, Placental Pathology, and REDCap metadata**). Built to mirror longitudinal clinical data workflows for academic perinatal research programs.

---

## 1. Clinical Data Problem
Operational hospital systems are built for clinical care rather than longitudinal research, creating four analytical risks:
* **Broken Mother-Infant Keys:** Newborns delivered emergently often lack permanent health card numbers (`infant_ohip`) at birth, breaking naive deterministic joins.
* **1-to-Many Duplication & Source Conflicts:** Multiple ultrasounds and blood draws per pregnancy cause silent Cartesian row inflation if joined without deduplication, while dating discrepancies arise between ultrasound and delivery logs.
* **Unstructured Clinical Narratives:** Histologic diagnoses (e.g., *acute chorioamnionitis*) appear in free-text pathology notes alongside negated history mentions (*"Rule out chorioamnionitis"*).
* **Missing-at-Random (MAR) Covariates:** Maternal BMI is disproportionately missing during emergency deliveries, biasing complete-case models.

---

## 2. Pipeline Architecture & Tech Stack

| Stage | Script | Tools Used | Core Function |
| :--- | :--- | :--- | :--- |
| **Metadata** | `redcap_data_dictionary.csv` | **REDCap Schema** | Defines field validation types and pipe-delimited numeric choice mappings. |
| **Ingestion** | `01_generate_hospital_data.py` | **Python (`pandas`, `numpy`)** | Generates 500 synthetic deliveries across 5 disconnected raw tables with realistic clinical edge cases. |
| **Staging & NLP** | `02a_staging_and_nlp.py` | **SQLite, Python (`re`)** | Stages raw exports without overwriting source data; standardizes censored labs (`<80.0`, `N/A`); extracts confirmed chorioamnionitis using `FINAL DIAGNOSIS:` scoping and negation rules. |
| **Linkage & QA** | `02b_sql_linkage_and_qa.py` | **SQL (`CTEs`, `ROW_NUMBER`), Python** | Executes tiered deterministic/fallback mother-infant linkage, deduplicates pre-delivery labs/scans, decodes REDCap choices, and writes an automated JSON QA audit log. |
| **Biostatistics** | `03_biostats_and_plots.R` | **R (`tidyverse`, `mice`, `survival`, `ggplot2`)** | Builds PI-ready Table 1, runs MICE multiple imputation (`m = 5`), fits pooled Logistic & Cox Proportional Hazards models, and exports 4 publication-grade figures. |

---

## 3. Automated Clinical QA & Linkage Audit
Verified programmatically via `data/analysis_ready/qa_audit_summary.json`:

* **Row-Count Reconciliation (Cartesian Duplication Check):** 500 raw deliveries -> 500 linked records (**PASS**)
* **Gestational Age Source Conflicts Flagged (>1.5 wks):** 27 pregnancies preserved with audit flags (raw fields untouched)
* **Ultrasound Temporal Anomalies Flagged (`scan_date > delivery_date`):** 11 records
* **Confirmed Histologic Chorioamnionitis (Negation-Filtered):** 67 cases
* **Missing Maternal BMI (Addressed via MICE):** 11.4%

| Linkage Tier | Linked Pregnancies (%) |
| :--- | :--- |
| Tier 1: Exact MRN + OHIP | 450 (90.0%) |
| Tier 2: MRN + 12hr Window Fallback | 50 (10.0%) |

### Cross-Source QA Concordance Visualization
![Cross-Source Gestational Age Concordance and QA Audit Flags](data/analysis_ready/qa_ga_concordance_plot.png)

---

## 4. PI-Ready Baseline Cohort Summary (Mock Table 1)
Stratified by gestational maturity at delivery (`Term >=37 wks` vs. `Preterm <37 wks`):

| Clinical Characteristic | Term (>=37 wks, n = 381) | Preterm (<37 wks, n = 119) |
| :--- | :---: | :---: |
| **Maternal Age (years), Mean (SD)** | 32.1 (4.6) | 32.0 (4.7) |
| **Missing Maternal BMI (%)** | 11.3% | 11.8% |
| **Histologic Chorioamnionitis (%)** | 6.3% | 36.1% |
| **Birth Weight (g), Median (IQR)** | 3375 (614) | 2763 (524) |
| **NICU Admission (%)** | 4.7% | 77.3% |

### Birth Weight Distribution by Gestational Maturity & Placental Pathology
![Neonatal Birth Weight by Gestational Maturity and Placental Pathology](data/analysis_ready/birthweight_pathology_plot.png)

---

## 5. Applied Biostatistics Results (R)

### Pooled Multivariable Logistic Regression - NICU Admission (`mice`, m = 5)
| Predictor | Adjusted Odds Ratio (aOR) | 95% CI | p-value |
| :--- | :---: | :---: | :---: |
| `preterm_birth` | 91.37 | 43.73 - 190.88 | <0.001 |
| `chorioamnionitis_flag` | 0.47 | 0.20 - 1.07 | 0.072 |
| `maternal_age` | 1.02 | 0.95 - 1.09 | 0.641 |
| `maternal_bmi` | 1.01 | 0.94 - 1.08 | 0.877 |

![Forest Plot of Multivariable Predictors of NICU Admission](data/analysis_ready/forest_plot_nicu_or.png)

### Cox Proportional Hazards Model & Kaplan-Meier Analysis - Time to NICU Discharge (`survival`)
*(Hazard Ratio > 1 indicates faster time to discharge among NICU-admitted infants)*

| Predictor | Hazard Ratio (HR) | 95% CI | p-value |
| :--- | :---: | :---: | :---: |
| `obs_ga_weeks` | 2.15 | 1.81 - 2.55 | <0.001 |
| `chorioamnionitis_flag` | 1.01 | 0.65 - 1.59 | 0.949 |
| `maternal_age` | 1.02 | 0.98 - 1.06 | 0.330 |

![Kaplan-Meier Curve for NICU Length of Stay](data/analysis_ready/km_nicu_discharge_plot.png)

---

## 6. How to Reproduce Locally
```bash
# 1. Generate synthetic fragmented hospital exports
python 01_generate_hospital_data.py

# 2. Stage tables into SQLite, standardize censored labs, and run pathology NLP
python 02a_staging_and_nlp.py

# 3. Run tiered SQL linkage, REDCap choice decoding, and automated QA audit
python 02b_sql_linkage_and_qa.py

# 4. Run R biostatistics (MICE imputation, Logistic/Cox models, 4 ggplot2 figures)
Rscript 03_biostats_and_plots.R
```

*Disclaimer: All data in this repository are 100% synthetically generated for methodological demonstration and contain zero Protected Health Information (PHI).*
