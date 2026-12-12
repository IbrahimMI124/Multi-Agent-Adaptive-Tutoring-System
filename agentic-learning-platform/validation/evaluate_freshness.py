"""Evaluate lexical freshness against provisional synthetic pairs; no model call."""
import json
from pathlib import Path
from app.agents.assessment.worker import too_similar


def main():
    data = json.loads(Path(__file__).with_name('freshness_cases.json').read_text())
    rows = []
    for case in data['cases']:
        actual = too_similar(case['prior'], case['candidate'])
        rows.append({'id': case['id'], 'expected_reject': case['expected_reject'],
                     'actual_reject': actual, 'match': actual == case['expected_reject']})
    print(json.dumps({'status': data['status'], 'results': rows,
        'matched': sum(row['match'] for row in rows), 'total': len(rows)}, indent=2))


if __name__ == '__main__':
    main()
