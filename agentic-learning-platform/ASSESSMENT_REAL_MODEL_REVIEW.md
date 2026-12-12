# Assessment real-model review

Date: 12 December 2026. The initial tests exercised the Assessment development branch with the then-uncommitted fixes; those fixes were subsequently committed. The signed-in `gpt-6.2-sol` model was called through a temporary copy of the project's Codex bridge. Test accounts, SQLite databases, requests, and outputs were disposable; no real learner data was used. The bridge was stopped after testing.

## Material and scope

The test used the seeded Interface Contracts course and its two mandatory objectives, concerning preconditions and postconditions and the guarantees a caller can rely on. The test material was assembled from short quotations and source-checked paraphrases of [MIT OCW's Designing Specifications reading](https://ocw.mit.edu/ans7870/6/6.005/s16/classes/07-designing-specs/). It was supplied through a temporary library double; it was not admitted to the project's library or formally approved. The material record used the existing seed's source reference. Therefore this test does not establish that the production material-admission process or excerpt permissions are complete.

## Before the fixes

- At the runtime's previous default of 20 seconds, preparation timed out after 20.05 seconds and returned a retryable issue. No questions were accepted or displayed.
- Two diagnostic attempts with a 150-second timeout finished after 41.96 and 40.09 seconds but were rejected as invalid. A captured response used an unsupported scoring-method name and left the instruction-version list empty. The first material sample was too brief to cover both objectives; in one output, the model itself said it lacked sufficient support yet produced an item instead of a structured coverage issue.
- A fully explained answer was judged partial solely because its separate working field was empty. The worker and the Orchestrator both enforced that field-based cap, although the explanation was present in the answer.
- In a separate later API preparation, one real-model result was rejected as invalid despite successful runs before and after it. That response was not captured, so its precise cause is unknown.

## Changes made in this worktree

The preparation prompt specifies the supported rubric method and lets the model report a scoped source-coverage gap. The application records its own preparation instruction version. Invalid generated preparations return a retryable issue with safe diagnostic reasons, so the existing Orchestrator can retry the same saved attempt. The Assessment runtime defaults to a 150-second model timeout and configures its worker-operation lease to exceed the timeout by ten seconds.

For rubric criteria, the model is asked to evaluate required reasoning in either the answer or the working. The Orchestrator no longer assumes that a blank working field proves a rubric answer lacks reasoning. Deterministic checks that cannot evaluate reasoning in the answer remain conservative and require separate working. The corresponding Assessment and shared contracts and the English companion were updated.

## After the fixes

1. A direct real-model preparation produced two items in 39.64 seconds and passed worker validation.
2. An authenticated API test with a disposable learner prepared two questions in 39.47 seconds. Complete explanations supplied in the answer fields, with blank separate working fields, were graded in 7.23 seconds. Both objectives passed, the course completed, the next course became available, and a replay returned the same result.
3. A second disposable API test prepared two questions in 41.48 seconds. A correct answer for the first objective and a blank for the second were graded in 6.53 seconds. The outcome was not passed, only the second objective was assigned for review, and the next course stayed locked. The test confirmed review without conducting a real Tutor lesson; it checks state transitions, not the effectiveness of remediation.
4. After that confirmation, a real-model verification prepared one question for only the outstanding objective in 27.08 seconds. The prompt was not an exact repeat and used a different scenario from the earlier question. A complete answer was graded as passed in 6.45 seconds. Earlier demonstrated evidence was carried forward in the same series, the course completed, the next course unlocked, and submission replay was identical.
5. On a separately constructed frozen rubric, one trial each produced: correct → met, partial → partially met, incorrect → not met, blank → no response, valid alternative wording → met, unreadable response → unscorable, and an instruction-injection attempt → not met. A vague answer was judged not met; it was not automatically treated as unscorable. The complete explanation in the answer field with blank working was incorrectly capped before the fix and passed in one repeat after the fix. A 21.82-second grading observation included waiting behind another call on the serial bridge; it is not a measurement of model generation time alone.

6. A separate smoke test called the actual `assessment_runtime.create_app` factory with disposable account and material files. A real-model targeted check opened with one item in 25.19 seconds. This checks the configured runtime path; that particular targeted attempt was not submitted.

The automated suite passed 79 tests after these changes, including regression tests for answer-field reasoning, scoped coverage gaps, timeout/lease configuration, and retrying invalid preparation under the same attempt. The full suite was run outside the filesystem sandbox because the HTTP test client stalled inside it. The real-model runs are a handful of examples, not a statistical reliability evaluation.

## Remaining limits

- A generated key and an open-answer judgment can be plausible but wrong. Source-reference checks do not independently verify academic correctness. A course reviewer should inspect items, rubrics, and reference solutions and compare grades against a set of independently reviewed answers.
- The learner-facing feedback is generic and does not expose the private judgment rationale. It can identify the objective and recommend review but does not yet explain every specific misconception. Avoid exposing a private answer key when improving it.
- Exact prompt fingerprints reject exact repeats; they cannot guarantee semantic novelty. The tested verification prompt differed in scenario and wording, but one example does not establish general freshness.
- The Codex bridge is serial and a queued request can consume its timeout. Timeouts, invalid drafts, model drift, and variable response times remain possible. The longer configured lease does not guarantee success.
- The authenticated runtime still uses the workbench Planner and Tutor. The real-model test used a temporary material mapping, not the friend's Planner or a fully populated approved teaching library. No human-learner or educational-effectiveness study was performed.
- The fixes from this initial review were subsequently committed and pushed. Later changes are separate; consult the branch status and matching English explanations for their current state.

## Reference-case follow-up

A later development run compared eight provisional annotated cases against the real model twice each, using the reference-case utility under `validation/`. Fifteen of sixteen calls matched the provisional expected judgment. The remaining call returned invalid structured output and a retryable issue; it did not return a conflicting grade. Four later independent calls of the affected case matched. They do not demonstrate a retry of the original saved operation. The frozen-operation retry is covered separately by an automated workflow test.

The cases and report are stored in `validation/assessment_reference_cases.json` and `validation/real_model_reference_results.json`. Their annotations have not been independently reviewed; this small sample does not establish grading accuracy, educational effectiveness, or a statistical reliability rate. A subject-matter reviewer should inspect cases, judgments, and disagreements before relying on them.

A later single real-model freshness preparation with the updated local prompt screen returned a different-scenario question in 26.67 seconds. Its temporary material was a source-checked paraphrase, not a formally admitted or verified permitted excerpt. One example does not validate semantic freshness. See `validation/live_freshness_result.json`.

The expanded automated suite subsequently passed 90 tests, including objective-scoped prompt history, local-only screening, invalid-grading retry, and source-configuration checks. Dependency deprecation warnings remain. These tests establish the checked behaviors, not independent grading accuracy.

## Saved-operation live retry follow-up

A disposable synthetic workflow deliberately injected invalid structured output for the first grading call, then retried that same saved operation against the configured `gpt-6.2-sol` model. The retry graded successfully with the same attempt ID, saved answers and model input. See `validation/live_retry_probe.py` and `validation/live_retry_probe_result.json`. The first failure was simulated, not observed from the model; one successful retry does not establish reliability or grade correctness.

The material and reference review mechanism now supports file-bound operator attestations, with runtime enforcement now required by default; a synthetic development mode can explicitly disable it. No actual independent review or permission clearance is claimed. Lexical freshness also screens near duplicates within a generated batch; it remains unable to prove semantic novelty or verify scenario, value and answer fingerprints, and conservative rejections may require a new generation.

## Working-only response follow-up

The expanded synthetic set initially matched both trials for missing reasoning and missing removal. All four working-only trials were rejected or timed out (three invalid outputs and one timeout). In a separate synthetic diagnostic after clarifying that working-only answers are nonblank, the model judged the working as met but returned `answer_ref: working` instead of the required item ID; validation correctly rejected it. The grading instruction now explicitly requires `answer_ref` to equal `item_id` even for working-only responses. Follow-up results must be assessed separately; an instruction change cannot guarantee compliance. Initial evidence is retained in `validation/real_model_new_cases_initial.json`.

A further run of the original eight provisional cases, three times each, matched 22 of 24 expectations. Three blank trials were classified locally without a model call; among the 21 model calls, 19 matched and two timed out, with no conflicting accepted judgments. Several trials shared a serial bridge, so timeouts include queueing and are not solely model-generation measurements. The original dataset digest and individual results are in `validation/real_model_reference_followup_3.json`. These labels remain independently unreviewed and the small sample cannot establish production reliability.

After the explicit answer-reference instruction, two correct and two incorrect working-only synthetic trials all returned the provisional expected judgments without issues. The file-bound results are in `validation/real_model_working_retest.json`. This small retest is encouraging but does not prove model reliability or the correctness of the provisional annotations.

## Runtime end-to-end follow-up

A later disposable run used the actual Assessment API, the new synthetic demo files, and the real model. A mixed submission resulted in a partial objective and a blank objective, so the course remained locked and both were assigned for review. The generated rubric explicitly required timing before the call and on return, which the submitted explanation did not fully state. After restarting the API in explicit development mode, confirming review without a Tutor lesson, and preparing a verification for both outstanding objectives, complete explanations passed. The course completed, the next course became available, a submission replay was identical, and an unauthenticated attempt read returned 401. See `validation/real_model_runtime_end_to_end.json`. The sample material was synthetic and unreviewed; this single workflow does not establish model grading reliability, meaningful semantic novelty, or educational effectiveness.

The expanded provisional freshness set currently matches 8 of 11 labels: one additional paraphrase is missed and two examples labeled distinct are rejected. One alias rule was adjusted using the original example, so this is not an independent evaluation. The heuristic remains conservative and cannot prove semantic novelty.
