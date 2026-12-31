"""Bounded public-only HTTP, hashing and path helpers; no credential reads."""
import datetime as dt, re, hashlib, html, ipaddress, json, mimetypes, os, shutil, socket, tempfile, urllib.parse, urllib.request, uuid
from pathlib import Path
from bs4 import BeautifulSoup
IST=dt.timezone(dt.timedelta(hours=5,minutes=30))
CONFIG=json.loads(Path(os.environ['PORTABLE_ARCHIVE_CONFIG']).read_text(encoding='utf-8-sig')) if os.environ.get('PORTABLE_ARCHIVE_CONFIG') else {}
SITE=CONFIG.get('site_url','https://example.com').rstrip('/')
parsed=urllib.parse.urlsplit(SITE)
if parsed.scheme!='https' or not parsed.hostname or parsed.username or parsed.password or parsed.port not in (None,443) or parsed.query or parsed.fragment or parsed.path not in ('','/'):
 raise ValueError('site_url must be a public HTTPS origin; subdirectory/plain-permalink sites are not supported by this release')
SITE_HOSTS={parsed.hostname.lower()}
SITE_HOSTS.add(parsed.hostname[4:] if parsed.hostname.startswith('www.') else 'www.'+parsed.hostname)
API=CONFIG.get('api_base',SITE+'/wp-json/wp/v2/').rstrip('/')+'/'
OWN=SITE_HOSTS|set(CONFIG.get('owned_asset_hosts',[]))
if any(not re.fullmatch(r'[A-Za-z0-9.-]+',host) for host in OWN):raise ValueError('owned_asset_hosts must contain hostname-only entries')
if urllib.parse.urlsplit(API).scheme!='https':raise ValueError('api_base must be HTTPS')
WP_COM_SITE=CONFIG.get('wordpress_com_site')
if WP_COM_SITE and not re.fullmatch(r'[A-Za-z0-9.-]+',str(WP_COM_SITE)):raise ValueError('Invalid wordpress_com_site')
DOWNLOAD_EXT={'.zip','.pdf','.py','.sh','.ps1','.txt','.json','.csv','.xlsx','.docx','.mp4','.webm','.mp3','.wav','.vtt','.png','.jpg','.jpeg','.svg','.webp','.gif','.exe','.whl','.tar','.gz'}
def digest(path):
 with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def save_json(path,value):
 path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);temp=path.with_name(path.name+'.tmp-'+uuid.uuid4().hex[:8]);temp.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8');os.replace(temp,path)
def within(path,root):
 path=Path(path).resolve();root=Path(root).resolve()
 if not path.is_relative_to(root):raise ValueError('Path outside intended archive workspace')
 return path
def check_url(url):
 p=urllib.parse.urlsplit(url)
 if p.scheme!='https' or not p.hostname or p.username or p.password or p.port not in (None,443):raise ValueError('Only ordinary public HTTPS URLs allowed')
 for info in socket.getaddrinfo(p.hostname,443,type=socket.SOCK_STREAM):
  if not ipaddress.ip_address(info[4][0]).is_global:raise ValueError('Non-public asset address refused')
 return url
class SafeRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,req,fp,code,msg,headers,newurl):
  check_url(newurl)
  return super().redirect_request(req,fp,code,msg,headers,newurl)
OPENER=urllib.request.build_opener(SafeRedirect())
def open_public(url,timeout=25):
 check_url(url)
 return OPENER.open(urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0 Portable public-content preservation archive','Accept':'*/*'}),timeout=timeout)
def api_json(endpoint):
 with open_public(API+endpoint) as res:
  raw=res.read(20*1024*1024+1)
  if len(raw)>20*1024*1024:raise ValueError('Unexpectedly large API response')
  return json.loads(raw),dict(res.headers)
def enumerate_api(kind):
 items=[];seen=set();expected=None;pages=None;page=1
 while True:
  suffix='&status=publish' if kind in ('posts','pages') else ''
  data,h=api_json(f'{kind}?per_page=100&page={page}{suffix}')
  total=int(h.get('X-WP-Total',h.get('x-wp-total','-1')));count=int(h.get('X-WP-TotalPages',h.get('x-wp-totalpages','-1')))
  if total<0 or count<0:raise ValueError('Missing pagination headers')
  if expected is None:expected,pages=total,count
  if (total,count)!=(expected,pages):raise ValueError('Inventory changed during pagination; retry next run')
  for item in data:
   if item['id'] in seen:raise ValueError('Repeated item during pagination')
   seen.add(item['id']);items.append(item)
  if page>=pages:break
  page+=1
 if len(items)!=expected:raise ValueError('Incomplete '+kind+' inventory')
 return items,dict(total=expected,total_pages=pages,pages_fetched=page)
def canonical_key(url):
 p=urllib.parse.urlsplit(urllib.parse.urljoin(SITE+'/',url));path=urllib.parse.unquote(p.path or '/')
 if p.hostname in SITE_HOSTS:return path.rstrip('/')+'/'
 return None
def page_path(url):
 p=urllib.parse.urlsplit(url)
 if p.query:raise ValueError('Plain/query permalinks are unsupported; use a reviewed export adapter')
 parts=urllib.parse.unquote(p.path).strip('/').split('/') if p.path.strip('/') else []
 if any(x in ('.','..') or '\\' in x or ':' in x or '\x00' in x for x in parts):raise ValueError('Unsafe article path')
 return Path(*parts)/'index.html'
def relative(target,page):
 return '/'.join(urllib.parse.quote(x) for x in os.path.relpath(target,page.parent).replace('\\','/').split('/'))
def metrics(markup):
 s=BeautifulSoup(markup,'html.parser')
 return dict(code=[x.get_text('',strip=False) for x in s.find_all('pre')],tables=[[[c.get_text('',strip=False) for c in row.find_all(['th','td'],recursive=False)] for row in t.find_all('tr')] for t in s.find_all('table')])
# SMB shares can expose unreliable file IDs to os.path.samefile. Copy via a
# distinct temporary sibling and atomic replacement, never truncate a source.
COPY_MEMORY_LIMIT=16*1024*1024

def copy_file(source,target):
 source=Path(source);target=Path(target)
 if source.resolve()==target.resolve():raise ValueError('Source and destination resolve to same path')
 size=source.stat().st_size
 if size>COPY_MEMORY_LIMIT and shutil.disk_usage(tempfile.gettempdir()).free<size+64*1024*1024:
  raise ValueError('Insufficient temporary staging space for verified copy')
 # Stage input FIRST and close its handle before opening any destination on
 # the same SMB share. Small files stay in RAM; large ones spool to owned Temp.
 # The temporary stage is automatically released; archive files are not deleted.
 with tempfile.SpooledTemporaryFile(max_size=COPY_MEMORY_LIMIT,mode='w+b',prefix='linuxsme-copy-stage-',dir=tempfile.gettempdir()) as staged:
  total=0;h=hashlib.sha256()
  with source.open('rb') as src:
   while block:=src.read(1024*1024):total+=len(block);h.update(block);staged.write(block)
  if total!=size:raise ValueError('Source changed during verified copy')
  expected=h.hexdigest();staged.seek(0)
  target.parent.mkdir(parents=True,exist_ok=True);temp=target.with_name(target.name+'.copy-'+uuid.uuid4().hex[:8])
  with temp.open('xb') as dst:
   while block:=staged.read(1024*1024):dst.write(block)
  if temp.stat().st_size!=size or digest(temp)!=expected:raise ValueError('Temporary copy byte/hash mismatch; destination retained')
  os.replace(temp,target)
  if target.stat().st_size!=size or digest(target)!=expected:raise ValueError('Final copy byte/hash mismatch')
