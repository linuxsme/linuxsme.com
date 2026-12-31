"""LinuxSME queue publisher v1.0: fail closed; never rebuild or silently retry an unknown upload."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import time
from urllib.parse import urlsplit

SCOPES = ['https://www.googleapis.com/auth/youtube.upload',
          'https://www.googleapis.com/auth/youtube.readonly']
KEY = re.compile(r'[a-z0-9][a-z0-9_-]{0,79}\Z')
SHA = re.compile(r'[a-f0-9]{64}\Z')
CHANNEL = re.compile(r'UC[A-Za-z0-9_-]{22}\Z')
VIDEO_ID = re.compile(r'[A-Za-z0-9_-]{11}\Z')

class Invalid(ValueError):
    pass

def read_json(path, limit=1_048_576):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > limit:
        raise Invalid('JSON input is missing, linked, or too large')
    try:
        value=json.loads(path.read_text(encoding='utf-8-sig'))
    except (ValueError,UnicodeError):
        raise Invalid('Invalid JSON input') from None
    if not isinstance(value,dict): raise Invalid('Expected a JSON object')
    return value

def text(value, name, maximum):
    if not isinstance(value,str) or not value.strip() or len(value)>maximum:
        raise Invalid('Invalid '+name)
    if any(c in value for c in '<>\x00'):
        raise Invalid('Disallowed character in '+name)
    return value

def chapter_text(chapters, duration):
    if not chapters: return ''
    if not isinstance(chapters,list) or len(chapters)<3 or len(chapters)>100:
        raise Invalid('Chapters require 3 to 100 reviewed entries')
    previous=-10; lines=[]
    for index,chapter in enumerate(chapters):
        if not isinstance(chapter,dict): raise Invalid('Invalid chapter object')
        seconds=chapter.get('seconds')
        if type(seconds) is not int or seconds<0 or seconds-previous<10:
            raise Invalid('Chapter timestamps must ascend with at least ten seconds')
        if index==0 and seconds!=0: raise Invalid('First chapter must start at zero')
        if seconds>=duration: raise Invalid('Chapter starts beyond video duration')
        title=text(chapter.get('title'),'chapter title',100)
        if '\n' in title or '\r' in title: raise Invalid('Multiline chapter title')
        hours,rem=divmod(seconds,3600);minutes,secs=divmod(rem,60)
        stamp=f'{hours:02d}:{minutes:02d}:{secs:02d}' if hours else f'{minutes:02d}:{secs:02d}'
        lines.append(stamp+' '+title);previous=seconds
    if duration-previous<10: raise Invalid('Final chapter is shorter than ten seconds')
    return '\n'.join(lines)

def validate_job(raw, media_root):
    if raw.get('schema_version')!=1: raise Invalid('Unsupported schema')
    key=raw.get('job_key','')
    if not isinstance(key,str) or not KEY.fullmatch(key): raise Invalid('Invalid job key')
    if raw.get('metadata_reviewed') is not True: raise Invalid('Metadata review required')
    if raw.get('superseded') is not False: raise Invalid('Current-version flag required')
    url=text(raw.get('source_url'),'source URL',2048)
    parsed=urlsplit(url)
    if parsed.scheme!='https' or not parsed.netloc or parsed.username or parsed.password:
        raise Invalid('Source must be an HTTPS URL without credentials')
    title=text(raw.get('title'),'title',100)
    description=text(raw.get('description'),'description',5000)
    if url not in description[:500]: raise Invalid('Put the direct article URL near the start')
    if raw.get('visibility')!='public': raise Invalid('This reviewed queue requires explicit public visibility')
    for flag in ('made_for_kids','contains_synthetic_media'):
        if type(raw.get(flag)) is not bool: raise Invalid('Explicit reviewed '+flag+' required')
    digest=raw.get('video_sha256','')
    if not isinstance(digest,str) or not SHA.fullmatch(digest): raise Invalid('Invalid video hash')
    path_value=raw.get('video_path')
    if not isinstance(path_value,str) or not path_value: raise Invalid('Missing video path')
    candidate=Path(path_value)
    if candidate.is_symlink(): raise Invalid('Linked video paths are not supported')
    root=media_root.resolve(strict=True); video=candidate.resolve(strict=True)
    if not video.is_relative_to(root) or not video.is_file() or video.suffix.lower()!='.mp4':
        raise Invalid('Video must be an MP4 under the approved media root')
    with video.open('rb') as f: actual=hashlib.file_digest(f,'sha256').hexdigest()
    if actual!=digest: raise Invalid('MP4 does not match accepted hash')
    evidence=raw.get('acceptance')
    if not isinstance(evidence,dict) or evidence.get('video_sha256')!=digest:
        raise Invalid('Acceptance report must reference the same video hash')
    for flag in ('full_decode_passed','source_preservation_passed','narration_coverage_passed'):
        if evidence.get(flag) is not True: raise Invalid('Video acceptance incomplete: '+flag)
    duration=evidence.get('duration_seconds')
    if type(duration) not in (int,float) or not 0<duration<=43200:
        raise Invalid('Invalid accepted duration')
    tags=raw.get('tags',[])
    if not isinstance(tags,list) or len(tags)>30 or any(not isinstance(t,str) or not t.strip() or '<' in t or '>' in t or '\x00' in t for t in tags):
        raise Invalid('Invalid tags')
    if sum(len(t)+(2 if ' ' in t else 0) for t in tags)+max(0,len(tags)-1)>500:
        raise Invalid('Tags exceed the conservative character budget')
    chapters=chapter_text(raw.get('chapters',[]),duration)
    marker='Publisher reference: '+key
    final_description=description+('\n\nChapters\n'+chapters if chapters else '')+'\n\n'+marker
    text(final_description,'final description',5000)
    # The manifest and acceptance assertions are trusted local producer data, not an attestation.
    return dict(raw,video_path=str(video),description=final_description,marker=marker,tags=tags)

class Store:
    def __init__(self,path):
        if path.is_symlink(): raise Invalid('Linked state database is not supported')
        path.parent.mkdir(parents=True,exist_ok=True)
        self.db=sqlite3.connect(path,timeout=10)
        self.db.row_factory=sqlite3.Row
        self.db.execute('CREATE TABLE IF NOT EXISTS jobs (job_key TEXT PRIMARY KEY, channel_id TEXT NOT NULL, sha256 TEXT NOT NULL, state TEXT NOT NULL, video_id TEXT, note TEXT, updated REAL NOT NULL, UNIQUE(channel_id,sha256))')
        self.db.commit()
    def close(self): self.db.close()
    def add(self,job,channel):
        with self.db:
            old=self.db.execute('SELECT * FROM jobs WHERE job_key=?',(job['job_key'],)).fetchone()
            if old:
                if old['sha256']!=job['video_sha256'] or old['channel_id']!=channel:
                    raise Invalid('Job key already exists for different content/channel; review the replacement')
                return dict(old)
            try:
                self.db.execute('INSERT INTO jobs VALUES (?,?,?,?,?,?,?)',(job['job_key'],channel,job['video_sha256'],'READY',None,'',time.time()))
            except sqlite3.IntegrityError:
                raise Invalid('Same media hash already has a job for this channel') from None
        return self.get(job['job_key'])
    def get(self,key):
        row=self.db.execute('SELECT * FROM jobs WHERE job_key=?',(key,)).fetchone()
        if not row: raise Invalid('Unknown job key')
        return dict(row)
    def claim(self,key):
        with self.db:
            # Durable state transition is committed before the external insert can start.
            cur=self.db.execute('UPDATE jobs SET state=?,updated=? WHERE job_key=? AND state=?',('STARTING',time.time(),key,'READY'))
        return cur.rowcount==1
    def set(self,key,state,video_id=None,note=''):
        with self.db:
            self.db.execute('UPDATE jobs SET state=?,video_id=COALESCE(?,video_id),note=?,updated=? WHERE job_key=?',(state,video_id,note,time.time(),key))
        return self.get(key)
    def rows(self):return [dict(x) for x in self.db.execute('SELECT * FROM jobs ORDER BY updated DESC')]

def run_job(store,job,api,channel):
    if api.owned_channels()!= {channel}: raise Invalid('OAuth-selected channel does not uniquely match the configured channel')
    row=store.add(job,channel)
    if row['state']=='READY':
        if not store.claim(job['job_key']):return store.get(job['job_key'])
        try:
            video_id=api.upload(job)
            if not isinstance(video_id,str) or not VIDEO_ID.fullmatch(video_id):raise Invalid('Missing or invalid upload response ID')
        except BaseException:
            store.set(job['job_key'],'UNKNOWN',note='Upload outcome unknown; inspect Studio before reconciliation')
            raise
        row=store.set(job['job_key'],'UPLOADED',video_id)
    if row['state']!='UPLOADED':return row
    try: observed=api.observe(row['video_id'])
    except Exception:return store.set(job['job_key'],'UPLOADED',note='Readback unavailable; retry status verification only')
    if observed.get('channel_id')!=channel:
        return store.set(job['job_key'],'HELD',note='Video channel identity mismatch')
    if observed.get('upload_status') in ('failed','rejected','deleted') or observed.get('processing_status') in ('failed','terminated'):
        return store.set(job['job_key'],'FAILED',note='YouTube processing/upload failure; do not reinsert automatically')
    if observed.get('privacy')=='public' and observed.get('upload_status')=='processed' and observed.get('processing_status')=='succeeded':
        return store.set(job['job_key'],'PUBLIC',note='API confirms public and processed; signed-out playback still needs checking')
    return store.set(job['job_key'],'UPLOADED',note='Accepted upload is not yet confirmed public and processed')

def private_directory(path):
    if path.is_symlink():raise Invalid('Linked private directory is not supported')
    path.mkdir(mode=0o700,parents=True,exist_ok=True)
    if os.name=='nt':
        # No string interpolation of paths into PowerShell; native ACLs, current user only.
        ps=r'''$ErrorActionPreference='Stop'
$p=$env:YT_PUBLISH_PRIVATE_DIR
$me=[Security.Principal.WindowsIdentity]::GetCurrent().User
$dir=New-Object System.IO.DirectoryInfo($p)
$acl=$dir.GetAccessControl([Security.AccessControl.AccessControlSections]::Access)
$acl.SetAccessRuleProtection($true,$false)
foreach($rule in @($acl.Access)){$acl.RemoveAccessRuleSpecific($rule)}
foreach($sid in @($me,(New-Object Security.Principal.SecurityIdentifier('S-1-5-18')),(New-Object Security.Principal.SecurityIdentifier('S-1-5-32-544')))){
 $rule=New-Object Security.AccessControl.FileSystemAccessRule($sid,'FullControl','ContainerInherit,ObjectInherit','None','Allow')
 $acl.AddAccessRule($rule)
}
$dir.SetAccessControl($acl)
$allowed=@($me.Value,'S-1-5-18','S-1-5-32-544')
foreach($name in @('client_secrets.json','token.json','state.sqlite3')){
 $file=Join-Path $p $name
 if(Test-Path -LiteralPath $file){
  foreach($rule in (Get-Acl -LiteralPath $file).Access){
   if($rule.AccessControlType -eq 'Allow' -and $rule.IdentityReference.Translate([Security.Principal.SecurityIdentifier]).Value -notin $allowed){throw 'Unexpected private file access rule'}
  }
 }
}
'''
        check=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',ps],env=dict(os.environ,YT_PUBLISH_PRIVATE_DIR=str(path)),capture_output=True,timeout=30)
        if check.returncode:raise Invalid('Could not protect the private directory')
    else:
        path.chmod(0o700)
    for name in ('client_secrets.json','token.json','state.sqlite3'):
        child=path/name
        if child.is_symlink():raise Invalid('Linked private files are not supported')
        if child.exists() and os.name!='nt':child.chmod(0o600)
    return path

def save_token(creds,private):
    pending=private/'token.pending.json'
    if pending.is_symlink():raise Invalid('Linked temporary token file')
    pending.write_text(creds.to_json(),encoding='utf-8')
    if os.name!='nt':pending.chmod(0o600)
    pending.replace(private/'token.json')

def service_from_token(private):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    token=private/'token.json'
    if not token.is_file() or token.is_symlink():raise Invalid('Authorize interactively first; worker never opens a consent browser')
    creds=Credentials.from_authorized_user_file(str(token),SCOPES)
    if not creds.has_scopes(SCOPES):raise Invalid('Stored authorization lacks required scopes')
    if creds.expired and creds.refresh_token:
        creds.refresh(Request());save_token(creds,private)
    if not creds.valid:raise Invalid('Authorization expired or revoked; reauthorize interactively')
    from google_auth_httplib2 import AuthorizedHttp
    import httplib2
    transport=AuthorizedHttp(creds,http=httplib2.Http(timeout=60))
    return build('youtube','v3',http=transport,cache_discovery=False,static_discovery=True)

class GoogleAPI:
    def __init__(self,service):self.service=service
    def owned_channels(self):
        items=self.service.channels().list(part='id',mine=True,maxResults=50).execute().get('items',[])
        return {i['id'] for i in items if i.get('id')}
    def upload(self,job):
        from googleapiclient.http import MediaFileUpload
        from googleapiclient.errors import HttpError
        media=MediaFileUpload(job['video_path'],mimetype='video/mp4',chunksize=8*1024*1024,resumable=True)
        body={'snippet':{'title':job['title'],'description':job['description'],'tags':job['tags'],'categoryId':'28','defaultLanguage':'en','defaultAudioLanguage':'en'},'status':{'privacyStatus':'public','selfDeclaredMadeForKids':job['made_for_kids'],'containsSyntheticMedia':job['contains_synthetic_media']}}
        request=self.service.videos().insert(part='snippet,status',body=body,media_body=media,notifySubscribers=False)
        response=None; failures=0; deadline=time.monotonic()+1200
        while response is None:
            if time.monotonic()>deadline:raise Invalid('Upload time budget exceeded; reconcile rather than reinsert')
            try:
                _,response=request.next_chunk(num_retries=0);failures=0
            except HttpError as exc:
                if exc.resp.status not in (429,500,502,503,504) or failures>=4:
                    raise Invalid('Upload API request failed; inspect account/quota and retained state') from None
                failures+=1;time.sleep(2**failures)
        return response.get('id')
    def observe(self,video_id):
        items=self.service.videos().list(part='snippet,status,processingDetails',id=video_id).execute().get('items',[])
        if len(items)!=1:raise Invalid('Video readback unavailable')
        item=items[0];status=item.get('status',{});processing=item.get('processingDetails',{})
        return {'channel_id':item.get('snippet',{}).get('channelId'),'privacy':status.get('privacyStatus'),'upload_status':status.get('uploadStatus'),'processing_status':processing.get('processingStatus'),'description':item.get('snippet',{}).get('description','')}

def authorize(private,channel,reauthorize=False):
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build
    if (private/'token.json').exists() and not reauthorize:
        raise Invalid('Existing token preserved; use --reauthorize only for a deliberate new consent')
    client=private/'client_secrets.json'
    if client.is_symlink() or not client.is_file():raise Invalid('Put a Desktop OAuth client JSON in the private directory first')
    flow=InstalledAppFlow.from_client_secrets_file(str(client),SCOPES)
    creds=flow.run_local_server(host='localhost',port=0,open_browser=True,timeout_seconds=300,
        authorization_prompt_message='Complete Google authorization in your browser.',
        success_message='Authorization received. Return to the publisher window.')
    api=GoogleAPI(build('youtube','v3',credentials=creds,cache_discovery=False,static_discovery=True))
    if api.owned_channels()!={channel}:raise Invalid('Wrong or ambiguous channel; new token was not saved')
    save_token(creds,private)
    return {'authorized':True,'channel_id':channel,'upload_performed':False}

def reconcile(store,key,video_id,api,channel,accepted):
    if not accepted:raise Invalid('Explicit reviewed reconciliation is required')
    if not VIDEO_ID.fullmatch(video_id):raise Invalid('Invalid video ID')
    row=store.get(key)
    if row['channel_id']!=channel or row['state'] not in ('STARTING','UNKNOWN'):
        raise Invalid('Only matching interrupted/unknown jobs can be reconciled')
    if api.owned_channels()!={channel}:raise Invalid('Wrong selected channel')
    observed=api.observe(video_id)
    if observed.get('channel_id')!=channel or 'Publisher reference: '+key not in observed.get('description',''):
        raise Invalid('Video channel and publisher reference must match')
    # Human confirmation must include inspecting the actual video; marker is not a media-hash proof.
    return store.set(key,'UPLOADED',video_id,note='Human-reconciled video ID; next worker verifies status only')

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['init','inspect','authorize','worker','status','reconcile'])
    parser.add_argument('--queue',type=Path)
    parser.add_argument('--media-root',type=Path)
    parser.add_argument('--channel-id')
    default=Path(os.environ.get('LOCALAPPDATA',str(Path.home()))) / 'LinuxSME' / 'YouTubePublisher'
    parser.add_argument('--private-dir',type=Path,default=default)
    parser.add_argument('--publish',action='store_true')
    parser.add_argument('--max-jobs',type=int,default=1)
    parser.add_argument('--reauthorize',action='store_true')
    parser.add_argument('--job-key')
    parser.add_argument('--video-id')
    parser.add_argument('--accept-reconciliation',action='store_true')
    args=parser.parse_args(argv)
    if args.action not in ('init','status') and (not args.channel_id or not CHANNEL.fullmatch(args.channel_id)):
        parser.error('Supply the exact intended UC... channel ID')
    if args.action in ('inspect','worker'):
        if not args.queue or not args.media_root:parser.error('--queue and --media-root are required')
        if not args.queue.is_dir() or args.queue.is_symlink():parser.error('Queue must be a trusted local directory')
    if args.action=='worker' and not args.publish:parser.error('worker requires --publish; use inspect for offline validation')
    if not 1<=args.max_jobs<=3:parser.error('--max-jobs must be 1 to 3')
    try:
        if args.action=='inspect':
            jobs=[validate_job(read_json(p),args.media_root) for p in sorted(args.queue.glob('*.json'))[:100]]
            print(json.dumps({'validated_jobs':[j['job_key'] for j in jobs],'network_used':False,'upload_performed':False},indent=2));return 0
        private=private_directory(args.private_dir)
        if args.action=='init':
            print(json.dumps({'private_directory':str(private),'upload_performed':False}));return 0
        if args.action=='authorize':
            print(json.dumps(authorize(private,args.channel_id,args.reauthorize),indent=2));return 0
        store=Store(private/'state.sqlite3')
        try:
            if args.action=='status':print(json.dumps(store.rows(),indent=2));return 0
            api=GoogleAPI(service_from_token(private))
            if args.action=='reconcile':
                if not args.job_key or not args.video_id:parser.error('reconcile requires --job-key and --video-id')
                print(json.dumps(reconcile(store,args.job_key,args.video_id,api,args.channel_id,args.accept_reconciliation),indent=2));return 0
            results=[];handled=0
            for path in sorted(args.queue.glob('*.json'))[:100]:
                raw=read_json(path);job=validate_job(raw,args.media_root)
                existing=store.add(job,args.channel_id)
                if existing['state'] not in ('READY','UPLOADED'):
                    results.append({'job_key':job['job_key'],'state':existing['state']});continue
                if handled>=args.max_jobs:break
                results.append(run_job(store,job,api,args.channel_id));handled+=1
            print(json.dumps({'results':results,'handled_jobs':handled},indent=2))
            return 0 if all(r['state']=='PUBLIC' for r in results) else 3
        finally:store.close()
    except KeyboardInterrupt:
        print('Interrupted. Preserve state and inspect Studio before retrying.',file=sys.stderr);return 130
    except (Invalid,OSError):
        # Do not echo exception strings from credentials or HTTP libraries.
        print('Input, filesystem, identity or upload check failed. Inspect your private state and reviewed configuration; no secret details printed.',file=sys.stderr);return 2
    except Exception:
        print('Authorization or transport failed. No secret details printed; inspect retained state before retrying.',file=sys.stderr);return 2

if __name__=='__main__':raise SystemExit(main())



