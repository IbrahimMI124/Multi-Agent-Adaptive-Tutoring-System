"""Run provisional reference cases against a configured model; no credentials are saved."""
import argparse
import hashlib
import json
import os
from pathlib import Path

from app.agents.assessment.model import ChatCompletionsModel
from app.agents.assessment.review import validate_review
from app.agents.assessment.schemas import (Answer, Criterion, GradeInput, GradeRequest, GradingSnapshot,
    PrivateItem, PublicItem, Scope)
from app.agents.assessment.worker import GroundedAssessment
from app.contracts.common import References
from app.orchestrator.assessment_state import POLICY_V1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--review', help='Require an approved review record for the exact reference file')
    parser.add_argument('--repeats', type=int, default=1)
    parser.add_argument('--timeout', type=float, default=150)
    parser.add_argument('--case', action='append', help='Run only these case IDs; repeat to select more than one')
    parser.add_argument('--output', required=True, help='JSON report path; contains synthetic answers')
    args = parser.parse_args()
    if args.repeats < 1 or args.timeout <= 0:
        parser.error('repeats and timeout must be positive')
    reference_path = Path(__file__).with_name('assessment_reference_cases.json')
    reference_bytes = reference_path.read_bytes()
    if args.review:
        validate_review(reference_bytes, args.review, 'reference_cases')
    data = json.loads(reference_bytes)
    known_ids = {case['id'] for case in data['cases']}
    if args.case and not set(args.case) <= known_ids:
        parser.error('unknown case ID')
    selected = [case for case in data['cases'] if not args.case or case['id'] in args.case]
    item = PublicItem(id='reference-item', prompt=data['prompt'], format='short_answer',
                      instructions='Explain your reasoning.', reasoning_required=True)
    criterion = Criterion(id='reference-criterion', objective_id='reference-objective', method='rubric',
                          required=True, reasoning_required=True, scoring_rules=tuple(data['rules']))
    snapshot = GradingSnapshot(attempt_id='reference-attempt', curriculum_version=1, course_id='reference-course',
        scope=Scope(purpose='targeted_check', objective_ids=('reference-objective',)), policy=POLICY_V1,
        instruction_versions=('reference-v1',), items=(PrivateItem(presentation=item, criteria=(criterion,),
        reference_solution=data['reference_solution']),))
    model = ChatCompletionsModel(os.environ['ASSESSMENT_BASE_URL'], os.environ['ASSESSMENT_MODEL'],
                                 os.environ['ASSESSMENT_API_KEY'], args.timeout)
    worker = GroundedAssessment(model, None)
    refs = References(curriculum_version=1, course_id='reference-course', attempt_id='reference-attempt')
    results = []
    for case in selected:
        for run in range(args.repeats):
            req = GradeRequest(request_id=f"{case['id']}-{run}", action='grade_submission', references=refs,
                payload=GradeInput(snapshot=snapshot, answers=(Answer(item_id=item.id, text=case['text'], working=case['working']),)))
            report = worker.grade_submission(req)
            actual = report.output.judgments[0].outcome if report.output else None
            results.append({'case': case['id'], 'run': run + 1, 'expected': case['expected'], 'actual': actual,
                            'match': actual == case['expected'], 'issue': report.issue.model_dump(mode='json') if report.issue else None})
    output = {'reference_sha256': hashlib.sha256(reference_bytes).hexdigest(), 'model': os.environ['ASSESSMENT_MODEL'], 'reference_status': 'operator-attested review' if args.review else data['status'], 'source': data['source'], 'results': results,
              'matched': sum(row['match'] for row in results), 'total': len(results)}
    Path(args.output).write_text(json.dumps(output, indent=2) + '\n')
    print(f"Matched {output['matched']} of {output['total']} provisional reference judgments.")


if __name__ == '__main__':
    main()
