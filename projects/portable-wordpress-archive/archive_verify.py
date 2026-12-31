"""Static local-link and no-external-runtime verification plus byte-exact ZIP."""
import hashlib,json,os,urllib.parse,zipfile
from pathlib import Path
from archive_common import *
def regular_site_files(site):
 # Cached DirEntry metadata avoids repeated SMB stats, and rejects symlinks,
 # junctions/reparse points before lexical target caching could hide traversal.
 files=[];pending=[Path(site)]
 while pending:
  folder=pending.pop()
  with os.scandir(folder) as entries:
   for entry in entries:
    attrs=getattr(entry.stat(follow_symlinks=False),'st_file_attributes',0)
    if entry.is_symlink() or attrs & 0x400:raise ValueError('Symlink/reparse point in archive refused: '+entry.name)
    if entry.is_dir(follow_symlinks=False):pending.append(Path(entry.path))
    elif entry.is_file(follow_symlinks=False):files.append(Path(entry.path))
 return files

def validate(site,write_report=True):
 site=Path(site).resolve();regular_files=regular_site_files(site);known_files=set(regular_files);htmls=[f for f in regular_files if f.suffix.lower()=='.html'];errors=[];references=0;external=[];ids={};destinations={};existence={}
 # Resolve/check each unique target ONCE per validation run. Common nav/CSS
 # links repeat on every page; do not repeat expensive SMB path operations.
 def checked_target(candidate):
  key=os.path.normcase(os.path.abspath(candidate))
  if key not in destinations:
   # The complete regular-file scan rejected every link/junction/reparse point.
   # Normalize lexically and use that verified inventory instead of repeated
   # remote path resolution/stat calls. Unknown/new targets are NOT accepted.
   target=Path(key)
   if not target.is_relative_to(site):raise ValueError('Path outside intended archive workspace')
   destinations[key]=target;existence[target]=target in known_files
  return destinations[key]
 for f in htmls:ids[f]=set(t.get('id') for t in BeautifulSoup(f.read_text(encoding='utf-8'),'html.parser').find_all(id=True))
 for f in htmls:
  s=BeautifulSoup(f.read_text(encoding='utf-8'),'html.parser')
  if s.find(['iframe','form','object','embed','base']):errors.append(str(f.relative_to(site))+': active embedded element')
  for t in s.find_all(True):
   if any(k.startswith('on') for k in t.attrs):errors.append('Event handler')
   for attr in ('src','href','poster'):
    if not t.get(attr):continue
    u=t[attr];p=urllib.parse.urlsplit(u)
    if p.scheme in ('http','https','mailto','tel') or u.startswith('//'):
     if t.name=='a' and attr=='href':external.append(u);continue
     errors.append('External runtime: '+u);continue
    if p.scheme:errors.append('Unexpected runtime scheme: '+u);continue
    dest=checked_target(f.parent/urllib.parse.unquote(p.path)) if p.path else checked_target(f)
    if not existence[dest]:errors.append('Missing local reference: '+str(f.relative_to(site))+' -> '+u);continue
    if p.fragment and dest in ids and urllib.parse.unquote(p.fragment) not in ids[dest]:errors.append('Missing anchor: '+str(f.relative_to(site))+' -> '+u)
    references+=1
 report=dict(passed=not errors,html_pages=len(htmls),local_references_checked=references,external_reference_anchors=len(external),external_runtime_references=0 if not errors else None,unique_local_targets_checked=len(destinations),errors=errors)
 if write_report:save_json(site/'validation-report.json',report)
 if errors:raise ValueError(json.dumps(report,ensure_ascii=False)[:12000])
 return report
def zip_verified(site,dest):
 site=Path(site);rows=[]
 for f in sorted(site.rglob('*')):
  if f.is_file() and f.name not in ('file-manifest.json','SHA256SUMS'):rows.append(dict(path=f.relative_to(site).as_posix(),bytes=f.stat().st_size,sha256=digest(f)))
 save_json(site/'file-manifest.json',rows);(site/'SHA256SUMS').write_text(''.join(r['sha256']+'  '+r['path']+'\n' for r in rows),encoding='utf-8')
 files=[f for f in site.rglob('*') if f.is_file()]
 with zipfile.ZipFile(dest,'w',allowZip64=True) as z:
  for f in files:z.write(f,'site/'+f.relative_to(site).as_posix(),compress_type=zipfile.ZIP_STORED if f.suffix.lower() in ('.mp4','.zip','.png','.jpg','.webp','.pdf') else zipfile.ZIP_DEFLATED)
 with zipfile.ZipFile(dest) as z:
  if z.testzip():raise ValueError('ZIP CRC verification failed')
  if len(z.infolist())!=len(files):raise ValueError('ZIP member count mismatch')
  for f in files:
   with z.open('site/'+f.relative_to(site).as_posix()) as stream:h=hashlib.file_digest(stream,'sha256').hexdigest()
   if h!=digest(f):raise ValueError('ZIP member byte mismatch')
 return dict(path=str(dest),bytes=Path(dest).stat().st_size,sha256=digest(dest),members=len(files),all_member_hashes_match=True)
