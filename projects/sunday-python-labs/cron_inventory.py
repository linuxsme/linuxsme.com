import json, re, sys
from collections import defaultdict
from pathlib import Path

def inventory(text, system=False):
    rows, skipped = [], []
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith('#'):
            continue
        if re.match(r'^[A-Za-z_][A-Za-z0-9_]*\s*=', line):
            skipped.append({'line': number, 'reason': 'environment assignment'})
            continue
        shortcut = line.startswith('@')
        count = (2 if shortcut else 6) if system else (1 if shortcut else 5)
        parts = line.split(None, count)
        if len(parts) != count + 1:
            skipped.append({'line': number, 'reason': 'unsupported or incomplete'})
            continue
        schedule = ' '.join(parts[:1 if shortcut else 5])
        user = parts[count-1] if system else '(owner of input crontab)'
        rows.append({'line': number, 'schedule': schedule, 'user': user,
                     'command': parts[-1]})
    groups = defaultdict(list)
    for row in rows:
        groups[(row['user'], row['command'])].append(row['line'])
    return {'jobs': rows, 'repeated_commands': [v for v in groups.values() if len(v)>1],
            'skipped': skipped}

if __name__ == '__main__':
    print(json.dumps(inventory(Path(sys.argv[1]).read_text(encoding='utf-8'),
                              system='--system' in sys.argv[2:]), indent=2))
