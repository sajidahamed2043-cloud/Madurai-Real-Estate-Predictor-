# Reliability Level Empirical Validation (v2 Structure)

- **Generated**: 2026-12-09
- **Model**: `no_locality` (`models_store/lightgbm_no_locality/`), calibration method `global_relative` (`q_80=0.15953`, `q_90=0.20941`)
- **Evaluation set**: Fresh synthetic validation set (`data/processed/validation_fresh.csv`, **3000 rows**, independent seed; never used for training, calibration, or threshold choice).
- **Comparables & range-bounds pool**: `train_proper` only (**3,840 rows** of `parcels_with_projects.csv`). Runtime assertions verified zero overlap with evaluation rows and zero self-matches.
- **Config policy**: Read-only evaluation using unchanged `config.yaml` thresholds.

## Ordering & Sample-Size Verdict

- **Error ordering (High <= Medium <= Low)**: **VIOLATED** — median APE is High=7.44%, Medium=14.47%, Low=17.50% (ordered); P90 APE is High=18.25%, Medium=36.99%, Low=24.58% (NOT ordered).
- **Low-count flag (< 30 rows)**: **FLAGGED** — Low (n=3).
- **Outside training range share**: **46 / 3000 rows (1.53%)**.

## Performance by Reliability Level

| Reliability Level | Rows | Median APE | P90 APE | 80% Conformal Coverage | 90% Conformal Coverage |
| --- | ---: | ---: | ---: | ---: | ---: |
| High | 2584 | 7.44% | 18.25% | 84.71% | 93.58% |
| Medium | 413 | 14.47% | 36.99% | 59.56% | 75.06% |
| Low | 3 | 17.50% | 24.58% | 66.67% | 100.00% |
| **Overall** | **3000** | **8.02%** | **20.95%** | **81.23%** | **91.03%** |

## Performance by `outside_training_range` Flag

| `outside_training_range` | Rows | Share | Median APE | P90 APE | 80% Conformal Coverage | 90% Conformal Coverage |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `false` (in range) | 2954 | 98.47% | 7.99% | 20.71% | 81.42% | 91.20% |
| `true` (outside range) | 46 | 1.53% | 10.14% | 31.20% | 69.57% | 80.43% |

## Performance by Land Type

| Land Type | Rows | High / Medium / Low | Median APE | P90 APE | 80% Conformal Coverage | 90% Conformal Coverage |
| --- | ---: | --- | ---: | ---: | ---: | ---: |
| agricultural | 285 | 0 / 283 / 2 | 12.15% | 30.76% | 67.02% | 84.21% |
| commercial | 692 | 659 / 33 / 0 | 7.57% | 19.37% | 82.80% | 91.04% |
| residential | 2023 | 1925 / 97 / 1 | 7.82% | 20.03% | 82.70% | 91.99% |

## Top 3 Most Common Failing Reasons per Level

### High (n=2584)
- None — all reliability signals passed for every High row.

### Medium (n=413)
- Calibration slice for agricultural plots is small (n=100). — **283** rows (68.5%)
- Model estimate differs noticeably from the comparable median. — **150** rows (36.3%)
- Area is larger than 99% of training plots. — **29** rows (7.0%)

### Low (n=3)
- Model estimate differs noticeably from the comparable median. — **3** rows (100.0%)
- Comparable parcel prices show wide spread for this profile. — **3** rows (100.0%)
- Calibration slice for agricultural plots is small (n=100). — **2** rows (66.7%)
