# Property value outliers: naive global z-score versus robust segment method

Produced by `python run_outlier_study.py`: 10 tapes of 5,000 loans (seeds 1 to 10), 7 property value error types, only property_value changed.

## Headline (error rate x1, 2.8% of loans)

| method | threshold | clean false positive rate | recall | precision | recall at matched 0.2% false positives | matched threshold |
|---|---|---|---|---|---|---|
| global_z_raw | 3.0 | 1.61% | 19.4% | 99.6% | 14.6% | 4.94 |
| global_z_log | 3.0 | 0.17% | 35.4% | 100.0% | 36.5% | 2.94 |
| global_robust_log | 3.5 | 0.02% | 52.8% | 99.3% | 55.9% | 2.86 |
| segment_z_log | 3.0 | 0.22% | 47.9% | 98.7% | 47.6% | 3.04 |
| segment_robust_log | 3.5 | 0.15% | 63.9% | 93.7% | 64.5% | 3.38 |

## A. False positives on clean tapes, conventional thresholds

| method | threshold | false positives | median value flagged | share in London | share above the tape median | rate |
|---|---|---|---|---|---|---|
| global_z_raw | 3.0 | 803 | £982,000 | 81.8% | 100.0% | 1.61% |
| global_z_log | 3.0 | 85 | £1,348,000 | 91.8% | 95.3% | 0.17% |
| global_robust_log | 3.5 | 8 | £1,743,500 | 100.0% | 100.0% | 0.02% |
| segment_z_log | 3.0 | 108 | £372,000 | 9.3% | 52.8% | 0.22% |
| segment_robust_log | 3.5 | 77 | £165,000 | 6.5% | 42.9% | 0.15% |

Clean false positives by region:

| region | global_z_raw | global_z_log | global_robust_log | segment_z_log | segment_robust_log |
|---|---|---|---|---|---|
| East Midlands | 0 | 0 | 0 | 10 | 10 |
| East of England | 28 | 0 | 0 | 10 | 4 |
| London | 657 | 78 | 8 | 10 | 5 |
| North East | 0 | 3 | 0 | 2 | 6 |
| North West | 0 | 1 | 0 | 13 | 9 |
| Scotland | 0 | 0 | 0 | 10 | 2 |
| South East | 103 | 3 | 0 | 19 | 9 |
| South West | 13 | 0 | 0 | 11 | 8 |
| Wales | 0 | 0 | 0 | 4 | 9 |
| West Midlands | 2 | 0 | 0 | 11 | 8 |
| Yorkshire and the Humber | 0 | 0 | 0 | 8 | 7 |

## B. Recall by error type, conventional thresholds

| error type (conventional thresholds) | global_z_raw | global_z_log | global_robust_log | segment_z_log | segment_robust_log | prediction (written before first run) |
|---|---|---|---|---|---|---|
| value_digits_transposed | 0.0% | 0.0% | 0.0% | 15.0% | 33.0% | Partial for every method; only large swaps (e.g. 19x to 91x) stand out |
| value_extra_zero | 81.5% | 28.0% | 88.0% | 63.0% | 100.0% | Segment robust catches nearly all; global raw z misses cheap regions (a x10 North East flat looks like a London house) |
| value_from_another_loan | 0.0% | 0.0% | 0.0% | 2.5% | 10.5% | Segment methods catch some (cross-region swaps); global methods almost none |
| value_in_thousands | 0.0% | 100.0% | 100.0% | 98.0% | 100.0% | All log-scale methods catch all; global raw z none |
| value_missing_zero | 0.0% | 19.5% | 81.5% | 64.5% | 100.0% | Log-scale methods catch nearly all; global raw z catches none (cannot see low values on a right-skewed scale) |
| value_placeholder | 54.0% | 100.0% | 100.0% | 90.5% | 100.0% | Log methods catch both ends; global raw z catches only the high placeholder |
| value_stale_original | 0.0% | 0.0% | 0.0% | 2.0% | 4.0% | Almost none for any method: a 20-45% drop is inside normal spread |

## C. Recall by error type at a matched false positive rate

Each method's threshold is set on clean tapes so it flags 0.2% of clean loans.

| error type (matched 0.2% false positives) | global_z_raw | global_z_log | global_robust_log | segment_z_log | segment_robust_log |
|---|---|---|---|---|---|
| value_digits_transposed | 0.0% | 0.0% | 0.5% | 15.0% | 34.5% |
| value_extra_zero | 48.0% | 31.5% | 98.0% | 62.5% | 100.0% |
| value_from_another_loan | 0.0% | 0.0% | 0.5% | 2.5% | 12.0% |
| value_in_thousands | 0.0% | 100.0% | 100.0% | 98.0% | 100.0% |
| value_missing_zero | 0.0% | 24.0% | 91.5% | 64.0% | 100.0% |
| value_placeholder | 54.0% | 100.0% | 100.0% | 90.0% | 100.0% |
| value_stale_original | 0.0% | 0.0% | 0.5% | 1.5% | 5.0% |

## D. Masking: as errors become more common

| method | recall x0.5 (1.4% of loans) | recall x1 (2.8% of loans) | recall x3 (8.4% of loans) | precision x0.5 (1.4% of loans) | precision x1 (2.8% of loans) | precision x3 (8.4% of loans) |
|---|---|---|---|---|---|---|
| global_z_raw | 20.9% | 19.4% | 13.7% | 86.4% | 99.6% | 100.0% |
| global_z_log | 47.1% | 35.4% | 21.6% | 100.0% | 100.0% | 100.0% |
| global_robust_log | 54.3% | 52.8% | 51.3% | 98.4% | 99.3% | 100.0% |
| segment_z_log | 54.9% | 47.9% | 28.8% | 89.5% | 98.7% | 100.0% |
| segment_robust_log | 64.1% | 63.9% | 62.4% | 87.4% | 93.7% | 98.8% |
