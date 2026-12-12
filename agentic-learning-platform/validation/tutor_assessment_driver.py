"""Cross-branch driver: run explicitly in an isolated snapshot with grounded Tutor.

The Assessment branch does not vendor the Tutor branch. To reproduce, overlay
only the Tutor branch's worker, schema, prompt and model-service files into a
copy of this branch, then run pytest against this file. No live model is called.
"""
import json

from fastapi.testclient import TestClient

from app.agents.planner.workbench import WorkbenchPlanner
from app.agents.tutor.worker import GroundedTutor
from app.api.learner_app import create_learner_app
from app.db.database import OrchestratorDatabase
from app.seed_curriculum import SPEC_SOURCE
from app.services.knowledge_service import Material, MaterialResult
from tests.test_assessment_contract_driver import RecordingAssessment, post


class TutorLibrary:
    def lookup(self, query):
        return MaterialResult(status='found', materials=(Material(source=SPEC_SOURCE,
            permitted_excerpt='Synthetic material: clients rely on the published interface contract.'),))


class TutorModel:
    def __init__(self):
        self.inputs = []
    def generate(self, instruction, payload, schema):
        self.inputs.append(payload)
        return json.dumps({'reply': 'Use the interface contract to reason about this practice example.',
            'source_ids': [SPEC_SOURCE.source_id],
            'practice': {'prompt': 'A library changes internal storage. Which published behavior may a caller rely on?'},
            'advice': {'action': 'practice', 'reason': 'Review the assigned objective.'}})


def test_grounded_tutor_receives_assessment_review_and_practice_is_excluded(tmp_path):
    assessment, model = RecordingAssessment(), TutorModel()
    tutor = GroundedTutor(model, TutorLibrary())
    app = create_learner_app(OrchestratorDatabase(tmp_path / 'combined.sqlite'), {'learner': 'test-password'},
                             WorkbenchPlanner(), tutor, assessment)
    with TestClient(app) as learner:
        assert learner.post('/auth/session', json={'username': 'learner', 'password': 'test-password'}).status_code == 204
        preview = post(learner, '/goal-previews', request_id='preview', goal='Software architecture')
        post(learner, '/curricula', request_id='publish', preview_id=preview['preview_id'])
        study = post(learner, '/curricula/1/courses/interface_contracts/sessions', request_id='open', start_as_planned=True)
        root = '/sessions/' + study['session_id']
        post(learner, root + '/finish-study', request_id='finish', assignment_revision=study['assignment_revision'])
        assessment_attempt = post(learner, root + '/assessments', request_id='assessment')
        first, second = assessment_attempt['presentation']['items']
        grade = post(learner, '/attempts/' + assessment_attempt['attempt_id'] + '/submission', request_id='submit', answers=[
            {'item_id': first['id'], 'text': 'The caller satisfies the precondition and the function guarantees the postcondition.', 'working': 'Reasoning.'},
            {'item_id': second['id'], 'text': '', 'working': ''}])
        assert grade['review_objective_ids'] == ['abstraction']
        review = learner.get(root).json()
        turn = post(learner, root + '/turns', request_id='review', kind='start')
        assert 'abstraction' in model.inputs[0]['remediation_feedback']
        assert 'spec_parts' not in model.inputs[0]['remediation_feedback']
        assert model.inputs[0]['objective']['statement'] == 'Explain what a caller can rely on'
        assert 'reference_solution' not in json.dumps(model.inputs[0])
        exercise = turn['pending_exercise']
        finished = post(learner, root + '/advance-objective', request_id='reviewed', objective_id='abstraction',
                        assignment_revision=review['assignment_revision'], set_aside_exercise_id=exercise['id'])
        post(learner, root + '/finish-study', request_id='ready', assignment_revision=finished['assignment_revision'])
        verification = post(learner, root + '/assessments', request_id='verification', purpose='post_remediation_verification')
        assert verification['scope']['objective_ids'] == ['abstraction']
        exclusions = assessment.preparations[-1].payload.exclusions
        assert exercise['prompt'] in exclusions.prior_prompts and second['prompt'] in exclusions.prior_prompts
        assert first['prompt'] not in exclusions.prior_prompts


def test_grounded_assessment_and_grounded_tutor_stubbed_models_full_flow(tmp_path):
    from app.agents.assessment.schemas import PrepareInput, PrepareRequest, Scope
    from app.agents.assessment.worker import GroundedAssessment
    from app.contracts.common import References
    from app.orchestrator.assessment_state import POLICY_V1
    from app.seed_curriculum import CONTRACTS
    from tests.fakes.assessment import FixtureAssessment
    from tests.test_assessment_contract_driver import RecordingAssessment

    class AssessmentModel:
        def __init__(self): self.inputs = []
        def generate(self, instruction, payload, schema):
            self.inputs.append(payload)
            if 'materials' in payload:
                req = PrepareRequest(request_id='fixture', action='prepare_assessment',
                    references=References.model_validate(payload['references']),
                    payload=PrepareInput(scope=Scope.model_validate(payload['scope']), syllabus=CONTRACTS, policy=POLICY_V1))
                prepared = FixtureAssessment().prepare_assessment(req).output
                items = []
                for item in prepared.snapshot.items:
                    objective_id = item.criteria[0].objective_id
                    material = payload['materials'][objective_id][0]
                    source = next(o.sources[0] for o in CONTRACTS.objectives if o.id == objective_id)
                    items.append(item.model_copy(update={'criteria': tuple(c.model_copy(update={'method': 'rubric'}) for c in item.criteria),
                        'source_references': (source,), 'permitted_excerpts': (material['permitted_excerpt'],)}))
                return prepared.model_copy(update={'snapshot': prepared.snapshot.model_copy(update={'items': tuple(items)})}).model_dump_json()
            return json.dumps({'judgments': [{'item_id': entry['item']['presentation']['id'],
                'criterion_id': entry['criterion']['id'], 'objective_id': entry['criterion']['objective_id'],
                'answer_ref': entry['item']['presentation']['id'], 'outcome': 'met', 'rationale': 'Synthetic model decision.'}
                for entry in payload['criteria']]})

    class RecordingGroundedAssessment:
        def __init__(self, engine): self.engine, self.preparations = engine, []
        def prepare_assessment(self, request):
            self.preparations.append(request)
            return self.engine.prepare_assessment(request)
        def grade_submission(self, request): return self.engine.grade_submission(request)

    assessment_model, tutor_model = AssessmentModel(), TutorModel()
    library = TutorLibrary()
    assessment = RecordingGroundedAssessment(GroundedAssessment(assessment_model, library))
    app = create_learner_app(OrchestratorDatabase(tmp_path / 'both-grounded.sqlite'), {'learner': 'test-password'},
                             WorkbenchPlanner(), GroundedTutor(tutor_model, library), assessment)
    with TestClient(app) as learner:
        assert learner.post('/auth/session', json={'username': 'learner', 'password': 'test-password'}).status_code == 204
        preview = post(learner, '/goal-previews', request_id='preview', goal='Software architecture')
        post(learner, '/curricula', request_id='publish', preview_id=preview['preview_id'])
        study = post(learner, '/curricula/1/courses/interface_contracts/sessions', request_id='open', start_as_planned=True)
        root = '/sessions/' + study['session_id']
        post(learner, root + '/finish-study', request_id='finish', assignment_revision=study['assignment_revision'])
        initial = post(learner, root + '/assessments', request_id='assessment')
        assert initial['status'] == 'open'
        first, second = initial['presentation']['items']
        grade = post(learner, '/attempts/' + initial['attempt_id'] + '/submission', request_id='submit', answers=[
            {'item_id': first['id'], 'text': 'Synthetic response', 'working': 'Synthetic reasoning.'},
            {'item_id': second['id'], 'text': '', 'working': ''}])
        assert grade['review_objective_ids'] == ['abstraction'] and not grade['course_complete']
        review = learner.get(root).json()
        turn = post(learner, root + '/turns', request_id='review', kind='start')
        assert 'abstraction' in tutor_model.inputs[0]['remediation_feedback']
        assert 'spec_parts' not in tutor_model.inputs[0]['remediation_feedback']
        assert 'reference_solution' not in json.dumps(tutor_model.inputs[0])
        exercise = turn['pending_exercise']
        finished = post(learner, root + '/advance-objective', request_id='reviewed', objective_id='abstraction',
                        assignment_revision=review['assignment_revision'], set_aside_exercise_id=exercise['id'])
        post(learner, root + '/finish-study', request_id='ready', assignment_revision=finished['assignment_revision'])
        verification = post(learner, root + '/assessments', request_id='verification', purpose='post_remediation_verification')
        assert verification['status'] == 'open' and verification['scope']['objective_ids'] == ['abstraction']
        assert exercise['prompt'] in assessment.preparations[-1].payload.exclusions.prior_prompts
        item = verification['presentation']['items'][0]
        body = {'request_id': 'verify-grade', 'answers': [{'item_id': item['id'], 'text': 'Synthetic response', 'working': 'Reasoning.'}]}
        path = '/attempts/' + verification['attempt_id'] + '/submission'
        response = learner.post(path, json=body)
        assert response.status_code == 200 and response.json()['course_complete']
        assert learner.post(path, json=body).json() == response.json()
        assert learner.get('/curricula/1').json()['courses'][1]['available']


def test_grounded_tutor_receives_only_active_objective_feedback(tmp_path):
    assessment, model = RecordingAssessment(), TutorModel()
    app = create_learner_app(OrchestratorDatabase(tmp_path / 'multi-grounded.sqlite'), {'learner': 'test-password'},
                             WorkbenchPlanner(), GroundedTutor(model, TutorLibrary()), assessment)
    with TestClient(app) as learner:
        assert learner.post('/auth/session', json={'username': 'learner', 'password': 'test-password'}).status_code == 204
        preview = post(learner, '/goal-previews', request_id='preview', goal='Software architecture')
        post(learner, '/curricula', request_id='publish', preview_id=preview['preview_id'])
        state = post(learner, '/curricula/1/courses/interface_contracts/sessions', request_id='open', start_as_planned=True)
        root = '/sessions/' + state['session_id']
        post(learner, root + '/finish-study', request_id='finish', assignment_revision=state['assignment_revision'])
        attempt = post(learner, root + '/assessments', request_id='assessment')
        answers = [{'item_id': item['id'], 'text': '', 'working': ''} for item in attempt['presentation']['items']]
        grade = post(learner, '/attempts/' + attempt['attempt_id'] + '/submission', request_id='submit', answers=answers)
        assert set(grade['review_objective_ids']) == {'spec_parts', 'abstraction'}
        post(learner, root + '/turns', request_id='review', kind='start')
        feedback = model.inputs[0]['remediation_feedback']
        assert 'spec_parts' in feedback and 'abstraction' not in feedback
