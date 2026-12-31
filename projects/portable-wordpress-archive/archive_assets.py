"""Public assets and explicitly accepted owner-supplied video copies; never runs article code."""
import hashlib,json,os,re,shutil,time,urllib.parse,xml.etree.ElementTree as ET
from pathlib import Path
from archive_common import *
from archive_videos import video_manifest
class Assets:
 def __init__(self,root,site,config):
  self.root=Path(root);self.site=Path(site);self.config=config;self.rows={};self.cache=self.root/'cache';self.cache.mkdir(parents=True,exist_ok=True)
 def copy(self,cached,kind,ext,key,source,mode,expected=None):
  dest=Path('assets')/kind/(key+ext);full=self.site/dest;full.parent.mkdir(parents=True,exist_ok=True)
  expected=expected or digest(cached);actual=digest(full) if full.exists() and full.stat().st_size==Path(cached).stat().st_size else None
  if actual!=expected:copy_file(cached,full);actual=digest(full)
  if actual!=expected:raise ValueError('Copied archive asset hash mismatch')
  self.rows[source]=dict(source=source,path=dest.as_posix(),bytes=full.stat().st_size,sha256=actual,acquisition=mode)
  metadata=self.cache/(hashlib.sha256(source.encode()).hexdigest()+'.json')
  if metadata.exists():
   m=json.loads(metadata.read_text(encoding='utf-8-sig'))
   if m.get('repair'):
    original=self.cache/(key+'.original.bin');orig_dest=Path('assets/originals')/(key+'.svg.txt');(self.site/orig_dest).parent.mkdir(parents=True,exist_ok=True);copy_file(original,self.site/orig_dest)
    if digest(self.site/orig_dest)!=m['repair']['original_sha256']:raise ValueError('Original malformed SVG hash mismatch')
    self.rows[source]['repair']=m['repair']|{'original_path':orig_dest.as_posix()}
  return dest
 def get(self,url,kind='images'):
  url=urllib.parse.urljoin(SITE+'/',html.unescape(url));url=urllib.parse.urldefrag(url)[0]
  if url in self.rows:return Path(self.rows[url]['path'])
  key=hashlib.sha256(url.encode()).hexdigest();cached=self.cache/(key+'.bin');meta=self.cache/(key+'.json')
  ext=Path(urllib.parse.unquote(urllib.parse.urlsplit(url).path)).suffix.lower()
  if ext not in DOWNLOAD_EXT:ext=''
  # Reuse only a recent, hash-verified public download during same-hour retries.
  if cached.exists() and meta.exists() and 0<=time.time()-meta.stat().st_mtime<3600:
   m=json.loads(meta.read_text(encoding='utf-8-sig'))
   if digest(cached)==m['sha256'] and cached.stat().st_size==m['bytes']:
    if m['extension']=='.svg':self.check_svg(cached)
    return self.copy(cached,kind,m['extension'],key,url,'hash_verified_recent_public_cache_under1hour')
  failure=None
  for attempt in range(3):
   part=self.cache/(key+'.partial')
   try:
    with open_public(url,timeout=40) as res,part.open('wb') as out:
     mime=res.headers.get_content_type();size=0
     if mime in ('text/html','application/xhtml+xml'):raise ValueError('HTML returned for required asset')
     if kind=='images' and not mime.startswith('image/'):raise ValueError('Nonimage response')
     while block:=res.read(1024*1024):
      size+=len(block)
      if size>512*1024*1024:raise ValueError('Asset exceeds512MiB bound')
      out.write(block)
     if not size:raise ValueError('Empty asset')
    if not ext:ext=mimetypes.guess_extension(mime) or '.bin'
    repair=None
    if ext=='.svg':repair=self.prepare_svg(part,key)
    size=part.stat().st_size
    os.replace(part,cached);save_json(meta,dict(url=url,bytes=size,sha256=digest(cached),extension=ext,mime=mime,repair=repair));failure=None;break
   except Exception as e:failure=str(e);time.sleep(attempt+1)
  mode='fresh_public_download'
  if failure:
   if not cached.exists() or not meta.exists():raise RuntimeError(f'Required asset failed {url}: {failure}')
   m=json.loads(meta.read_text(encoding='utf-8-sig'))
   if digest(cached)!=m['sha256'] or cached.stat().st_size!=m['bytes']:raise ValueError('Corrupt fallback asset')
   ext=m['extension'];mode='verified_cache_fallback: '+failure
  return self.copy(cached,kind,ext,key,url,mode)
 def prepare_svg(self,path,key):
  try:self.check_svg(path);return None
  except ET.ParseError:
   raw=path.read_bytes();text=raw.decode('utf-8-sig');fixed,count=re.subn(r'&(?!amp;|lt;|gt;|quot;|apos;|#[0-9]+;|#x[0-9A-Fa-f]+;)','&amp;',text)
   if not count:raise
   original=self.cache/(key+'.original.bin');original.write_bytes(raw);path.write_text(fixed,encoding='utf-8');self.check_svg(path)
   return {'change':'Archive-only XML escaping of bare ampersands; text meaning unchanged','ampersands_escaped':count,'original_sha256':hashlib.sha256(raw).hexdigest(),'original_bytes':len(raw)}
 @staticmethod
 def check_svg(path):
  tree=ET.parse(path)
  for elem in tree.iter():
   tag=elem.tag.rsplit('}',1)[-1].lower()
   if tag in ('script','foreignobject','iframe','image','audio','video'):raise ValueError('Active/dependent SVG refused')
   if tag=='style':
    css=''.join(elem.itertext())
    if chr(92) in css or re.search(r'@import|expression\s*\(|javascript:|https?:|//',css,re.I):raise ValueError('Active/external SVG stylesheet')
    for match in re.findall(r'url\s*\(\s*([^)]*)\)',css,re.I):
     if not re.fullmatch(r'[\x27\x22]?#[-A-Za-z0-9_]+[\x27\x22]?',match.strip()):raise ValueError('External SVG CSS resource')
   for k,v in elem.attrib.items():
    if k.rsplit('}',1)[-1].lower().startswith('on'):raise ValueError('Active SVG attribute')
    if 'url(' in v and not re.fullmatch(r'.*url\(#[A-Za-z0-9_-]+\).*',v):raise ValueError('External SVG style')
    if k.rsplit('}',1)[-1] in ('href','src') and not v.startswith('#'):raise ValueError('External SVG reference')
 def home_video(self,v):
  # Deliberately no SSH, credentials, private acceptance reports or YouTube downloader.
  source=Path(v['local_path']);key=v['sha256'];cached=self.cache/(key+'.mp4')
  def valid(path):return path.is_file() and path.stat().st_size==v['bytes'] and digest(path)==key
  if not valid(source):raise ValueError('Supplied local MP4 size/SHA256 mismatch')
  if not valid(cached):copy_file(source,cached)
  if not valid(cached):raise ValueError('Cached MP4 size/SHA256 mismatch')
  return self.copy(cached,'videos','.mp4',key,v['source_url']+'#accepted-companion-video','hash_exact_owner_supplied_local_mp4',key)
def accepted_videos(config):return video_manifest(config)
