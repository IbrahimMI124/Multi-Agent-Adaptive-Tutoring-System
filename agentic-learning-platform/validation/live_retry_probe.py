"""Exercise a synthetic saved grading operation with an injected failure and live retry."""
import argparse
import json
import os
import tempfile
from pathlib import Path
from app.agents.assessment.model import ChatCompletionsModel
from app.agents.assessment.schemas import Answer
from app.agents.assessment.worker import GroundedAssessment
from app.agents.assessment.workbench import WorkbenchAssessment
from app.agents.planner.workbench import WorkbenchPlanner
from app.db.assessment_repository import AssessmentRepository
from app.db.database import OrchestratorDatabase
from app.db.repositories import CurriculumRepository
from app.db.study_repository import StudyRepository
from app.orchestrator.assessment import AssessmentWorkflow
from app.orchestrator.assessment_state import StartSelection
from app.orchestrator.study import CourseStudy
from app.orchestrator.workflows import BuildSelection, CurriculumWorkflow
from tests.component_fixtures import CONTRACTS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    real = ChatCompletionsModel(os.environ['ASSESSMENT_BASE_URL'], os.environ['ASSESSMENT_MODEL'], os.environ['ASSESSMENT_API_KEY'], 150)
    class FailOnce:
        def __init__(self): self.inputs = []
        def generate(self, instruction, payload, schema):
            self.inputs.append(payload)
            return '{}' if len(self.inputs) == 1 else real.generate(instruction, payload, schema)
    model = FailOnce()
    class Engine(WorkbenchAssessment):
        def prepare_assessment(self, request):
            result = super().prepare_assessment(request)
            snap = result.output.snapshot
            items = tuple(item.model_copy(update={'criteria': tuple(c.model_copy(update={'method': 'rubric'}) for c in item.criteria)}) for item in snap.items)
            return result.model_copy(update={'output': result.output.model_copy(update={'snapshot': snap.model_copy(update={'items': items})})})
        def grade_submission(self, request):
            return GroundedAssessment(model, None).grade_submission(request)
    with tempfile.TemporaryDirectory(prefix='assessment-retry-') as tmp:
        ops = CurriculumRepository(OrchestratorDatabase(Path(tmp) / 'state.db'))
        planner = WorkbenchPlanner(); curriculum = CurriculumWorkflow(ops, planner)
        preview = curriculum.preview_goal('synthetic', 'preview', 'Software architecture')
        curriculum.build_curriculum('synthetic', 'publish', BuildSelection(preview_id=preview.preview_id))
        state = CourseStudy(StudyRepository(ops), planner).open_course('synthetic', 'open', 1, CONTRACTS.id)
        workflow = AssessmentWorkflow(AssessmentRepository(ops), Engine())
        workflow.finish_study('synthetic', 'finish', state.context.session_id, state.assignment_revision)
        attempt = workflow.start('synthetic', 'start', state.context.session_id, StartSelection())
        answers = tuple(Answer(item_id=item.id, text='The caller must meet the precondition. If it does, the operation guarantees the postcondition.', working='The specification defines each responsibility.') for item in attempt.prepared.presentation.items)
        failed = workflow.submit('synthetic', 'submit', attempt.id, answers)
        if failed.status != 'grading' or not failed.issue or not failed.issue.retryable:
            raise RuntimeError('Injected failure did not leave a retryable grading operation')
        retried = workflow.retry('synthetic', 'retry', attempt.id)
        result = {'initial_failure': failed.issue.code, 'failure_injected': True,
                  'same_attempt': retried.id == attempt.id, 'same_model_input': len(model.inputs) == 2 and model.inputs[0] == model.inputs[1],
                  'same_answers': retried.answers == failed.answers, 'final_status': retried.status,
                  'retry_issue': retried.issue.model_dump(mode='json') if retried.issue else None,
                  'live_model': os.environ['ASSESSMENT_MODEL'], 'synthetic_data': True}
        Path(args.output).write_text(json.dumps(result, indent=2) + '\n')
        print(json.dumps(result, indent=2))
        if not result['same_attempt'] or not result['same_model_input'] or not result['same_answers'] or retried.issue:
            raise SystemExit(1)


if __name__ == '__main__':
    main()
