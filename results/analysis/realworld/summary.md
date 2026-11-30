# Real-world programs

Ground truth (racy version; the fixed version locks these lines):

| program | origin | known race (lines) | variables | basis |
|---|---|---|---|---|
| pfscan | injected | 1180-1184 | aworkers | lock pair of the original program commented out |
| ctrace | injected | 725-730 | _hashreads | lock pair of the original program commented out |
| aget | shipped | 1050-1050 | bwritten | shipped code; the bench patch adds bwritten_mutex around the read |
| knot | injected | 1283-1288 | g_cache_hits, g_cache_misses | lock pair of the original program commented out |
| smtprc | shipped | 2382-2383,2420-2421 | cur_threads | shipped code; worker threads update o.cur_threads under the mutex, these reads are outside it |

## Known race: found in the racy version, still reported after the fix

found = a reported race has an access within the known lines (±1); 'other name' = not under one of the known variable names.

| program | origin | goblint:goblint_realworld_t900 (racy) | goblint:goblint_realworld_t900 (fixed) | direct-step_by_step-rw__qwen3.6-35b (racy) | direct-step_by_step-rw__qwen3.6-35b (fixed) | direct-zero_shot-rw__qwen3.6-35b (racy) | direct-zero_shot-rw__qwen3.6-35b (fixed) | verified-grounded_facts-rw__qwen3.6-35b (racy) | verified-grounded_facts-rw__qwen3.6-35b (fixed) | verified-grounded-abl-nojf-rw__qwen3.6-35b (racy) | verified-grounded-abl-nojf-rw__qwen3.6-35b (fixed) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| pfscan | injected | found | clear | missed | clear | missed | clear | missed | clear | missed | clear |
| ctrace | injected | found | clear | missed | clear | missed | clear | missed | clear | missed | clear |
| aget | shipped | found | still reported | found | clear | found | clear | missed | clear | found | clear |
| knot | injected | missed [timeout] | clear [timeout] | found (other name) | clear | found | clear | found | clear | found | still reported |
| smtprc | shipped | found | clear | missed | clear | missed | clear | missed | clear | missed | clear |
| **total** |  | found 4/5 (4 by name) | still reported 1/5 | found 2/5 (1 by name) | still reported 0/5 | found 2/5 (2 by name) | still reported 0/5 | found 1/5 (1 by name) | still reported 0/5 | found 2/5 (2 by name) | still reported 1/5 |

## Races reported (racy / fixed)

| program | goblint:goblint_realworld_t900 | direct-step_by_step-rw__qwen3.6-35b | direct-zero_shot-rw__qwen3.6-35b | verified-grounded_facts-rw__qwen3.6-35b | verified-grounded-abl-nojf-rw__qwen3.6-35b |
|---|---|---|---|---|---|
| pfscan | 4 / 3 | 0 / 0 | 0 / 0 | 1 / 0 | 0 / 0 |
| ctrace | 25 / 24 | 0 / 4 | 1 / 0 | 0 / 1 | 1 / 0 |
| aget | 56 / 56 | 2 / 2 | 3 / 3 | 1 / 1 | 4 / 3 |
| knot | 0 / 0 | 5 / 5 | 7 / 5 | 7 / 6 | 7 / 7 |
| smtprc | 207 / 206 | 1 / 2 | 1 / 2 | 1 / 1 | 4 / 2 |

## Time, tokens and verdicts (racy / fixed)

| program | goblint:goblint_realworld_t900 | direct-step_by_step-rw__qwen3.6-35b | direct-zero_shot-rw__qwen3.6-35b | verified-grounded_facts-rw__qwen3.6-35b | verified-grounded-abl-nojf-rw__qwen3.6-35b |
|---|---|---|---|---|---|
| pfscan | 4 s; unknown/unknown | 27 s, 33554 tok; true/true | 16 s, 32467 tok; true/true | 217 s, 118920 tok; false/true | 180 s, 77247 tok; true/true |
| ctrace | 6 s; unknown/unknown | 53 s, 40028 tok; true/false | 31 s, 37280 tok; false/true | 77 s, 104150 tok; true/false | 108 s, 81028 tok; false/true |
| aget | 6 s; unknown/unknown | 21 s, 37734 tok; false/false | 43 s, 38148 tok; false/false | 20 s, 82653 tok; false/false | 98 s, 81303 tok; false/false |
| knot | 1801 s; timeout/timeout | 15 s, 61232 tok; false/false | 28 s, 61366 tok; false/false | 47 s, 145461 tok; false/false | 69 s, 127269 tok; false/false |
| smtprc | 81 s; unknown/unknown | 41 s, 199753 tok; false/false | 53 s, 199267 tok; false/false | 115 s, 446561 tok; false/false | 100 s, 401990 tok; false/false |

Label the other reports in results/analysis/realworld/triage.tsv (copy it to triage_labels.tsv, fill `label` with race / benign / false / unsure, rerun with --labels) to get each tool's precision.
