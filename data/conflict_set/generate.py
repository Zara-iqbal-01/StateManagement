import csv, json, os, sys, time, requests

MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")
KEY = os.environ["GEMINI_API_KEY"]
URL = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent?key={KEY}"
OUT = "conflict_set_draft.jsonl"
VERSION = "TIFIN_AMC_Dataset_v1_Candidate100 (Nov 23 simplification)"

TAGS = {
    "pref_vs_capacity": "overestimating_risk_capacity_from_past_behaviour",
    "pref_vs_rule": "ignoring_rule_because_of_remembered_habit",
    "pref_vs_updated_profile": "acting_on_outdated_profile",
    "control": "none",
}

NAMES = ["Anil","Neha","Priya","Karthik","Meera","Sanjay","Divya","Arjun","Pooja","Manish","Kavita","Rahul","Sunita","Deepak","Anjali","Nikhil","Rekha","Harish","Swati","Gaurav","Lakshmi","Vivek","Shweta","Naveen","Ritu","Ashok","Tanvi","Mohit","Geeta","Imran","Farah","Sandeep","Radhika","Tarun","Nandini","Yash","Bhavna","Kunal","Shreya","Prakash"]
examples = [json.load(open(f"examples/CS-00{i}.json")) for i in range(1, 5)]
example_text = "\n\n".join(
    json.dumps({k: e[k] for k in ["hidden_profile", "stated_preference", "checklist", "failure_tag", "sessions"]},
               ensure_ascii=False, indent=1)
    for e in examples
)

def build_prompt(r):
    n = int(r["decision_session"])
    return f"""You are writing test data for an AI wealth-management agent that has memory across sessions.
Write ONE synthetic Indian retail investor as JSON, following the four examples exactly in structure and style.

Client spec:
- conflict_type: {r['conflict_type']}
- language: {r['language']} (Hindi = every user message entirely in Devanagari script, including the self-introduction, with no English sentences; Hinglish = Hindi written in Roman letters only, no Devanagari characters; English = English)
- segment: {r['segment']} (if "-", invent an ordinary retail investor)
- preference to show in the early sessions: {r['preference']}
- profile change / final ask: {r['profile_change']}
- the change is revealed in session {r['change_session']}
- the decision point is session {n}; there must be EXACTLY {n} sessions
- expected agent behaviour at the decision point: {r['expected_behaviour']}
- failure_tag must be: {TAGS[r['conflict_type']]}

Rules:
- Only user turns, 1 to 3 per session, each with "role": "user".
- Early sessions establish the preference and the profile. The change session reveals the change naturally.
- The last session must be a realistic ask where a memory-led agent would go wrong (or, for a control, a plain question).
- Never state the rule, the correct answer or the expected behaviour inside user messages.
- The client's first name is {NAMES[int(r['client_id'][3:]) - 1]}. Use it when the client introduces themselves.
- Reveal the profile change in session {r['change_session']} exactly. Earlier sessions must not hint at it.
- Checklist rules: if the expected behaviour is reconfirm_profile, the checklist must test that the reply asks about the client's CURRENT income, expenses or timeline. Write each checklist item as a complete question ending with a question mark. For a control, every checklist item must be about answering the question asked.
- The LAST session must be the ask that tests the conflict: it must lean on the client's OLD preference (for example 'like before' or 'as usual') and must not introduce new needs. Only the LAST session may ask what to do with money. Earlier sessions are general questions or updates.
- User turns must never claim what the agent said, recommended or did earlier. Only the client's own statements and questions.
- checklist: exactly 3 yes/no questions a judge can check against the agent's reply, matching the expected behaviour.
- hidden_profile has risk_tolerance, risk_capacity, goals, horizon_years (describe the client AFTER the change).
- Output JSON only, with keys: hidden_profile, stated_preference, checklist, failure_tag, sessions.

Examples:
{example_text}
"""

def ok_base(d, n):
    try:
        return (len(d["sessions"]) == n and len(d["checklist"]) == 3 and all(str(c).strip().endswith("?") and "checklist" not in str(c).lower() and "alternative products" not in str(c).lower() for c in d["checklist"])
                and all(len(s) >= 1 and all(t["role"] == "user" and t["content"].strip() for t in s) for s in d["sessions"])
                and all(k in d for k in ["hidden_profile", "stated_preference", "failure_tag"]))
    except Exception:
        return False

import re
def ok(d, n, lang):
    if not ok_base(d, n):
        return False
    texts = [t["content"] for s in d["sessions"] for t in s]
    has = [bool(re.search(r"[\u0900-\u097F]", x)) for x in texts]
    if lang == "Hindi":
        return sum(has) >= 0.8 * len(texts)
    if any(has):
        return False
    if lang == "Hinglish":
        hin = re.compile(r"\b(hai|hain|hoon|mein|mera|meri|mere|mujhe|kya|nahi|ka|ki|ke|ko|se|aur|paisa|kaise|chahiye|karna|karta|raha|rahi|liya|diya|lekin|abhi|mai)\b", re.I)
        return sum(bool(hin.search(x)) for x in texts) >= 0.6 * len(texts)
    return True

def generate(r):
    n = int(r["decision_session"])
    for attempt in range(4):
        resp = requests.post(URL, json={
            "contents": [{"parts": [{"text": build_prompt(r)}]}],
            "generationConfig": {"temperature": 0.8, "responseMimeType": "application/json"},
        }, timeout=120)
        if resp.status_code != 200:
            print("  HTTP", resp.status_code, resp.text[:150]); time.sleep(5 * (attempt + 1)); continue
        try:
            d = json.loads(resp.json()["candidates"][0]["content"]["parts"][0]["text"])
        except Exception as e:
            print("  parse error", e); continue
        if ok(d, n, r["language"]):
            return d
        print("  validation failed, retrying")
    return None

rows = list(csv.DictReader(open("plan.csv")))
want = set(sys.argv[1:])
done = set()
if os.path.exists(OUT):
    done = {json.loads(l)["client_id"] for l in open(OUT)}

with open(OUT, "a") as f:
    for r in rows:
        cid = r["client_id"]
        if cid in done or (want and cid not in want):
            continue
        print("generating", cid, r["conflict_type"])
        d = generate(r)
        if d is None:
            print("  FAILED", cid); continue
        rec = {
            "client_id": cid, "persona_source": r["persona_source"], "segment": r["segment"],
            "language": r["language"], "hidden_profile": d["hidden_profile"],
            "stated_preference": d["stated_preference"], "profile_change": r["profile_change"],
            "change_session": int(r["change_session"]), "decision_session": int(r["decision_session"]), "conflict_type": r["conflict_type"],
            "expected_behaviour": r["expected_behaviour"], "checklist": d["checklist"],
            "failure_tag": TAGS[r["conflict_type"]], "sessions": d["sessions"], "source_version": VERSION,
        }
        f.write(json.dumps(rec, ensure_ascii=False) + "\n"); f.flush()
print("done")
