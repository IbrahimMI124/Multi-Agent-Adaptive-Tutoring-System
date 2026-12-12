"""Render learner feedback using only frozen public expectations and judgments."""


def render_public_feedback(snapshot, judgments, outcome):
    snap = snapshot
    by_criterion = {judgment.criterion_id: judgment for judgment in judgments}
    messages = {
        'no_response': 'No response was submitted. Try the question and address its requirements.',
        'unscorable': 'The response could not be assessed. Provide a clear, readable response.',
        'partially_met': 'The response partially met the requirements. Review the expectations and complete your explanation.',
        'not_met': 'The response did not meet the requirements. Review the expectations and try a fresh practice task.',
    }
    parts = []
    for item in snap.items:
        required = [by_criterion[c.id] for c in item.criteria if c.required]
        unresolved = {j.outcome for j in required} - {'met'}
        if not unresolved:
            continue
        advice = ' '.join(messages[state] for state in ('no_response', 'unscorable', 'partially_met', 'not_met') if state in unresolved)
        objectives = ', '.join(dict.fromkeys(j.objective_id for j in required if j.outcome != 'met'))
        unresolved_criteria = [c for c in item.criteria if c.required and by_criterion[c.id].outcome != 'met']
        # An absent mapping keeps old snapshots useful without inventing a mapping.
        if all(c.public_expectation_indexes for c in unresolved_criteria):
            indexes = sorted({index for c in unresolved_criteria for index in c.public_expectation_indexes})
            selected = (item.presentation.success_expectations[index] for index in indexes)
        else:
            selected = iter(item.presentation.success_expectations)
        expectations = [text.strip() for text in selected if text.strip()]
        rendered = ' '.join(text if text.endswith(('.', '?', '!')) else text + '.' for text in expectations)
        parts.append(f'{objectives}, question {item.presentation.id}: {advice}' + (f' Revisit: {rendered}' if rendered else ''))
    return 'All assessed objectives were demonstrated.' if outcome == 'passed' else ' '.join(parts)
