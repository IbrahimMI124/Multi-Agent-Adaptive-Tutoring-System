# Research basis for teaching and assessment

Use these decisions with the [Tutor](../../TUTOR.md), [Orchestrator](../../LEARNING_ORCHESTRATOR.md), and [Assessment](../../ASSESSMENT.md) specifications. The workbench tests the flow with fixtures. Evaluating learning and the accuracy of real grades requires evidence from the intended course and learners.

## How the Orchestrator directs teaching

Give the Tutor one assigned objective, the current exercise, the help already given, the learner's work on the objective, and the selected instructions. The Tutor interprets the work and recommends a move. The Orchestrator validates a durable switch and saves the reason, qualifying evidence IDs, and selected strategy version. The next turn uses those instructions.

| What the learner shows | Teaching move | Evidence for the following decision |
| --- | --- | --- |
| Prior knowledge is unclear, or the learner says they are stuck | Ask a focused question or invite a short first attempt. | Which part the learner can explain or attempt. Preserve the origin of self-reports and observed work. |
| The learner starts but struggles at a step | Give the smallest useful hint and let them try again. | Which step succeeds and what help they used. |
| The learner cannot start, or difficulty persists through practice | Work through an analogous problem. Ask why a key step works, then leave part for the learner to complete. | The explanation and response as support is reduced. |
| The learner succeeds with a hint or example | Offer a fresh task without cues. | Independent performance to inform instruction and readiness. |
| The learner asks to change the approach | Consider the named supported strategy and preserve the current exercise. | The learner's preference and their response on the next turn. |

Contingent scaffolding and worked-example experiments support the sequence from help, through self-explanation, to independent practice. These experiments concern particular tasks and populations. Cognitive Tutors tie focused feedback to observed steps in a learner's work. In this system, those findings motivate looking at the work and its assistance before selecting a move. [Wood, Bruner and Ross, 1976](https://doi.org/10.1111/j.1469-7610.1976.tb00381.x) · [Atkinson, Renkl and Merrill, 2003](https://doi.org/10.1037/0022-0663.95.4.774) · [Anderson et al., 1995](https://doi.org/10.1207/s15327809jls0402_2)

Tutor CoPilot's field experiment gave human tutors access to AI suggestions and found more guiding questions and better topic mastery in that setting. StratL used a transition graph to steer an LLM tutor across turns. Its small field study measured adherence to the chosen strategy. These motivate explicit teaching instructions and inspectable turn decisions in our architecture. [Wang et al., Tutor CoPilot](https://arxiv.org/abs/2410.03017) · [StratL field study](https://aclanthology.org/2025.findings-acl.1348/)

MultiTutor provides an example of assigning distinct tasks to specialist agents. Its evaluation focused on qualities of the generated materials. For evidence on learning outcomes, an adaptive Python tutoring field experiment reported gains on an unaided final exam over fixed sequencing. That working paper motivates evaluating sequencing in our own courses. [Sun and Tai, MultiTutor](https://proceedings.mlr.press/v273/sun25a.html) · [Chung et al., adaptive Python tutoring](https://doi.org/10.2139/ssrn.6423358)

Bastani et al.'s high-school math experiment found that learners using a general chat interface did better during practice and worse on the unaided exam. The guarded tutor largely removed the exam penalty in that setting. Use new unaided work to evaluate learning and measure delayed retention or transfer where feasible. [Bastani et al., 2025](https://doi.org/10.1073/pnas.2422633122) · [Butler, 2010](https://doi.org/10.1037/a0019902)

The workbench can accept an explicit learner request for a supported switch. For a difficulty-based switch, require two accepted turns for the same objective since the prior switch if one observation is tied to submitted practice. Three distinct accepted turns and three distinct evidence excerpts can support a switch from dialogue alone. The latest turn must include difficulty. Multiple observations on a turn contribute one turn. The thresholds are local rules to calibrate. This lets the Orchestrator apply contingent scaffolding during an explanation without requiring an exercise after every response.

For an instructional move, use a supported observation on fresh unaided practice to explain a suggestion. The learner confirms moving on in the saved assignment. Treat the response as formative evidence, and use formal assessment for course clearance. The workbench tracks exact prompt repeats after normalizing text. Course reviewers still evaluate whether real tasks ask for meaningfully new work.

## How assessment supports course decisions

Use evidence-centered design. State what the learner should be able to do, specify the features of a response that would support that claim, then design a task that elicits those features at the published depth. To assess abstraction, for example, give a new interface scenario and ask the learner to justify which behavior callers can still rely on. Score the justification and accept valid alternative reasoning. [Mislevy, Almond and Lukas, 2003](https://onlinelibrary.wiley.com/doi/10.1002/j.2333-8504.2003.tb01908.x)

| Decision | Evidence and limits |
| --- | --- |
| Give feedback or recommend review | Use specific feedback from a scoped observation or targeted check. Give a concrete next step and retain the practice assistance record. |
| Assign review after a completion or verification grade | Use the latest validated judgment on each outstanding objective to choose a practice step. An inconclusive result calls for fresh evidence. The grade and the completion series determine which objectives still require verification. |
| Offer course assessment | Use the saved assignment and the learner's readiness confirmation. A familiarity skip affects instruction. Course assessment still covers all mandatory objectives. |
| Record course completion | Require eligible completion or verification evidence on every mandatory objective in the series. Link each judgment to its saved criterion and submitted item. Show when an objective rests on one item. |
| Verify after review | Use a materially fresh task with comparable reasoning demands. Verify only the remaining objectives and preserve earlier eligible evidence in the series. |
| Handle an ambiguous response or task | Use the inconclusive path when required evidence cannot be scored and preserve the reason for review. Keep scoring uncertainty distinct from a wrong or blank answer. |

Track task coverage, scoring agreement, and accessibility for each intended use. One item per objective is the workbench floor. Claims about broader mastery require course-specific sampling and validation. The app withholds in-app tutoring during a live assessment. The learner's submitted work is unproctored and outside assistance is unknown. [AERA, APA and NCME Standards](https://www.testingstandards.net/uploads/7/6/6/4/76643089/standards_2014edition.pdf)

The model-backed Assessment can screen previous prompts for close textual overlap. A 0.90 normalized character-similarity threshold, a 0.95 token-multiset overlap threshold for at least eight tokens, a 0.88 overlap threshold on at least four locally normalized English concept tokens, and a 4,000-character per-prompt limit and a 20,000-character history budget are local engineering choices, not validated measures of semantic freshness. Reject an unsupported comparison rather than claim novelty; course reviewers check materially new work. Feedback repeats only learner-visible success expectations and a next step; optional criterion-to-expectation mappings focus feedback on unresolved criteria, but do not diagnose a misconception. It does not disclose private rubrics. These choices follow the evidence and coverage limits above and require course-specific review.

For a grading worker, freeze the task, rubric, policy, and submission before scoring. Evaluate criterion-level agreement with human-reviewed responses for each supported format. Include valid alternatives, ambiguous answers, and cases where a different judgment changes clearance. Inspect disagreement, test replay, and route unresolved cases to the review workflow. Published results with a particular rubric inform this evaluation design. [Criterion-based grading study](https://doi.org/10.1038/s41539-024-00291-1)

A grade addresses the objectives and tasks under its original syllabus and policy. Keep that scope visible after replanning. The workbench requires eligible evidence under the new version for new clearance. Reviewing equivalence across versions would require checking both objective alignment and the evidence each task elicited. [Evidence-centered design](https://onlinelibrary.wiley.com/doi/10.1002/j.2333-8504.2003.tb01908.x)

## Development and validation cases

- Replay a difficulty report and show it contributes once. Check that a single chat difficulty does not change the strategy. Confirm that a supported switch cites two distinct turns including practice, or three distinct dialogue turns.
- Verify that hinted, worked-example-assisted, and independent practice retain distinct provenance and reach only the relevant Tutor objective.
- Give a saved assessment judgment a different answer reference. Reject it and keep prerequisites pending. Check the one-item coverage note and private rubric boundary.
- Have course reviewers check alignment, accessibility, and material novelty. Compare grades with independently reviewed responses and inspect disagreements that change progression.
- In an educational pilot, compare strategy selection against a fixed baseline and measure new unaided work and delayed retention. Report the result for that course and cohort.

A behavioral acceptance case gives one item two public expectations mapped to separate required criteria: when one criterion is met and the other is not, feedback selects only the latter public expectation, without copying a private rationale. A legacy item without a mapping falls back to its public expectations. An independent course reviewer must check that a mapping is meaningful. The lexical thresholds and mapping design are local engineering choices; technical tests do not establish educational effectiveness.

For an objective that requires reasoning, apply evidence-centered design by checking that at least one required criterion assesses the learner's reasoning. Separate factual criteria can be required. The acceptance case opens a verification with both kinds of criteria and preserves the review assignment if the learner gets the facts right and leaves the reasoning incomplete. Course reviewers still check whether tasks elicit the intended reasoning and whether the rubric identifies sufficient evidence.

A limited local English alias screen was tuned against a known synthetic paraphrase. On the expanded unreviewed 11-pair development set it matched eight labels, missed one paraphrase and rejected two prompts labeled distinct. These hand-selected cases are not an independent evaluation. The alias rule can produce false positives and false negatives; it does not establish semantic novelty.

For review after an assessment, the Orchestrator prepares Tutor guidance for each outstanding objective from that objective’s fixed evidence and public success expectations. A Tutor turn receives only the active objective’s guidance; the full feedback remains on the learner’s assessment result. This applies the objective-scoped feedback and fresh practice rules described above. The wording is a local implementation choice: tests verify the handoff, not whether the feedback improves learning. Existing multi-objective review sessions without the new saved guidance receive a generic active-objective fallback.

Explain, apply, and analyze are the project's depth labels for work that requires reasoning. New curricula record this in the objective's demonstration. When exact-match scoring establishes a factual result, full credit for a reasoning objective still depends on a rubric judgment of the reasoning. The software tests check the policy boundary. Reviewing the actual task and rubric remains necessary to establish evidence quality.

For learner-flow acceptance, start a substantive lesson, continue with follow-up questions, then supply three distinct statements of difficulty on the current topic. Confirm that a supported strategy change is visible and applies on the following Tutor turn. Check that an optional practice response stays in the Tutor session. Open the formal assessment only after the learner closes the chapter study assignment. Evaluate the usefulness of the chosen strategy separately from these workflow checks.
