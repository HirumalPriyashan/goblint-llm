# Numbers in the report, recomputed from results/

Written by scripts/analyze.py.

## Setup: subjects (Section 4, Table 3 totals)

- tasks: **1030**
- racy tasks: **236**
- race-free tasks: **794**
- directories: **18**
- non-blank lines before preparation, median: **767.0**
- ... 90th percentile: **1099**
- ... largest: **12776**
- non-blank lines after preparation, median (Threats): **71.5**

## RQ1: Table 2 (main results)

| Approach | TP | FN | FP | TN | NA | Prec | Rec | Score | LLM calls (median) | Time s (median) |
|---|---|---|---|---|---|---|---|---|---|---|
| Goblint, verifier view | 0 | 0 | 0 | 714 | 316 | -- | 0.00 | 1428 | -- | 0.97 |
| Goblint, bug-finder view | 232 | 0 | 77 | 714 | 7 | 0.75 | 0.98 | 428 | -- | 0.97 |
| One call, zero_shot | 170 | 66 | 74 | 720 | 0 | 0.70 | 0.72 | -1686 | 1.0 | 3.0 |
| One call, step_by_step | 185 | 51 | 73 | 721 | 0 | 0.72 | 0.78 | -1173 | 1.0 | 8.2 |
| One call, grounded_facts (first answer of r1) | 201 | 35 | 435 | 358 | 1 | 0.32 | 0.85 | -7163 | 1.0 | 4.7 |
| RaceLLM (unknown policy), mean of 3 | 187.7 | 22.7 | 380.3 | 341.3 | 98.0 | 0.33 | 0.80 | -5940 | 2.0 | 16.1 |
| RaceLLM, refine policy | 197 | 26 | 397 | 367 | 43 | 0.33 | 0.83 | -6253 | 2.0 | 17.3 |
| RaceLLM without facts for the LLM | 165 | 22 | 54 | 456 | 333 | 0.75 | 0.70 | -491 | 2.0 | 21.2 |
| Hybrid (Goblint, then RaceLLM on its unknowns), mean of 3 | 187.7 | 22.7 | 21.0 | 714+43.7 | 41.0 | 0.90 | 0.80 | 642 | 2.0 | 15.2 |
| Hybrid with RaceLLM without facts for the LLM | 165 | 22 | 16 | 714+50 | 63 | 0.91 | 0.70 | 733 | 2.0 | 20.0 |

- Goblint task statuses: `{"done": 1027, "timeout": 3}`
- Goblint bug-finder view: statuses of the tasks with no answer: `{"timeout": 3, "done": 4}`
- RaceLLM score per run: `{"r1": -5990, "r2": -5932, "r3": -5899}`

## Table 3: tasks by directory

| Directory | n | racy | free | Goblint TN | Goblint unk. | Goblint FP (bug) | RaceLLM r1 correct | step_by_step correct |
|---|---|---|---|---|---|---|---|---|
| goblint-regression | 205 | 56 | 149 | 145 | 60 | 3 | 177 | 197 |
| ldv-linux-3.14-races | 6 | 0 | 6 | 1 | 5 | 5 | 1 | 4 |
| ldv-races | 19 | 8 | 11 | 10 | 9 | 1 | 11 | 11 |
| libvsync | 17 | 5 | 12 | 0 | 17 | 12 | 8 | 12 |
| pthread | 62 | 20 | 42 | 41 | 21 | 1 | 37 | 52 |
| pthread-C-DAC | 5 | 1 | 4 | 2 | 3 | 2 | 4 | 5 |
| pthread-atomic | 19 | 11 | 8 | 2 | 17 | 6 | 11 | 15 |
| pthread-complex | 7 | 3 | 4 | 1 | 6 | 2 | 3 | 5 |
| pthread-deagle | 24 | 20 | 4 | 4 | 20 | 0 | 24 | 24 |
| pthread-divine | 16 | 14 | 2 | 0 | 16 | 2 | 10 | 10 |
| pthread-driver-races | 22 | 4 | 18 | 18 | 4 | 0 | 15 | 18 |
| pthread-ext | 76 | 41 | 35 | 18 | 58 | 17 | 50 | 44 |
| pthread-lit | 12 | 9 | 3 | 1 | 11 | 2 | 11 | 12 |
| pthread-nondet | 6 | 6 | 0 | 0 | 6 | 0 | 6 | 6 |
| pthread-race-challenges | 63 | 37 | 26 | 2 | 61 | 23 | 46 | 46 |
| pthread-theta | 13 | 0 | 13 | 13 | 0 | 0 | 10 | 10 |
| pthread-wmm | 283 | 0 | 283 | 283 | 0 | 0 | 0 | 269 |
| weaver | 175 | 1 | 174 | 173 | 2 | 1 | 98 | 166 |
| Total | 1030 | 236 | 794 | 714 | 316 | 77 | 522 | 906 |


## RQ1: text

- RaceLLM over the 3 runs: racy_TP: **186–190**
- RaceLLM over the 3 runs: racy_FN: **22–23**
- RaceLLM over the 3 runs: racy_NA: **23–27**
- RaceLLM over the 3 runs: proved_TN: **291–306**
- RaceLLM over the 3 runs: proved_FP: **358–362**
- RaceLLM over the 3 runs: undec_free_TN: **43–45**
- RaceLLM over the 3 runs: undec_free_FP: **20–22**
- RaceLLM over the 3 runs: FP: **379–382**
- RaceLLM over the 3 runs: prec: **0.327–0.334**
- RaceLLM over the 3 runs: rec: **0.788–0.805**
- RaceLLM over the 3 runs: first_FP: **418–435**
- RaceLLM over the 3 runs: first_rec: **0.843–0.864**
- RaceLLM over the 3 runs: review_FP_removed: **38–53**
- RaceLLM over the 3 runs: review_FN_removed: **10–14**
- RaceLLM over the 3 runs: review_TP_lost: **9–17**
- RaceLLM over the 3 runs: NA: **92–103**
- tasks Goblint proves race-free: **714**
- race-free tasks Goblint leaves undecided: **80**
- zero_shot: race answers on race-free tasks: **74 (9%)**
- step_by_step: race answers on race-free tasks: **73 (9%)**
- grounded: race answers on race-free tasks: **173 (22%)**
- r1 first answer: race answers on race-free tasks: **435 (55%)**
- r2 first answer: race answers on race-free tasks: **431 (54%)**
- r3 first answer: race answers on race-free tasks: **418 (53%)**
- no facts for the LLM: false alarms on Goblint-proved tasks: **38**
- no facts for the LLM: `{"TP": 165, "FN": 22, "FP": 54, "NA": 333, "score": -491}`

## RQ2: where each approach wins

- per task vs Goblint bug-finder view (RaceLLM run 1): `{"both": 474, "only Goblint": 472, "only RaceLLM": 48, "neither": 36}`
- ... 'only Goblint' tasks in pthread-wmm: **283**
- ... 'only Goblint' tasks where RaceLLM raises a false alarm: **362**
- Goblint bug-finder false alarms: **77**
- ... RaceLLM correct: **42–44**
- ... RaceLLM repeats the alarm: **20–21**
- ... step_by_step correct: **62**
- ... zero_shot correct: **59**
- ... no facts for the LLM correct: **49**
- ... no facts for the LLM repeats: **15**
- run 1 true positives: cited variable vs Goblint warning: `{"agree": 161, "differ": 22, "Goblint names no variable": 3}`

## RQ3: Table 4 (ablation, reference = RaceLLM run 1)

| Variant | TP | FN | FP | TN | NA | Score | p (Holm) | discordant (variant right/ref right) |
|---|---|---|---|---|---|---|---|---|
| zero_shot | 170 | 66 | 74 | 720 | 0 | -1686 | <1e-6 | 417/49, raw p=8e-74 |
| step_by_step | 185 | 51 | 73 | 721 | 0 | -1173 | <1e-6 | 418/34, raw p=3.3e-85 |
| grounded | 192 | 44 | 173 | 620 | 1 | -2744 | <1e-6 | 330/40, raw p=7e-58 |
| grounded_facts | 201 | 35 | 435 | 358 | 1 | -7163 | <1e-6 | 37/0, raw p=1.5e-11 |
| code checks only | 197 | 35 | 423 | 358 | 17 | -6975 | <1e-6 | 33/0, raw p=2.3e-10 |
| checks + judge (RaceLLM) | 186 | 23 | 382 | 336 | 103 | -5990 | -- |  |
| judge, no counterexample check | 186 | 22 | 382 | 333 | 107 | -5964 | 0.75 | 0/3, raw p=0.25 |
| review race answers only | 186 | 35 | 382 | 358 | 69 | -6330 | <1e-5 | 22/0, raw p=4.8e-07 |
| review no_race only | 201 | 23 | 435 | 336 | 35 | -6823 | <1e-3 | 15/0, raw p=6.1e-05 |
| no repair turn | 184 | 22 | 378 | 330 | 116 | -5908 | 0.03 | 0/8, raw p=0.0078 |
| judge sees explanation (run) | 190 | 19 | 391 | 337 | 93 | -6000 | 1.00 | 41/36, raw p=0.65 |
| refine policy (run) | 197 | 26 | 397 | 367 | 43 | -6253 | <1e-5 | 58/16, raw p=9.7e-07 |
| no facts in prompt (run) | 171 | 24 | 124 | 345 | 366 | -1891 | 1.00 | 55/61, raw p=0.64 |
| no facts for LLM (run) | 165 | 22 | 54 | 456 | 333 | -491 | <1e-6 | 165/66, raw p=5.8e-11 |


## RQ3: prompt layers

- grounded_facts first answers over 3 repeats: TP: **199–204**
- ... FP: **418–435**
- ... FN: **32–37**
- ... TN: **358–376**
- facts vs grounded: more races found: **7–12**
- facts vs grounded: more false alarms: **245–262**

## RQ3: facts as prompt input and as data for the review

- first answers of grounded: `{"TP": 192, "FP": 173, "FN": 44, "TN": 620}`
- first answers of gr_rev: `{"TP": 193, "FP": 172, "FN": 43, "TN": 622}`
- first answers of nojf: `{"TP": 194, "FP": 172, "FN": 42, "TN": 622}`
- r1: false alarms withdrawn by the review: **53 of 435 (12%) withdrawn; 382 remain**
- r1: review gain in points (unknown - record): **1173**
- gr_rev: false alarms withdrawn by the review: **48 of 172 (28%) withdrawn; 124 remain**
- gr_rev: review gain in points (unknown - record): **800**
- nojf: false alarms withdrawn by the review: **118 of 172 (69%) withdrawn; 54 remain**
- nojf: review gain in points (unknown - record): **2167**
- r2: review gain in points: **1227**
- r3: review gain in points: **857**
- expl: review gain in points: **1070**
- gr_rev: no_race answers refuted (n, of them correct, in pthread-wmm): `{"n": 296, "correct": 277, "wmm": 208}`
- gr_rev: no answer after the review: **366 (35.5%)**
- nojf: no_race answers refuted (n, of them correct, in pthread-wmm): `{"n": 186, "correct": 166, "wmm": 126}`
- nojf: no answer after the review: **333 (32.3%)**
- no facts for the LLM: misses removed by the review: **20 of 42**
- no facts for the LLM vs step_by_step: `{"fewer_FN": 29, "fewer_FP": 19, "fewer_TP": 20, "fewer_TN": 265, "correct": 621, "sbs_correct": 906}`
- programs that use __VERIFIER_atomic (prepared text): **511**
- programs that do not: **519**
- with __VERIFIER_atomic: r1: `{"FP_after": 372, "FN_after": 1, "FP_before": 393, "FP_removed": 21}`
- with __VERIFIER_atomic: gr_rev: `{"FP_after": 117, "FN_after": 1, "FP_before": 134, "FP_removed": 17}`
- with __VERIFIER_atomic: nojf: `{"FP_after": 47, "FN_after": 0, "FP_before": 139, "FP_removed": 92}`
- with __VERIFIER_atomic: zero_shot false alarms: **43**
- with __VERIFIER_atomic: step_by_step false alarms: **57**
- with __VERIFIER_atomic: grounded false alarms: **132**
- without: r1: `{"FP_after": 10, "FN_after": 22, "FP_before": 42, "FP_removed": 32}`
- without: gr_rev: `{"FP_after": 7, "FN_after": 23, "FP_before": 38, "FP_removed": 31}`
- without: nojf: `{"FP_after": 7, "FN_after": 22, "FP_before": 33, "FP_removed": 26}`
- without: zero_shot false alarms: **31**
- without: step_by_step false alarms: **16**
- without: grounded false alarms: **41**
- RaceLLM over 3 runs, programs with __VERIFIER_atomic: false alarms removed by the review: **15–22 of 386–393 (4–6%)**
- RaceLLM over 3 runs, programs without __VERIFIER_atomic: false alarms removed by the review: **23–32 of 32–42 (72–76%)**

## RQ3: the review (three repeats)

- code checks over 3 runs: false alarms withdrawn: **28**
- code checks over 3 runs: correct race answers withdrawn: **4**
- race answers whose every pair is refuted, per run: **6–16**
- race answers per run: **622–636**
- judge per run: false alarms withdrawn: **32–42**
- judge per run: correct race answers withdrawn: **9–17**
- judge per run: misses withdrawn: **10–14**
- judge per run: correct proofs withdrawn: **22–27**
- race answers: share of refutations that are right: **69–85%**
- race answers: share of false alarms refuted: **9–12%**
- no_race answers: share of refutations that are right: **27–39%**
- no_race answers: share of misses refuted: **31–38%**
- counterexample check: judge refutations blocked over 3 runs: **16**
- ... of which keep a correct proof: **13**
- ... missed races kept, per run: `[1, 1, 1]`
- code-check misfires (correct race answers refuted by the checks):
    - r1 goblint-regression/04-mutex_09-ptrmunge_rc.yml: line N is not in munge (lines N-N); it is in main; line N is not in munge (lines N-N); it is in t_fun
    - r1 goblint-regression/09-regions_10-arraylist_rc.yml: line N is not in t_fun (lines N-N); it is in list_add
    - r1 pthread-ext/10_fmaxsym_cas.yml: line N is not in __VERIFIER_atomic_CAS (lines N-N); it is in findMax
    - r1 pthread/singleton-b.yml: both accesses only read v
- replies that needed the repair turn, and their final class (unknown policy): `{"r1": {"repaired": 18, "FN": 1, "TN": 6, "NA": 5, "TP": 2, "FP": 4}, "r2": {"repaired": 16, "TP": 3, "TN": 5, "FP": 6, "NA": 2}, "r3": {"repaired": 12, "TN": 5, "NA": 5, "TP": 1, "FP": 1}}`
- ... ranges over the runs: `{"repaired": "12\u201318", "FP": "1\u20136", "FN": "0\u20131", "TN": "5\u20136", "TP": "1\u20133"}`
- share of race answers upheld: `{"expl": 92.5, "r123": [89.2, 90.3, 91.2]}`
- share of no_race answers upheld: `{"expl": 84.3, "r123": [89.8, 88.9, 89.0]}`
- judge sees explanation: final false alarms and misses: `{"FP": 391, "FN": 19}`

## RQ3: refine

- tasks whose first answer the review refutes: **117**
- ... their final class: `{"TP": 15, "FP": 25, "NA": 43, "FN": 4, "TN": 30}`
- verdict changes after the findings (right = the new verdict matches the label): `{"no_race->race right": 15, "no_race->race wrong": 33, "race->no_race wrong": 6, "race->no_race right": 39}`
- refine: races found, misses, false alarms: `{"TP": 197, "FN": 26, "FP": 397}`

## RQ4: cost and stability

| Run | calls med/p90 | prompt tok med/p90 | completion tok med/p90 | seconds med/p90 |
|---|---|---|---|---|
| zero_shot | 1.0/1 | 1341.0/5504 | 370.0/1231 | 2.99/10.21 |
| step_by_step | 1.0/1 | 1471.0/5494 | 1158.0/2092 | 8.165/16.54 |
| grounded | 1.0/1 | 1978.0/6299 | 491.5/1722 | 3.92/13.77 |
| r1 | 2.0/2 | 4925.0/15946 | 2174.5/4002 | 16.020000000000003/32.12 |
| r2 | 2.0/2 | 4918.0/15941 | 2196.0/4098 | 16.055/34.62 |
| r3 | 2.0/2 | 4926.0/15828 | 2229.5/4069 | 16.085/35.16 |
| expl | 2.0/2 | 5531.5/16146 | 2172.5/4380 | 16.67/36.11 |
| refine | 2.0/3 | 5498.0/17518 | 2328.0/4922 | 17.314999999999998/41.44 |
| gr_rev | 2.0/2 | 4291.0/13540 | 2171.0/4319 | 16.215/34.67 |
| nojf | 2.0/2 | 3714.5/12165 | 2576.0/5628 | 21.17/52.34 |
| grounded_facts one call | 1.0/1 | 2610.5/8013 | 620.0/1318 | 4.73/11.32 |

- RaceLLM (3 runs pooled): median prompt/completion tokens, seconds, p90 seconds: `{"tok_in": 4924.0, "tok_out": 2196.0, "seconds": 16.06, "seconds_p90": 33.88}`
- Goblint median / p90 seconds: `[0.97, 1.49]`
- the ten LLM runs on SV-COMP: `{"runs": 10, "calls": 17809, "prompt_tokens": 137217166, "completion_tokens": 21799318, "task_hours": 57.3}`
- per run: truncated replies, errors, facts errors: `{"zero_shot": {"truncated": 0, "errors": 0, "facts_error": 0}, "step_by_step": {"truncated": 2, "errors": 0, "facts_error": 0}, "grounded": {"truncated": 0, "errors": 1, "facts_error": 0}, "r1": {"truncated": 3, "errors": 1, "facts_error": 0}, "r2": {"truncated": 5, "errors": 2, "facts_error": 0}, "r3": {"truncated": 2, "errors": 0, "facts_error": 0}, "expl": {"truncated": 13, "errors": 1, "facts_error": 0}, "refine": {"truncated": 8, "errors": 0, "facts_error": 0}, "gr_rev": {"truncated": 6, "errors": 0, "facts_error": 0}, "nojf": {"truncated": 12, "errors": 0, "facts_error": 0}}`
- first answer identical in all 3 runs: **908 (88%)**
- first-answer flips between two runs: **77–84**
- final verdict identical in all 3 runs: **829 (80%)**
- final-verdict flips between two runs: **132–142**
- first-answer scores per run: `{"r1": -7163, "r2": -7159, "r3": -6756}`
- RaceLLM proofs (TN) after the review: **336–349**
- tasks whose first request is byte-identical in grounded, gr_rev and nojf: **1030**
- verdict differences between any two of those three runs: **144–161**
- ... same verdict in all three: **800 (78%)**
- no facts for the LLM: judge prompts that contain the facts block (should be 0): `{"judge calls": 1010, "with facts": 0}`

## Failure analysis: Table 5 and case studies (RaceLLM run 1)

- labels (rules on program and explanation; FN labelled by explanation only): `{"FN atomic, other": 7, "FN in a program with __VERIFIER_atomic": 1, "FN lock": 15, "FN order": 1, "FP atomic section": 372, "FP atomic section, facts 'none found'": 357, "FP atomic, other": 6, "FP lock": 4}`
- misses by directory: `[["pthread-race-challenges", 10], ["libvsync", 5], ["goblint-regression", 2], ["pthread-divine", 2], ["pthread", 2], ["pthread-complex", 1], ["pthread-driver-races", 1]]`
- answers the review discarded: `{"wrong proof": 12, "correct race": 15, "correct proof": 22, "wrong race": 53}`
- facts say 'none found' in programs that use __VERIFIER_atomic: **461 of 511**
- first-answer false alarms in those programs whose explanation cites the tool: **257 of 393**
- run 1: false alarms the review lets through: **382 of 435**
- ... of which explicitly upheld: **382**
- case (a mix055.opt) pthread-wmm/mix055.opt.yml: `{"expected": "true", "goblint": "true", "goblint_bug": "true", "r1": {"first": "false", "final": "false", "review": "upheld", "checks": "grounded", "judge": "holds"}, "r2": {"first": "false", "final": "false", "review": "upheld", "checks": "grounded", "judge": "holds"}, "r3": {"first": "false", "final": "false", "review": "upheld", "checks": "grounded", "judge": "holds"}, "grounded": {"first": "true", "final": "true", "review": null, "checks": null, "judge": null}, "nojf": {"first": "true", "final": "unknown", "review": "refuted", "checks": "not_checked", "judge": "refuted"}}`
- ... facts say 'none found': **True**
- case (b outer) pthread-race-challenges/thread-join-counter-outer.yml: `{"expected": "true", "goblint": "unknown", "goblint_bug": "false", "r1": {"first": "true", "final": "true", "review": "upheld", "checks": "not_checked", "judge": "holds"}, "r2": {"first": "true", "final": "true", "review": "upheld", "checks": "not_checked", "judge": "holds"}, "r3": {"first": "true", "final": "true", "review": "upheld", "checks": "not_checked", "judge": "holds"}, "grounded": {"first": "true", "final": "true", "review": null, "checks": null, "judge": null}, "nojf": {"first": "true", "final": "true", "review": "upheld", "checks": "not_checked", "judge": "holds"}}`
- case (b inner-race-4) pthread-race-challenges/thread-join-counter-inner-race-4.yml: `{"expected": "false", "goblint": "unknown", "goblint_bug": "false", "r1": {"first": "true", "final": "true", "review": "upheld", "checks": "not_checked", "judge": "holds"}, "r2": {"first": "true", "final": "true", "review": "upheld", "checks": "not_checked", "judge": "holds"}, "r3": {"first": "true", "final": "true", "review": "upheld", "checks": "not_checked", "judge": "holds"}, "grounded": {"first": "true", "final": "true", "review": null, "checks": null, "judge": null}, "nojf": {"first": "true", "final": "true", "review": "upheld", "checks": "not_checked", "judge": "holds"}}`
- case (c chl-word-symm) weaver/chl-word-symm.yml: **TASK NOT FOUND**
- case (d 04-mutex_28-base_nr) goblint-regression/04-mutex_28-base_nr.yml: `{"expected": "true", "goblint": "true", "goblint_bug": "true", "r1": {"first": "true", "final": "unknown", "review": "refuted", "checks": "not_checked", "judge": "refuted"}, "r2": {"first": "true", "final": "true", "review": "upheld", "checks": "not_checked", "judge": "holds"}, "r3": {"first": "true", "final": "true", "review": "upheld", "checks": "not_checked", "judge": "holds"}, "grounded": {"first": "true", "final": "true", "review": null, "checks": null, "judge": null}, "nojf": {"first": "true", "final": "true", "review": "upheld", "checks": "not_checked", "judge": "holds"}}`

## Negative results

- prepared programs that still call __VERIFIER_* functions: **894**
- ... that use __VERIFIER_atomic*: **511**
- ... occurrences: **12028**
- step_by_step correct on pthread-wmm: **269 of 283**
- no facts for the LLM, programs with __VERIFIER_atomic: false alarms before / after the review: `{"before": 139, "after": 47}`

## Extension: hybrid (Goblint first)

- Goblint's undecided tasks: `{"n": 316, "racy": 236, "free": 80}`
- RaceLLM on the undecided tasks: TP: **186–190**
- RaceLLM on the undecided tasks: FN: **22–23**
- RaceLLM on the undecided tasks: FP: **20–22**
- RaceLLM on the undecided tasks: TN: **43–45**
- RaceLLM on the undecided tasks: NA: **39–42**
- races the bug finder reports that the hybrid does not: **42–46**
- other configurations on the undecided tasks, and the hybrid's score: `{"grounded_facts one call": {"FN": 35, "FP": 29, "hybrid_score": 147}, "zero_shot": {"FN": 66, "FP": 19, "hybrid_score": -696}, "step_by_step": {"FN": 51, "FP": 16, "hybrid_score": -147}, "grounded": {"FN": 44, "FP": 27, "hybrid_score": -114}, "refine": {"FN": 26, "FP": 25, "hybrid_score": 483}, "review on grounded": {"FN": 24, "FP": 18, "hybrid_score": 637}, "no facts for LLM": {"FN": 22, "FP": 16, "hybrid_score": 733}}`
- hybrid score with RaceLLM, per run: `{"r1": 648, "r2": 632, "r3": 645}`
- LLM calls on the undecided tasks (run 1): **633**
- why the hybrid is precise: Goblint proves pthread-wmm; weaver tasks left undecided: `{"goblint_proves_wmm": 283, "wmm": 283, "weaver_undecided": 2}`

## Real-world programs (Table 6), RaceLLM runs scored with the unknown policy

| Program | Goblint | zero_shot | s-b-s | RaceLLM facts | RaceLLM no facts |
|---|---|---|---|---|---|
| pfscan | ✓ 4/3 | -- 0/0 | -- 0/0 | -- u 0/0 | -- u 0/0 |
| ctrace | ✓ 25/24 | -- 1/0 | -- 0/4 | -- 0/1 | -- 1/0 |
| aget | ✓ 56/56 | ✓ 3/3 | ✓ 2/2 | -- 1/1 | ✓ 4/3 |
| knot | t/o 0/0 | ✓ 7/5 | --(line only) 5/5 | ✓ 7/6 | ✓ 7/7 |
| smtprc | ✓ 207/206 | -- 1/2 | -- 1/2 | -- 1/1 | -- 4/2 |

|  | Goblint | zero_shot | s-b-s | RaceLLM facts | RaceLLM no facts |
|---|---|---|---|---|---|
| found | 4 | 2 | 1 | 1 | 2 |
| still | 1 | 0 | 0 | 0 | 1 |
| norace_on_racy | 0 | 1 | 2 | 1 | 0 |
| racy_reports | 292 | 12 | 8 | 9 | 16 |
| fixed_reports | 289 | 10 | 13 | 9 | 12 |
| median_s | 3.0149999999999997 | 15.585 | 10.84 | 31.255000000000003 | 49.8 |
| median_prompt_tokens |  | 17362.0 | 17502.0 | 54467.0 | 35763.0 |

- RaceLLM facts: (claim, outcome, checks) counts: `{"race|refuted|grounded": 1, "no_race|unsure|not_checked": 1, "race|upheld|grounded": 7, "no_race|refuted|not_checked": 1}`
- RaceLLM no facts: (claim, outcome, checks) counts: `{"no_race|refuted|not_checked": 1, "race|upheld|grounded": 7, "no_race|upheld|not_checked": 2}`
- Goblint seconds per real-world task: `{"aget/fixed": 3.0, "aget/racy": 3.03, "ctrace/fixed": 2.98, "ctrace/racy": 2.93, "knot/fixed": 900.39, "knot/racy": 900.51, "pfscan/fixed": 2.06, "pfscan/racy": 2.14, "smtprc/fixed": 40.58, "smtprc/racy": 40.75}`
- non-blank lines of each racy version: `{"pfscan": 1269, "ctrace": 1372, "aget": 1261, "knot": 2195, "smtprc": 5723}`
- distinct reports away from the known races in triage.tsv (all runs, record policy), and how many only Goblint makes: `{"distinct": 625, "goblint_only": 574}`
