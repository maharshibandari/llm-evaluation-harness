# Run comparison: core -> core-truncated

Primary metric `token_f1`, tolerance 0.050. Verdict: **REGRESSIONS FOUND**.

## Metric deltas

| metric | n | mean A | mean B | delta | improved | regressed | ties |
|---|---:|---:|---:|---:|---:|---:|---:|
| exact_match | 40 | 0.625 | 0.150 | -0.475 | 1 | 20 | 19 |
| token_f1 | 40 | 0.858 | 0.598 | -0.260 | 3 | 31 | 6 |
| tfidf_cosine | 40 | 0.867 | 0.633 | -0.234 | 3 | 31 | 6 |
| rubric | 24 | 0.833 | 0.625 | -0.208 | 1 | 13 | 10 |

## Verdict flips on `token_f1`

| case | direction | A | B |
|---|---|---:|---:|
| core-001 | pass -> fail | 1.000 | 0.000 |
| core-011 | pass -> fail | 0.500 | 0.000 |
| core-012 | pass -> fail | 0.500 | 0.000 |
| core-021 | pass -> fail | 0.769 | 0.400 |
| core-022 | pass -> fail | 0.632 | 0.429 |
| core-039 | pass -> fail | 1.000 | 0.400 |

## Regressions beyond tolerance

| case | metric | A | B | delta |
|---|---|---:|---:|---:|
| core-001 | exact_match | 1.000 | 0.000 | -1.000 |
| core-001 | token_f1 | 1.000 | 0.000 | -1.000 |
| core-001 | tfidf_cosine | 1.000 | 0.000 | -1.000 |
| core-002 | exact_match | 1.000 | 0.000 | -1.000 |
| core-005 | exact_match | 1.000 | 0.000 | -1.000 |
| core-009 | exact_match | 1.000 | 0.000 | -1.000 |
| core-010 | exact_match | 1.000 | 0.000 | -1.000 |
| core-016 | exact_match | 1.000 | 0.000 | -1.000 |
| core-018 | exact_match | 1.000 | 0.000 | -1.000 |
| core-020 | exact_match | 1.000 | 0.000 | -1.000 |
| core-020 | rubric | 1.000 | 0.000 | -1.000 |
| core-023 | exact_match | 1.000 | 0.000 | -1.000 |
| core-025 | exact_match | 1.000 | 0.000 | -1.000 |
| core-026 | exact_match | 1.000 | 0.000 | -1.000 |
| core-027 | exact_match | 1.000 | 0.000 | -1.000 |
| core-029 | exact_match | 1.000 | 0.000 | -1.000 |
| core-033 | exact_match | 1.000 | 0.000 | -1.000 |
| core-034 | exact_match | 1.000 | 0.000 | -1.000 |
| core-035 | exact_match | 1.000 | 0.000 | -1.000 |
| core-036 | exact_match | 1.000 | 0.000 | -1.000 |
| core-037 | exact_match | 1.000 | 0.000 | -1.000 |
| core-039 | exact_match | 1.000 | 0.000 | -1.000 |
| core-040 | exact_match | 1.000 | 0.000 | -1.000 |
| core-033 | rubric | 1.000 | 0.333 | -0.667 |
| core-039 | token_f1 | 1.000 | 0.400 | -0.600 |
| core-015 | tfidf_cosine | 0.550 | 0.000 | -0.550 |
| core-011 | tfidf_cosine | 0.543 | 0.000 | -0.543 |
| core-039 | tfidf_cosine | 1.000 | 0.496 | -0.504 |
| core-005 | token_f1 | 1.000 | 0.500 | -0.500 |
| core-011 | token_f1 | 0.500 | 0.000 | -0.500 |
| core-012 | token_f1 | 0.500 | 0.000 | -0.500 |
| core-017 | rubric | 1.000 | 0.500 | -0.500 |
| core-018 | rubric | 1.000 | 0.500 | -0.500 |
| core-019 | rubric | 0.500 | 0.000 | -0.500 |
| core-027 | rubric | 1.000 | 0.500 | -0.500 |
| core-005 | tfidf_cosine | 1.000 | 0.506 | -0.494 |
| core-003 | tfidf_cosine | 0.475 | 0.000 | -0.475 |
| core-012 | tfidf_cosine | 0.455 | 0.000 | -0.455 |
| core-015 | token_f1 | 0.444 | 0.000 | -0.444 |
| core-034 | token_f1 | 1.000 | 0.583 | -0.417 |
| core-025 | tfidf_cosine | 1.000 | 0.607 | -0.393 |
| core-023 | token_f1 | 1.000 | 0.615 | -0.385 |
| core-025 | token_f1 | 1.000 | 0.615 | -0.385 |
| core-037 | token_f1 | 1.000 | 0.615 | -0.385 |
| core-033 | token_f1 | 1.000 | 0.625 | -0.375 |
| core-029 | tfidf_cosine | 1.000 | 0.625 | -0.375 |
| core-036 | token_f1 | 1.000 | 0.629 | -0.371 |
| core-021 | token_f1 | 0.769 | 0.400 | -0.369 |
| core-029 | token_f1 | 1.000 | 0.636 | -0.364 |
| core-026 | tfidf_cosine | 1.000 | 0.639 | -0.361 |
| core-027 | tfidf_cosine | 1.000 | 0.660 | -0.340 |
| core-002 | token_f1 | 1.000 | 0.667 | -0.333 |
| core-003 | token_f1 | 0.333 | 0.000 | -0.333 |
| core-009 | token_f1 | 1.000 | 0.667 | -0.333 |
| core-010 | token_f1 | 1.000 | 0.667 | -0.333 |
| core-016 | token_f1 | 1.000 | 0.667 | -0.333 |
| core-017 | token_f1 | 1.000 | 0.667 | -0.333 |
| core-023 | rubric | 1.000 | 0.667 | -0.333 |
| core-025 | rubric | 1.000 | 0.667 | -0.333 |
| core-026 | token_f1 | 1.000 | 0.667 | -0.333 |
| core-027 | token_f1 | 1.000 | 0.667 | -0.333 |
| core-030 | rubric | 1.000 | 0.667 | -0.333 |
| core-034 | rubric | 1.000 | 0.667 | -0.333 |
| core-036 | rubric | 1.000 | 0.667 | -0.333 |
| core-037 | rubric | 1.000 | 0.667 | -0.333 |
| core-039 | rubric | 1.000 | 0.667 | -0.333 |
| core-040 | token_f1 | 1.000 | 0.667 | -0.333 |
| core-009 | tfidf_cosine | 1.000 | 0.675 | -0.325 |
| core-010 | tfidf_cosine | 1.000 | 0.675 | -0.325 |
| core-016 | tfidf_cosine | 1.000 | 0.675 | -0.325 |
| core-040 | tfidf_cosine | 1.000 | 0.692 | -0.308 |
| core-021 | tfidf_cosine | 0.777 | 0.481 | -0.296 |
| core-018 | token_f1 | 1.000 | 0.706 | -0.294 |
| core-020 | token_f1 | 1.000 | 0.706 | -0.294 |
| core-018 | tfidf_cosine | 1.000 | 0.710 | -0.290 |
| core-020 | tfidf_cosine | 1.000 | 0.718 | -0.282 |
| core-002 | tfidf_cosine | 1.000 | 0.731 | -0.269 |
| core-037 | tfidf_cosine | 1.000 | 0.752 | -0.248 |
| core-019 | token_f1 | 0.900 | 0.667 | -0.233 |
| core-017 | tfidf_cosine | 1.000 | 0.775 | -0.225 |
| core-022 | tfidf_cosine | 0.628 | 0.403 | -0.225 |
| core-030 | tfidf_cosine | 0.749 | 0.529 | -0.220 |
| core-019 | tfidf_cosine | 0.885 | 0.677 | -0.208 |
| core-022 | token_f1 | 0.632 | 0.429 | -0.203 |
| core-023 | tfidf_cosine | 1.000 | 0.818 | -0.182 |
| core-036 | tfidf_cosine | 1.000 | 0.836 | -0.164 |
| core-034 | tfidf_cosine | 1.000 | 0.841 | -0.159 |
| core-028 | tfidf_cosine | 0.687 | 0.529 | -0.158 |
| core-033 | tfidf_cosine | 1.000 | 0.845 | -0.155 |
| core-035 | token_f1 | 1.000 | 0.857 | -0.143 |
| core-031 | token_f1 | 0.897 | 0.762 | -0.135 |
| core-030 | token_f1 | 0.667 | 0.560 | -0.107 |
| core-028 | token_f1 | 0.667 | 0.571 | -0.095 |
| core-035 | tfidf_cosine | 1.000 | 0.910 | -0.090 |
| core-031 | tfidf_cosine | 0.900 | 0.815 | -0.085 |

## Status changes

No case changed status.

## Cases only in one run

Both runs cover the same cases.

## Headline counts

| measure | A | B |
|---|---:|---:|
| cases | 40 | 40 |
| scored | 40 | 40 |
| errored | 0 | 0 |
| retries | 0 | 0 |
| total_tokens | 2904 | 2904 |
| cost_usd | $0.000621 | $0.000621 |
