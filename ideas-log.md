# Ideas log

Ideas considered for this repository. A built idea links to its folder.

| Date | Idea | Status | Folder |
| --- | --- | --- | --- |
| 2026-12-16 | number-gate: check every number in a note against its source table | built | [number-gate](number-gate) |
| 2026-12-16 | skill-preflight: list what a skill would have an agent do, before it is installed | queued | |
| 2026-12-16 | grill-my-analysis: question an analysis or evaluation plan until its weak points show | queued | |
| 2026-12-16 | eval-set-starter: draft a first set of test cases for a prompt or a skill | queued | |
| 2026-12-17 | eval-compare: tell whether the gap between two eval runs on the same items is real or noise | built | [eval-compare](eval-compare) |
| 2026-12-17 | skill-preflight: list what a skill would have an agent do, before it is installed | skipped: many skill vetting and scanning skills already exist | |
| 2026-12-17 | grill-my-analysis: question an analysis or evaluation plan until its weak points show | skipped: too close to grill-me and its many copies | |
| 2026-12-17 | eval-set-starter: draft a first set of test cases for a prompt or a skill | skipped: skill-creator already drafts test cases and checks | |
| 2026-12-17 | judge-check: measure how often an LLM judge agrees with human labels before trusting its scores | queued | |
| 2026-12-17 | noise-floor: measure how much an eval score moves between identical reruns | queued | |
| 2026-12-18 | noise-floor: measure how much an eval score moves between identical reruns | built | [noise-floor](noise-floor) |
| 2026-12-18 | judge-check: measure how often an LLM judge agrees with human labels before trusting its scores | skipped: validate-evaluator in hamelsmu/evals-skills already checks a judge against human labels | |
| 2026-12-18 | label-suspects: flag eval items whose reference answer is probably wrong, from the answers many runs or models give | queued | |
| 2026-12-19 | label-suspects: flag eval items whose reference answer is probably wrong, from the answers many runs or models give | built | [label-suspects](label-suspects) |
| 2026-12-19 | eval-trim: pick a smaller set of items that ranks models the same way, from item-level results | queued | |
| 2026-12-19 | grader-check: find answers the grader marked wrong only because of their format | skipped: label-suspects already flags one answer graded both ways | |
| 2026-12-20 | slice-check: test which groups of eval items really fail more often, allowing for how many groups were compared | built | [slice-check](slice-check) |
| 2026-12-20 | eval-trim: pick a smaller set of items that ranks models the same way, from item-level results | skipped: the sparseeval skill on skills.sh already picks a small anchor set from a model-item matrix | |
| 2026-12-20 | judge-swap: measure an LLM judge's position bias from verdicts given in both orders | queued | |
| 2026-12-21 | judge-swap: measure an LLM judge's position bias from verdicts given in both orders | built | [judge-swap](judge-swap) |
| 2026-12-21 | judge-length: measure how much an LLM judge's pairwise verdicts follow answer length | queued | |
| 2026-12-21 | rater-agreement: measure how far human labelers agree before their labels become an answer key | queued | |
| 2026-12-22 | judge-length: measure how much an LLM judge's pairwise verdicts follow answer length | built | [judge-length](judge-length) |
| 2026-12-22 | judge-self: measure whether an LLM judge favors answers written by its own model family | queued | |
| 2026-12-23 | judge-self: measure whether an LLM judge favors answers written by its own model family | built | [judge-self](judge-self) |
| 2026-12-23 | trace-check: find the step where an agent run went wrong, from its trace | skipped: several public skills already debug agent traces | |
| 2026-12-24 | judge-panel: find which LLM judges in a panel to keep, and how many independent votes it is worth | built | [judge-panel](judge-panel) |
| 2026-12-24 | rater-agreement: measure how far human labelers agree before their labels become an answer key | skipped: public tools and a skill already compute kappa and list the disagreements | |
| 2026-12-24 | key-ceiling: estimate how wrong an answer key is from several labelers' votes, and the highest score it allows | queued | |
| 2026-12-25 | key-ceiling: estimate how wrong an answer key is from a small recheck, and the highest score it allows | built | [key-ceiling](key-ceiling) |
| 2026-12-25 | tool-mixups: find which similar tools an agent confuses, from its logs | skipped: public skills already test tool choice and work from confusion patterns | |
| 2026-12-25 | key-copy: tell whether a model has seen a test, from how often it repeats the answer key's mistakes | queued | |
| 2026-12-26 | key-copy: tell whether a model has seen a test's answer key, from how often it repeats the key's mistakes | built | [key-copy](key-copy) |
| 2026-12-26 | judge-drift: tell whether a score moved because the model changed or because the judge did | skipped: several public tools and skills already watch a judge for drift | |
| 2026-12-26 | answer-leak: find test questions and answers sitting in the prompts, examples or skill files an agent reads | queued | |
| 2026-12-27 | winner-luck: work out what the best of many prompts would score on new questions, after it was picked on the same ones | built | [winner-luck](winner-luck) |
| 2026-12-27 | answer-leak: find test questions and answers sitting in the prompts, examples or skill files an agent reads | skipped: contamcheck and fewshot-leak already do the core of it | |
| 2026-12-27 | cheap-first: tell whether a cheap model first and a strong one only when needed would score the same for less | skipped: public tools already tune model cascades | |
| 2026-12-27 | loop-gain: tell how much of a self improving loop's gain is real, from the results of every step | queued | |
| 2026-12-28 | vote-gain: work out what asking a model several times and taking a vote would add, and what it costs, from recorded answers | built | [vote-gain](vote-gain) |
| 2026-12-28 | loop-gain: tell how much of a self improving loop's gain is real, from the results of every step | skipped: the public tool realgain already works that out from a loop's log | |
| 2026-12-28 | trust-line: find the confidence above which a model's answers can go out unchecked | skipped: public tools already set that line from labeled answers | |
| 2026-12-28 | prompt-parts: find which parts of a prompt earn their place by testing them all at once | skipped: several public tools already do this | |
| 2026-12-28 | mix-shift: tell how much of a change in a score or a cost comes from a different mix of cases, and how much is real | queued | |
| 2026-12-29 | lost-runs: work out what runs that crashed, timed out or never came back do to an eval score, and whether the same model still wins | built | [lost-runs](lost-runs) |
| 2026-12-29 | mix-shift: tell how much of a change in a score or a cost comes from a different mix of cases, and how much is real | skipped: a public data analysis skill already splits a change into mix and rate | |
| 2026-12-29 | cache-break: find what breaks a prompt cache by comparing the requests in a log | skipped: the Claude API can report that itself now | |
| 2026-12-29 | traffic-fit: work out what an eval score would be on the real mix of requests, and which questions to add | queued | |
| 2026-12-30 | traffic-fit: work out what an eval score would be on the real mix of requests, and which questions to add | built | [traffic-fit](traffic-fit) |
| 2026-12-30 | twin-questions: find near copies in a generated test set and how many questions it is really worth | skipped: public tools already find and drop near copies | |
| 2026-12-30 | fix-first: work out how much the pass rate would rise if each kind of failure were fixed, and which one to fix first | queued | |
| 2026-12-31 | fix-first: work out how much the pass rate would rise if each kind of failure were fixed, and which one to fix first | built | [fix-first](fix-first) |
| 2026-12-31 | fix-luck: work out how much of an improvement is luck when only the failed runs are repeated after a fix | queued | |
| 2026-12-31 | judge-scale: check whether an LLM judge really uses its scale from 1 to 5, or gives nearly everything the same grade | queued | |
| 2027-01-01 | fix-luck: work out how much of an improvement is luck when only the failed cases are run again after a fix | built | [fix-luck](fix-luck) |
| 2027-01-01 | steady-pass: work out how often an agent passes a task every time and not only once | skipped: public tools already report it | |
| 2027-01-01 | seen-gap: tell whether a fix helps as much with failures nobody looked at as with those it was written for | queued | |
| 2027-01-02 | judge-scale: work out how many of an LLM judge's grades mean something, and whether fewer grades or pass or fail would do | built | [judge-scale](judge-scale) |
| 2027-01-02 | judge-halo: tell whether a judge's grades for accuracy, tone and so on measure different things, or one impression given several times | queued | |
