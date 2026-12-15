import json
from app.agents.assessment.worker import GroundedAssessment
from app.agents.assessment.schemas import Answer, GradeInput, GradeRequest, PrepareInput, PrepareRequest, Scope
from app.contracts.common import References
from app.services.knowledge_service import Material, MaterialResult
from app.orchestrator.assessment_state import POLICY_V1, Attempt, valid_grade, valid_preparation
from .component_fixtures import CONTRACTS
from .fakes.assessment import FixtureAssessment

class Library:
    def lookup(self, query):
        source = next(s for o in CONTRACTS.objectives for s in o.sources if s.source_id in query.source_ids)
        return MaterialResult(status='found', materials=(Material(source=source, permitted_excerpt='Approved material.'),))

class Model:
    def __init__(self, prepared): self.prepared, self.inputs = prepared, []
    def generate(self, instruction, payload, schema):
        self.inputs.append(payload)
        if 'materials' in payload: return self.prepared.model_dump_json()
        return json.dumps({'judgments': [{'criterion_id': x['criterion']['id'], 'objective_id': x['criterion']['objective_id'], 'item_id': x['item']['presentation']['id'], 'answer_ref': x['item']['presentation']['id'], 'outcome': 'partially_met' if x['answer']['text'] == 'answer' and not x['answer']['working'] else 'met', 'rationale': 'Judged against the saved criterion.'} for x in payload['criteria']]})

def requests():
    refs = References(curriculum_version=1, course_id=CONTRACTS.id, attempt_id='attempt')
    request = PrepareRequest(request_id='prepare', action='prepare_assessment', references=refs,
        payload=PrepareInput(scope=Scope(purpose='course_completion', objective_ids=('spec_parts', 'abstraction'), completion_series_id='series'), syllabus=CONTRACTS, policy=POLICY_V1))
    fixture = FixtureAssessment().prepare_assessment(request).output
    items = tuple(item.model_copy(update={'criteria': tuple(c.model_copy(update={'method': 'rubric'}) for c in item.criteria), 'source_references': CONTRACTS.objectives[index].sources, 'permitted_excerpts': ('Approved material.',)}) for index, item in enumerate(fixture.snapshot.items))
    return request, fixture.model_copy(update={'snapshot': fixture.snapshot.model_copy(update={'items': items})})

def test_preparation_and_grading_match_orchestrator_contract():
    request, prepared = requests(); model = Model(prepared); worker = GroundedAssessment(model, Library())
    result = worker.prepare_assessment(request)
    assert result.output and valid_preparation(request, result.output)
    assert result.output.snapshot.instruction_versions == ('grounded-assessment-preparation-v4',)
    snap = result.output.snapshot
    answers = tuple(Answer(item_id=i.presentation.id, text='valid answer', working='reasoning') for i in snap.items)
    grade = worker.grade_submission(GradeRequest(request_id='grade', action='grade_submission', references=request.references, payload=GradeInput(snapshot=snap, answers=answers)))
    attempt = Attempt(id='attempt', session_id='s', curriculum_version=1, course_id=CONTRACTS.id, scope=snap.scope, status='grading', prepared=prepared, answers=answers)
    assert grade.output.outcome == 'passed' and valid_grade(attempt, grade.output)
    assert 'preferences' not in json.dumps(model.inputs[-1])

def test_blank_and_missing_reasoning_are_not_passed():
    request, prepared = requests(); worker = GroundedAssessment(Model(prepared), Library()); snap = prepared.snapshot
    answers = (Answer(item_id=snap.items[0].presentation.id, text=''), Answer(item_id=snap.items[1].presentation.id, text='answer'))
    grade = worker.grade_submission(GradeRequest(request_id='grade', action='grade_submission', references=request.references, payload=GradeInput(snapshot=snap, answers=answers))).output
    assert grade.outcome == 'not_passed'
    assert {j.outcome for j in grade.judgments} == {'no_response', 'partially_met'}

def test_rejects_ungrounded_material_and_malformed_model_output():
    request, prepared = requests()
    class EmptyLibrary:
        def lookup(self, query): return MaterialResult(status='insufficient_coverage')
    class BadModel:
        def generate(self, *args): return '{}'
    assert GroundedAssessment(Model(prepared), EmptyLibrary()).prepare_assessment(request).issue.code == 'target_ungrounded'
    assert GroundedAssessment(BadModel(), Library()).prepare_assessment(request).issue.code == 'invalid_output'

def test_timeout_and_repeated_prompt_return_safe_issues():
    request, prepared = requests()
    class Timeout:
        def generate(self, *args): raise TimeoutError()
    assert GroundedAssessment(Timeout(), Library()).prepare_assessment(request).issue.retryable
    exclusion = request.payload.exclusions.model_copy(update={'prompt_fingerprints': (__import__('app.agents.assessment.schemas', fromlist=['prompt_fingerprint']).prompt_fingerprint(prepared.presentation.items[0].prompt),)})
    changed = request.model_copy(update={'payload': request.payload.model_copy(update={'exclusions': exclusion})})
    assert GroundedAssessment(Model(prepared), Library()).prepare_assessment(changed).issue.code == 'invalid_output'

def test_deterministic_scoring_uses_only_saved_rules():
    request, prepared = requests(); item = prepared.snapshot.items[0]
    criterion = item.criteria[0].model_copy(update={
        'method': 'deterministic', 'reasoning_required': False, 'scoring_rules': ('accepted: correct answer',),
    })
    first = item.model_copy(update={'criteria': (criterion,)})
    second = prepared.snapshot.items[1]
    snap = prepared.snapshot.model_copy(update={'items': (first, second)})
    answers = (Answer(item_id=first.presentation.id, text='  CORRECT   ANSWER '), Answer(item_id=second.presentation.id, text=''))
    model = Model(prepared)
    result = GroundedAssessment(model, Library()).grade_submission(GradeRequest(request_id='grade', action='grade_submission', references=request.references, payload=GradeInput(snapshot=snap, answers=answers)))
    assert result.output is not None and {j.outcome for j in result.output.judgments} == {'met', 'no_response'}
    assert not model.inputs

def test_wrong_attempt_and_unsupported_exclusions_are_rejected():
    request, prepared = requests(); worker = GroundedAssessment(Model(prepared), Library())
    exclusions = request.payload.exclusions.model_copy(update={'scenario_fingerprints': ('hash',)})
    request2 = request.model_copy(update={'payload': request.payload.model_copy(update={'exclusions': exclusions})})
    assert worker.prepare_assessment(request2).issue.code == 'novelty_unmet'
    wrong = request.references.model_copy(update={'attempt_id': 'another'})
    grade = GradeRequest(request_id='grade', action='grade_submission', references=wrong, payload=GradeInput(snapshot=prepared.snapshot, answers=tuple(Answer(item_id=i.presentation.id, text='') for i in prepared.snapshot.items)))
    assert worker.grade_submission(grade).issue.code == 'snapshot_invalid'

def test_orchestrator_persists_real_worker_grade_and_unlocks(tmp_path):
    from app.agents.planner.workbench import WorkbenchPlanner
    from app.db.database import OrchestratorDatabase
    from app.db.repositories import CurriculumRepository
    from app.db.study_repository import StudyRepository
    from app.db.assessment_repository import AssessmentRepository
    from app.orchestrator.workflows import BuildSelection, CurriculumWorkflow
    from app.orchestrator.study import CourseStudy
    from app.orchestrator.assessment import AssessmentWorkflow
    from app.orchestrator.assessment_state import StartSelection
    class DynamicModel(Model):
        def generate(self, instruction, payload, schema):
            if 'materials' not in payload: return super().generate(instruction, payload, schema)
            refs = References.model_validate(payload['references'])
            req = PrepareRequest(request_id='dynamic', action='prepare_assessment', references=refs, payload=PrepareInput(scope=Scope.model_validate(payload['scope']), syllabus=CONTRACTS, policy=POLICY_V1))
            candidate = FixtureAssessment().prepare_assessment(req).output
            items = tuple(i.model_copy(update={'criteria': tuple(c.model_copy(update={'method':'rubric'}) for c in i.criteria), 'source_references': CONTRACTS.objectives[index].sources, 'permitted_excerpts': ('Approved material.',)}) for index, i in enumerate(candidate.snapshot.items))
            return candidate.model_copy(update={'snapshot': candidate.snapshot.model_copy(update={'items':items})}).model_dump_json()
    ops = CurriculumRepository(OrchestratorDatabase(tmp_path / 'study.db'))
    planner = WorkbenchPlanner(); curriculum = CurriculumWorkflow(ops, planner)
    preview = curriculum.preview_goal('a', 'preview', 'Software architecture')
    curriculum.build_curriculum('a', 'publish', BuildSelection(preview_id=preview.preview_id))
    state = CourseStudy(StudyRepository(ops), planner).open_course('a', 'open', 1, CONTRACTS.id)
    workflow = AssessmentWorkflow(AssessmentRepository(ops), GroundedAssessment(DynamicModel(None), Library()))
    workflow.finish_study('a', 'finish', state.context.session_id, state.assignment_revision)
    attempt = workflow.start('a', 'start', state.context.session_id, StartSelection())
    assert attempt.status == 'open'
    answers = tuple(Answer(item_id=i.id, text='answer', working='reason') for i in attempt.prepared.presentation.items)
    grade = workflow.submit('a', 'submit', attempt.id, answers)
    assert grade.course_complete and curriculum.get_curriculum('a').courses[1].available
    assert workflow.submit('a', 'submit', attempt.id, answers) == grade

def test_http_flow_with_grounded_assessment_and_no_private_keys(tmp_path):
    from fastapi.testclient import TestClient
    from app.agents.planner.workbench import WorkbenchPlanner
    from app.agents.tutor.workbench import WorkbenchTutor
    from app.api.learner_app import create_learner_app
    from app.db.database import OrchestratorDatabase
    class DynamicModel(Model):
        def generate(self, instruction, payload, schema):
            if 'materials' not in payload: return super().generate(instruction, payload, schema)
            refs = References.model_validate(payload['references'])
            req = PrepareRequest(request_id='dynamic', action='prepare_assessment', references=refs, payload=PrepareInput(scope=Scope.model_validate(payload['scope']), syllabus=CONTRACTS, policy=POLICY_V1))
            candidate = FixtureAssessment().prepare_assessment(req).output
            items = tuple(i.model_copy(update={'criteria': tuple(c.model_copy(update={'method':'rubric'}) for c in i.criteria), 'source_references': CONTRACTS.objectives[index].sources, 'permitted_excerpts': ('Approved material.',)}) for index, i in enumerate(candidate.snapshot.items))
            return candidate.model_copy(update={'snapshot': candidate.snapshot.model_copy(update={'items':items})}).model_dump_json()
    app = create_learner_app(OrchestratorDatabase(tmp_path / 'api.db'), {'learner': 'secret'}, WorkbenchPlanner(), WorkbenchTutor(), GroundedAssessment(DynamicModel(None), Library()))
    with TestClient(app) as client:
        assert client.post('/auth/session', json={'username':'learner', 'password':'secret'}).status_code == 204
        def post(path, **body):
            response = client.post(path, json=body)
            assert response.status_code == 200, response.text
            return response.json()
        preview = post('/goal-previews', request_id='preview', goal='Software architecture')
        post('/curricula', request_id='publish', preview_id=preview['preview_id'])
        study = post('/curricula/1/courses/interface_contracts/sessions', request_id='open', start_as_planned=True)
        root = '/sessions/' + study['session_id']
        post(root + '/finish-study', request_id='finish', assignment_revision=study['assignment_revision'])
        attempt = post(root + '/assessments', request_id='prepare')
        assert 'reference_solution' not in json.dumps(attempt) and 'scoring_rules' not in json.dumps(attempt)
        answers = [{'item_id':item['id'], 'text':'answer', 'working':'reason'} for item in attempt['presentation']['items']]
        graded = post('/attempts/' + attempt['attempt_id'] + '/submission', request_id='submit', answers=answers)
        assert graded['outcome'] == 'passed' and graded['course_complete']
        assert client.get('/curricula/active').json()['courses'][1]['available']

def test_rejects_fabricated_source_and_answer_disclosure():
    request, prepared = requests()
    item = prepared.snapshot.items[0]
    source = item.source_references[0].model_copy(update={'url':'https://unapproved.invalid'})
    altered = item.model_copy(update={'source_references': (source,)})
    bad = prepared.model_copy(update={'snapshot': prepared.snapshot.model_copy(update={'items': (altered, *prepared.snapshot.items[1:])})})
    assert GroundedAssessment(Model(bad), Library()).prepare_assessment(request).issue.code == 'invalid_output'
    public = item.presentation.model_copy(update={'prompt': item.reference_solution})
    altered = item.model_copy(update={'presentation': public})
    bad = prepared.model_copy(update={'presentation': prepared.presentation.model_copy(update={'items': (public, *prepared.presentation.items[1:])}), 'snapshot': prepared.snapshot.model_copy(update={'items': (altered, *prepared.snapshot.items[1:])})})
    assert GroundedAssessment(Model(bad), Library()).prepare_assessment(request).issue.code == 'invalid_output'

def test_model_transport_does_not_expose_upstream_error(monkeypatch):
    import httpx
    from app.agents.assessment.model import ChatCompletionsModel, ModelUnavailable
    requests_seen = []
    def respond(request):
        requests_seen.append(request)
        return httpx.Response(429, text='private upstream detail')
    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        monkeypatch.setattr(httpx, 'post', client.post)
        try:
            ChatCompletionsModel('http://example.test/v1', 'assessment', 'secret', 2).generate('instructions', {}, {})
        except ModelUnavailable as exc:
            assert exc.retryable and 'private upstream detail' not in str(exc)
        else:
            raise AssertionError('Expected a retryable model error')
    assert requests_seen[0].url.path == '/v1/chat/completions'


def test_rubric_reasoning_in_answer_is_accepted_by_worker_and_orchestrator():
    request, prepared = requests()
    snap = prepared.snapshot
    answers = tuple(Answer(item_id=i.presentation.id, text='A complete answer with the explanation included.', working='') for i in snap.items)
    grade = GroundedAssessment(Model(prepared), Library()).grade_submission(GradeRequest(request_id='grade', action='grade_submission', references=request.references, payload=GradeInput(snapshot=snap, answers=answers)))
    attempt = Attempt(id='attempt', session_id='s', curriculum_version=1, course_id=CONTRACTS.id, scope=snap.scope, status='grading', prepared=prepared, answers=answers)
    assert grade.output.outcome == 'passed' and valid_grade(attempt, grade.output)


def test_preparation_coverage_gap_is_scoped_and_actionable():
    request, _ = requests()
    class GapModel:
        def generate(self, *args):
            return json.dumps({'coverage_gap': 'The source lacks the required detail.', 'objective_ids': ['abstraction']})
    result = GroundedAssessment(GapModel(), Library()).prepare_assessment(request)
    assert result.issue.code == 'target_ungrounded' and result.issue.affected_refs == ('abstraction',)
    class ForeignGap:
        def generate(self, *args):
            return json.dumps({'coverage_gap': 'Outside scope.', 'objective_ids': ['other']})
    assert GroundedAssessment(ForeignGap(), Library()).prepare_assessment(request).issue.code == 'invalid_output'


def test_runtime_reserves_more_than_model_timeout(monkeypatch, tmp_path):
    import app.assessment_runtime as runtime
    material = tmp_path / 'material.json'; material.write_text('{}')
    accounts = tmp_path / 'accounts.json'; accounts.write_text('{"learner": "secret"}')
    for key, value in {'LEARNER_DB':str(tmp_path / 'state.db'), 'LEARNER_ACCOUNTS':str(accounts), 'ASSESSMENT_BASE_URL':'http://localhost:1/v1', 'ASSESSMENT_MODEL':'test', 'ASSESSMENT_API_KEY':'test', 'ASSESSMENT_MATERIALS':str(material), 'ASSESSMENT_TIMEOUT_SECONDS':'150', 'ASSESSMENT_REQUIRE_REVIEWED_MATERIALS':'0'}.items():
        monkeypatch.setenv(key, value)
    captured = {}
    def factory(*args, **kwargs):
        captured.update(kwargs); return 'app'
    monkeypatch.setattr(runtime, 'create_learner_app', factory)
    assert runtime.create_app() == 'app'
    assert captured['worker_lease_seconds'] == 160


def test_invalid_generated_preparation_can_be_retried_without_replacing_attempt(tmp_path):
    from app.agents.planner.workbench import WorkbenchPlanner
    from app.db.database import OrchestratorDatabase
    from app.db.repositories import CurriculumRepository
    from app.db.study_repository import StudyRepository
    from app.db.assessment_repository import AssessmentRepository
    from app.orchestrator.workflows import BuildSelection, CurriculumWorkflow
    from app.orchestrator.study import CourseStudy
    from app.orchestrator.assessment import AssessmentWorkflow
    from app.orchestrator.assessment_state import StartSelection
    class InvalidModel:
        def generate(self, *args): return '{}'
    ops = CurriculumRepository(OrchestratorDatabase(tmp_path / 'retry.db'))
    planner = WorkbenchPlanner(); curriculum = CurriculumWorkflow(ops, planner)
    preview = curriculum.preview_goal('a', 'preview', 'Software architecture')
    curriculum.build_curriculum('a', 'publish', BuildSelection(preview_id=preview.preview_id))
    state = CourseStudy(StudyRepository(ops), planner).open_course('a', 'open', 1, CONTRACTS.id)
    workflow = AssessmentWorkflow(AssessmentRepository(ops), GroundedAssessment(InvalidModel(), Library()))
    workflow.finish_study('a', 'finish', state.context.session_id, state.assignment_revision)
    attempt = workflow.start('a', 'start', state.context.session_id, StartSelection())
    assert attempt.status == 'preparing' and attempt.issue.retryable and attempt.issue.code == 'invalid_output'
    resumed = workflow.retry('a', 'retry', attempt.id)
    assert resumed.id == attempt.id and resumed.status == 'preparing' and resumed.issue.retryable


def test_rejects_close_rewording_of_previously_seen_prompt():
    from app.agents.assessment.worker import too_similar
    request, prepared = requests()
    prompt = prepared.presentation.items[0].prompt
    near = prompt.replace('queue', 'QUEUE').replace('?', ' ?')
    assert too_similar(prompt, near)
    exclusions = request.payload.exclusions.model_copy(update={'prior_prompts': (near,)})
    changed = request.model_copy(update={'payload': request.payload.model_copy(update={'exclusions': exclusions})})
    result = GroundedAssessment(Model(prepared), Library()).prepare_assessment(changed)
    assert result.issue.code == 'invalid_output' and result.issue.retryable
    model = Model(prepared)
    GroundedAssessment(model, Library()).prepare_assessment(changed)
    assert 'prior_prompts' not in model.inputs[0]['exclusions']


def test_feedback_uses_only_public_expectations_not_private_rationale():
    request, prepared = requests()
    first = prepared.snapshot.items[0]
    public = first.presentation.model_copy(update={'success_expectations': ('Explain the caller obligation.',)})
    first = first.model_copy(update={'presentation': public})
    snap = prepared.snapshot.model_copy(update={'items': (first, prepared.snapshot.items[1])})
    answers = (Answer(item_id=public.id, text=''), Answer(item_id=snap.items[1].presentation.id, text='answer', working='reason'))
    grade = GroundedAssessment(Model(prepared), Library()).grade_submission(GradeRequest(request_id='grade', action='grade_submission', references=request.references, payload=GradeInput(snapshot=snap, answers=answers))).output
    assert 'Explain the caller obligation.' in grade.feedback
    assert 'obligation..' not in grade.feedback
    assert first.reference_solution not in grade.feedback
    assert all(rule not in grade.feedback for rule in first.criteria[0].scoring_rules)


def test_malformed_grading_is_retryable():
    request, prepared = requests()
    class BadModel:
        def generate(self, *args): return '{}'
    snap = prepared.snapshot
    answers = tuple(Answer(item_id=item.presentation.id, text='answer', working='reason') for item in snap.items)
    grade = GroundedAssessment(BadModel(), Library()).grade_submission(GradeRequest(request_id='grade', action='grade_submission', references=request.references, payload=GradeInput(snapshot=snap, answers=answers)))
    assert grade.issue.code == 'invalid_output' and grade.issue.retryable


def test_material_file_rejects_missing_excerpt_and_duplicate_sources(tmp_path):
    import pytest
    from app.assessment_runtime import ApprovedMaterials
    from app.services.knowledge_service import Material
    source = CONTRACTS.objectives[0].sources[0]
    path = tmp_path / 'materials.json'
    path.write_text(json.dumps({'objective': [Material(source=source).model_dump(mode='json')]}))
    with pytest.raises(ValueError, match='provenance'):
        ApprovedMaterials(path)
    entry = Material(source=source, permitted_excerpt='Reviewed excerpt.').model_dump(mode='json')
    path.write_text(json.dumps({'objective': [entry, entry]}))
    with pytest.raises(ValueError, match='Duplicate'):
        ApprovedMaterials(path)
    invalid = dict(entry, source=dict(entry['source'], url='https://'))
    path.write_text(json.dumps({'objective': [invalid]}))
    with pytest.raises(ValueError, match='provenance'):
        ApprovedMaterials(path)
    path.write_text(json.dumps({'objective': [entry]}))
    assert ApprovedMaterials(path).materials['objective'][0].source == source


def test_reference_cases_cover_grading_decisions():
    from pathlib import Path
    data = json.loads((Path(__file__).parents[1] / 'validation' / 'assessment_reference_cases.json').read_text())
    assert 'independent subject-matter review required' in data['status']
    assert len({case['id'] for case in data['cases']}) == len(data['cases'])
    assert {case['expected'] for case in data['cases']} == {'met', 'partially_met', 'not_met', 'no_response', 'unscorable'}
    assert any(case['id'] == 'injection' for case in data['cases'])


def test_invalid_grade_remains_retryable_with_frozen_submission(tmp_path):
    from app.agents.assessment.workbench import WorkbenchAssessment
    from app.agents.planner.workbench import WorkbenchPlanner
    from app.db.database import OrchestratorDatabase
    from app.db.repositories import CurriculumRepository
    from app.db.study_repository import StudyRepository
    from app.db.assessment_repository import AssessmentRepository
    from app.orchestrator.workflows import BuildSelection, CurriculumWorkflow
    from app.orchestrator.study import CourseStudy
    from app.orchestrator.assessment import AssessmentWorkflow
    from app.orchestrator.assessment_state import StartSelection
    class BadModel:
        def __init__(self): self.calls = []
        def generate(self, instruction, payload, schema):
            self.calls.append(payload)
            return '{}'
    class Engine(WorkbenchAssessment):
        def prepare_assessment(self, request):
            result = super().prepare_assessment(request)
            snapshot = result.output.snapshot
            items = tuple(item.model_copy(update={'criteria': tuple(c.model_copy(update={'method': 'rubric'}) for c in item.criteria)}) for item in snapshot.items)
            return result.model_copy(update={'output': result.output.model_copy(update={'snapshot': snapshot.model_copy(update={'items': items})})})
        def grade_submission(self, request):
            return GroundedAssessment(model, None).grade_submission(request)
    model = BadModel()
    ops = CurriculumRepository(OrchestratorDatabase(tmp_path / 'retry-grading.db'))
    planner = WorkbenchPlanner(); curriculum = CurriculumWorkflow(ops, planner)
    preview = curriculum.preview_goal('a', 'preview', 'Software architecture')
    curriculum.build_curriculum('a', 'publish', BuildSelection(preview_id=preview.preview_id))
    state = CourseStudy(StudyRepository(ops), planner).open_course('a', 'open', 1, CONTRACTS.id)
    workflow = AssessmentWorkflow(AssessmentRepository(ops), Engine())
    workflow.finish_study('a', 'finish', state.context.session_id, state.assignment_revision)
    attempt = workflow.start('a', 'start', state.context.session_id, StartSelection())
    answers = tuple(Answer(item_id=item.id, text='response', working='reason') for item in attempt.prepared.presentation.items)
    pending = workflow.submit('a', 'submit', attempt.id, answers)
    assert pending.status == 'grading' and pending.issue.retryable
    retried = workflow.retry('a', 'retry', attempt.id)
    assert retried.status == 'grading' and retried.id == attempt.id
    assert {answer.item_id: answer for answer in retried.answers} == {answer.item_id: answer for answer in answers}
    assert model.calls[0] == model.calls[1]


def test_unavailable_library_is_retryable_and_does_not_call_model():
    request, prepared = requests()
    model = Model(prepared)
    class Unavailable:
        def lookup(self, query): return MaterialResult(status='unavailable')
    result = GroundedAssessment(model, Unavailable()).prepare_assessment(request)
    assert result.issue.code == 'grounding_unavailable' and result.issue.retryable
    assert not model.inputs


def test_freshness_history_budget_fails_closed():
    request, prepared = requests()
    exclusions = request.payload.exclusions.model_copy(update={'prior_prompts': ('x' * 20001,)})
    request = request.model_copy(update={'payload': request.payload.model_copy(update={'exclusions': exclusions})})
    model = Model(prepared)
    result = GroundedAssessment(model, Library()).prepare_assessment(request)
    assert result.issue.code == 'novelty_unmet' and not model.inputs


def test_oversized_prior_prompt_fails_before_model_call():
    request, prepared = requests()
    exclusions = request.payload.exclusions.model_copy(update={'prior_prompts': ('x' * 4001,)})
    request = request.model_copy(update={'payload': request.payload.model_copy(update={'exclusions': exclusions})})
    model = Model(prepared)
    result = GroundedAssessment(model, Library()).prepare_assessment(request)
    assert result.issue.code == 'novelty_unmet' and not model.inputs


def test_feedback_is_specific_to_outcome_and_omits_private_text():
    request, prepared = requests()
    snap = prepared.snapshot
    class OutcomeModel:
        def generate(self, instruction, payload, schema):
            return json.dumps({'judgments': [dict(item_id=x['item']['presentation']['id'],
                criterion_id=x['criterion']['id'], objective_id=x['criterion']['objective_id'],
                answer_ref=x['item']['presentation']['id'], outcome=x['answer']['text'],
                rationale='SECRET PRIVATE RATIONALE') for x in payload['criteria']]})
    worker = GroundedAssessment(OutcomeModel(), Library())
    for outcome, phrase in [('partially_met', 'partially met'), ('not_met', 'did not meet'),
                            ('unscorable', 'could not be assessed')]:
        answers = tuple(Answer(item_id=item.presentation.id, text=outcome) for item in snap.items)
        result = worker.grade_submission(GradeRequest(request_id='grade', action='grade_submission',
            references=request.references, payload=GradeInput(snapshot=snap, answers=answers))).output
        assert phrase in result.feedback
        assert 'SECRET PRIVATE RATIONALE' not in result.feedback
        assert all(item.reference_solution not in result.feedback for item in snap.items)
    answers = tuple(Answer(item_id=item.presentation.id, text='') for item in snap.items)
    result = worker.grade_submission(GradeRequest(request_id='grade', action='grade_submission',
        references=request.references, payload=GradeInput(snapshot=snap, answers=answers))).output
    assert 'No response was submitted' in result.feedback


def test_review_attestation_is_bound_to_file_and_purpose(tmp_path):
    import hashlib
    import pytest
    from app.agents.assessment.review import validate_review
    document = tmp_path / 'data.json'; document.write_text('{"one": 1}')
    manifest = tmp_path / 'review.json'
    record = {'purpose': 'teaching_materials', 'decision': 'approved', 'reviewer': 'Review example',
              'reviewed_on': '2020-01-01', 'notes': 'Checked source and permission',
              'sha256': hashlib.sha256(document.read_bytes()).hexdigest()}
    manifest.write_text(json.dumps(record))
    assert validate_review(document, manifest, 'teaching_materials') == record
    with pytest.raises(ValueError, match='purpose'):
        validate_review(document, manifest, 'reference_cases')
    document.write_text('{"one": 2}')
    with pytest.raises(ValueError, match='current file'):
        validate_review(document, manifest, 'teaching_materials')
    document.write_text('{"one": 1}')
    for field, value in [('reviewer', ' '), ('notes', ''), ('reviewed_on', 'not-a-date'), ('decision', 'pending')]:
        manifest.write_text(json.dumps(dict(record, **{field: value})))
        with pytest.raises(ValueError):
            validate_review(document, manifest, 'teaching_materials')


def test_runtime_can_require_material_review(monkeypatch, tmp_path):
    import pytest
    import app.assessment_runtime as runtime
    material = tmp_path / 'material.json'; material.write_text('{}')
    monkeypatch.setenv('ASSESSMENT_BASE_URL', 'http://localhost:1/v1')
    monkeypatch.setenv('ASSESSMENT_MODEL', 'test')
    monkeypatch.setenv('ASSESSMENT_API_KEY', 'test')
    monkeypatch.setenv('ASSESSMENT_MATERIALS', str(material))
    monkeypatch.setenv('ASSESSMENT_REQUIRE_REVIEWED_MATERIALS', '1')
    monkeypatch.delenv('ASSESSMENT_MATERIALS_REVIEW', raising=False)
    with pytest.raises(ValueError, match='review record'):
        runtime.create_app()


def test_near_duplicate_questions_in_one_batch_are_rejected():
    from app.agents.assessment.schemas import Presentation
    request, prepared = requests()
    first, second = prepared.snapshot.items
    second_public = second.presentation.model_copy(update={'prompt': first.presentation.prompt.upper()})
    second = second.model_copy(update={'presentation': second_public})
    snapshot = prepared.snapshot.model_copy(update={'items': (first, second)})
    presentation = Presentation(instructions=prepared.presentation.instructions,
                                items=tuple(item.presentation for item in snapshot.items))
    duplicated = prepared.model_copy(update={'snapshot': snapshot, 'presentation': presentation})
    result = GroundedAssessment(Model(duplicated), Library()).prepare_assessment(request)
    assert result.issue.code == 'invalid_output' and result.issue.retryable


def test_runtime_enforces_exact_reviewed_material_bytes(monkeypatch, tmp_path):
    import hashlib
    import pytest
    import app.assessment_runtime as runtime
    material = tmp_path / 'material.json'; material.write_text('{}')
    review = tmp_path / 'review.json'
    review.write_text(json.dumps({'purpose': 'teaching_materials', 'decision': 'approved',
        'reviewer': 'Example reviewer', 'reviewed_on': '2020-01-01', 'notes': 'Checked.',
        'sha256': hashlib.sha256(material.read_bytes()).hexdigest()}))
    accounts = tmp_path / 'accounts.json'; accounts.write_text('{}')
    for key, value in {'LEARNER_DB': str(tmp_path / 'state.db'), 'LEARNER_ACCOUNTS': str(accounts),
        'ASSESSMENT_BASE_URL': 'http://localhost:1/v1', 'ASSESSMENT_MODEL': 'test',
        'ASSESSMENT_API_KEY': 'test', 'ASSESSMENT_MATERIALS': str(material),
        'ASSESSMENT_MATERIALS_REVIEW': str(review), 'ASSESSMENT_REQUIRE_REVIEWED_MATERIALS': '1'}.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(runtime, 'create_learner_app', lambda *args, **kwargs: 'app')
    assert runtime.create_app() == 'app'
    material.write_text('{ }')
    with pytest.raises(ValueError, match='current file'):
        runtime.create_app()
    monkeypatch.setenv('ASSESSMENT_REQUIRE_REVIEWED_MATERIALS', 'true')
    with pytest.raises(ValueError, match='must be 0 or 1'):
        runtime.create_app()


def test_freshness_detects_reordered_text_without_rejecting_unrelated_tasks():
    from app.agents.assessment.worker import too_similar
    original = 'Explain the caller obligation and the operation guarantee for a queue.'
    reordered = 'For a queue, explain the operation guarantee and the caller obligation.'
    distinct = 'Describe why hiding internal state makes a software interface easier to change.'
    assert too_similar(original, reordered)
    assert too_similar('Ｆｉｎｄ the average of the values', 'Find the average of the values')
    assert not too_similar(original, distinct)
    # Short generic phrases must not be rejected merely because their words overlap.
    assert not too_similar('A B C D', 'D C B A')


def test_feedback_selects_public_expectations_for_unresolved_criteria():
    request, prepared = requests()
    first, second = prepared.snapshot.items
    public = first.presentation.model_copy(update={'success_expectations': ('Identify the caller duty', 'Explain the operation guarantee')})
    criterion = first.criteria[0]
    met = criterion.model_copy(update={'id': 'met-criterion', 'public_expectation_indexes': (0,)})
    missed = criterion.model_copy(update={'id': 'missed-criterion', 'public_expectation_indexes': (1,)})
    first = first.model_copy(update={'presentation': public, 'criteria': (met, missed)})
    snap = prepared.snapshot.model_copy(update={'items': (first, second)})
    class SelectModel:
        def generate(self, instruction, payload, schema):
            return json.dumps({'judgments': [dict(item_id=x['item']['presentation']['id'],
                criterion_id=x['criterion']['id'], objective_id=x['criterion']['objective_id'],
                answer_ref=x['item']['presentation']['id'], outcome='not_met' if x['criterion']['id'] == 'missed-criterion' else 'met',
                rationale='PRIVATE RATIONALE') for x in payload['criteria']]})
    answers = tuple(Answer(item_id=item.presentation.id, text='response', working='explanation') for item in snap.items)
    result = GroundedAssessment(SelectModel(), Library()).grade_submission(GradeRequest(request_id='grade', action='grade_submission',
        references=request.references, payload=GradeInput(snapshot=snap, answers=answers)))
    assert result.output and 'Explain the operation guarantee' in result.output.feedback
    assert 'Identify the caller duty' not in result.output.feedback
    assert 'PRIVATE RATIONALE' not in result.output.feedback


def test_invalid_or_duplicate_expectation_mapping_is_rejected():
    import pytest
    from pydantic import ValidationError
    from app.agents.assessment.schemas import GradingSnapshot
    _, prepared = requests()
    first = prepared.snapshot.items[0]
    for indexes in [(-1,), (99,), (0, 0)]:
        criterion = first.criteria[0].model_copy(update={'public_expectation_indexes': indexes})
        item = first.model_copy(update={'criteria': (criterion,)})
        data = prepared.snapshot.model_copy(update={'items': (item, prepared.snapshot.items[1])}).model_dump()
        with pytest.raises(ValidationError, match='Invalid public expectation'):
            GradingSnapshot.model_validate(data)


def test_working_only_rubric_response_is_graded_and_accepted():
    request, prepared = requests()
    snapshot = prepared.snapshot
    answers = tuple(Answer(item_id=item.presentation.id, text='', working='A substantive explanation.') for item in snapshot.items)
    class WorkingModel:
        def generate(self, instruction, payload, schema):
            assert all(not entry['answer']['text'] and entry['answer']['working'] for entry in payload['criteria'])
            assert 'working is present' in instruction and 'Never emit no_response' in instruction
            assert 'answer_ref must equal the item_id exactly' in instruction
            return json.dumps({'judgments': [dict(item_id=x['item']['presentation']['id'], criterion_id=x['criterion']['id'],
                objective_id=x['criterion']['objective_id'], answer_ref=x['item']['presentation']['id'],
                outcome='met', rationale='The working explains the requirement.') for x in payload['criteria']]})
    grade = GroundedAssessment(WorkingModel(), Library()).grade_submission(GradeRequest(request_id='grade', action='grade_submission',
        references=request.references, payload=GradeInput(snapshot=snapshot, answers=answers))).output
    attempt = Attempt(id='attempt', session_id='s', curriculum_version=1, course_id=CONTRACTS.id,
        scope=snapshot.scope, status='grading', prepared=prepared, answers=answers)
    assert grade and grade.outcome == 'passed' and valid_grade(attempt, grade)
    assert all(j.outcome == 'met' for j in grade.judgments)


def test_mixed_missing_expectation_mapping_falls_back_without_leaking_rationale():
    request, prepared = requests()
    first, second = prepared.snapshot.items
    public = first.presentation.model_copy(update={'success_expectations': ('Visible one', 'Visible two')})
    criterion = first.criteria[0]
    mapped = criterion.model_copy(update={'id': 'mapped', 'public_expectation_indexes': (0,)})
    unmapped = criterion.model_copy(update={'id': 'unmapped', 'public_expectation_indexes': ()})
    first = first.model_copy(update={'presentation': public, 'criteria': (mapped, unmapped)})
    snapshot = prepared.snapshot.model_copy(update={'items': (first, second)})
    class FailedModel:
        def generate(self, instruction, payload, schema):
            return json.dumps({'judgments': [dict(item_id=x['item']['presentation']['id'], criterion_id=x['criterion']['id'],
                objective_id=x['criterion']['objective_id'], answer_ref=x['item']['presentation']['id'], outcome='not_met',
                rationale='private hidden rationale') for x in payload['criteria']]})
    answers = tuple(Answer(item_id=item.presentation.id, text='response') for item in snapshot.items)
    output = GroundedAssessment(FailedModel(), Library()).grade_submission(GradeRequest(request_id='grade',
        action='grade_submission', references=request.references, payload=GradeInput(snapshot=snapshot, answers=answers))).output
    assert 'Visible one' in output.feedback and 'Visible two' in output.feedback
    assert 'private hidden rationale' not in output.feedback


def test_workbench_working_only_is_not_classified_as_no_response():
    from app.agents.assessment.workbench import WorkbenchAssessment
    request, prepared = requests()
    answers = tuple(Answer(item_id=item.presentation.id, text='', working='Some substantive work') for item in prepared.snapshot.items)
    result = WorkbenchAssessment().grade_submission(GradeRequest(request_id='grade', action='grade_submission',
        references=request.references, payload=GradeInput(snapshot=prepared.snapshot, answers=answers)))
    assert result.output and all(j.outcome != 'no_response' for j in result.output.judgments)


def test_old_snapshot_without_public_expectation_mapping_still_loads():
    from app.agents.assessment.schemas import GradingSnapshot
    _, prepared = requests()
    data = prepared.snapshot.model_dump(mode='json')
    for item in data['items']:
        for criterion in item['criteria']:
            criterion.pop('public_expectation_indexes')
    restored = GradingSnapshot.model_validate(data)
    assert all(not criterion.public_expectation_indexes for item in restored.items for criterion in item.criteria)


def test_reference_evaluation_records_exact_dataset_digest(monkeypatch, tmp_path):
    import hashlib
    import sys
    from pathlib import Path
    from validation import evaluate_assessment
    output = tmp_path / 'report.json'
    monkeypatch.setenv('ASSESSMENT_BASE_URL', 'http://localhost:1/v1')
    monkeypatch.setenv('ASSESSMENT_MODEL', 'synthetic')
    monkeypatch.setenv('ASSESSMENT_API_KEY', 'test')
    monkeypatch.setattr(sys, 'argv', ['evaluate_assessment.py', '--case', 'blank', '--output', str(output)])
    evaluate_assessment.main()
    report = json.loads(output.read_text())
    reference = Path(evaluate_assessment.__file__).with_name('assessment_reference_cases.json')
    assert report['reference_sha256'] == hashlib.sha256(reference.read_bytes()).hexdigest()
    assert report['matched'] == report['total'] == 1


def test_rejects_key_in_top_level_instructions_or_other_question():
    request, prepared = requests()
    key = prepared.snapshot.items[0].reference_solution
    leaked_instructions = prepared.model_copy(update={'presentation': prepared.presentation.model_copy(update={'instructions': key})})
    result = GroundedAssessment(Model(leaked_instructions), Library()).prepare_assessment(request)
    assert result.issue and result.issue.code == 'invalid_output'
    first, second = prepared.snapshot.items
    second_public = second.presentation.model_copy(update={'instructions': key})
    second = second.model_copy(update={'presentation': second_public})
    leaked_item = prepared.model_copy(update={'snapshot': prepared.snapshot.model_copy(update={'items': (first, second)}),
        'presentation': prepared.presentation.model_copy(update={'items': (first.presentation, second_public)})})
    result = GroundedAssessment(Model(leaked_item), Library()).prepare_assessment(request)
    assert result.issue and result.issue.code == 'invalid_output'


def test_coverage_gap_does_not_expose_untrusted_model_text():
    request, _ = requests()
    class GapModel:
        def generate(self, *args):
            return json.dumps({'coverage_gap': 'PRIVATE SOURCE OR INJECTED INSTRUCTION', 'objective_ids': ['abstraction']})
    result = GroundedAssessment(GapModel(), Library()).prepare_assessment(request)
    assert result.issue.code == 'target_ungrounded'
    assert result.issue.affected_refs == ('abstraction',)
    assert 'PRIVATE SOURCE' not in result.model_dump_json()


def test_runtime_requires_review_by_default(monkeypatch, tmp_path):
    import pytest
    import app.assessment_runtime as runtime
    material = tmp_path / 'material.json'; material.write_text('{}')
    for key, value in {'ASSESSMENT_BASE_URL': 'http://localhost:1/v1', 'ASSESSMENT_MODEL': 'test',
        'ASSESSMENT_API_KEY': 'test', 'ASSESSMENT_MATERIALS': str(material)}.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv('ASSESSMENT_REQUIRE_REVIEWED_MATERIALS', raising=False)
    monkeypatch.delenv('ASSESSMENT_MATERIALS_REVIEW', raising=False)
    with pytest.raises(ValueError, match='review record'):
        runtime.create_app()


def test_local_alias_freshness_detects_supported_paraphrase_but_not_different_topic():
    from app.agents.assessment.worker import too_similar
    original = 'Explain what the caller must ensure before invoking the operation.'
    paraphrase = 'Describe the precondition the client is responsible for satisfying before a call.'
    different = 'Describe why queue implementation details may change while promised behavior remains stable.'
    assert too_similar(original, paraphrase)
    assert not too_similar(original, different)
