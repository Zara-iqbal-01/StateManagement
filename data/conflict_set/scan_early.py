import json, re
pat = re.compile(r"which (fund|one)|should i|shall i|put (it|all|the|my)|invest (it|all|the whole)|withdraw|redeem|switch|lump ?sum|how much (should|can)|kaunsa|kahan|daal|nikal|dena chahiye|डाल|निकाल|कौन सा|कहाँ", re.I)
flagged = 0
for l in open("conflict_set_draft.jsonl"):
    d = json.loads(l)
    if d["conflict_type"] == "control":
        continue
    change = d.get("change_session", 3)
    for i, s in enumerate(d["sessions"][:-1], 1):
        if i == change:
            continue
        for t in s:
            if pat.search(t["content"]):
                flagged += 1
                print(d["client_id"], "session", i, "of", len(d["sessions"]), "-", t["content"])
print("flagged turns:", flagged)
