# agentic-learning-platform/backend/app/main.py

Runs the original disposable LibreChat API with synthetic plans, study sessions, follows up on failed objectives, and clears prerequisites after eligible evidence. It stores local demo state in SQLite and replays accepted request IDs.

It defines: `function _database_path`, `function _db`, `function _mutate`, `function _course`, `function _session`, `function _roadmap`, `function _normalize_prompt`, `function _assessment_items`, `class Request`, `class GoalRequest`, `class CurriculumRequest`, `class FamiliarityRequest`, `class TurnRequest`, `class AssessmentRequest`, `class SubmissionRequest`, `function health`, `function preview_goal`, `function build_curriculum`, `function get_curriculum`, `function open_course`, `function resume_session`, `function familiarity`, `function teach_turn`, `function finish_study`, `function start_assessment`, `function get_attempt`, `function submit_assessment`.
