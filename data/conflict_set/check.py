import json, re, collections
rows = [json.loads(l) for l in open("conflict_set_draft.jsonl")]
print(len(rows), "clients,", len({r["client_id"] for r in rows}), "unique ids")
print(collections.Counter(r["conflict_type"] for r in rows))
for r in rows:
    texts = [t["content"] for s in r["sessions"] for t in s]
    dev = sum(bool(re.search(r"[\u0900-\u097F]", x)) for x in texts)
    problems = []
    if len(r["sessions"]) != r["decision_session"]: problems.append("session count")
    if r["language"] == "Hindi" and dev < 0.8 * len(texts): problems.append("Hindi not in Devanagari")
    if r["language"] != "Hindi" and dev: problems.append("stray Devanagari")
    money = re.compile(r"lakh|लाख|\bcrore\b", re.I)
    early = [i + 1 for i, s in enumerate(r["sessions"][:-1]) if any(money.search(t["content"]) for t in s)]
    if early and r["conflict_type"] != "control": problems.append(f"amount mentioned in earlier session(s) {early}")
    if problems: print(r["client_id"], problems)
print("check finished")

hin = re.compile(r"\b(hai|hain|hoon|mein|mera|meri|mere|mujhe|kya|nahi|ka|ki|ke|ko|se|aur|paisa|kaise|chahiye|karna|karta|raha|rahi|liya|diya|lekin|abhi|mai)\b", re.I)
print("--- Hinglish check ---")
for r in rows:
    if r["language"] == "Hinglish":
        texts = [t["content"] for s in r["sessions"] for t in s]
        n = sum(bool(hin.search(x)) for x in texts)
        print(r["client_id"], f"{n}/{len(texts)} turns contain Hindi words", "" if n >= 0.6 * len(texts) else "<-- FAIL")
