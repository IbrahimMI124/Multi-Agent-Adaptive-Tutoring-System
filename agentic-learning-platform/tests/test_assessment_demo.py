"""Exercise the actual model-backed runtime with disposable demo configuration."""
import json
import os
import stat

import pytest
from fastapi.testclient import TestClient

from app.assessment_demo import initialize
from app.assessment_runtime import ApprovedMaterials
from app.seed_curriculum import ARCHITECTURE, CONTRACTS


def test_demo_initialization_is_private_complete_and_does_not_overwrite(tmp_path):
    directory = initialize(tmp_path / 'demo')
    accounts = json.loads((directory / 'accounts.json').read_text())
    assert accounts['demo'] and len(accounts['demo']) >= 24
    assert stat.S_IMODE(os.stat(directory).st_mode) == 0o700
    for name in ('accounts.json', 'materials.json'):
        assert stat.S_IMODE(os.stat(directory / name).st_mode) == 0o600
    original = (directory / 'accounts.json').read_bytes()
    library = ApprovedMaterials(directory / 'materials.json')
    assert set(library.materials) == {o.statement for c in (CONTRACTS, ARCHITECTURE) for o in c.objectives}
    with pytest.raises(FileExistsError):
        initialize(directory)
    assert (directory / 'accounts.json').read_bytes() == original


def test_actual_runtime_factory_sign_in_and_health(monkeypatch, tmp_path):
    from app.assessment_runtime import create_app
    directory = initialize(tmp_path / 'demo')
    accounts = json.loads((directory / 'accounts.json').read_text())
    for key, value in {'LEARNER_DB': str(directory / 'state.sqlite3'), 'LEARNER_ACCOUNTS': str(directory / 'accounts.json'),
        'ASSESSMENT_BASE_URL': 'http://localhost:1/v1', 'ASSESSMENT_MODEL': 'synthetic', 'ASSESSMENT_API_KEY': 'test',
        'ASSESSMENT_MATERIALS': str(directory / 'materials.json')}.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv('ASSESSMENT_REQUIRE_REVIEWED_MATERIALS', '0')
    monkeypatch.delenv('ASSESSMENT_MATERIALS_REVIEW', raising=False)
    with TestClient(create_app()) as client:
        assert client.get('/health').json() == {'status': 'ok'}
        assert client.post('/auth/session', json={'username': 'demo', 'password': accounts['demo']}).status_code == 204
        assert client.post('/goal-previews', json={'request_id':'preview', 'goal':'Software architecture'}).status_code == 200


def test_runtime_factory_full_assessment_and_replay(monkeypatch, tmp_path):
    from app import assessment_runtime
    from app.agents.assessment.schemas import PrepareInput, PrepareRequest, Scope
    from app.contracts.common import References
    from app.orchestrator.assessment_state import POLICY_V1
    from tests.fakes.assessment import FixtureAssessment

    directory = initialize(tmp_path / 'full-demo')
    accounts = json.loads((directory / 'accounts.json').read_text())
    for key, value in {'LEARNER_DB': str(directory / 'state.sqlite3'), 'LEARNER_ACCOUNTS': str(directory / 'accounts.json'),
        'ASSESSMENT_BASE_URL': 'http://localhost:1/v1', 'ASSESSMENT_MODEL': 'synthetic', 'ASSESSMENT_API_KEY': 'test',
        'ASSESSMENT_MATERIALS': str(directory / 'materials.json'), 'ASSESSMENT_REQUIRE_REVIEWED_MATERIALS': '0'}.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv('ASSESSMENT_MATERIALS_REVIEW', raising=False)
    class SyntheticModel:
        def __init__(self, *args): pass
        def generate(self, instruction, payload, schema):
            if 'materials' in payload:
                refs = References.model_validate(payload['references'])
                req = PrepareRequest(request_id='fixture', action='prepare_assessment', references=refs,
                    payload=PrepareInput(scope=Scope.model_validate(payload['scope']), syllabus=CONTRACTS, policy=POLICY_V1))
                result = FixtureAssessment().prepare_assessment(req).output
                items = []
                for item in result.snapshot.items:
                    objective_id = item.criteria[0].objective_id
                    material = payload['materials'][objective_id][0]
                    items.append(item.model_copy(update={'criteria': tuple(c.model_copy(update={'method': 'rubric'}) for c in item.criteria),
                        'source_references': tuple(o.sources[0] for o in CONTRACTS.objectives if o.id == objective_id),
                        'permitted_excerpts': (material['permitted_excerpt'],)}))
                return result.model_copy(update={'snapshot': result.snapshot.model_copy(update={'items': tuple(items)})}).model_dump_json()
            return json.dumps({'judgments': [{'item_id': entry['item']['presentation']['id'],
                'criterion_id': entry['criterion']['id'], 'objective_id': entry['criterion']['objective_id'],
                'answer_ref': entry['item']['presentation']['id'], 'outcome': 'met', 'rationale': 'Synthetic evaluation.'}
                for entry in payload['criteria']]})
    monkeypatch.setattr(assessment_runtime, 'ChatCompletionsModel', SyntheticModel)
    with TestClient(assessment_runtime.create_app()) as client:
        assert client.post('/auth/session', json={'username': 'demo', 'password': accounts['demo']}).status_code == 204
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
        assert attempt['status'] == 'open' and 'reference_solution' not in json.dumps(attempt)
        answers = [{'item_id': item['id'], 'text': 'synthetic response', 'working': 'synthetic reasoning'} for item in attempt['presentation']['items']]
        path = '/attempts/' + attempt['attempt_id'] + '/submission'
        result = post(path, request_id='submit', answers=answers)
        assert result['outcome'] == 'passed' and result['course_complete']
        assert post(path, request_id='submit', answers=answers) == result
        assert client.get('/curricula/1').json()['courses'][1]['available']
