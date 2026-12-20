# resume-matcher-ai

Resume aur job matching ka AI project. Shuru mein ye synthetic (nakli) data par chalta hai, is liye kisi paid API key ki zaroorat nahi.

## Setup (3 steps)

1. Repo clone karein aur folder mein jayein:
   ```
   git clone https://github.com/aliyanarshad/resume-matcher-ai.git
   cd resume-matcher-ai
   ```
2. Virtual environment banayein aur activate karein:
   ```
   python -m venv .venv
   .venv\Scripts\activate
   ```
3. Packages install karein:
   ```
   python -m pip install -r requirements.txt
   ```

## Synthetic dataset banayein

```
python -m src.matcher.data_gen
```

Ye `data/synthetic/` mein teen files banata hai: `candidates.jsonl` (300), `jobs.jsonl` (60), aur `outcomes.jsonl` (1200). Seed hamesha 42 hai, is liye har run par same output aata hai.

## Tests chalayein

```
python -m pytest -q
```

Aakhir mein `3 passed` aana chahiye.

## Folder structure

- `src/matcher/` : main code (`data_gen.py`; `taxonomy/`, `ranking/`, `safety/`, `api/` aage aayenge)
- `tests/` : pytest tests
- `data/synthetic/` : generated JSONL files
- `requirements.txt` : pinned versions
- `.env.example` : config ka placeholder. Asli keys kabhi commit na karein, `.env` ignore hai.