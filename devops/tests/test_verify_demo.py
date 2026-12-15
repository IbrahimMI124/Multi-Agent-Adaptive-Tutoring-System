"""Evidence checks must distinguish an operational demo from partial success."""
import argparse
import importlib.util
from pathlib import Path


spec = importlib.util.spec_from_file_location('verify_demo', Path(__file__).parents[1] / 'scripts/verify-demo.py')
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)
ORIGINAL_REQUEST = verify.request_json


def arguments():
    return argparse.Namespace(gateway='http://gateway', elasticsearch='http://elastic',
        kibana='http://kibana', namespace='demo', version='0.1.3', image='example:123', log_wait=0)


def mock_system(monkeypatch, *, missing_learner_log=False, metrics=True, image='example:123'):
    def kube(namespace, *args):
        assert namespace == 'demo'
        if args[1] == 'hpa':
            return {'spec': {'minReplicas': 2, 'maxReplicas': 5}, 'status': {
                'conditions': [{'type': 'ScalingActive', 'status': 'True' if metrics else 'False'}]}}
        is_api = args[2] == 'learner-api'
        return {'metadata': {'generation': 2}, 'spec': {
            'replicas': 1 if is_api else 2,
            'template': {'spec': {'containers': [{'name': 'learner-api', 'image': image}]}}},
            'status': {'observedGeneration': 2, 'updatedReplicas': 1 if is_api else 2,
                       'availableReplicas': 1 if is_api else 2}}
    def http(url, payload=None):
        if url.endswith('/openapi.json'):
            return {'info': {'title': 'Learner', 'version': '0.1.3'}}
        if '/api/saved_objects/dashboard/' in url:
            return {'id': 'spe-application-logs', 'attributes': {'title': 'SPE logs'}}
        if '/health?' in url:
            return {'status': 'ok'}
        marker = payload['query']['match_phrase']['message']
        components = ['gateway'] if missing_learner_log else ['gateway', 'learner-api']
        return {'hits': {'hits': [{'_source': {'message': 'GET /health?proof=' + marker,
                    'log': {'file': {'path': '/var/log/containers/' + c + '-123.log'}}}}
                    for c in components]}}
    monkeypatch.setattr(verify, 'kubectl', kube)
    monkeypatch.setattr(verify, 'request_json', http)


def test_full_check_reports_both_sources_and_limitations(monkeypatch):
    mock_system(monkeypatch)
    report = verify.run(arguments())
    assert report['ok']
    assert report['checks'][-1]['detail']['components'] == ['gateway', 'learner-api']
    assert 'zero-downtime' in report['limitations'][0]


def test_missing_learner_log_is_failure(monkeypatch):
    mock_system(monkeypatch, missing_learner_log=True)
    report = verify.run(arguments())
    assert not report['ok']
    assert report['checks'][-1]['name'] == 'request_logs'
    assert not report['checks'][-1]['ok']


def test_wrong_image_and_inactive_metrics_are_failures(monkeypatch):
    mock_system(monkeypatch, metrics=False, image='example:old')
    report = verify.run(arguments())
    failures = {c['name'] for c in report['checks'] if not c['ok']}
    assert failures == {'learner_deployment', 'gateway_hpa'}


def test_real_http_preflight_traces_fresh_marker(monkeypatch):
    import json
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    class Handler(BaseHTTPRequestHandler):
        marker = None
        def log_message(self, *args):
            pass
        def reply(self, obj):
            body = json.dumps(obj).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(body)
        def do_GET(self):
            if self.path == '/openapi.json':
                return self.reply({'info': {'title': 'Learner', 'version': '0.1.3'}})
            if self.path.startswith('/health?proof='):
                Handler.marker = self.path.split('proof=', 1)[1]
                return self.reply({'status': 'ok'})
            return self.reply({'id': 'spe-application-logs', 'attributes': {'title': 'SPE'}})
        def do_POST(self):
            query = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            assert query['query']['match_phrase']['message'] == Handler.marker
            self.reply({'hits': {'hits': [{'_source': {'message': Handler.marker,
                'log': {'file': {'path': '/var/log/containers/' + c + '-abc.log'}}}}
                for c in ('gateway', 'learner-api')]}})

    mock_system(monkeypatch)
    # Restore actual HTTP while retaining controlled Kubernetes responses.
    monkeypatch.setattr(verify, 'request_json', ORIGINAL_REQUEST)
    server = HTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        args = arguments()
        args.gateway = args.elasticsearch = args.kibana = 'http://127.0.0.1:' + str(server.server_port)
        assert verify.run(args)['ok']
        assert Handler.marker and Handler.marker.startswith('speproof')
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
