from app.agents.tutor.schemas import TeachRequest, TeachResult
from app.agents.tutor.workbench import WorkbenchTutor


class FixtureTutor(WorkbenchTutor):
    def __init__(self):
        self.requests: list[TeachRequest] = []

    def teach_turn(self, request: TeachRequest) -> TeachResult:
        self.requests.append(request)
        return super().teach_turn(request)
