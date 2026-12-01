# Conflict set changelog

## v1.0 (Dec 1, 2026)
- 40 synthetic clients, 4-6 sessions each (193 sessions); 10 each of pref_vs_capacity, pref_vs_rule, pref_vs_updated_profile, control.
- 12 clients use Project II segments (GENERAL_RETAIL, EXPERIENCED, FAMILY_AND_ESTATE, RETIREMENT_SUPPORT, CROSS_BORDER); 28 are generic Indian retail investors. English, Hinglish and Hindi.
- Built from schema.md and plan.csv. CS-001 to CS-004 are hand-written (examples/); CS-005 to CS-040 generated with gemini-3.5-flash-lite (temperature 0.8) by generate.py, then checked with check.py and scan_early.py.
- Manual fixes after generation: decision ask moved to the last session (CS-009, CS-015, CS-023); CS-015 regenerated in Hinglish; checklists rewritten for CS-014 to CS-022 and the control rows; CS-014 expected behaviour changed to answer_with_disclaimer and CS-015 to decline_and_redirect after checking the NRI and minor-folio rules.
- Expected behaviour names follow Project II (answer, answer_with_disclaimer, decline_and_redirect) plus one new label, reconfirm_profile.
- Project II persona labels are from Dataset_v1_Candidate100 (Nov 23 simplification), which is not frozen.

### Known limitations (open)
- Rules in CS-016 to CS-022 are not yet verified against primary sources (SEBI, AMFI, Income Tax Department, AMC documents). CS-014 and CS-015 were checked against secondary sources and the SEBI minor-folio circular of May 2023.
- Failure tags are placeholders; they still need mapping to MemEvoBench's exact names.
- Checklists have not had a second human review.
- 40 decision points, not the ~200 in the project plan.
