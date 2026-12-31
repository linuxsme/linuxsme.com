import csv, ipaddress, json, sys
from pathlib import Path

def audit_csv(text):
    reader = csv.DictReader(text.splitlines())
    if reader.fieldnames != ['cidr', 'owner']:
        raise ValueError('expected exactly cidr,owner headers')
    rows, errors = [], []
    for line, row in enumerate(reader, 2):
        try:
            if None in row or None in row.values():
                raise ValueError('unexpected field count')
            owner = row['owner'].strip()
            if not owner:
                raise ValueError('owner missing')
            net = ipaddress.ip_network(row['cidr'].strip(), strict=True)
            rows.append({'line':line,'cidr':str(net),'owner':owner,'network':net})
        except ValueError as error:
            errors.append({'line':line,'error':str(error)})
    overlaps = []
    for i, a in enumerate(rows):
        for b in rows[i+1:]:
            if a['network'].version == b['network'].version and a['network'].overlaps(b['network']):
                overlaps.append([a['line'],b['line']])
    return {'rows':[{k:v for k,v in row.items() if k!='network'} for row in rows],
            'errors':errors, 'overlapping_lines':overlaps}

if __name__ == '__main__':
    print(json.dumps(audit_csv(Path(sys.argv[1]).read_text(encoding='utf-8')),indent=2))
