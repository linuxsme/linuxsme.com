"""Private VS Code Codex original-text logger: standard library, read-only sources.
Never reads auth/browser files, reasoning/system records or subagent chat.
"""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys

VERSION = '1.0.0'
IST = timezone(timedelta(hours=5, minutes=30), name='IST')
VISIBLE = {None, 'commentary', 'final_answer', 'final'}
TOOLS = {'function_call','function_call_output','custom_tool_call','custom_tool_call_output','web_search_call'}
LEGACY_TOOLS = {'FileChange','WebSearch','CommandExecution','McpToolCall'}

def dumps(v):
    return json.dumps(v, ensure_ascii=False, separators=(',', ':'))

def sha(data):
    return hashlib.sha256(data).hexdigest()

def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_bytes() == data:
        return
    tmp = path.with_name(path.name + '.tmp')
    with tmp.open('wb') as f:
        f.write(data); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, path)

def json_file(path, v):
    write(path, (json.dumps(v, ensure_ascii=False, indent=2)+'\n').encode('utf-8'))

def parts(content):
    text, attachments = [], 0
    for c in content or []:
        if isinstance(c, dict) and isinstance(c.get('text'), str):
            text.append(c['text'])
        else:
            attachments += 1
    return text, attachments

def select(record, session, filename, line, digest):
    outer, p = record.get('type'), record.get('payload')
    if not isinstance(p, dict) or p.get('channel') in {'analysis','reasoning'}:
        return None
    kind = p.get('type')
    role, phase, text, attachments, identity = None, None, [], 0, None
    if outer == 'event_msg' and kind in {'user_message','agent_message'}:
        role = 'user' if kind == 'user_message' else 'assistant'
        phase = p.get('phase')
        if role == 'assistant' and phase not in VISIBLE:
            return None
        if not isinstance(p.get('message'), str):
            return None
        text = [p['message']]
        category, stream = 'message','event'
        payload = {k:p[k] for k in ('type','message','phase','client_id','images','local_images','text_elements','local_audio') if k in p}
        attachments = sum(len(p.get(k) or []) for k in ('images','local_images','local_audio'))
        identity = p.get('client_id') if role == 'user' else None
    elif outer == 'event_msg' and kind == 'item_completed':
        i = p.get('item')
        if not isinstance(i, dict):
            return None
        if i.get('type') in {'UserMessage','AgentMessage'}:
            role = 'user' if i['type'] == 'UserMessage' else 'assistant'
            phase = i.get('phase')
            if role == 'assistant' and phase not in VISIBLE:
                return None
            text, attachments = parts(i.get('content'))
            category, stream, identity = 'message','event',i.get('id')
            payload = {k:i[k] for k in ('type','id','client_id','content','phase') if k in i}
        elif i.get('type') in LEGACY_TOOLS:
            category, stream, identity = 'action','legacy_action',i.get('id')
            payload = {k:v for k,v in i.items() if k != 'internal_chat_message_metadata_passthrough'}
        else:
            return None
    elif outer == 'response_item' and kind == 'message':
        role, phase = p.get('role'),p.get('phase')
        if role not in {'user','assistant'}:
            return None
        if role == 'assistant' and phase not in {'commentary','final_answer','final'}:
            return None  # Fail closed for ambiguous phase-less assistant records.
        text, attachments = parts(p.get('content'))
        category, stream, identity = 'message','response_fallback',p.get('id')
        payload = {k:p[k] for k in ('type','id','role','phase','content') if k in p}
    elif outer == 'response_item' and kind in TOOLS:
        category, stream, identity = 'action','response_action',p.get('id')
        payload = {k:p[k] for k in ('type','id','status','name','arguments','input','call_id','output','action') if k in p}
    else:
        return None
    dt = datetime.fromisoformat(record['timestamp'].replace('Z','+00:00'))
    if dt.tzinfo is None:
        raise ValueError('Source timestamp lacks timezone')
    dt = dt.astimezone(timezone.utc); local = dt.astimezone(IST)
    uid = f'{stream}:{identity}:{sha(dumps(payload).encode("utf-8"))}' if identity else f'line:{line}'
    return {'session_id':session['id'],'source_file':filename,'source_line':line,'source_record_sha256':digest,
            'timestamp_utc':dt.isoformat(),'timestamp_ist':local.isoformat(),'date_ist':local.date().isoformat(),
            'category':category,'stream':stream,'role':role,'phase':phase,'text_parts':text,
            'attachment_count':attachments,'source_payload':payload,'uid':uid}

def connect(path):
    db = sqlite3.connect(path, timeout=30); db.row_factory = sqlite3.Row
    db.executescript('''
    CREATE TABLE IF NOT EXISTS files (path TEXT PRIMARY KEY,session_id TEXT,accepted INTEGER,
        header_sha TEXT,offset INTEGER,line_no INTEGER,anchor_sha TEXT);
    CREATE TABLE IF NOT EXISTS records (source_path TEXT,uid TEXT,session_id TEXT,source_line INTEGER,
        category TEXT,stream TEXT,role TEXT,day TEXT,timestamp_utc TEXT,record_json TEXT,
        PRIMARY KEY(source_path,uid));
    CREATE INDEX IF NOT EXISTS records_day ON records(day,timestamp_utc);
    ''')
    return db

def ingest(db, path, warnings):
    name = str(path)
    saved = db.execute('SELECT * FROM files WHERE path=?',(name,)).fetchone()
    with path.open('rb') as f:
        header = f.readline()
        if not header.endswith(b'\n'):
            warnings.append({'code':'partial_session_header','file':name}); return
        first = json.loads(header.decode('utf-8')); m = first.get('payload') or {}
        if first.get('type') != 'session_meta':
            warnings.append({'code':'unknown_session_header','file':name}); return
        source = m.get('source')
        accepted = source == 'vscode' or (source is None and m.get('originator') == 'codex_vscode')
        if isinstance(source,dict) and 'subagent' in source:
            accepted = False
        sid = m.get('id')
        if not isinstance(sid,str) or not sid or any(c not in '0123456789abcdefABCDEF-' for c in sid):
            warnings.append({'code':'unsupported_session_id','file':name}); return
        size = os.fstat(f.fileno()).st_size
        offset,line = (saved['offset'],saved['line_no']) if saved else (len(header),1)
        if saved and (saved['header_sha'] != sha(header) or size < offset):
            warnings.append({'code':'source_rewritten_or_truncated','file':name,'saved_messages_retained':True}); return
        if not accepted:
            db.execute('INSERT OR IGNORE INTO files VALUES (?,?,?,?,?,?,?)',
                       (name,sid,0,sha(header),len(header),1,sha(header[-512:])))
            return
        if saved:
            f.seek(max(0,offset-512))
            if sha(f.read(min(offset,512))) != saved['anchor_sha']:
                warnings.append({'code':'source_tail_changed','file':name}); return
        f.seek(offset)
        while f.tell() < size:
            start = f.tell(); raw = f.readline()
            if not raw.endswith(b'\n') or f.tell() > size:
                f.seek(start); break
            line += 1
            try:
                item = select(json.loads(raw.decode('utf-8')),m,path.name,line,sha(raw))
            except (ValueError,TypeError,AttributeError,KeyError) as e:
                warnings.append({'code':'invalid_source_record','file':name,'line':line,'error_type':type(e).__name__}); item=None
            if item:
                db.execute('INSERT OR IGNORE INTO records VALUES (?,?,?,?,?,?,?,?,?,?)',
                           (name,item['uid'],sid,line,item['category'],item['stream'],item['role'],
                            item['date_ist'],item['timestamp_utc'],dumps(item)))
        offset = f.tell(); f.seek(max(0,offset-512)); anchor = f.read(min(offset,512))
        db.execute('INSERT OR REPLACE INTO files VALUES (?,?,?,?,?,?,?)',
                   (name,sid,1,sha(header),offset,line,sha(anchor)))
def chosen(db):
    records = [json.loads(row[0]) for row in db.execute('SELECT record_json FROM records ORDER BY timestamp_utc,session_id,source_line')]
    canonical = {(r['session_id'],r['role']) for r in records if r['category']=='message' and r['stream']=='event'}
    return [r for r in records if not(r['stream']=='response_fallback' and (r['session_id'],r['role']) in canonical)]

NOTICE = '''PRIVATE CODEX VS CODE CHAT ARCHIVE
Timezone: IST / UTC+05:30 (Asia/Calcutta).
Original visible text is not rewritten; the logger adds headers and separators.
Only records retained locally by this VS Code installation can be recovered.
System/developer instructions, hidden reasoning and subagent chats are excluded.
Attachment pixels/audio are not copied; metadata is retained where available.
Tool calls/results are in actions/. They are records, not proof of successful
execution. This logger never executes their contents.
Logs can contain sensitive text you originally entered. Do not publish them.
UTF-8 JSONL text_parts preserves exact Unicode/whitespace. originals/ contains
selected source payloads, not full internal rollouts. SQLite retains ingested
messages if an original source subsequently disappears.
'''

def text_record(r):
    phase = f" / {r['phase']}" if r['phase'] else ''
    body = '\n\n--- ORIGINAL TEXT PART ---\n\n'.join(r['text_parts'])
    note = '\n[Attachment metadata recorded; binary not copied.]' if r['attachment_count'] else ''
    return (f"{'='*78}\n[{r['timestamp_ist']}] {r['role'].upper()}{phase}\n"
            f"Session: {r['session_id']} | {r['source_file']} line {r['source_line']} | {r['stream']}\n"
            f"{'-'*78}\n{body}{note}\n\n")

def render(db, output, warnings):
    selected = chosen(db)
    messages = [r for r in selected if r['category']=='message']
    actions = [r for r in selected if r['category']=='action']
    days = sorted({r['date_ist'] for r in selected}); sessions=sorted({r['session_id'] for r in selected}); files=[]
    def save(relative,text):
        p=output/relative; write(p,text.encode('utf-8')); files.append(p)
    save('README.txt',NOTICE); counts=[]
    for day in days:
        m=[r for r in messages if r['date_ist']==day]; a=[r for r in actions if r['date_ist']==day]
        save(f'daily/{day}-conversation.txt',NOTICE+f'\nDAY: {day}\n\n'+''.join(map(text_record,m)))
        save(f'daily/{day}-conversation.jsonl',''.join(dumps(r)+'\n' for r in m))
        save(f'actions/{day}-actions.jsonl',''.join(dumps(r)+'\n' for r in a))
        counts.append({'date_ist':day,'user':sum(r['role']=='user' for r in m),
                       'assistant':sum(r['role']=='assistant' for r in m),'tool_records':len(a)})
    for sid in sessions:
        save(f'originals/{sid}-visible-records.jsonl',''.join(dumps(r)+'\n' for r in selected if r['session_id']==sid))
    save('all-conversations.txt',NOTICE+'\n'+''.join(map(text_record,messages)))
    for sid in sorted({r['session_id'] for r in messages if r['stream']=='response_fallback'}):
        warnings.append({'code':'response_only_session_fallback','session':sid,
                         'note':'Visible events absent; fallback may include replayed context.'})
    manifest={'version':VERSION,'sessions':len(sessions),'days':counts,'messages':len(messages),'actions':len(actions),
              'earliest_day_ist':days[0] if days else None,'latest_day_ist':days[-1] if days else None,
              'files':[{'relative_path':str(p.relative_to(output)),'bytes':p.stat().st_size,'sha256':sha(p.read_bytes())} for p in files]}
    json_file(output/'manifest.json',manifest); files.append(output/'manifest.json')
    return manifest,files

def run(config):
    output=Path(config['output_root']); output.mkdir(parents=True,exist_ok=True)
    state=output/'_state'; state.mkdir(exist_ok=True)
    lock=(state/'run.lock').open('a+b')
    if lock.tell()==0:
        lock.write(b'\0'); lock.flush()
    lock.seek(0)
    if os.name=='nt':
        import msvcrt
        try: msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:
            lock.close(); return {'status':'already_running'},0
    db=None; warnings=[]; started=datetime.now(timezone.utc).isoformat()
    try:
        db=connect(state/'state.sqlite'); roots=[Path(p) for p in config['source_roots']]
        if not roots[0].is_dir():
            warnings.append({'code':'source_root_unavailable','path':str(roots[0])})
        source_files=sorted({p for root in roots if root.is_dir() for p in root.rglob('*.jsonl')}); found={str(p) for p in source_files}
        for row in db.execute('SELECT path FROM files WHERE accepted=1'):
            if row[0] not in found:
                warnings.append({'code':'previous_source_missing','file':row[0],'saved_messages_retained':True})
        for p in source_files:
            try:
                with db: ingest(db,p,warnings)
            except (OSError,ValueError,sqlite3.Error) as e:
                warnings.append({'code':'source_read_failed','file':str(p),'error_type':type(e).__name__})
        manifest,files=render(db,output,warnings)
        accepted=db.execute('SELECT COUNT(*) FROM files WHERE accepted=1').fetchone()[0]
        ignored=db.execute('SELECT COUNT(*) FROM files WHERE accepted=0').fetchone()[0]
        if not accepted: warnings.append({'code':'no_supported_vscode_sessions'})
        mirror_status={'enabled':bool(config.get('mirror_root')),'status':'disabled'}
        if config.get('mirror_root'):
            mirror=Path(config['mirror_root'])
            try:
                if mirror.resolve()==output.resolve(): raise ValueError('Mirror must differ from local output')
                for p in files: write(mirror/p.relative_to(output),p.read_bytes())
                mirror_status.update(status='complete',path=str(mirror))
            except (OSError,ValueError) as e:
                mirror_status.update(status='failed_local_archive_retained',error_type=type(e).__name__)
                warnings.append({'code':'mirror_unavailable_local_retained'})
        result={'status':'complete' if not warnings else 'complete_with_warnings','version':VERSION,
                'started_utc':started,'completed_ist':datetime.now(IST).isoformat(),'source_files_found':len(source_files),
                'accepted_vscode_sessions':accepted,'ignored_non_vscode_or_subagent_sessions':ignored,
                'output_root':str(output),'mirror':mirror_status,'messages':manifest['messages'],'actions':manifest['actions'],
                'days':manifest['days'],'warnings':warnings,'reads_authentication_or_browser_files':False,'uploads_to_public_host':False}
        json_file(state/'last-run.json',result)
        with (state/'run-history.jsonl').open('a',encoding='utf-8',newline='\n') as f: f.write(dumps(result)+'\n')
        if mirror_status['status']=='complete':
            try: json_file(Path(config['mirror_root'])/'last-run.json',result)
            except OSError: pass
        return result,0 if not warnings else 2
    finally:
        if db: db.close()
        if os.name=='nt':
            import msvcrt
            lock.seek(0); msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)
        lock.close()

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--config',required=True); parser.add_argument('--print-status',action='store_true')
    args=parser.parse_args(); config=json.loads(Path(args.config).read_text(encoding='utf-8-sig'))
    try: status,code=run(config)
    except Exception as e:
        status={'status':'failed','error_type':type(e).__name__,'message':str(e),'completed_ist':datetime.now(IST).isoformat()}
        json_file(Path(config['output_root'])/'_state'/'last-run.json',status); code=1
    if args.print_status: print(json.dumps(status,ensure_ascii=False,indent=2))
    return code

if __name__=='__main__':
    sys.exit(main())
