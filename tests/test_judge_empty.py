"""BatchJudge empty/non-parsable handling (D1, point 1b)."""
from src.evaluation.judge import BatchJudge
from src.models.llm_client import LLMClient


class _EmptyClient:
    def __init__(self):
        self.model = "m"
    def complete(self, prompt, max_tokens=1024, temperature=0.0):
        return ""


def test_empty_response_marks_invalid_not_recall_zero():
    client = _EmptyClient()
    judge = BatchJudge(client, judge_model="judge", generator_model="gen", max_tokens=16)
    truth = [{"title": "t", "asset": "a", "category": "c"}]
    preds = [{"title": "p", "asset": "a", "category": "c"}]
    verdicts = judge(preds, truth)
    assert verdicts == {}
    assert judge.empty_responses == 1
    assert judge.parse_failures == 0
    assert judge.calls == 0
    assert judge.empty_responses / (judge.empty_responses + judge.parse_failures + judge.calls) == 1.0


class _BadJsonClient:
    def __init__(self):
        self.model = "m"
    def complete(self, prompt, max_tokens=1024, temperature=0.0):
        return "not json at all"


def test_non_parsable_marks_parse_failure():
    client = _BadJsonClient()
    judge = BatchJudge(client, judge_model="judge", generator_model="gen", max_tokens=16)
    truth = [{"title": "t", "asset": "a", "category": "c"}]
    preds = [{"title": "p", "asset": "a", "category": "c"}]
    verdicts = judge(preds, truth)
    assert verdicts == {}
    assert judge.parse_failures == 1
    assert judge.empty_responses == 0
    assert judge.calls == 0
