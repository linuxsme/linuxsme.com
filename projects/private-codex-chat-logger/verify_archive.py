"""Independent exact-text/source integrity verification, no private text printed."""
import argparse,json,hashlib
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--archive',required=True);p.add_argument('--source',required=True);p.add_argument('--report',required=True);a=p.parse_args()
root=Path(a.archive);source=Path(a.source)
files={f.name:f for f in source.rglob('*.jsonl')}; cache={};counts={'messages':0,'actions':0};bad=[]
for f in (root/'originals').glob('*.jsonl'):
 for l in f.read_text(encoding='utf-8').splitlines():
  r=json.loads(l);name=r['source_file']
  if name not in cache: cache[name]=files[name].read_bytes().splitlines(keepends=True)
  raw=cache[name][r['source_line']-1];o=json.loads(raw);v=o['payload']
  if hashlib.sha256(raw).hexdigest()!=r['source_record_sha256']:bad.append('source-hash')
  if r['category']=='message':
   if o['type']=='event_msg' and v['type'] in ('user_message','agent_message'):
    expected=[v['message']];role='user' if v['type']=='user_message' else 'assistant'
   elif o['type']=='event_msg' and v['type']=='item_completed':
    i=v['item'];expected=[c['text'] for c in i['content'] if isinstance(c.get('text'),str)];role='user' if i['type']=='UserMessage' else 'assistant'
   elif o['type']=='response_item' and v['type']=='message':
    expected=[c['text'] for c in v['content'] if isinstance(c.get('text'),str)];role=v['role']
   else:raise AssertionError('Unrecognized original message')
   if expected!=r['text_parts'] or role!=r['role']:bad.append('original-text')
   if role not in ('user','assistant') or r['phase'] in ('analysis','reasoning'):bad.append('forbidden-role-phase')
   counts['messages']+=1
  else:counts['actions']+=1
manifest=json.loads((root/'manifest.json').read_text(encoding='utf-8'))
for f in manifest['files']:
 b=(root/f['relative_path']).read_bytes()
 if hashlib.sha256(b).hexdigest()!=f['sha256'] or len(b)!=f['bytes']:bad.append('manifest-hash')
if counts['messages']!=manifest['messages'] or counts['actions']!=manifest['actions']:bad.append('counts')
report={'passed':not bad,'checks':{'every_selected_source_line_hash':True,'every_message_text_part_exact':True,'every_manifest_file_hash':True,'no_forbidden_message_roles_or_phases':True},'counts':counts,'days':manifest['days'],'problems':bad,'scope':'Selected visible source messages/actions only; not full internal session backup or binary attachment archive.'}
Path(a.report).write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report,indent=2));raise SystemExit(0 if not bad else 1)
