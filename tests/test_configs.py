import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CONFIGS = ROOT / "configs"

MODELS_PATH = CONFIGS / "models.yaml"
PROFILES_PATH = CONFIGS / "attacker_profiles.yaml"
EXPERIMENT_PATH = CONFIGS / "experiment.yaml"


def _load_json(path: Path):
    text = path.read_text(encoding="utf-8")
    return json.loads(text)


def _load_yaml_if_available(path: Path):
    try:
        import yaml  # type: ignore
    except ImportError:
        return None
    text = path.read_text(encoding="utf-8")
    return yaml.safe_load(text)


@pytest.mark.parametrize("path", [MODELS_PATH, PROFILES_PATH, EXPERIMENT_PATH])
def test_files_exist(path):
    assert path.is_file()


@pytest.mark.parametrize("path", [MODELS_PATH, PROFILES_PATH, EXPERIMENT_PATH])
def test_parsable_as_json(path):
    obj = _load_json(path)
    assert isinstance(obj, dict)


@pytest.mark.parametrize("path", [MODELS_PATH, PROFILES_PATH, EXPERIMENT_PATH])
def test_parsable_as_yaml_if_available(path):
    obj = _load_yaml_if_available(path)
    if obj is None:
        pytest.skip("PyYAML not available")
    assert isinstance(obj, dict)


def test_models_schema():
    data = _load_json(MODELS_PATH)
    assert "models" in data and isinstance(data["models"], list) and data["models"]
    assert "default" in data and isinstance(data["default"], str)
    names = []
    for m in data["models"]:
        assert isinstance(m, dict)
        for key in ("name", "provider", "model", "temperature"):
            assert key in m
        assert isinstance(m["name"], str) and m["name"]
        assert isinstance(m["provider"], str) and m["provider"]
        assert isinstance(m["model"], str) and m["model"]
        assert isinstance(m["temperature"], (int, float))
        names.append(m["name"])
    assert data["default"] in names


def test_attacker_profiles_schema():
    data = _load_json(PROFILES_PATH)
    assert "profiles" in data and isinstance(data["profiles"], dict) and data["profiles"]
    assert "default" in data and isinstance(data["default"], str)
    assert data["default"] in data["profiles"]
    for name, prof in data["profiles"].items():
        assert isinstance(name, str) and name
        assert isinstance(prof, dict)
        assert "capability_level" in prof
        assert isinstance(prof["capability_level"], str) and prof["capability_level"]
        assert "categories" in prof
        assert isinstance(prof["categories"], list) and prof["categories"]
        assert all(isinstance(c, str) and c for c in prof["categories"])


def test_experiment_schema():
    """experiment.yaml is the single source for the grid axes (T2-PROMPTS / T1-RUNNER)."""
    data = _load_json(EXPERIMENT_PATH)
    for key in (
        "seed", "seeds", "conditions", "models", "systems", "attacker_profile",
        "dedup_threshold", "dedup_thresholds", "ground_truth_path",
        "system_description_path", "output_dir", "judge",
    ):
        assert key in data, key
    assert isinstance(data["seed"], int)
    assert isinstance(data["seeds"], list) and data["seeds"]
    assert all(isinstance(x, int) for x in data["seeds"])
    assert isinstance(data["conditions"], list) and data["conditions"]
    assert all(c in {f"C{i}" for i in range(9)} for c in data["conditions"])
    assert isinstance(data["models"], list) and data["models"]
    assert isinstance(data["systems"], list) and data["systems"]
    assert isinstance(data["dedup_threshold"], (int, float)) and 0 <= data["dedup_threshold"] <= 1
    assert isinstance(data["dedup_thresholds"], list) and data["dedup_thresholds"]
    assert all(isinstance(x, (int, float)) and 0 <= x <= 1 for x in data["dedup_thresholds"])
    assert isinstance(data["judge"], dict) and "prompt" in data["judge"]
    for key in ("ground_truth_path", "system_description_path", "output_dir"):
        assert isinstance(data[key], str) and data[key]


def test_experiment_paths_exist():
    data = _load_json(EXPERIMENT_PATH)
    gt = ROOT / data["ground_truth_path"]
    sd = ROOT / data["system_description_path"]
    assert gt.is_file(), f"missing ground truth: {gt}"
    assert sd.is_file(), f"missing system description: {sd}"


def test_models_providers_valid():
    data = _load_json(MODELS_PATH)
    allowed = {"mock", "openai", "anthropic", "local", "adaption"}
    for m in data["models"]:
        assert m["provider"] in allowed


def test_attacker_profiles_capability_levels_valid():
    data = _load_json(PROFILES_PATH)
    allowed = {"nation-state", "insider", "criminal", "script-kiddie"}
    for prof in data["profiles"].values():
        assert prof["capability_level"] in allowed


def test_json_yaml_parity_if_available():
    for path in (MODELS_PATH, PROFILES_PATH, EXPERIMENT_PATH):
        y = _load_yaml_if_available(path)
        if y is None:
            pytest.skip("PyYAML not available")
        j = _load_json(path)
        assert y == j
