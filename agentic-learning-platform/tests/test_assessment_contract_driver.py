"""Driver tests for Assessment boundaries and Tutor remediation handoff.

All learners and model behavior are synthetic; worker stubs expose only the
contracts they would normally provide to the Orchestrator.
"""
import json

import pytest
from fastapi.testclient import TestClient

from app.agents.assessment.model import ChatCompletionsModel, ModelUnavailable
from app.agents.assessment.workbench import WorkbenchAssessment
from app.agents.planner.workbench import WorkbenchPlanner
from app.agents.tutor.workbench import WorkbenchTutor
from app.api.learner_app import create_learner_app
from app.db.database import OrchestratorDatabase


class RecordingAssessment(WorkbenchAssessment):
    def __init__(self):
        self.preparations = []
        self.grades = []

    def prepare_assessment(self, request):
        self.preparations.append(request)
        return super().prepare_assessment(request)

    def grade_submission(self, request):
        self.grades.append(request)
        return super().grade_submission(request)


class RecordingTutor(WorkbenchTutor):
    def __init__(self):
        self.requests = []

    def teach_turn(self, request):
        self.requests.append(request)
        return super().teach_turn(request)


def post(client, path, **body):
    response = client.post(path, json=body)
    assert response.status_code == 200, response.text
    return response.json()


def test_assessment_tutor_assessment_driver_preserves_scope_history_and_privacy(tmp_path):
    assessment, tutor = RecordingAssessment(), RecordingTutor()
    app = create_learner_app(OrchestratorDatabase(tmp_path / 'driver.sqlite'), {'learner': 'test-password'},
                             WorkbenchPlanner(), tutor, assessment)
    with TestClient(app) as learner, TestClient(app) as stranger:
        assert learner.post('/auth/session', json={'username': 'learner', 'password': 'test-password'}).status_code == 204
        preview = post(learner, '/goal-previews', request_id='preview', goal='Software architecture')
        post(learner, '/curricula', request_id='publish', preview_id=preview['preview_id'])
        study = post(learner, '/curricula/1/courses/interface_contracts/sessions', request_id='open', start_as_planned=True)
        root = '/sessions/' + study['session_id']
        post(learner, root + '/finish-study', request_id='finish', assignment_revision=study['assignment_revision'])
        attempt = post(learner, root + '/assessments', request_id='assessment')
        items = attempt['presentation']['items']
        private = assessment.preparations[0]
        answers = [{'item_id': items[0]['id'], 'text': 'The caller satisfies the precondition and the operation guarantees the postcondition.', 'working': 'It follows from the contract.'},
                   {'item_id': items[1]['id'], 'text': '', 'working': ''}]
        grade = post(learner, '/attempts/' + attempt['attempt_id'] + '/submission', request_id='submit', answers=answers)
        assert grade['outcome'] == 'not_passed' and grade['review_objective_ids'] == ['abstraction']
        assert not learner.get('/curricula/1').json()['courses'][1]['available']
        public = json.dumps(grade)
        assert 'reference_solution' not in public and 'scoring_rules' not in public
        assert stranger.get('/attempts/' + attempt['attempt_id']).status_code == 401
        review = learner.get(root).json()
        turn = post(learner, root + '/turns', request_id='review-turn', kind='start')
        request = tutor.requests[-1]
        assert request.payload.objective.id == 'abstraction'
        assert request.payload.remediation.missed_objective_ids == ('abstraction',)
        assert 'abstraction' in request.payload.remediation.feedback and 'spec_parts' not in request.payload.remediation.feedback
        assert request.references.curriculum_version == private.references.curriculum_version
        assert 'reference_solution' not in request.payload.model_dump_json()
        exercise = turn['pending_exercise']
        advanced = post(learner, root + '/advance-objective', request_id='reviewed', objective_id='abstraction',
                        assignment_revision=review['assignment_revision'], set_aside_exercise_id=exercise['id'])
        post(learner, root + '/finish-study', request_id='review-finished', assignment_revision=advanced['assignment_revision'])
        verify = post(learner, root + '/assessments', request_id='verify', purpose='post_remediation_verification')
        exclusion = assessment.preparations[-1].payload.exclusions
        assert verify['scope']['objective_ids'] == ['abstraction']
        assert items[1]['prompt'] in exclusion.prior_prompts
        assert exercise['prompt'] in exclusion.prior_prompts
        assert items[0]['prompt'] not in exclusion.prior_prompts
        assert answers[0]['text'] not in exclusion.model_dump_json()
        verification_answers = [{'item_id': verify['presentation']['items'][0]['id'],
            'text': 'The interface contract guarantees observable behavior and hides implementation details.', 'working': 'The promise is observable.'}]
        path = '/attempts/' + verify['attempt_id'] + '/submission'
        result = post(learner, path, request_id='verify-submit', answers=verification_answers)
        assert result['outcome'] == 'passed' and result['course_complete']
        assert post(learner, path, request_id='verify-submit', answers=verification_answers) == result
        assert learner.get('/curricula/1').json()['courses'][1]['available']
        assert len(assessment.grades) == 2


@pytest.mark.parametrize(('status', 'retryable'), [(400, False), (401, False), (408, True), (429, True), (500, True), (503, True)])
def test_model_gateway_classifies_errors_without_exposing_upstream(monkeypatch, status, retryable):
    import httpx
    def response(url, **kwargs):
        return httpx.Response(status, request=httpx.Request('POST', url), text='PRIVATE UPSTREAM DETAILS')
    monkeypatch.setattr(httpx, 'post', response)
    with pytest.raises(ModelUnavailable) as caught:
        ChatCompletionsModel('https://model.example/v1', 'synthetic', 'secret', 1).generate('instruction', {}, {})
    assert caught.value.retryable is retryable
    assert 'PRIVATE UPSTREAM' not in str(caught.value) and 'secret' not in str(caught.value)


@pytest.mark.parametrize('body', [{}, {'choices': []}, {'choices': [{'message': {'content': None}}]},
                                  {'choices': [{'message': {'content': ''}}]}])
def test_model_gateway_rejects_malformed_response(monkeypatch, body):
    import httpx
    def response(url, **kwargs):
        return httpx.Response(200, request=httpx.Request('POST', url), json=body)
    monkeypatch.setattr(httpx, 'post', response)
    with pytest.raises(ValueError):
        ChatCompletionsModel('https://model.example/v1', 'synthetic', 'secret', 1).generate('instruction', {}, {})


@pytest.mark.parametrize('damage', [
    'wrong_scope', 'wrong_policy', 'missing_judgment', 'duplicate_judgment', 'wrong_item',
    'wrong_objective', 'wrong_answer_ref', 'false_blank', 'wrong_evidence_status',
    'wrong_evidence_attempt', 'wrong_evidence_criteria', 'wrong_evidence_count', 'wrong_evidence_format',
    'wrong_outcome', 'blank_rationale', 'blank_basis', 'blank_reason', 'blank_feedback', 'leaked_reference', 'leaked_evidence',
])
def test_grade_validator_rejects_damaged_assessment_stub(damage):
    from app.agents.assessment.schemas import Answer, GradeInput, GradeRequest
    from app.orchestrator.assessment_state import Attempt, valid_grade
    from tests.test_grounded_assessment import requests, Model, Library
    from app.agents.assessment.worker import GroundedAssessment
    request, prepared = requests()
    answers = tuple(Answer(item_id=item.presentation.id, text='answer', working='explanation') for item in prepared.snapshot.items)
    grade_request = GradeRequest(request_id='grade', action='grade_submission', references=request.references,
                                 payload=GradeInput(snapshot=prepared.snapshot, answers=answers))
    grade = GroundedAssessment(Model(prepared), Library()).grade_submission(grade_request).output
    attempt = Attempt(id='attempt', session_id='session', curriculum_version=1, course_id=prepared.snapshot.course_id,
                      scope=prepared.snapshot.scope, status='grading', prepared=prepared, answers=answers)
    assert grade and valid_grade(attempt, grade)
    first, second = grade.judgments
    first_evidence, second_evidence = grade.objective_evidence
    if damage == 'wrong_scope': grade = grade.model_copy(update={'scope': grade.scope.model_copy(update={'objective_ids': ('abstraction',)})})
    elif damage == 'wrong_policy': grade = grade.model_copy(update={'policy_version': 'wrong'})
    elif damage == 'missing_judgment': grade = grade.model_copy(update={'judgments': (first,)})
    elif damage == 'duplicate_judgment': grade = grade.model_copy(update={'judgments': (first, first)})
    elif damage in ('wrong_item', 'wrong_objective', 'wrong_answer_ref', 'false_blank', 'blank_rationale'):
        field, value = {'wrong_item': ('item_id', second.item_id), 'wrong_objective': ('objective_id', second.objective_id),
                        'wrong_answer_ref': ('answer_ref', second.item_id), 'false_blank': ('outcome', 'no_response'),
                        'blank_rationale': ('rationale', '  ')}[damage]
        grade = grade.model_copy(update={'judgments': (first.model_copy(update={field: value}), second)})
    elif damage.startswith('wrong_evidence') or damage == 'blank_basis':
        field, value = {'wrong_evidence_status': ('status', 'partial'), 'wrong_evidence_attempt': ('attempt_id', 'other'),
                        'wrong_evidence_criteria': ('criterion_refs', ('wrong',)), 'wrong_evidence_count': ('item_count', 5),
                        'wrong_evidence_format': ('formats', ('wrong',)), 'blank_basis': ('basis', ' ')}[damage]
        grade = grade.model_copy(update={'objective_evidence': (first_evidence.model_copy(update={field: value}), second_evidence)})
    elif damage == 'wrong_outcome': grade = grade.model_copy(update={'outcome': 'not_passed'})
    elif damage == 'blank_reason': grade = grade.model_copy(update={'reason': ' '})
    elif damage == 'blank_feedback': grade = grade.model_copy(update={'feedback': ' '})
    elif damage == 'leaked_reference': grade = grade.model_copy(update={'feedback': prepared.snapshot.items[0].reference_solution})
    elif damage == 'leaked_evidence':
        leaked = first_evidence.model_copy(update={'basis': prepared.snapshot.items[0].reference_solution})
        grade = grade.model_copy(update={'objective_evidence': (leaked, second_evidence)})
    assert not valid_grade(attempt, grade)


@pytest.mark.parametrize('field', ['feedback', 'evidence', 'rationale'])
def test_api_rejects_leaking_or_incomplete_grade_without_unlock(tmp_path, field):
    class BadAssessment(WorkbenchAssessment):
        def grade_submission(self, request):
            report = super().grade_submission(request)
            grade = report.output
            if field == 'feedback':
                grade = grade.model_copy(update={'feedback': request.payload.snapshot.items[0].reference_solution})
            elif field == 'evidence':
                first, second = grade.objective_evidence
                first = first.model_copy(update={'basis': request.payload.snapshot.items[0].reference_solution})
                grade = grade.model_copy(update={'objective_evidence': (first, second)})
            else:
                first, second = grade.judgments
                grade = grade.model_copy(update={'judgments': (first.model_copy(update={'rationale': ' '}), second)})
            return report.model_copy(update={'output': grade})
    app = create_learner_app(OrchestratorDatabase(tmp_path / 'bad.sqlite'), {'learner': 'test-password'},
                             WorkbenchPlanner(), WorkbenchTutor(), BadAssessment())
    with TestClient(app) as learner:
        assert learner.post('/auth/session', json={'username': 'learner', 'password': 'test-password'}).status_code == 204
        preview = post(learner, '/goal-previews', request_id='preview', goal='Software architecture')
        post(learner, '/curricula', request_id='publish', preview_id=preview['preview_id'])
        state = post(learner, '/curricula/1/courses/interface_contracts/sessions', request_id='open', start_as_planned=True)
        root = '/sessions/' + state['session_id']
        post(learner, root + '/finish-study', request_id='finish', assignment_revision=state['assignment_revision'])
        attempt = post(learner, root + '/assessments', request_id='assessment')
        answers = [{'item_id': item['id'], 'text': 'The caller satisfies the precondition and the interface contract guarantees observable behavior and hides implementation details.', 'working': 'Reasoning.'}
                   for item in attempt['presentation']['items']]
        grade = post(learner, '/attempts/' + attempt['attempt_id'] + '/submission', request_id='submit', answers=answers)
        assert grade['status'] == 'failed' and grade['issue']['code'] == 'invalid_output'
        assert grade['feedback'] is None and not grade['course_complete']
        assert not learner.get('/curricula/1').json()['courses'][1]['available']


@pytest.mark.parametrize('damage', ['wrong_attempt', 'wrong_policy', 'repeated_id', 'repeated_prompt',
                                    'blank_key', 'blank_instruction', 'blank_prompt', 'leak_instructions', 'leak_other_item'])
def test_prepare_validator_rejects_damaged_assessment_stub(damage):
    from app.agents.assessment.schemas import prompt_fingerprint
    from app.orchestrator.assessment_state import valid_preparation
    from tests.test_grounded_assessment import requests
    request, prepared = requests()
    assert valid_preparation(request, prepared)
    first, second = prepared.snapshot.items
    if damage == 'wrong_attempt':
        prepared = prepared.model_copy(update={'snapshot': prepared.snapshot.model_copy(update={'attempt_id': 'other'})})
    elif damage == 'wrong_policy':
        wrong = prepared.snapshot.policy.model_copy(update={'version': 'other'})
        prepared = prepared.model_copy(update={'snapshot': prepared.snapshot.model_copy(update={'policy': wrong})})
    elif damage in ('repeated_id', 'repeated_prompt'):
        field, value = ('item_or_exercise_ids', (first.presentation.id,)) if damage == 'repeated_id' else ('prompt_fingerprints', (prompt_fingerprint(first.presentation.prompt),))
        exclusions = request.payload.exclusions.model_copy(update={field: value})
        request = request.model_copy(update={'payload': request.payload.model_copy(update={'exclusions': exclusions})})
    elif damage == 'blank_key':
        prepared = prepared.model_copy(update={'snapshot': prepared.snapshot.model_copy(update={'items': (first.model_copy(update={'reference_solution': ' '}), second)})})
    elif damage == 'leak_instructions':
        prepared = prepared.model_copy(update={'presentation': prepared.presentation.model_copy(update={'instructions': first.reference_solution})})
    else:
        field, value = {'blank_instruction': ('instructions', ' '), 'blank_prompt': ('prompt', ' '),
                        'leak_other_item': ('instructions', first.reference_solution)}[damage]
        target = second if damage == 'leak_other_item' else first
        altered = target.model_copy(update={'presentation': target.presentation.model_copy(update={field: value})})
        new_items = (first, altered) if target is second else (altered, second)
        prepared = prepared.model_copy(update={'snapshot': prepared.snapshot.model_copy(update={'items': new_items}),
            'presentation': prepared.presentation.model_copy(update={'items': tuple(i.presentation for i in new_items)})})
    assert not valid_preparation(request, prepared)


@pytest.mark.parametrize("damage", ["leaked_reference", "malformed_report"])
def test_api_retries_rejected_preparation_without_presenting_it(tmp_path, damage):
    class FaultyAssessment(WorkbenchAssessment):
        def __init__(self):
            self.requests = []

        def prepare_assessment(self, request):
            self.requests.append(request)
            report = super().prepare_assessment(request)
            if len(self.requests) > 1:
                return report
            if damage == "malformed_report":
                return None
            leaked = report.output.snapshot.items[0].reference_solution
            presentation = report.output.presentation.model_copy(update={'instructions': leaked})
            return report.model_copy(update={'output': report.output.model_copy(update={'presentation': presentation})})
    assessment = FaultyAssessment()
    app = create_learner_app(OrchestratorDatabase(tmp_path / 'leaking.sqlite'), {'learner': 'test-password'},
                             WorkbenchPlanner(), WorkbenchTutor(), assessment)
    with TestClient(app) as learner:
        assert learner.post('/auth/session', json={'username': 'learner', 'password': 'test-password'}).status_code == 204
        preview = post(learner, '/goal-previews', request_id='preview', goal='Software architecture')
        post(learner, '/curricula', request_id='publish', preview_id=preview['preview_id'])
        state = post(learner, '/curricula/1/courses/interface_contracts/sessions', request_id='open', start_as_planned=True)
        root = '/sessions/' + state['session_id']
        post(learner, root + '/finish-study', request_id='finish', assignment_revision=state['assignment_revision'])
        attempt = post(learner, root + '/assessments', request_id='assessment')
        assert attempt['status'] == 'preparing' and attempt['issue']['code'] == 'invalid_output'
        assert attempt['issue']['retryable']
        assert attempt['presentation'] is None
        assert not learner.get('/curricula/1').json()['courses'][1]['available']
        retried = post(learner, f"/attempts/{attempt['attempt_id']}/retry", request_id='retry')
        assert retried['status'] == 'open' and retried['attempt_id'] == attempt['attempt_id']
        assert assessment.requests[0] == assessment.requests[1]


def test_grounding_io_failure_is_retryable_without_exposing_exception():
    from app.agents.assessment.worker import GroundedAssessment
    from tests.test_grounded_assessment import requests, Model
    request, prepared = requests()
    class BrokenLibrary:
        def lookup(self, query): raise OSError('PRIVATE LOCAL PATH')
    model = Model(prepared)
    result = GroundedAssessment(model, BrokenLibrary()).prepare_assessment(request)
    assert result.issue.code == 'grounding_unavailable' and result.issue.retryable
    assert 'PRIVATE LOCAL PATH' not in result.model_dump_json() and not model.inputs


def test_model_unavailable_message_is_not_exposed_in_assessment_issues():
    from app.agents.assessment.schemas import Answer, GradeInput, GradeRequest
    from app.agents.assessment.worker import GroundedAssessment
    from tests.test_grounded_assessment import requests, Library
    request, prepared = requests()
    class Unavailable:
        def generate(self, *args): raise ModelUnavailable('PRIVATE MODEL DETAILS', retryable=True)
    worker = GroundedAssessment(Unavailable(), Library())
    prep = worker.prepare_assessment(request)
    answers = tuple(Answer(item_id=i.presentation.id, text='response') for i in prepared.snapshot.items)
    grade_request = GradeRequest(request_id='grade', action='grade_submission', references=request.references,
                                 payload=GradeInput(snapshot=prepared.snapshot, answers=answers))
    grade = worker.grade_submission(grade_request)
    for result in (prep, grade):
        assert result.issue.retryable and 'PRIVATE MODEL DETAILS' not in result.model_dump_json()


def test_model_gateway_distinguishes_timeout_and_connection_failure(monkeypatch):
    import httpx
    model = ChatCompletionsModel('https://model.example/v1', 'synthetic', 'secret', 1)
    def timeout(*args, **kwargs): raise httpx.ReadTimeout('PRIVATE TIMEOUT')
    monkeypatch.setattr(httpx, 'post', timeout)
    with pytest.raises(TimeoutError): model.generate('instruction', {}, {})
    def unavailable(*args, **kwargs): raise httpx.ConnectError('PRIVATE CONNECTION')
    monkeypatch.setattr(httpx, 'post', unavailable)
    with pytest.raises(ModelUnavailable) as caught: model.generate('instruction', {}, {})
    assert caught.value.retryable and 'PRIVATE CONNECTION' not in str(caught.value)


def test_multiobjective_review_handoff_is_scoped_to_active_objective(tmp_path):
    """Each Tutor turn receives guidance for its active objective only."""
    tutor = RecordingTutor()
    app = create_learner_app(OrchestratorDatabase(tmp_path / 'multi.sqlite'), {'learner': 'test-password'},
                             WorkbenchPlanner(), tutor, RecordingAssessment())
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
        import sqlite3
        from contextlib import closing
        from app.orchestrator.orchestrator import TeachingSession
        with closing(sqlite3.connect(tmp_path / 'multi.sqlite')) as database:
            raw = database.execute('SELECT session_json FROM study_sessions WHERE session_id=?', (state['session_id'],)).fetchone()[0]
        restored = TeachingSession.model_validate_json(raw)
        assert set(restored.remediation_feedback_by_objective) == {'spec_parts', 'abstraction'}
        post(learner, root + '/turns', request_id='review', kind='start')
        remediation = tutor.requests[-1].payload.remediation
        assert tutor.requests[-1].payload.objective.id == 'spec_parts'
        assert remediation.missed_objective_ids == ('spec_parts',)
        assert 'spec_parts' in remediation.feedback and 'abstraction' not in remediation.feedback
        review = learner.get(root).json()
        exercise = review['pending_exercise']
        advanced = post(learner, root + '/advance-objective', request_id='next-review', objective_id='spec_parts',
                        assignment_revision=review['assignment_revision'], set_aside_exercise_id=exercise['id'])
        assert advanced['objective_id'] == 'abstraction'
        post(learner, root + '/turns', request_id='second-review', kind='start')
        second = tutor.requests[-1].payload.remediation
        assert second.missed_objective_ids == ('abstraction',)
        assert 'abstraction' in second.feedback and 'spec_parts' not in second.feedback


def test_legacy_review_without_objective_map_uses_safe_fallback(teaching_session):
    from app.agents.tutor.schemas import LearnerInput, Remediation
    from app.orchestrator.orchestrator import Orchestrator, TeachingSession
    from tests.fakes.turn_store import MemoryTurnStore
    legacy_data = teaching_session.model_dump(mode='json')
    legacy_data.pop('remediation_feedback_by_objective')
    legacy_data['remediation'] = {'missed_objective_ids': ['spec_parts', 'abstraction'],
                                  'feedback': 'Combined old feedback for spec_parts and abstraction.'}
    restored = TeachingSession.model_validate(legacy_data)
    tutor = RecordingTutor()
    service = Orchestrator(MemoryTurnStore('learner-1', restored), tutor)
    result = service.teach_turn('learner-1', 'session-1', 'legacy-review', LearnerInput(kind='start'))
    assert result.output
    remediation = tutor.requests[0].payload.remediation
    assert remediation.missed_objective_ids == ('spec_parts',)
    assert remediation.feedback == 'Review this objective and try a fresh practice task.'
    assert 'abstraction' not in remediation.feedback


@pytest.mark.parametrize('mapped', [True, False])
def test_scoped_review_feedback_does_not_repeat_other_objective_expectations(mapped):
    from app.agents.assessment.schemas import Answer, GradeInput, GradeRequest
    from app.agents.assessment.worker import GroundedAssessment
    from app.orchestrator.assessment import _scoped_review_feedback
    from app.orchestrator.assessment_state import Attempt
    from tests.test_grounded_assessment import requests, Model, Library
    request, prepared = requests()
    answers = tuple(Answer(item_id=item.presentation.id, text='answer', working='explanation') for item in prepared.snapshot.items)
    grade = GroundedAssessment(Model(prepared), Library()).grade_submission(GradeRequest(request_id='grade', action='grade_submission',
        references=request.references, payload=GradeInput(snapshot=prepared.snapshot, answers=answers))).output
    first, second = prepared.snapshot.items
    public = first.presentation.model_copy(update={'success_expectations': ('First objective public expectation.', 'Other objective public expectation.')})
    criterion1 = first.criteria[0].model_copy(update={'public_expectation_indexes': (0,) if mapped else ()})
    criterion2 = second.criteria[0].model_copy(update={'public_expectation_indexes': (1,)})
    shared = first.model_copy(update={'presentation': public, 'criteria': (criterion1, criterion2)})
    prepared = prepared.model_copy(update={'snapshot': prepared.snapshot.model_copy(update={'items': (shared,)}),
        'presentation': prepared.presentation.model_copy(update={'items': (public,)})})
    attempt = Attempt(id='attempt', session_id='s', curriculum_version=1, course_id=prepared.snapshot.course_id,
        scope=prepared.snapshot.scope, status='graded', prepared=prepared)
    feedback = _scoped_review_feedback(attempt, grade, criterion1.objective_id)
    assert 'Other objective public expectation' not in feedback
    assert ('First objective public expectation' in feedback) is mapped


def test_single_objective_review_reuses_only_verified_public_feedback():
    from app.agents.assessment.schemas import Answer, GradeInput, GradeRequest
    from app.agents.assessment.worker import GroundedAssessment
    from app.orchestrator.assessment import _single_objective_public_feedback
    from app.orchestrator.assessment_state import Attempt
    from tests.test_grounded_assessment import requests, Model, Library
    request, prepared = requests()
    first, second = prepared.snapshot.items
    answers = (Answer(item_id=first.presentation.id, text='answer', working='reasoning'),
               Answer(item_id=second.presentation.id, text=''))
    grade = GroundedAssessment(Model(prepared), Library()).grade_submission(GradeRequest(request_id='grade',
        action='grade_submission', references=request.references, payload=GradeInput(snapshot=prepared.snapshot, answers=answers))).output
    attempt = Attempt(id='attempt', session_id='s', curriculum_version=1, course_id=prepared.snapshot.course_id,
                      scope=prepared.snapshot.scope, status='graded', prepared=prepared, answers=answers)
    assert _single_objective_public_feedback(attempt, grade, 'abstraction') == grade.feedback
    untrusted = grade.model_copy(update={'feedback': 'spec_parts: unrelated feedback'})
    scoped = _single_objective_public_feedback(attempt, untrusted, 'abstraction')
    assert 'spec_parts' not in scoped and 'abstraction' in scoped


def test_single_outstanding_objective_does_not_reuse_shared_item_feedback():
    from app.agents.assessment.schemas import Answer, GradeInput, GradeRequest
    from app.agents.assessment.worker import GroundedAssessment
    from app.orchestrator.assessment import _single_objective_public_feedback
    from app.orchestrator.assessment_state import Attempt
    from tests.test_grounded_assessment import requests, Model, Library
    request, prepared = requests()
    first, second = prepared.snapshot.items
    public = first.presentation.model_copy(update={'success_expectations': ('First objective expectation.', 'Second objective expectation.')})
    criteria = (first.criteria[0].model_copy(update={'public_expectation_indexes': (0,)}),
                second.criteria[0].model_copy(update={'public_expectation_indexes': (1,)}))
    item = first.model_copy(update={'presentation': public, 'criteria': criteria})
    snap = prepared.snapshot.model_copy(update={'items': (item,)})
    prepared = prepared.model_copy(update={'snapshot': snap, 'presentation': prepared.presentation.model_copy(update={'items': (public,)})})
    answer = Answer(item_id=public.id, text='')
    grade = GroundedAssessment(Model(prepared), Library()).grade_submission(GradeRequest(request_id='grade', action='grade_submission',
        references=request.references, payload=GradeInput(snapshot=snap, answers=(answer,)))).output
    attempt = Attempt(id='attempt', session_id='s', curriculum_version=1, course_id=snap.course_id, scope=snap.scope,
                      status='graded', prepared=prepared, answers=(answer,))
    scoped = _single_objective_public_feedback(attempt, grade, 'spec_parts')
    assert 'First objective expectation' in scoped and 'Second objective expectation' not in scoped
    assert scoped != grade.feedback
