# RFC: Smart Resume-to-Job Matching Assistant

Status: Draft, Phase 1

## Context

Employers and fresh graduates distrust black-box scores such as "64% Match" with no explanation. Every score we return must show how it was built and which required skills matched or are missing. The design must handle 50,000 candidates and 5,000 active jobs.

## 1. Two-Stage Architecture Flow

Stage 1 finds 100 likely jobs cheaply. Stage 2 scores those jobs and explains each score.

```
Candidate profile (id, skills, years)
          |
          v
   [ API: validate ] ---> [ Result cache ] --hit--> API response
          |                      ^    
          | miss                 | store
          v                      |
   [ Stage 1: recall ] <--- [ Index snapshot ] <--- Job changes
     skill index + vectors       |
          | top 100 job IDs      |
          v                      |
   [ Stage 2: re-rank ] ---------+
     score, matched, missing
          |
          v
   API response (ranked jobs with explanations)
```

### Stage 1: Recall (under 25 ms)

**Data structures.** A skill inverted index maps each canonical skill ID to the jobs that require or prefer it. A vector matrix holds one normalized embedding per job. Both stay in memory. At 5,000 jobs, exact vector search is fast enough, so we need no approximate index or separate vector database.

**Build and refresh.** At startup we build both from all active jobs. When a job is added, edited or closed, we update its entries and publish a new read-only snapshot within 60 seconds. Requests never see a half-built index. A nightly full rebuild corrects any drift.

**Query.** Candidate skills are mapped to canonical IDs (Section 2) and deduplicated. The candidate embedding is computed from those skills when the profile is saved, not during the request. City and name are left out.

**Selection.** We take up to 80 jobs from the skill index, ranked by required and preferred skill coverage. We fill the rest of the 100 with the nearest vector matches not already chosen. Ties break by job ID. A candidate with no recognized skills gets an empty result and a prompt to add skills.

### Stage 2: Explainable re-rank (under 125 ms)

**Inputs.** Candidate skill IDs and years of experience; each job's required skills, preferred skills and optional minimum years. Minimum years is a new field that the current synthetic data does not have.

| Component | Points | Rule |
|---|---|---|
| Required skills | 70 | 70 x (matched / total required) |
| Preferred skills | 20 | 20 x (matched / total preferred) |
| Experience | 10 | 10 x min(1, candidate years / minimum years) |

If a job does not state preferred skills or minimum years, that component is dropped and the rest is rescaled: score = 100 x points earned / points available, rounded half up. Each response lists the points per component, matched required skills and missing required skills.

**Why deterministic.** The score uses fixed rules and no model call, randomness or clock. The same candidate, job and scorer version always give the same result, so it can be audited and tested. Embedding similarity only helps find jobs; it never changes the score.

### Latency budget

The end-to-end target is 200 ms at p95 on a cache miss. This target and the figures below are design budgets, not measurements.

| Step | Budget |
|---|---|
| Validate request and check cache | 10 ms |
| Load candidate features | 10 ms |
| Stage 1: recall | 25 ms |
| Load job features (in memory) | 5 ms |
| Stage 2: re-rank and explain | 125 ms |
| Build and send response | 10 ms |
| Spare | 15 ms |
| **Total** | **200 ms** |

The result cache is checked before Stage 1, and a hit should return in about 20 ms. Its key is candidate ID, profile version, index version and scorer version, so a change to any of them stops old results being served. Frequent job edits will lower the hit rate, so the uncached path must meet the target on its own.

### Capacity notes

Assume 384-number embeddings at 4 bytes each. Job vectors need about 8 MB and all 50,000 candidate vectors about 77 MB. With 10 skills per job, the index holds about 50,000 entries, only a few MB.

If 10% of candidates are active daily and each makes 5 requests, that is 25,000 requests a day, or about 0.3 per second on average. We plan for a peak of 20 per second. One CPU server should handle this; we run two for availability. Each holds its own index snapshot and they share the result cache. Load tests must confirm these estimates.

## 2. Canonical Skill Taxonomy

Candidates and jobs are compared only by canonical skill ID, never by raw text.

**Naming rule.** Each skill has one lowercase ID based on its official name, with hyphens for spaces and no version number, such as `vue`, `scikit-learn` or `postgresql`. A published ID is never renamed. A reviewer adds a new skill or alias after checking that it does not already exist, and releases a new taxonomy version.

| Raw text | Canonical ID |
|---|---|
| Vue3 / Vue.js | `vue` |
| scikit-learn / sklearn | `scikit-learn` |
| Postgres / PostgreSQL | `postgresql` |
| React / React.js / ReactJS | `react` |
| Node.js / NodeJS | `nodejs` |
| JavaScript / JS | `javascript` |
| Python / Python3 | `python` |
| FastAPI / Fast API | `fastapi` |
| Machine Learning / ML | `machine-learning` |

**Normalization.** Raw text and stored aliases go through the same steps:

1. Lowercase, trim and collapse repeated spaces.
2. Remove spaces and punctuation to form a lookup key. Keep `+` and `#`, so `C`, `C++` and `C#` stay different.
3. If the key has no match, remove a trailing version from the text ("Vue 3", "Python 3.11"), repeat step 2 and look up again. Exact matches come first, so names such as `S3` are not cut.

**Required and preferred.** A job lists each skill under `required` or `preferred`. Required skills feed the 70 point score and preferred skills the 20 point score. Aliases that map to one ID count once. A skill in both lists counts only as required.

**Unknown skills.** Text with no match is stored as `unmapped` with its source and logged for review. It is left out of the index, embedding and score, and the response lists it as not scored. A job needs at least one mapped required skill before it can be matched.

**Storage.** The taxonomy is one versioned file, `src/matcher/taxonomy/skills.json`:

```json
{
  "version": "1.0.0",
  "skills": [
    {"id": "vue", "aliases": ["vue", "vue.js", "vuejs"]},
    {"id": "scikit-learn", "aliases": ["scikit-learn", "sklearn"]},
    {"id": "postgresql", "aliases": ["postgresql", "postgres"]}
  ]
}
```

A new version re-maps stored skills and rebuilds embeddings and the index. This raises the profile and index versions, so old cached results are not reused.

## 3. Explainable API JSON Contract

`POST /v1/matches` returns ranked jobs for one candidate.

```json
{"candidate_id": "C0042", "limit": 1}
```

`candidate_id` (string, required) names a stored profile. `limit` (integer, optional) is the most jobs to return: default 10, minimum 1, maximum 50.

Example response:

```json
{
  "candidate_id": "C0042",
  "model_version": "ranker-v1.0.0",
  "message": null,
  "unscored_skills": ["team player"],
  "matches": [
    {
      "job_id": "J017",
      "score": 62,
      "matched_required": ["python", "postgresql"],
      "missing_required": ["docker"],
      "matched_preferred": ["react"],
      "missing_preferred": ["aws"],
      "score_breakdown": {
        "required": {"points": 47, "max": 70},
        "preferred": {"points": 10, "max": 20},
        "experience": {"points": 5, "max": 10}
      },
      "unscored_skills": [],
      "upskilling_tip": "Learn docker next: this job requires it and it is not on your profile."
    }
  ]
}
```

Here the candidate has 1 year of experience and the job asks for 2.

| Field | Type | Meaning | Can be empty? |
|---|---|---|---|
| `candidate_id` | string | Profile that was matched | No |
| `model_version` | string | Scorer version that produced the scores | No |
| `message` | string or null | Advice when there are no matches, such as "Add skills to your profile." | Null when matches exist |
| `unscored_skills` (top level) | string array | Candidate skill text with no canonical ID | Yes |
| `matches` | object array | Jobs by score, highest first, then job ID | Yes |
| `job_id` | string | The matched job | No |
| `score` | integer, 0 to 100 | Total match score | No; can be 0 |
| `matched_required` | string array | Required skills the candidate has | Yes |
| `missing_required` | string array | Required skills the candidate lacks, in the job's order | Yes |
| `matched_preferred` | string array | Preferred skills the candidate has | Yes |
| `missing_preferred` | string array | Preferred skills the candidate lacks | Yes |
| `score_breakdown` | object | Holds `required`, `preferred` and `experience` | No |
| `points` | integer | Points earned by that component | No; can be 0 |
| `max` | integer | Most that component can earn for this job | No; 0 if not used |
| `unscored_skills` (per match) | string array | Job skill text with no canonical ID | Yes |
| `upskilling_tip` | string or null | Next skill to learn | Null when no required skill is missing |

### Explanation rules

1. `score` always equals the sum of the three `points` values, and the three `max` values add up to 100.
2. If a component is dropped (Section 1), its `points` and `max` are 0 and the others are rescaled.
3. To keep whole numbers, round the score and each `max` total as Section 1 describes, giving leftover units to the largest fractions. Ties go to required, then preferred. `points` never exceeds `max`.
4. All matched and missing skills are canonical IDs from Section 2.
5. `upskilling_tip` uses a fixed template and the first skill in `missing_required`. No model writes it.

### Errors

An unknown candidate returns HTTP 422:

```json
{
  "error": {
    "code": "candidate_not_found",
    "message": "No candidate exists with id C9999."
  }
}
```

`error.code` is a fixed, non-empty string for programs; `error.message` is a non-empty sentence for people. A `limit` outside 1 to 50 returns 422 with code `invalid_request`. A candidate with no mapped skills is not an error: the response is 200 with empty `matches` and a `message`. Jobs with no mapped required skill are never returned.

## 4. Evaluation, Fairness and Fallback

### Chronological split

We split historical applications by application date: the oldest data is for training, the next for validation and the most recent for testing, in a ratio of about 4 months for training, 1 month for validation and 1.6 months for testing. A January to June example is only illustrative. On the synthetic data (July 2026 to January 2027), train on July to October, validate on November and test on December to 19 January, since the data ends on 19 January 2027. It has no decision dates, so until real application dates and decision dates are added, this split can only test the pipeline, not hiring quality. "Train" means tuning weights or fitting a future model; `ranker-v1.0.0` uses fixed rules. We measure whether shortlisted jobs are in the Stage 1 top 100 and how high Stage 2 ranks them.

A random split would mix later applications into training. This is leakage: the model learns from a future it could not know in real use, so test results look better than they are.

**Rule.** Features for an application use only data available before its application date, including the profile and job as they were then. A hiring outcome is used in training only if it was decided before the validation period starts. This needs dated profile and job history and a decision date, which we must start storing.

### Excluded proxy features

| Not used | Reason | Used instead |
|---|---|---|
| Gender | Protected trait, not a job skill | Matched skills |
| Age or birth date | Invites age bias | Years of experience, capped at the job's minimum |
| City or locality | Invites stereotypes about areas and income | Skills and experience |
| University name | Rewards prestige and family background | Skills the candidate has |
| Name or any name-based signal | Can reveal gender, religion or ethnicity | Candidate ID, only to load the profile |

These fields reach neither the embedding nor the score. Before each release, a swap test changes only these fields and requires identical results. A fairness audit also compares average scores and top 10 rates across groups. A group below 80% of the best group's rate is reviewed. Group data is collected with consent, stored apart and never read by the ranker. Experience can still track age, and past shortlisting can carry human bias, so the audit covers both.

### Fallback policy

If the embedding model fails to load or times out, needed vectors may be missing. Stage 1 then takes up to 100 jobs from the skill inverted index only. Vector search that exceeds its time limit, set inside the 25 ms budget, is handled the same way. Stage 2 runs with the same fixed rules.

Every match response adds two top-level fields to the Section 3 contract. `degraded` (boolean, never empty) says whether vector search was skipped. `degraded_reason` (string or null) is null when it was not; otherwise it is `embedding_load_failed`, `embedding_timeout` or `vector_search_timeout`.

```json
{
  "model_version": "ranker-v1.0.0+skills-only",
  "degraded": true,
  "degraded_reason": "embedding_timeout"
}
```

This excerpt omits the other fields. The normal path returns `ranker-v1.0.0`, `false` and `null`. The suffix shows the path taken; the scoring rules are unchanged.

Scores stay fully explainable, with the same breakdown and skill lists. Some jobs found only by vector search may be absent. Each fallback is logged with time, candidate ID, reason and index version, and a rising rate raises an alert. Degraded responses are not cached.

## Consistency notes

Checked and matching: the latency steps in Section 1 add to 200 ms; the Section 3 example scores 46.67 + 10 + 5 = 61.67, shown as 62; its points (47 + 10 + 5) equal `score` and its `max` values add to 100.

No mismatch was edited in Sections 1 to 3. Open items:

1. The Section 3 example and field table do not include `degraded` or `degraded_reason`. Section 4 defines them.
2. Section 3 calls `model_version` the scorer version. Section 4 adds a suffix for the fallback path. The cache key keeps the scorer version `ranker-v1.0.0`.
3. `docker` and `aws` in Section 3 follow the Section 2 naming rule but are not in its alias table. The taxonomy file must include them, along with `sql` and `pytorch` from the synthetic data.
4. The Section 1 cache key has no `limit`. The cache should hold all scored jobs and apply `limit` when reading.
5. Section 3 rule 3 is loosely worded. It means: round `score` half up, make the whole-number `points` add to it and the `max` values add to 100.
6. The synthetic outcomes run from July 2026 to January 2027, so the January to June split cannot run on them. For a pipeline test only, use July to October for training, November for validation, and December to 19 January for testing.
7. Synthetic outcomes are generated from required skill overlap, so results on them say nothing about real hiring quality. They also have no decision date.
