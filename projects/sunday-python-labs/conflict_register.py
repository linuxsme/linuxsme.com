def conflict_register(rows, scope, authorized_ids):
    groups = {}
    for row in rows:
        if row['id'] not in authorized_ids or row['scope'] != scope:
            raise ValueError('unauthorized or wrong-scope record')
        key = (row['subject'], row['attribute'])
        groups.setdefault(key, []).append(row)
    conflicts = []
    for (subject, attribute), evidence in sorted(groups.items()):
        if len({row['value'] for row in evidence}) > 1:
            conflicts.append({'subject':subject,'attribute':attribute,
                              'evidence_ids':[row['id'] for row in evidence],
                              'decision':'human review; no automatic winner'})
    return conflicts

if __name__ == '__main__':
    rows=[{'id':'a','scope':'lab','subject':'api','attribute':'port','value':'8000'},
          {'id':'b','scope':'lab','subject':'api','attribute':'port','value':'8080'}]
    print(conflict_register(rows,'lab',{'a','b'}))
