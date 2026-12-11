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
    criterion = item.criteria[0].model_copy(update={'method': 'deterministic', 'scoring_rules': ('accepted: correct answer',)})
    first = item.model_copy(update={'criteria': (criterion,)})
    second = prepared.snapshot.items[1]
    snap = prepared.snapshot.model_copy(update={'items': (first, second)})
    answers = (Answer(item_id=first.presentation.id, text='  CORRECT   ANSWER ', working='explanation'), Answer(item_id=second.presentation.id, text=''))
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
    for key, value in {'LEARNER_DB':str(tmp_path / 'state.db'), 'LEARNER_ACCOUNTS':str(accounts), 'ASSESSMENT_BASE_URL':'http://localhost:1/v1', 'ASSESSMENT_MODEL':'test', 'ASSESSMENT_API_KEY':'test', 'ASSESSMENT_MATERIALS':str(material), 'ASSESSMENT_TIMEOUT_SECONDS':'150'}.items():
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
