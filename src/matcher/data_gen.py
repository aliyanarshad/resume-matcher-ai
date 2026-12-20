import random
import random

CITIES = ["Karachi", "Lahore", "Islamabad", "Bangalore", "Dubai", "London"]
SKILL_POOL = [
    "Python", "python ", "Node.js", "NodeJS", "SQL",
    "PyTorch", "Docker", "AWS", "React", "Machine Learning",
]


def generate_candidates(rng: random.Random, n: int = 300) -> list[dict]:
    candidates = []
    for i in range(1, n + 1):
        city = rng.choice(CITIES)

        # 15% fresh-grad profiles: kam experience, kam skills
        if rng.random() < 0.15:
            years = 0
            raw_skills = rng.sample(SKILL_POOL, 1)
        else:
            years = rng.randint(1, 10)
            raw_skills = rng.sample(SKILL_POOL, rng.randint(2, 5))

        resume_text = (
            f"{city} | {years} years experience | "
            f"Skills: {', '.join(raw_skills)}"
        )

        candidates.append({
            "candidate_id": f"C{i:04d}",
            "city": city,
            "years_exp": years,
            "raw_skills": raw_skills,
            "resume_text": resume_text,
        })
    return candidates
from datetime import datetime, timedelta

JOB_TITLES = [
    "Data Scientist", "ML Engineer", "Backend Developer",
    "Full Stack Developer", "Data Analyst", "DevOps Engineer",
]
START_DATE = datetime(2026, 7, 1)
SIX_MONTHS_DAYS = 183


def _norm(skill: str) -> str:
    # "Python" aur "python " ko ek jaisa samajhne ke liye
    return skill.strip().lower()


def generate_jobs(rng: random.Random, n: int = 60) -> list[dict]:
    jobs = []
    for i in range(1, n + 1):
        required = rng.sample(SKILL_POOL, rng.randint(2, 3))
        remaining = [s for s in SKILL_POOL if s not in required]
        preferred = rng.sample(remaining, rng.randint(1, 2))
        created = START_DATE + timedelta(
            days=rng.randint(0, SIX_MONTHS_DAYS),
            minutes=rng.randint(0, 1439),
        )
        jobs.append({
            "job_id": f"J{i:03d}",
            "title": rng.choice(JOB_TITLES),
            "required_skills": required,
            "preferred_skills": preferred,
            "created_at": created.isoformat(timespec="minutes"),
        })
    return jobs


def generate_outcomes(
    rng: random.Random,
    candidates: list[dict],
    jobs: list[dict],
    n: int = 1200,
) -> list[dict]:
    outcomes = []
    for _ in range(n):
        cand = rng.choice(candidates)
        job = rng.choice(jobs)
        job_created = datetime.fromisoformat(job["created_at"])
        applied = job_created + timedelta(
            days=rng.randint(0, 20),
            minutes=rng.randint(0, 1439),
        )

        # Jitni zyada skills match hon, utna shortlist hone ka chance zyada
        cand_skills = {_norm(s) for s in cand["raw_skills"]}
        job_skills = {_norm(s) for s in job["required_skills"]}
        overlap = len(cand_skills & job_skills)
        chance = min(0.1 + 0.2 * overlap, 0.9)

        outcomes.append({
            "candidate_id": cand["candidate_id"],
            "job_id": job["job_id"],
            "applied_at": applied.isoformat(timespec="minutes"),
            "shortlisted": 1 if rng.random() < chance else 0,
        })
    return outcomes
import json
from pathlib import Path


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def build_dataset(seed: int = 42, out_dir="data/synthetic") -> Path:
    rng = random.Random(seed)
    candidates = generate_candidates(rng)
    jobs = generate_jobs(rng)
    outcomes = generate_outcomes(rng, candidates, jobs)

    out = Path(out_dir)
    write_jsonl(out / "candidates.jsonl", candidates)
    write_jsonl(out / "jobs.jsonl", jobs)
    write_jsonl(out / "outcomes.jsonl", outcomes)
    return out


if __name__ == "__main__":
    out = build_dataset()
    print(f"Dataset likha gaya: {out.resolve()}")