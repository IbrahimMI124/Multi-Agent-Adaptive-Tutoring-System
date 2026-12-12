# TUTOR.md

The Tutor teaches one assigned objective at a time. It uses the learner's scoped history, preferences, practice work, and the Orchestrator's chosen strategy to answer questions or offer the next activity. When an assessment reveals a gap, the Tutor uses learner-facing feedback to guide review. The Orchestrator saves the work and decides on strategy changes, assessment availability, and course progression.

The first model-backed runtime takes a list of approved teaching excerpts for each published objective statement. If the objective lacks suitable material, the result identifies the objective that needs material. To try the runtime with a configured model, use the environment variables and startup command in the Tutor spec on `codex/tutor`.

For local development, a signed-in Codex CLI can call a hosted model through the project's bridge. The Tutor connects to the bridge on loopback. A start message can also carry an explicit preference, such as wanting to attempt the first exercise independently.
