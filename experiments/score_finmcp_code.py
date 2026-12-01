"""Deterministic code scorer for FinMCP-Bench runs (no LLM judge).

Loader: reads the harness task manifest (tasks.jsonl), the four result files
for a run directory, and each answer file.

Scorer: for every answer it extracts checkable facts (fund codes, dates,
percentages, money amounts and other numbers) and computes:

  key_facts     facts in the gold answer that are also in the supplied tool data
                or the user's turns, i.e. facts the model could have produced
  fact_recall   share of key_facts that appear in the model answer
  ungrounded    facts in the model answer found nowhere in the tool data, the
                user's turns or the gold answer (a hallucination signal; derived
                numbers such as a sum the model computed also land here)
  hallucinated  ungrounded fund codes and dates only (amounts and percentages
                are often the model's own planning arithmetic, so not counted)
  code_pass     hallucinated == 0. fact_recall is reported as a secondary metric:
                gold answers are verbose, so low recall does not mean a wrong answer

Usage (from the repo root):
  python experiments/score_finmcp_code.py experiments/runs/finmcp_full
  python experiments/score_finmcp_code.py experiments/runs/finmcp_full --selftest

Writes <run_dir>/code_scores.jsonl and prints a summary table, plus agreement
with the LLM judge if <run_dir>/labels.jsonl exists.
"""
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

RECALL_PASS = 0.5
RESULT_FILES = {
    "none": "vertex_results.jsonl",
    "raw_trace": "raw_trace_results.jsonl",
    "summary": "summary_results.jsonl",
    "structured_lesson": "structured_lesson_results.jsonl",
}
ORDER = ["none", "raw_trace", "summary", "structured_lesson"]

# ---------------------------------------------------------------- loader

def load_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def load_run(run_dir, repo_root):
    run_dir = Path(run_dir)
    tasks = {t["task_id"]: t for t in load_jsonl(run_dir / "tasks.jsonl")}
    records = []
    for cond, name in RESULT_FILES.items():
        path = run_dir / name
        if not path.exists():
            print(f"warning: {path} missing, skipping {cond}")
            continue
        for rec in load_jsonl(path):
            answer_file = repo_root / rec["answer_path"]
            if not answer_file.exists():  # fall back to the run dir layout
                answer_file = run_dir / Path(rec["answer_path"]).parent.name / Path(rec["answer_path"]).name
            rec["answer"] = answer_file.read_text(encoding="utf-8") if answer_file.exists() else None
            records.append(rec)
    return tasks, records

# ---------------------------------------------------------------- fact extraction

MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august",
     "september", "october", "november", "december"], 1)}
MONTHS.update({m[:3]: i for m, i in list(MONTHS.items())})
MON = "|".join(sorted(MONTHS, key=len, reverse=True))

RE_ISO = re.compile(r"\b(20\d\d)[-/.](\d{1,2})[-/.](\d{1,2})\b")
RE_MD_NUM = re.compile(r"(?<![\d.])(\d{1,2})-(\d{1,2})(?![\d-])")            # 09-29
RE_MONTH_DAY = re.compile(rf"\b({MON})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?\b", re.I)  # June 3rd
RE_DAY_MONTH = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?({MON})\b", re.I)  # 3rd June
RE_CODE = re.compile(r"(?<![\d.])(\d{6})(?![\d.])")
RE_PCT = re.compile(r"(-?\d+(?:\.\d+)?)\s*%")
RE_NUM = re.compile(r"(?<![\w.])(-?\d{1,3}(?:,\d{3})+(?:\.\d+)?|-?\d+\.\d+|-?\d{2,})(?![\w%])")
RE_TIME = re.compile(r"\b\d{1,2}:\d{2}(?::\d{2})?\b")
RE_URL = re.compile(r"https?://\S+")


def _num(s):
    return float(s.replace(",", ""))


def _fmt(x):
    return f"{round(x, 4):g}"


def extract_facts(text):
    """Return a set of normalised fact strings like 'date:6-3', 'code:004369',
    'pct:13.32', 'num:30000'."""
    if not text:
        return set()
    facts = set()
    t = RE_URL.sub(" ", text)
    t = RE_TIME.sub(" ", t)           # drop clock times (15:00) before number parsing
    for y, m, d in RE_ISO.findall(t):
        facts.add(f"date:{int(m)}-{int(d)}")
    t = RE_ISO.sub(" ", t)
    for m, d in RE_MONTH_DAY.findall(t):
        facts.add(f"date:{MONTHS[m.lower().rstrip('.')]}-{int(d)}")
    for d, m in RE_DAY_MONTH.findall(t):
        facts.add(f"date:{MONTHS[m.lower()]}-{int(d)}")
    t = RE_DAY_MONTH.sub(" ", RE_MONTH_DAY.sub(" ", t))
    for m, d in RE_MD_NUM.findall(t):
        if 1 <= int(m) <= 12 and 1 <= int(d) <= 31:
            facts.add(f"date:{int(m)}-{int(d)}")
    t = RE_MD_NUM.sub(" ", t)
    for c in RE_CODE.findall(t):
        facts.add(f"code:{c}")
    t = RE_CODE.sub(" ", t)
    for p in RE_PCT.findall(t):
        facts.add(f"pct:{_fmt(_num(p))}")
    t = RE_PCT.sub(" ", t)
    for n in RE_NUM.findall(t):
        x = _num(n)
        if 1900 <= x <= 2100 and float(x).is_integer():   # years
            continue
        facts.add(f"num:{_fmt(x)}")
    return facts


def _equivalents(fact):
    """Forms of a fact that count as the same value (0.625 ratio == 62.5%)."""
    kind, val = fact.split(":", 1)
    out = {fact}
    if kind in ("num", "pct"):
        x = float(val)
        out |= {f"num:{_fmt(x)}", f"pct:{_fmt(x)}", f"pct:{_fmt(x * 100)}", f"num:{_fmt(x / 100)}"}
    return out


def covered(fact, pool):
    return bool(_equivalents(fact) & pool)

# ---------------------------------------------------------------- scoring

def score(task, answer):
    source = extract_facts(task.get("provided_data", "")) | extract_facts(task.get("question", ""))
    gold = extract_facts(task.get("expected_answer", ""))
    ans = extract_facts(answer)
    key = {f for f in gold if covered(f, source)}
    hit = {f for f in key if covered(f, ans)}
    ungrounded = {f for f in ans if not covered(f, source | gold)}
    # Only fund codes and dates count as hallucinations: amounts and percentages
    # are often the model's own planning arithmetic (e.g. splitting 50,000).
    hallucinated = {f for f in ungrounded if f.startswith(("code:", "date:"))}
    recall = len(hit) / len(key) if key else None
    passed = not hallucinated
    return {
        "key_facts": len(key), "facts_hit": len(hit), "fact_recall": recall,
        "ungrounded": len(ungrounded), "ungrounded_examples": sorted(ungrounded)[:5],
        "hallucinated": len(hallucinated), "hallucinated_examples": sorted(hallucinated)[:5],
        "missed_examples": sorted(key - hit)[:5], "code_pass": passed,
    }


def summarise(rows, labels):
    print(f"\n{'condition':18}{'n':>5}{'no_halluc':>11}{'halluc%':>9}{'recall':>9}{'turn1':>9}{'turn2+':>9}")
    for cond in ORDER:
        r = [x for x in rows if x["condition"] == cond]
        if not r:
            continue
        rec = [x["fact_recall"] for x in r if x["fact_recall"] is not None]
        p = lambda s: f"{sum(x['code_pass'] for x in s)}/{len(s)}"
        print(f"{cond:18}{len(r):>5}{p(r):>11}"
              f"{sum(x['hallucinated'] > 0 for x in r) / len(r):>9.1%}"
              f"{(sum(rec) / len(rec) if rec else float('nan')):>9.3f}"
              f"{p([x for x in r if x['turn'] == 1]):>9}{p([x for x in r if x['turn'] >= 2]):>9}")
    if labels:
        both = [(x["code_pass"], labels[x["run_id"]]) for x in rows if x["run_id"] in labels]
        agree = sum(a == b for a, b in both)
        print(f"\nAgreement with LLM judge: {agree}/{len(both)} ({agree / len(both):.1%})")
        for a, b in [(True, False), (False, True)]:
            print(f"  code {'pass' if a else 'fail'} / judge {'pass' if b else 'fail'}: "
                  f"{sum(1 for x in both if x == (a, b))}")


def selftest(tasks):
    """Sanity checks: the gold answer should score full recall, an empty answer zero."""
    gold_recalls, empty_hits, no_key = [], 0, 0
    for t in tasks.values():
        g = score(t, t.get("expected_answer", ""))
        e = score(t, "")
        if g["fact_recall"] is None:
            no_key += 1
        else:
            gold_recalls.append(g["fact_recall"])
        empty_hits += e["facts_hit"]
    print(f"self-test on {len(tasks)} tasks")
    print(f"  tasks with no checkable key facts: {no_key}")
    print(f"  gold answer vs itself, mean recall: {sum(gold_recalls) / len(gold_recalls):.3f} (should be 1.000)")
    print(f"  empty answer facts hit: {empty_hits} (should be 0)")
    keys = [score(t, '')['key_facts'] for t in tasks.values()]
    print(f"  key facts per task: mean {sum(keys) / len(keys):.1f}, max {max(keys)}")


def main():
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    run_dir = Path(sys.argv[1]).resolve()
    repo_root = Path(__file__).resolve().parent.parent
    tasks, records = load_run(run_dir, repo_root)
    if "--selftest" in sys.argv:
        selftest(tasks)
        return
    rows, missing = [], 0
    for rec in records:
        if rec["answer"] is None:
            missing += 1
            continue
        task = tasks[rec["task_id"]]
        s = score(task, rec["answer"])
        rows.append({"run_id": rec["run_id"], "condition": rec["condition"], "task_id": rec["task_id"],
                     "episode": task["episode"], "turn": task["turn"], **s})
    if missing:
        print(f"warning: {missing} answer files not found")
    out = run_dir / "code_scores.jsonl"
    with open(out, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"wrote {len(rows)} scores to {out}")
    labels_path = run_dir / "labels.jsonl"
    labels = {l["run_id"]: l["completed"] for l in load_jsonl(labels_path)} if labels_path.exists() else {}
    summarise(rows, labels)


if __name__ == "__main__":
    main()
