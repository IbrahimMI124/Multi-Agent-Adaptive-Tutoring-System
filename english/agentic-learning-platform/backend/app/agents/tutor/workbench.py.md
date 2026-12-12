# What the workbench Tutor returns

Use the request’s objective, strategy, and pending exercise. The fixture has sample prompts for specification parts, abstraction, and architecture trade-offs. Guided practice asks for a task attempt with a hint. Guided questioning asks a focused question. Worked examples demonstrate an analogous case and offer separate practice. Keep an existing exercise ID and prompt and record help when it is given. Follow hinted practice with an independent task during guided practice.

On a matching answer, record the exercise and its assistance. Classify any worked-example help as worked-example-assisted, hints as hinted, and no recorded help as independent. Return a fresh turn reference. An explicit request or a fixture difficulty phrase can produce a strategy recommendation. Difficulty also produces an observation tied to this turn. The report advises a switch, while the following turn applies whichever strategy the Orchestrator saved.

An explicit inability to start in a submitted practice answer produces a difficulty observation tied to the exercise and leaves it pending. A chat message can produce a difficulty observation without a submitted exercise reference.

An assisted answer produces a different practice task without help. The seed has specific tasks and expected terms for each demo objective. When an unaided answer to that task contains the expected elements, report demonstrated practice and advise offering the next objective. The fixture uses simple matching.
