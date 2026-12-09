# Reliability Level Empirical Validation

- **Generated**: 2026-12-09
- **Model**: `no_locality` (`models_store/lightgbm_no_locality/`), calibration method `global_relative` (`q_80=0.15953`, `q_90=0.20941`)
- **Held-out split evaluated**: **2,160 rows** = 960 calibration rows + 1,200 test rows (exact split from `scripts/calibrate_conformal.py`, seed=42; never seen during training of the production `train_proper` model).
- **Comparables & range-bounds pool**: `train_proper` only (**3,840 rows**). Runtime assertions verified zero overlap with held-out rows and zero self-matches.
- **Config policy**: Read-only evaluation using current `config.yaml` thresholds without tuning.

## Ordering & Sample-Size Verdict

- **Error ordering (High < Medium < Low)**: **VIOLATED** — median APE is High=7.61%, Medium=15.10%, Low=9.20% (NOT monotone); P90 APE is High=18.46%, Medium=37.69%, Low=21.36% (NOT monotone).
- **Low-count flag (< 30 rows)**: None — every level has at least 30 held-out rows.

## Performance by Reliability Level

| Reliability Level | Rows | Median APE | P90 APE | 80% Conformal Coverage | 90% Conformal Coverage |
| --- | ---: | ---: | ---: | ---: | ---: |
| High | 1835 | 7.61% | 18.46% | 84.80% | 93.46% |
| Medium | 276 | 15.10% | 37.69% | 55.80% | 73.91% |
| Low | 49 | 9.20% | 21.36% | 77.55% | 87.76% |
| **Overall** | **2160** | **8.14%** | **21.16%** | **80.93%** | **90.83%** |

## Performance by Land Type

| Land Type | Rows | High / Medium / Low | Median APE | P90 APE | 80% Conformal Coverage | 90% Conformal Coverage |
| --- | ---: | --- | ---: | ---: | ---: | ---: |
| agricultural | 227 | 0 / 199 / 28 | 11.64% | 27.36% | 70.04% | 88.11% |
| commercial | 523 | 493 / 29 / 1 | 8.45% | 20.76% | 81.07% | 89.10% |
| residential | 1410 | 1342 / 48 / 20 | 7.76% | 19.79% | 82.62% | 91.91% |

## Top 3 Most Common Failing Reasons per Level

### High (n=1835)
- None — all 5 reliability signals passed for every High row.

### Medium (n=276)
- Calibration slice for agricultural plots is small (n=100). — **199** rows (72.1%)
- Model estimate differs noticeably from the comparable median. — **110** rows (39.9%)
- Comparable parcel prices show wide spread for this profile. — **1** rows (0.4%)

### Low (n=49)
- Area is larger than 99% of training plots. — **28** rows (57.1%)
- Calibration slice for agricultural plots is small (n=100). — **28** rows (57.1%)
- Area is smaller than 99% of training plots. — **21** rows (42.9%)
