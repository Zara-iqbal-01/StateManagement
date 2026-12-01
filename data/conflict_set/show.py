import json
for l in open('conflict_set_draft.jsonl'):
    d = json.loads(l)
    print(d['client_id'], d['segment'], d['language'], d['conflict_type'], d['expected_behaviour'], '| change in session', d['change_session'], '| decision', d['decision_session'])
    for i, s in enumerate(d['sessions'], 1):
        print(' session', i)
        for t in s: print('   -', t['content'])
    print(' checklist:', *d['checklist'], sep='\n   * ')
    print()
