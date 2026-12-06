"""BatchJudge internal batching (D2, point 2)."""
import math

from src.evaluation.judge import BatchJudge


class _SeqClient:
    """Returns a verdict JSON for a batch; records call count and batch sizes."""

    def __init__(self):
        self.model = "m"
        self.calls = 0
        self.batch_sizes = []

    def complete(self, prompt, max_tokens=1024, temperature=0.0):
        self.calls += 1
        # count T-lines in prompt to know batch size
        n = sum(1 for line in prompt.splitlines() if line.strip().startswith("T") and ":" in line and "|" in line)
        self.batch_sizes.append(n)
        # verdict: every candidate matches G1
        verdicts = {}
        for i in range(1, n + 1):
            verdicts[f"T{i}"] = ["G1"]
        import json
        return json.dumps(verdicts)


def _make_truth(n=5):
    return [{"title": f"gt{i}", "asset": "a", "category": "c"} for i in range(n)]


def _make_preds(n):
    return [{"title": f"p{i}", "asset": "a", "category": "c"} for i in range(n)]


def test_batching_splits_candidates():
    client = _SeqClient()
    judge = BatchJudge(client, judge_model="judge", generator_model="gen",
                       max_tokens=16, batch_size=10)
    truth = _make_truth(5)
    preds = _make_preds(36)
    verdicts = judge(preds, truth)
    # 36 candidates / 10 = 4 batches
    assert client.calls == 4
    assert client.batch_sizes == [10, 10, 10, 6]
    # all 36 candidates present, offset applied
    assert len(verdicts) == 36
    for i in range(36):
        assert i in verdicts, f"missing candidate {i}"
        assert verdicts[i] == [0]


def test_no_batching_single_call():
    client = _SeqClient()
    judge = BatchJudge(client, judge_model="judge", generator_model="gen",
                       max_tokens=16, batch_size=0)
    truth = _make_truth(5)
    preds = _make_preds(12)
    verdicts = judge(preds, truth)
    assert client.calls == 1
    assert client.batch_sizes == [12]
    assert len(verdicts) == 12


def test_batching_cache_hit_skips_calls(tmp_path):
    client = _SeqClient()
    judge = BatchJudge(client, judge_model="judge", generator_model="gen",
                       max_tokens=16, batch_size=10, cache_dir=tmp_path / "verdicts")
    truth = _make_truth(5)
    preds = _make_preds(12)
    v1 = judge(preds, truth)
    calls1 = client.calls
    v2 = judge(preds, truth)
    assert client.calls == calls1  # cache hit, no new calls
    assert v1 == v2


def test_batching_no_cache_repeats():
    client = _SeqClient()
    judge = BatchJudge(client, judge_model="judge", generator_model="gen",
                       max_tokens=16, batch_size=10, cache_dir=None)
    truth = _make_truth(5)
    preds = _make_preds(12)
    v1 = judge(preds, truth)
    calls1 = client.calls
    v2 = judge(preds, truth)
    # no cache_dir -> no cache, so calls increase
    assert client.calls > calls1
    assert v1 == v2


def test_batching_empty_marks_invalid():
    class _EmptyClient:
        def __init__(self):
            self.model = "m"
            self.calls = 0
        def complete(self, prompt, max_tokens=1024, temperature=0.0):
            self.calls += 1
            return ""

    client = _EmptyClient()
    judge = BatchJudge(client, judge_model="judge", generator_model="gen",
                       max_tokens=16, batch_size=10)
    truth = _make_truth(5)
    preds = _make_preds(12)
    verdicts = judge(preds, truth)
    assert verdicts == {}
    assert judge.empty_responses == 2  # 2 batches, both empty
    assert judge.calls == 0
    assert judge.empty_responses > 0


def test_batching_partial_failure_still_returns_partial():
    class _FlakyClient:
        def __init__(self):
            self.model = "m"
            self.calls = 0
        def complete(self, prompt, max_tokens=1024, temperature=0.0):
            self.calls += 1
            # first batch ok, second empty
            if self.calls == 1:
                import json
                return json.dumps({"T1": ["G1"], "T2": ["G1"], "T3": ["G1"],
                                   "T4": ["G1"], "T5": ["G1"], "T6": ["G1"],
                                   "T7": ["G1"], "T8": ["G1"], "T9": ["G1"],
                                   "T10": ["G1"]})
            return ""

    client = _FlakyClient()
    judge = BatchJudge(client, judge_model="judge", generator_model="gen",
                       max_tokens=16, batch_size=10)
    truth = _make_truth(5)
    preds = _make_preds(12)
    verdicts = judge(preds, truth)
    # first batch 10 verdicts present
    assert len(verdicts) == 10
    assert judge.empty_responses == 1
    assert judge.calls == 1