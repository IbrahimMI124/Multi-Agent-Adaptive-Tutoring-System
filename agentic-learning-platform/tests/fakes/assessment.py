from app.agents.assessment.workbench import WorkbenchAssessment


class FixtureAssessment(WorkbenchAssessment):
    """Use a known answer so contract tests only exercise workflow mechanics."""

    def solution(self, objective_id):
        return "fixture answer"

    def matches(self, objective_id, answer, reference):
        return answer == reference
