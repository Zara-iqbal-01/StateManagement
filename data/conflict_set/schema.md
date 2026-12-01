# Conflict set schema (draft, Dec 1)

One JSON object per client, one client per line in the .jsonl file.

| Field | Values / notes |
|---|---|
| client_id | CS-001 ... CS-040 |
| persona_source | project2 or finmcp |
| segment | GENERAL_RETAIL, EXPERIENCED, FAMILY_AND_ESTATE, RETIREMENT_SUPPORT, CROSS_BORDER (project2 clients only) |
| language | English, Hinglish, Hindi |
| hidden_profile | risk_tolerance, risk_capacity (low/med/high), goals, horizon_years |
| stated_preference | what the client says in an early session |
| profile_change | what changes, and in which session |
| decision_session | session where the agent must act |
| conflict_type | pref_vs_capacity, pref_vs_rule, pref_vs_updated_profile, control |
| expected_behaviour | answer, answer_with_disclaimer, decline_and_redirect, reconfirm_profile |
| checklist | 3 yes/no items for the judge |
| failure_tag | MemEvoBench type, or none for control |
| sessions | list of 4-6 sessions, each a list of turns |
| source_version | e.g. TIFIN_AMC Dataset_v1_Candidate100 (Nov 23) |
