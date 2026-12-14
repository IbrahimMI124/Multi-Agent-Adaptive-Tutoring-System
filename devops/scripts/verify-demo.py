#!/usr/bin/env python3
"""Check a running demo without changing Kubernetes or retrieving secret values."""
import argparse
import json
import math
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone


def request_json(url, payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as response:
        return json.load(response)


def kubectl(namespace, *args):
    result = subprocess.run(["kubectl", "--request-timeout=5s", "-n", namespace, *args, "-o", "json"],
                            capture_output=True, text=True, timeout=20, check=True)
    return json.loads(result.stdout)


def run(args):
    checks = []
    def check(name, operation):
        try:
            detail = operation()
            checks.append({"name": name, "ok": True, "detail": detail})
        except (OSError, ValueError, KeyError, TypeError, AssertionError,
                subprocess.SubprocessError, urllib.error.URLError, StopIteration) as exc:
            checks.append({"name": name, "ok": False, "detail": str(exc) or type(exc).__name__})

    def api():
        info = request_json(args.gateway.rstrip('/') + '/openapi.json')['info']
        assert info['version'] == args.version, 'Unexpected API version: ' + str(info['version'])
        return {'title': info.get('title'), 'version': info['version']}

    def deployment():
        obj = kubectl(args.namespace, 'get', 'deployment', 'learner-api')
        status, spec = obj['status'], obj['spec']
        generation = obj['metadata']['generation']
        desired = spec.get('replicas', 1)
        assert desired > 0, 'Learner deployment has no replicas'
        assert status.get('observedGeneration', 0) >= generation, 'Deployment generation not observed'
        assert status.get('updatedReplicas', 0) == desired and status.get('availableReplicas', 0) == desired, 'Deployment is not ready'
        containers = spec['template']['spec']['containers']
        image = next(c['image'] for c in containers if c['name'] == 'learner-api')
        assert image == args.image, 'Unexpected deployed image: ' + image
        return {'image': image, 'replicas': desired, 'strategy': spec.get('strategy', {}).get('type')}

    def gateway():
        obj = kubectl(args.namespace, 'get', 'deployment', 'gateway')
        status, spec = obj['status'], obj['spec']
        assert spec.get('replicas', 1) > 0, 'Gateway deployment has no replicas'
        assert status.get('observedGeneration', 0) >= obj['metadata']['generation'], 'Gateway generation not observed'
        assert status.get('availableReplicas', 0) >= spec.get('replicas', 1), 'Gateway replicas not ready'
        return {'available_replicas': status.get('availableReplicas', 0), 'strategy': spec.get('strategy', {}).get('type')}

    def hpa():
        obj = kubectl(args.namespace, 'get', 'hpa', 'gateway')
        conditions = obj.get('status', {}).get('conditions', [])
        assert any(c.get('type') == 'ScalingActive' and c.get('status') == 'True' for c in conditions), 'HPA metrics are not active'
        return {'min': obj['spec'].get('minReplicas', 1), 'max': obj['spec']['maxReplicas'],
                'current_replicas': obj['status'].get('currentReplicas'),
                'current_metrics': obj['status'].get('currentMetrics', [])}

    def dashboard():
        obj = request_json(args.kibana.rstrip('/') + '/api/saved_objects/dashboard/spe-application-logs')
        assert obj.get('id') == 'spe-application-logs', 'Expected dashboard not found'
        return {'id': obj['id'], 'title': obj.get('attributes', {}).get('title')}

    def logs():
        marker = 'speproof' + uuid.uuid4().hex
        result = request_json(args.gateway.rstrip('/') + '/health?' + urllib.parse.urlencode({'proof': marker}))
        assert result.get('status') == 'ok', 'Health request failed'
        query = {'size': 100, 'query': {'match_phrase': {'message': marker}}}
        deadline = time.monotonic() + args.log_wait
        found = set()
        while True:
            try:
                response = request_json(args.elasticsearch.rstrip('/') + '/spe-logs-*/_search', query)
                for hit in response['hits']['hits']:
                    src = hit['_source']
                    path = src.get('log', {}).get('file', {}).get('path', '')
                    message = src.get('message', '')
                    if marker in message:
                        for name in ('gateway', 'learner-api'):
                            if '/' + name + '-' in path:
                                found.add(name)
            except urllib.error.HTTPError as exc:
                if exc.code != 404:
                    raise
            if found == {'gateway', 'learner-api'}:
                return {'marker': marker, 'components': sorted(found)}
            if time.monotonic() >= deadline:
                raise AssertionError('Marker not found in both component log paths; found: ' + ', '.join(sorted(found)))
            time.sleep(min(2, max(0, deadline - time.monotonic())))

    for name, fn in [('api', api), ('learner_deployment', deployment), ('gateway_deployment', gateway),
                     ('gateway_hpa', hpa), ('kibana_dashboard', dashboard), ('request_logs', logs)]:
        check(name, fn)
    return {'checked_at_utc': datetime.now(timezone.utc).isoformat(), 'namespace': args.namespace,
            'checks': checks, 'ok': all(c['ok'] for c in checks),
            'limitations': ['This check does not prove a Jenkins webhook, browser refresh, HPA scale event, live-model workflow, assessment review, or zero-downtime rollout.']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--gateway', default='http://127.0.0.1:18081')
    parser.add_argument('--elasticsearch', default='http://127.0.0.1:19200')
    parser.add_argument('--kibana', default='http://127.0.0.1:15601')
    parser.add_argument('--namespace', default='spe-devops')
    parser.add_argument('--version', required=True)
    parser.add_argument('--image', required=True, help='Exact image reference expected in learner deployment')
    parser.add_argument('--log-wait', type=float, default=90)
    args = parser.parse_args()
    if not math.isfinite(args.log_wait) or not 0 <= args.log_wait <= 600:
        parser.error('--log-wait must be between 0 and 600 seconds')
    report = run(args)
    print(json.dumps(report, indent=2))
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
