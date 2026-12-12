"""Create disposable configuration for the model-backed Assessment API.

The material is synthetic and unreviewed; this setup is for development only.
"""
import argparse
import json
import os
import secrets
import shlex
from pathlib import Path

from .seed_curriculum import ARCHITECTURE, CONTRACTS


DEMO_EXCERPTS = {
    'spec_parts': 'A caller must satisfy a precondition before using an operation. If it does, the operation must satisfy its postcondition.',
    'abstraction': 'A client may rely on observable guarantees in an interface contract, not unspecified implementation details.',
    'justify_choice': 'Compare alternatives by explaining a quality attribute and the associated trade-offs and costs.',
}


def initialize(directory):
    directory = Path(directory).expanduser().resolve()
    # Never overwrite existing accounts, databases, or operator-provided material.
    directory.mkdir(mode=0o700, parents=False, exist_ok=False)
    materials = {}
    for course in (CONTRACTS, ARCHITECTURE):
        for objective in course.objectives:
            materials[objective.statement] = [{
                'source': objective.sources[0].model_dump(mode='json'),
                'permitted_excerpt': DEMO_EXCERPTS[objective.id],
                'version_fingerprint': 'synthetic-development-example-not-reviewed',
            }]
    accounts = {'demo': secrets.token_urlsafe(24)}
    for name, content in [('accounts.json', accounts), ('materials.json', materials)]:
        path = directory / name
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
            json.dump(content, stream, indent=2)
            stream.write('\n')
    return directory


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', required=True, help='New directory; existing paths are never overwritten')
    args = parser.parse_args()
    directory = initialize(args.directory)
    print('Development-only synthetic materials are not reviewed or approved for real learners.')
    print('Credentials are stored privately in', directory / 'accounts.json')
    print('Set ASSESSMENT_BASE_URL, ASSESSMENT_MODEL, and ASSESSMENT_API_KEY for your model service.')
    print('export ASSESSMENT_REQUIRE_REVIEWED_MATERIALS=0  # synthetic development only')
    for name, filename in [('LEARNER_DB', 'learner.sqlite3'), ('LEARNER_ACCOUNTS', 'accounts.json'), ('ASSESSMENT_MATERIALS', 'materials.json')]:
        print(f'export {name}={shlex.quote(str(directory / filename))}')
    print('PYTHONPATH=backend uvicorn app.assessment_runtime:create_app --factory --host 127.0.0.1 --port 8002')


if __name__ == '__main__':
    main()
