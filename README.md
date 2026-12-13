# Mortgage Credit Risk Lakehouse

An end-to-end **IFRS 9 expected credit loss (ECL)** platform on **Databricks**, built on 200,000 real US mortgages (Freddie Mac Single-Family Loan-Level Dataset) and US unemployment data (FRED). Raw files go in; a controlled, governed, automated monthly risk report comes out.

**Headline result (June 2026):** ECL of **$125.8m** on **$9.47bn** owed (1.33% coverage), or **$94.6m** (1.00%) after weighting three economic scenarios. Every run is checked by 21 BCBS 239-style controls before anything is published.

## Architecture

```mermaid
flowchart LR
  A[Freddie Mac files] --> B[Bronze<br/>raw text + lineage]
  F[FRED unemployment] --> B
  B --> C[Silver<br/>typed, cleaned, audited]
  C --> D[Gold<br/>stages, PD, LGD, ECL, scenarios]
  D --> E{21 controls<br/>quality gate}
  E -- pass --> G[Reporting table<br/>row filter + column mask]
  G --> H[Dashboard]
  E -- fail --> X[Stop: nothing published]
```

| Layer | What happens | Main tables |
|---|---|---|
| Bronze | Auto Loader ingests pipe-delimited files as text, with source file and load time | `bronze.origination`, `bronze.performance`, `bronze.fred_observations` |
| Silver | Types, "not available" codes set to null (with an audit column), dates, delinquency split | `silver.origination`, `silver.performance`, `silver.macro_monthly` |
| Gold | IFRS 9 stage per loan-month, PD, LGD, ECL, forward-looking scenarios | `gold.loan_month_status`, `gold.pd_12m`, `gold.lgd_by_segment`, `gold.ecl_loan_month`, `gold.ecl_scenarios` |
| Controls | 21 checks saved to an append-only audit table | `gold.control_results` |
| Reporting | Latest month, governed for report users | `reporting.ecl_latest` |

## Credit risk logic
- **Default:** 90+ days late, repossessed (REO), or closed by a credit event (zero-balance codes 02/03/09).
- **IFRS 9 stages:** Stage 3 = default; Stage 2 = 30–89 days late, modified, or in a payment-assistance plan; Stage 1 = performing. Every stage has a `stage_reason`.
- **ECL = PD × LGD × EAD.** PD: 12-month for Stage 1 (1.71%), lifetime for Stage 2 (22.87%), 100% for Stage 3. LGD by loan-to-value band after mortgage insurance (50.7% overall). EAD = current balance.
- **Forward-looking scenarios:** a log-linear fit of default rates on unemployment (×1.5 per percentage point, R² 0.86). Upside / Base / Downside weighted 20 / 50 / 30.

| June 2026 | Balance | ECL | Coverage |
|---|---|---|---|
| Stage 1 | | $57.3m | 0.63% |
| Stage 2 | | $44.9m | 17.81% |
| Stage 3 | | $23.6m | 46.33% |
| **Total** | **$9.47bn** | **$125.8m** | **1.33%** |
| Scenario-weighted | | $94.6m | 1.00% |

Bad news hurts more than good news helps: the downside adds $100.9m against the base, the upside saves $7.8m.

## Data quality and controls (BCBS 239)
21 controls run after every build: row counts across layers, money totals to the cent ($2,018,627,385,048.54 in Bronze, Silver and Gold), uniqueness, orphan records, valid ranges, timeliness. Each is mapped to a BCBS 239 principle (P3 accuracy, P4 completeness, P5 timeliness) and saved with a run ID. If any control fails, the job stops before publishing.

## Governance (Unity Catalog)
- Report users read a separate `reporting` table, never the pipeline layers.
- **Row filter** from an access-list table: a user sees only their allowed states (tested: NY + NJ access → 3,212 of 46,388 loans).
- **Column mask:** loan IDs show as `****1234` unless the user is in `loan_id_readers`.
- **Least-privilege grants**, table tags, and the dashboard published with **individual data permissions** so filters still apply to viewers.

## Automation and CI
- **Lakeflow Job** (`credit_risk_monthly`), 13 tasks with dependencies, defined as YAML in `resources/` (Declarative Automation Bundle format) and deployed with the Databricks SDK (`deploy_job`). Full run: 4 min 25 s on serverless.
- **GitHub Actions** (`.github/workflows/ci.yml`) runs `tests/check_repo.py` on every push: no notebook outputs (keeps licensed data off GitHub), every notebook has a title, the job only references notebooks that exist, and no secrets or emails in code.

## Things I found along the way
- **A null-logic bug:** `zero_balance_code IN (...)` on a null gives null, not false, so healthy loans had a blank default flag. Fixed with `coalesce` and a control (C11).
- **Lower loss at higher LTV:** traced to mortgage insurance. Before insurance, losses rise with LTV as expected.
- **A gap in public data:** October 2025 US unemployment was never published (government shutdown). Filled by interpolation, with a flag.
- **A misleading chart:** Stage 2 seemed to collapse in 2019. It was a mix effect: the sample has loans from 2006, 2007, 2019 and 2020 only, so the total balance jumped when the 2019 loans arrived.
- **Liquid Clustering, measured:** no speed-up, because each table was a single file, so there was nothing to skip. Kept for growth.

## Limitations
- Four origination years only, so PD and LGD come from two extremes (crisis and recent loans).
- Modified loans stay in Stage 2 permanently (no probation period to return to Stage 1).
- Scenarios use one economic variable (unemployment); scenario shocks and weights are assumptions.

## Repository
```
Notebooks/      01–15: explore → Bronze → Silver → Gold → controls → governance → optimise
resources/      Lakeflow job definition (YAML)
tests/          repository checks run by CI
.github/        GitHub Actions workflow
databricks.yml  bundle definition
deploy_job      creates/updates the job from the YAML

## Run it yourself
1. Databricks Free Edition: create catalog `credit_risk` with schemas `raw`, `bronze`, `silver`, `gold`.
2. Download the Freddie Mac sample files (free registration; data is **not included** here under Freddie Mac's terms) and upload them to the volume `credit_risk.raw.landing`.
3. Link this repo as a Git folder, run `deploy_job`, then run the job `credit_risk_monthly`.

**Stack:** Databricks (Unity Catalog, Delta Lake, Auto Loader, serverless, Lakeflow Jobs, AI/BI dashboards), PySpark, SQL, Python, GitHub Actions.
Credit Risk Monthly Report.lvdash.json   the dashboard (layout and SQL only)
```
