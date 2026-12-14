user_lib <- Sys.getenv("R_LIBS_USER")
.libPaths(c(user_lib, .libPaths()))

library(tidyverse)
library(mice)
library(survival)
library(broom)

df <- read_csv("data/analysis_ready/analysis_cohort.csv", show_col_types = FALSE)

# 1. Generate PI-Ready Baseline Cohort Summary (Mock Table 1)
table1_summary <- df %>%
  group_by(preterm_birth) %>%
  summarise(
    n = n(),
    maternal_age_mean = round(mean(maternal_age, na.rm = TRUE), 1),
    maternal_age_sd = round(sd(maternal_age, na.rm = TRUE), 1),
    bmi_missing_pct = round(mean(is.na(maternal_bmi)) * 100, 1),
    chorioamnionitis_pct = round(mean(chorioamnionitis_flag, na.rm = TRUE) * 100, 1),
    birth_weight_median = round(median(birth_weight_g, na.rm = TRUE), 0),
    birth_weight_iqr = round(IQR(birth_weight_g, na.rm = TRUE), 0),
    nicu_admission_pct = round(mean(nicu_admission, na.rm = TRUE) * 100, 1)
  )

write_csv(table1_summary, "data/analysis_ready/table1_cohort_summary.csv")

# 2. Multiple Imputation by Chained Equations (MICE) for Missing Maternal BMI
imp_data <- df %>%
  select(maternal_bmi, maternal_age, obs_ga_weeks, delivery_mode_code, preterm_birth, chorioamnionitis_flag, nicu_admission)

imp <- mice(imp_data, m = 5, method = "pmm", seed = 42, printFlag = FALSE)

# 3. Pooled Multivariable Logistic Regression (Outcome: NICU Admission)
fit_logit <- with(imp, glm(nicu_admission ~ preterm_birth + chorioamnionitis_flag + maternal_age + maternal_bmi, family = binomial))
pooled_logit <- summary(pool(fit_logit), conf.int = TRUE, exponentiate = TRUE) %>%
  as_tibble() %>%
  select(term, estimate, conf.low, conf.high, p.value) %>%
  rename(odds_ratio = estimate, ci_lower = conf.low, ci_upper = conf.high)

write_csv(pooled_logit, "data/analysis_ready/logistic_regression_nicu_or.csv")

# 4. Cox Proportional Hazards Survival Analysis (Time to NICU Discharge)
nicu_df <- df %>% filter(nicu_admission == 1, nicu_los_days > 0)
cox_fit <- coxph(Surv(nicu_los_days, discharged_alive) ~ obs_ga_weeks + chorioamnionitis_flag + maternal_age, data = nicu_df)
cox_summary <- tidy(cox_fit, exponentiate = TRUE, conf.int = TRUE)
write_csv(cox_summary, "data/analysis_ready/cox_survival_nicu_los.csv")

# ------------------------------------------------------------------
# VISUALIZATION 1: Birth Weight by Gestational Maturity & Pathology
# ------------------------------------------------------------------
p1 <- ggplot(df, aes(
  x = factor(preterm_birth, labels = c("Term (>=37 wks)", "Preterm (<37 wks)")),
  y = birth_weight_g,
  fill = factor(chorioamnionitis_flag, labels = c("No Chorioamnionitis", "Chorioamnionitis"))
)) +
  geom_boxplot(alpha = 0.85, outlier.shape = 21) +
  scale_fill_manual(values = c("#3B7EA1", "#D95F02")) +
  labs(
    title = "Neonatal Birth Weight by Gestational Maturity and Placental Pathology",
    subtitle = "Simulated Maternal-Neonatal Research Cohort (n = 500)",
    x = "Gestational Maturity at Delivery",
    y = "Birth Weight (grams)",
    fill = "Placental Pathology"
  ) +
  theme_minimal(base_size = 12) +
  theme(legend.position = "top", plot.title = element_text(face = "bold"))

ggsave("data/analysis_ready/birthweight_pathology_plot.png", plot = p1, width = 8, height = 5, dpi = 300)

# ------------------------------------------------------------------
# VISUALIZATION 2: Clinical QA Audit — GA Source Concordance Plot
# ------------------------------------------------------------------
qa_plot_df <- df %>%
  filter(!is.na(obs_ga_weeks), !is.na(us_estimated_ga_weeks)) %>%
  mutate(
    qa_status = case_when(
      us_temporal_error_flag == 1 ~ "Temporal Anomaly (Scan > Delivery)",
      ga_source_conflict_flag == 1 ~ "GA Source Conflict (>1.5 wks)",
      TRUE ~ "Concordant (<=1.5 wks)"
    ),
    qa_status = factor(qa_status, levels = c(
      "Concordant (<=1.5 wks)",
      "GA Source Conflict (>1.5 wks)",
      "Temporal Anomaly (Scan > Delivery)"
    ))
  )

p2 <- ggplot(qa_plot_df, aes(x = obs_ga_weeks, y = us_estimated_ga_weeks, color = qa_status, shape = qa_status)) +
  geom_abline(slope = 1, intercept = 0, color = "grey40", linewidth = 0.6) +
  geom_abline(slope = 1, intercept = 1.5, linetype = "dashed", color = "#D95F02", linewidth = 0.6) +
  geom_abline(slope = 1, intercept = -1.5, linetype = "dashed", color = "#D95F02", linewidth = 0.6) +
  geom_point(alpha = 0.8, size = 2.3) +
  scale_color_manual(values = c(
    "Concordant (<=1.5 wks)" = "#4C72B0",
    "GA Source Conflict (>1.5 wks)" = "#D95F02",
    "Temporal Anomaly (Scan > Delivery)" = "#C44E52"
  )) +
  labs(
    title = "Cross-Source Gestational Age Concordance & QA Audit Flags",
    subtitle = "Dashed lines mark +/-1.5 week clinical discrepancy threshold; raw fields preserved",
    x = "Obstetrics Delivery Log GA (weeks)",
    y = "Latest Ultrasound Estimated GA (weeks)",
    color = "QA Audit Status",
    shape = "QA Audit Status"
  ) +
  theme_minimal(base_size = 12) +
  theme(legend.position = "top", plot.title = element_text(face = "bold"))

ggsave("data/analysis_ready/qa_ga_concordance_plot.png", plot = p2, width = 8, height = 5, dpi = 300)

# ------------------------------------------------------------------
# VISUALIZATION 3: Forest Plot — Pooled MICE Logistic Regression
# ------------------------------------------------------------------
forest_df <- pooled_logit %>%
  filter(term != "(Intercept)") %>%
  mutate(
    label = case_when(
      term == "preterm_birth" ~ "Preterm Birth (<37 wks)",
      term == "chorioamnionitis_flag" ~ "Histologic Chorioamnionitis",
      term == "maternal_age" ~ "Maternal Age (per year)",
      term == "maternal_bmi" ~ "Maternal BMI (imputed, per unit)",
      TRUE ~ term
    ),
    label = fct_reorder(label, odds_ratio),
    sig = if_else(p.value < 0.05, "p < 0.05", "Not Significant"),
    or_label = sprintf("aOR %.2f (%.2f - %.2f)", odds_ratio, ci_lower, ci_upper)
  )

p3 <- ggplot(forest_df, aes(x = odds_ratio, y = label, color = sig)) +
  geom_vline(xintercept = 1, linetype = "dashed", color = "grey45", linewidth = 0.7) +
  geom_linerange(aes(xmin = ci_lower, xmax = ci_upper), linewidth = 1.0) +
  geom_point(size = 3.5) +
  geom_text(aes(label = or_label), vjust = -1.1, size = 3.5, show.legend = FALSE) +
  scale_x_log10() +
  scale_color_manual(values = c("p < 0.05" = "#C44E52", "Not Significant" = "#4C72B0")) +
  labs(
    title = "Multivariable Predictors of NICU Admission (Pooled MICE Model)",
    subtitle = "Adjusted Odds Ratios with 95% Confidence Intervals (log scale, m = 5 imputations)",
    x = "Adjusted Odds Ratio (Log Scale)",
    y = NULL,
    color = "Statistical Significance"
  ) +
  theme_minimal(base_size = 12) +
  theme(legend.position = "top", plot.title = element_text(face = "bold"))

ggsave("data/analysis_ready/forest_plot_nicu_or.png", plot = p3, width = 8.5, height = 4.8, dpi = 300)

# ------------------------------------------------------------------
# VISUALIZATION 4: Kaplan-Meier Curve — Time to NICU Discharge
# ------------------------------------------------------------------
km_fit <- survfit(Surv(nicu_los_days, discharged_alive) ~ preterm_birth, data = nicu_df)
km_tidy <- tidy(km_fit)

km_start <- km_tidy %>%
  distinct(strata) %>%
  mutate(time = 0, estimate = 1, n.censor = 0)

km_plot_df <- bind_rows(km_start, km_tidy) %>%
  mutate(
    Group = if_else(str_detect(strata, "1"), "Preterm (<37 wks)", "Term (>=37 wks)")
  ) %>%
  arrange(Group, time)

p4 <- ggplot(km_plot_df, aes(x = time, y = estimate, color = Group)) +
  geom_step(linewidth = 1.15) +
  geom_point(
    data = filter(km_plot_df, n.censor > 0),
    shape = 3,
    size = 2.6,
    stroke = 1.0
  ) +
  scale_y_continuous(labels = scales::percent_format(accuracy = 1), limits = c(0, 1)) +
  scale_color_manual(values = c("Term (>=37 wks)" = "#3B7EA1", "Preterm (<37 wks)" = "#D95F02")) +
  labs(
    title = "Kaplan-Meier Curve: Probability of Remaining in NICU Over Time",
    subtitle = "Stratified by Gestational Maturity (+ marks right-censored long-stay transfers)",
    x = "NICU Length of Stay (Days)",
    y = "Proportion Still Admitted in NICU",
    color = "Gestational Maturity"
  ) +
  theme_minimal(base_size = 12) +
  theme(legend.position = "top", plot.title = element_text(face = "bold"))

ggsave("data/analysis_ready/km_nicu_discharge_plot.png", plot = p4, width = 8, height = 5, dpi = 300)

print("All 4 ggplot2 visualizations and statistical tables saved in data/analysis_ready/!")