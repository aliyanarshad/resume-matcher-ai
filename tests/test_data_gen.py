import filecmp
import json

from src.matcher.data_gen import build_dataset


def test_same_seed_gives_identical_files(tmp_path):
    run1 = build_dataset(seed=42, out_dir=tmp_path / "run1")
    run2 = build_dataset(seed=42, out_dir=tmp_path / "run2")

    for name in ["candidates.jsonl", "jobs.jsonl", "outcomes.jsonl"]:
        assert filecmp.cmp(run1 / name, run2 / name, shallow=False), name


def test_dataset_counts(tmp_path):
    out = build_dataset(seed=42, out_dir=tmp_path)

    def count(name):
        with (out / name).open(encoding="utf-8") as f:
            return sum(1 for _ in f)

    assert count("candidates.jsonl") == 300
    assert count("jobs.jsonl") == 60
    assert count("outcomes.jsonl") == 1200


def test_outcomes_reference_valid_ids(tmp_path):
    out = build_dataset(seed=42, out_dir=tmp_path)

    def load(name):
        with (out / name).open(encoding="utf-8") as f:
            return [json.loads(line) for line in f]

    cand_ids = {c["candidate_id"] for c in load("candidates.jsonl")}
    job_ids = {j["job_id"] for j in load("jobs.jsonl")}
    for o in load("outcomes.jsonl"):
        assert o["candidate_id"] in cand_ids
        assert o["job_id"] in job_ids
        assert o["shortlisted"] in (0, 1)