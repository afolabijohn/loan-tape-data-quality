# Evaluation results

Produced by `python run_evaluation.py`: 10 synthetic tapes of 5,000 loans per test set (seeds 1 to 10). Recall and precision are pooled; ranges are the lowest and highest single tape. Exact duplicates are scored per group.

## Headline: drifted world (realistic balances)

Balances built through product resets, overpayments and arrears. Assumed shares: {'fix_months': ([24, 60], [0.6, 0.4]), 'svr_share_at_reset': 0.2, 'svr_margin_pct': 3.5, 'overpayer_share': 0.15, 'overpay_pct_per_year': (1.0, 10.0)}.

| test set | checker | recall | precision |
|---|---|---|---|
| Seeded (15 types) | v1 | 42.7% (41.1% to 44.0%) | 30.4% (28.7% to 33.0%) |
| Seeded (15 types) | v2, legacy W08 | 100.0% (100.0% to 100.0%) | 8.8% (8.6% to 8.9%) |
| Seeded (15 types) | v2, band W08 | 100.0% (100.0% to 100.0%) | 73.5% (72.2% to 75.8%) |
| Seeded (15 types) | v2 without W08 | 100.0% (100.0% to 100.0%) | 97.4% (95.8% to 98.9%) |
| Held-out 1 (5 types, W08 tuned after) | v1 | 21.1% (18.8% to 24.2%) | 7.8% (6.8% to 8.5%) |
| Held-out 1 (5 types, W08 tuned after) | v2, legacy W08 | 74.6% (68.5% to 79.8%) | 3.2% (2.9% to 3.4%) |
| Held-out 1 (5 types, W08 tuned after) | v2, band W08 | 21.4% (18.0% to 24.2%) | 21.4% (18.5% to 26.5%) |
| Held-out 1 (5 types, W08 tuned after) | v2 without W08 | 18.0% (16.2% to 20.0%) | 76.1% (64.9% to 92.3%) |
| Held-out 2 (7 new types, frozen) | v1 | 7.0% (3.4% to 10.9%) | 3.7% (1.8% to 5.6%) |
| Held-out 2 (7 new types, frozen) | v2, legacy W08 | 91.6% (89.1% to 95.4%) | 5.2% (5.0% to 5.4%) |
| Held-out 2 (7 new types, frozen) | v2, band W08 | 46.1% (42.3% to 51.4%) | 44.5% (41.1% to 47.9%) |
| Held-out 2 (7 new types, frozen) | v2 without W08 | 18.0% (16.6% to 22.3%) | 80.8% (68.2% to 91.4%) |
| Held-out 3 (7 new types, frozen before band W08) | v1 | 12.6% (9.4% to 18.8%) | 6.3% (4.8% to 9.2%) |
| Held-out 3 (7 new types, frozen before band W08) | v2, legacy W08 | 93.6% (90.0% to 97.1%) | 5.1% (5.0% to 5.4%) |
| Held-out 3 (7 new types, frozen before band W08) | v2, band W08 | 58.5% (57.1% to 59.4%) | 49.6% (47.3% to 54.1%) |
| Held-out 3 (7 new types, frozen before band W08) | v2 without W08 | 41.6% (40.0% to 42.9%) | 90.4% (83.0% to 95.8%) |

## Headline: exact world (idealised balances)

Every balance follows the amortisation formula on the loan's stated rate. This flatters the legacy W08.

| test set | checker | recall | precision |
|---|---|---|---|
| Seeded (15 types) | v1 | 42.8% (42.2% to 44.0%) | 30.1% (28.4% to 33.1%) |
| Seeded (15 types) | v2, legacy W08 | 100.0% (100.0% to 100.0%) | 97.4% (95.8% to 98.9%) |
| Seeded (15 types) | v2, band W08 | 100.0% (100.0% to 100.0%) | 97.4% (95.8% to 98.9%) |
| Seeded (15 types) | v2 without W08 | 100.0% (100.0% to 100.0%) | 97.4% (95.8% to 98.9%) |
| Held-out 1 (5 types, W08 tuned after) | v1 | 21.0% (18.6% to 24.0%) | 7.7% (6.5% to 8.5%) |
| Held-out 1 (5 types, W08 tuned after) | v2, legacy W08 | 63.0% (60.0% to 65.9%) | 91.8% (86.0% to 97.6%) |
| Held-out 1 (5 types, W08 tuned after) | v2, band W08 | 20.0% (17.8% to 22.3%) | 78.0% (66.7% to 93.3%) |
| Held-out 1 (5 types, W08 tuned after) | v2 without W08 | 18.5% (16.3% to 20.2%) | 76.6% (64.9% to 92.3%) |
| Held-out 2 (7 new types, frozen) | v1 | 6.9% (3.4% to 10.3%) | 3.6% (1.8% to 5.2%) |
| Held-out 2 (7 new types, frozen) | v2, legacy W08 | 82.6% (81.1% to 84.6%) | 95.1% (91.0% to 98.0%) |
| Held-out 2 (7 new types, frozen) | v2, band W08 | 43.1% (38.9% to 46.9%) | 91.0% (84.1% to 96.4%) |
| Held-out 2 (7 new types, frozen) | v2 without W08 | 18.2% (16.6% to 22.3%) | 80.9% (68.9% to 91.4%) |
| Held-out 3 (7 new types, frozen before band W08) | v1 | 8.6% (5.3% to 15.3%) | 4.4% (2.8% to 7.6%) |
| Held-out 3 (7 new types, frozen before band W08) | v2, legacy W08 | 86.1% (84.1% to 88.2%) | 95.1% (90.7% to 98.0%) |
| Held-out 3 (7 new types, frozen before band W08) | v2, band W08 | 58.8% (58.8% to 58.8%) | 93.0% (87.0% to 97.1%) |
| Held-out 3 (7 new types, frozen before band W08) | v2 without W08 | 42.2% (40.6% to 43.5%) | 90.5% (83.0% to 95.8%) |

## Choosing the band W08 overpayment allowance

Rule fixed before the sweep was first run: the smallest allowance whose W08 false positive rate on clean drifted tapes is at most 2%. Uses no error labels. Chosen: **7.5% a year**.

| overpay allowance (% a year) | W08 false positives, clean drifted | W08 false positives, clean exact |
|---|---|---|
| 0.0 | 14.2% | 0.0% |
| 1.0 | 12.7% | 0.0% |
| 2.0 | 11.0% | 0.0% |
| 3.0 | 9.5% | 0.0% |
| 5.0 | 6.0% | 0.0% |
| 7.5 | 1.9% | 0.0% |
| 10.0 | 0.0% | 0.0% |

## False positives on clean tapes (band W08)

| rule_id | exact | drifted | rule | severity |
|---|---|---|---|---|
| C01 | 0.00% | 0.00% | Loan number present | critical |
| C02 | 0.00% | 0.00% | Current balance present | critical |
| I01 | 3.98% | 3.98% | EPC rating present | info |
| C03 | 0.00% | 0.00% | Loan number is unique | critical |
| C04 | 0.00% | 0.00% | No exact duplicate records | critical |
| C05 | 0.00% | 0.00% | Balance is not negative | critical |
| W01 | 0.00% | 0.00% | Interest rate in a plausible range | warning |
| W02 | 0.00% | 0.00% | EPC rating is a valid band | warning |
| W03 | 0.00% | 0.00% | Region is a recognised value | warning |
| C06 | 0.00% | 0.00% | Maturity after origination | critical |
| C07 | 0.00% | 0.00% | Origination not in the future | critical |
| W04 | 0.00% | 0.00% | Maturity matches origination plus term | warning |
| W05 | 0.00% | 0.00% | Balance not above original advance | warning |
| W06 | 0.00% | 0.00% | Repayment balance has been updated | warning |
| W07 | 0.00% | 0.00% | Loan to value is plausible | warning |
| A01 | 0.15% | 0.15% | Property value is not an outlier within its segment | warning |
| W08 | 0.00% | 1.93% | Balance is possible given the loan's terms | warning |

## Legacy W08 on clean drifted tapes, by tolerance (for the record)

| legacy W08 tolerance | false positives, clean drifted |
|---|---|
| 2% | 60.5% |
| 5% | 38.5% |
| 10% | 20.0% |
| 15% | 14.9% |
| 20% | 11.7% |
| 30% | 8.8% |
| 50% | 4.1% |

## Recall by error type

### Seeded (15 types), exact world

| error type | errors | v1 | v2, legacy W08 | v2, band W08 | v2 without W08 | rules that fired, band (share of errors) |
|---|---|---|---|---|---|---|
| balance_above_original | 200 | 6.0% | 100.0% | 100.0% | 100.0% | W05 100%, W08 100% |
| current_balance_extra_zero | 150 | 90.7% | 100.0% | 100.0% | 100.0% | W05 100%, W08 100%, W07 97% |
| duplicate_loan_number | 300 | 6.0% | 100.0% | 100.0% | 100.0% | C03 100% |
| duplicate_row | 200 | 100.0% | 100.0% | 100.0% | 100.0% | C04 100% |
| future_origination | 100 | 4.0% | 100.0% | 100.0% | 100.0% | C07 100% |
| invalid_epc | 150 | 0.7% | 100.0% | 100.0% | 100.0% | W02 100% |
| invalid_region | 150 | 6.7% | 100.0% | 100.0% | 100.0% | W03 100%, A01 2% |
| maturity_before_origination | 150 | 4.0% | 100.0% | 100.0% | 100.0% | C06 100%, C07 100%, W04 100% |
| maturity_term_mismatch | 200 | 6.0% | 100.0% | 100.0% | 100.0% | W04 100%, A01 0% |
| missing_current_balance | 200 | 100.0% | 100.0% | 100.0% | 100.0% | C02 100% |
| missing_loan_number | 200 | 100.0% | 100.0% | 100.0% | 100.0% | C01 100% |
| negative_balance | 100 | 14.0% | 100.0% | 100.0% | 100.0% | C05 100%, W08 100% |
| property_value_extra_zero | 150 | 99.3% | 100.0% | 100.0% | 100.0% | A01 100% |
| rate_stored_as_decimal | 200 | 100.0% | 100.0% | 100.0% | 100.0% | W01 100% |
| stale_balance | 300 | 5.0% | 100.0% | 100.0% | 100.0% | W06 100%, W08 99% |

### Held-out 1 (5 types, W08 tuned after), exact world

| error type | errors | v1 | v2, legacy W08 | v2, band W08 | v2 without W08 | rules that fired, band (share of errors) |
|---|---|---|---|---|---|---|
| balance_off_by_8pct | 300 | 6.7% | 100.0% | 14.3% | 11.0% | W08 14%, W05 11% |
| origination_shifted_one_year | 200 | 8.0% | 84.0% | 5.0% | 0.0% | W08 5% |
| property_type_mislabelled | 300 | 5.3% | 1.7% | 1.7% | 1.7% | A01 2% |
| rates_swapped_between_loans | 294 | 6.8% | 48.3% | 0.3% | 0.3% | A01 0% |
| term_typo_30_for_300 | 200 | 100.0% | 100.0% | 100.0% | 100.0% | W04 100%, W08 4% |

### Held-out 2 (7 new types, frozen), exact world

| error type | errors | v1 | v2, legacy W08 | v2, band W08 | v2 without W08 | rules that fired, band (share of errors) | prediction (written before first run) |
|---|---|---|---|---|---|---|---|
| arrears_longer_than_loan | 250 | 7.2% | 0.0% | 0.0% | 0.0% | none | Nothing: no rule looks at arrears |
| balance_from_another_loan | 250 | 6.0% | 98.4% | 67.2% | 30.8% | W08 67%, W05 31%, W07 8% | W08 catches most; W05 and W07 catch some |
| balance_in_thousands | 250 | 5.2% | 100.0% | 100.0% | 0.4% | W08 100%, A01 0% | W08 catches nearly all |
| balance_one_year_stale | 250 | 5.6% | 91.6% | 6.8% | 0.4% | W08 6%, A01 0% | W08 catches some; drift is near the 2% tolerance on long loans |
| original_balance_is_property_value | 250 | 11.6% | 100.0% | 24.4% | 0.0% | W08 24% | W08 catches most |
| origination_day_month_swapped | 250 | 7.2% | 88.4% | 88.0% | 88.0% | W04 88%, W08 3% | W04 catches when the shift is over 31 days (March onwards); February missed |
| repayment_type_flipped | 250 | 5.6% | 100.0% | 15.6% | 7.6% | W08 15%, W06 8% | W08 catches most; young loans have barely paid down so are missed |

### Held-out 3 (7 new types, frozen before band W08), exact world

| error type | errors | v1 | v2, legacy W08 | v2, band W08 | v2 without W08 | rules that fired, band (share of errors) | prediction (written before first run) |
|---|---|---|---|---|---|---|---|
| balance_doubled | 250 | 19.6% | 100.0% | 100.0% | 86.4% | W08 100%, W05 86%, W07 21% | Nearly all: W05 for young loans, band W08 (above the high edge) for older ones |
| balance_is_monthly_payment | 250 | 5.2% | 100.0% | 100.0% | 0.4% | W08 100%, A01 0% | Band W08 catches nearly all: far below any plausible balance |
| balance_straight_line | 250 | 4.4% | 100.0% | 0.0% | 0.0% | none | Almost none: the gap is smaller than the 7.5% a year overpayment allowance |
| maturity_extended_term_unchanged | 250 | 6.0% | 100.0% | 100.0% | 100.0% | W04 100% | W04 catches all (shift of 2 years or more) |
| near_duplicate_loan_number | 200 | 7.5% | 0.0% | 0.0% | 0.0% | none | Nothing: C03 and C04 compare loan numbers exactly |
| original_balance_in_thousands | 250 | 8.0% | 100.0% | 100.0% | 100.0% | W05 100%, A01 0% | W05 catches all; W08 skips them (expected balance under £1,000) |
| rate_is_tracker_margin | 250 | 9.6% | 85.2% | 0.0% | 0.0% | none | Nothing (band ignores the stated rate; margins sit above W01's 0.5% floor) |

### Seeded (15 types), drifted world

| error type | errors | v1 | v2, legacy W08 | v2, band W08 | v2 without W08 | rules that fired, band (share of errors) |
|---|---|---|---|---|---|---|
| balance_above_original | 200 | 6.5% | 100.0% | 100.0% | 100.0% | W05 100%, W08 100% |
| current_balance_extra_zero | 150 | 87.3% | 100.0% | 100.0% | 100.0% | W05 100%, W08 100%, W07 99% |
| duplicate_loan_number | 300 | 6.0% | 100.0% | 100.0% | 100.0% | C03 100%, W08 2% |
| duplicate_row | 200 | 100.0% | 100.0% | 100.0% | 100.0% | C04 100%, W08 2% |
| future_origination | 100 | 4.0% | 100.0% | 100.0% | 100.0% | C07 100% |
| invalid_epc | 150 | 0.7% | 100.0% | 100.0% | 100.0% | W02 100%, W08 1% |
| invalid_region | 150 | 6.7% | 100.0% | 100.0% | 100.0% | W03 100%, A01 2%, W08 1% |
| maturity_before_origination | 150 | 4.0% | 100.0% | 100.0% | 100.0% | C06 100%, C07 100%, W04 100% |
| maturity_term_mismatch | 200 | 6.0% | 100.0% | 100.0% | 100.0% | W04 100%, W08 3%, A01 0% |
| missing_current_balance | 200 | 100.0% | 100.0% | 100.0% | 100.0% | C02 100% |
| missing_loan_number | 200 | 100.0% | 100.0% | 100.0% | 100.0% | C01 100%, W08 0% |
| negative_balance | 100 | 16.0% | 100.0% | 100.0% | 100.0% | C05 100%, W08 100% |
| property_value_extra_zero | 150 | 99.3% | 100.0% | 100.0% | 100.0% | A01 100%, W08 1% |
| rate_stored_as_decimal | 200 | 100.0% | 100.0% | 100.0% | 100.0% | W01 100%, W08 2% |
| stale_balance | 300 | 5.0% | 100.0% | 100.0% | 100.0% | W06 100%, W08 99% |

### Held-out 1 (5 types, W08 tuned after), drifted world

| error type | errors | v1 | v2, legacy W08 | v2, band W08 | v2 without W08 | rules that fired, band (share of errors) |
|---|---|---|---|---|---|---|
| balance_off_by_8pct | 300 | 6.7% | 91.7% | 16.3% | 8.7% | W08 16%, W05 9% |
| origination_shifted_one_year | 200 | 8.0% | 67.0% | 7.0% | 0.0% | W08 7% |
| property_type_mislabelled | 300 | 5.7% | 56.3% | 3.3% | 1.7% | A01 2%, W08 2% |
| rates_swapped_between_loans | 292 | 6.5% | 63.7% | 1.0% | 0.3% | W08 1%, A01 0% |
| term_typo_30_for_300 | 200 | 100.0% | 100.0% | 100.0% | 100.0% | W04 100%, W08 4% |

### Held-out 2 (7 new types, frozen), drifted world

| error type | errors | v1 | v2, legacy W08 | v2, band W08 | v2 without W08 | rules that fired, band (share of errors) | prediction (written before first run) |
|---|---|---|---|---|---|---|---|
| arrears_longer_than_loan | 250 | 7.2% | 61.2% | 0.4% | 0.0% | W08 0% | Nothing: no rule looks at arrears |
| balance_from_another_loan | 250 | 6.0% | 98.4% | 68.4% | 31.2% | W08 68%, W05 31%, W07 7% | W08 catches most; W05 and W07 catch some |
| balance_in_thousands | 250 | 5.2% | 100.0% | 100.0% | 0.4% | W08 100%, A01 0% | W08 catches nearly all |
| balance_one_year_stale | 250 | 5.6% | 86.4% | 12.0% | 0.4% | W08 12%, A01 0% | W08 catches some; drift is near the 2% tolerance on long loans |
| original_balance_is_property_value | 250 | 11.2% | 100.0% | 29.2% | 0.0% | W08 29% | W08 catches most |
| origination_day_month_swapped | 250 | 7.6% | 95.2% | 88.0% | 88.0% | W04 88%, W08 4% | W04 catches when the shift is over 31 days (March onwards); February missed |
| repayment_type_flipped | 250 | 6.0% | 100.0% | 24.4% | 6.0% | W08 24%, W06 6% | W08 catches most; young loans have barely paid down so are missed |

### Held-out 3 (7 new types, frozen before band W08), drifted world

| error type | errors | v1 | v2, legacy W08 | v2, band W08 | v2 without W08 | rules that fired, band (share of errors) | prediction (written before first run) |
|---|---|---|---|---|---|---|---|
| balance_doubled | 250 | 19.6% | 99.6% | 94.0% | 82.4% | W08 94%, W05 82%, W07 20% | Nearly all: W05 for young loans, band W08 (above the high edge) for older ones |
| balance_is_monthly_payment | 250 | 5.2% | 100.0% | 100.0% | 0.4% | W08 100%, A01 0% | Band W08 catches nearly all: far below any plausible balance |
| balance_straight_line | 250 | 4.0% | 100.0% | 0.0% | 0.0% | none | Almost none: the gap is smaller than the 7.5% a year overpayment allowance |
| maturity_extended_term_unchanged | 250 | 6.0% | 100.0% | 100.0% | 100.0% | W04 100%, W08 2% | W04 catches all (shift of 2 years or more) |
| near_duplicate_loan_number | 200 | 8.0% | 60.0% | 2.0% | 0.0% | W08 2% | Nothing: C03 and C04 compare loan numbers exactly |
| original_balance_in_thousands | 250 | 8.0% | 100.0% | 100.0% | 100.0% | W05 100%, A01 0% | W05 catches all; W08 skips them (expected balance under £1,000) |
| rate_is_tracker_margin | 250 | 36.4% | 89.2% | 2.4% | 0.0% | W08 2% | Nothing (band ignores the stated rate; margins sit above W01's 0.5% floor) |
