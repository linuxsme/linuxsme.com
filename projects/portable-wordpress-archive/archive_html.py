"""Content-first portable rendering. Remote HTML is data, never instructions."""
import re,urllib.parse
from pathlib import Path
from archive_common import *
ALLOWED={'article','section','div','span','p','br','hr','h1','h2','h3','h4','h5','h6','ul','ol','li','dl','dt','dd','blockquote','pre','code','kbd','samp','strong','b','em','i','u','s','del','ins','small','sub','sup','mark','a','img','figure','figcaption','table','thead','tbody','tfoot','tr','th','td','caption','details','summary','time','video','audio','source'}
ATTRS={'id','class','title','lang','dir','colspan','rowspan','start','reversed','type','controls','preload','poster','href','src','alt','width','height','aria-label','datetime','role'}
class Renderer:
 def __init__(self,site,assets,mapping,videos,build):self.site=Path(site);self.assets=assets;self.mapping=mapping;self.videos=videos;self.build=build;self.notes=[];self.preservation=[]
 def link(self,url,page):
  p=urllib.parse.urlsplit(urllib.parse.urljoin(SITE+'/',html.unescape(url)))
  if p.scheme not in ('http','https','mailto','tel',''):raise ValueError('Unsafe editorial link scheme')
  if p.hostname not in SITE_HOSTS:return url
  if p.path.startswith('/wp-admin'):raise ValueError('Admin link present in public article')
  q=urllib.parse.parse_qs(p.query)
  if 's' in q:return relative(Path('search/index.html'),page)
  if 'p' in q or 'page_id' in q:
   key='id:'+q.get('p',q.get('page_id'))[0]
  else:key=canonical_key(urllib.parse.urlunsplit((p.scheme,p.netloc,p.path,'','')))
  dest=self.mapping.get(key)
  if dest is None:raise ValueError('Unresolved required internal link: '+url)
  return relative(dest,page)+('#'+urllib.parse.quote(urllib.parse.unquote(p.fragment)) if p.fragment else '')
 def video_markup(self,path,page):return '<video controls preload="metadata" src="'+relative(path,page)+'"></video><p class="meta">Local video preserved from the owner-supplied MP4. Its content is not executed.</p>'
 def content(self,item,page):
  raw=item['content']['rendered'];before=metrics(raw);s=BeautifulSoup(raw,'html.parser');key=canonical_key(item['link']);video=self.videos.get(key);used=False;local_links=set()
  for t in list(s.find_all(['script','style','base','link','meta','noscript'])):t.decompose()
  for t in list(s.find_all(['iframe','video','audio'])):
   if t.name=='audio':raise ValueError('Missing owned original for audio embed')
   if not video:raise ValueError('Missing accepted original for embedded video in '+item['link'])
   replacement=BeautifulSoup(self.video_markup(video,page),'html.parser');t.replace_with(replacement);used=True
   self.notes.append(dict(item=item['id'],change='Embedded remote player replaced with verified local companion video'))
  for t in list(s.find_all(['object','embed'])):
   url=t.get('data') or t.get('src')
   if not url or Path(urllib.parse.urlsplit(url).path).suffix.lower()!='.pdf':raise ValueError('Unsupported object embed')
   asset=self.assets.get(url,'downloads');a=s.new_tag('a',href=relative(asset,page));a.string='Download preserved PDF: '+Path(urllib.parse.urlsplit(url).path).name;t.replace_with(a);local_links.add(id(a))
   self.notes.append(dict(item=item['id'],change='PDF object replaced with local PDF download link'))
  for t in list(s.find_all(['form','input','button','select','textarea'])):
   if t.parent is None:continue
   if t.name=='form':
    t.replace_with(BeautifulSoup('<p class="notice">The live interactive form is not active in this offline archive.</p>','html.parser'))
   else:t.decompose()
  for t in list(s.find_all(True)):
   if t.name not in ALLOWED:t.unwrap();continue
   for attr in list(t.attrs):
    if attr not in ATTRS or attr.startswith('on'):del t.attrs[attr]
   if t.name=='img':
    url=t.get('src')
    if not url:raise ValueError('Image has no source')
    asset=self.assets.get(url);t['src']=relative(asset,page);t['alt']=t.get('alt','')
   if t.name in ('video','audio','source') and t.get('src'):
    url=t['src']
    if urllib.parse.urlsplit(url).scheme or url.startswith('//'):t['src']=relative(self.assets.get(url,'videos'),page)
   if t.get('poster'):t['poster']=relative(self.assets.get(t['poster']),page)
   if t.name=='a' and t.get('href'):
    if id(t) in local_links:continue
    url=urllib.parse.urljoin(item['link'],t['href']);p=urllib.parse.urlsplit(url)
    if p.hostname in OWN and Path(p.path).suffix.lower() in DOWNLOAD_EXT:
     t['href']=relative(self.assets.get(url,'downloads'),page)
    else:t['href']=self.link(url,page)
    t.attrs.pop('target',None)
  after=metrics(str(s))
  if before!=after:raise ValueError('Code/table preservation mismatch for '+str(item['id']))
  self.preservation.append(dict(id=item['id'],url=item['link'],pre_blocks=len(before['code']),tables=len(before['tables']),exact_code_and_table_cells=True))
  if item.get('_featured_url') and item['_featured_url'] not in raw:
   asset=self.assets.get(item['_featured_url']);s.insert(0,BeautifulSoup('<figure><img src="'+relative(asset,page)+'" alt="'+html.escape(item.get('_featured_alt',''),quote=True)+'"><figcaption>Preserved featured image</figcaption></figure>','html.parser'))
  if video and not used:s.append(BeautifulSoup('<section><h2>Preserved companion video</h2><p class="notice">Archive addition: this available original is included locally for preservation; this does not change the live article.</p>'+self.video_markup(video,page)+'</section>','html.parser'))
  return str(s)
 def page(self,path,title,body,extra='',source=None):
  path=Path(path);css=relative(Path('assets/css/site.css'),path);nav=''.join('<a href="'+relative(Path(p),path)+'">'+n+'</a> ' for n,p in [('Home','index.html'),('Articles','articles/index.html'),('Pages','pages/index.html'),('Categories','categories/index.html'),('Search','search/index.html'),('Videos','videos/index.html')])
  origin='<p class="meta">Original publication: '+html.escape(source)+'</p>' if source else ''
  doc='<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex,nofollow"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src \'self\' file: data:; media-src \'self\' file:; style-src \'self\' file:; script-src \'self\' file:; connect-src \'none\'; frame-src \'none\'; object-src \'none\'; base-uri \'none\'; form-action \'none\'"><title>'+html.escape(title)+' | Portable website offline archive</title><link rel="stylesheet" href="'+css+'"></head><body><header><strong>Portable public-content archive</strong><nav>'+nav+'</nav></header><main><article><h1>'+html.escape(title)+'</h1>'+origin+body+'</article></main><footer>Snapshot '+self.build+'. Read-only offline copy. External reference links need Internet. WordPress services, comments and forms are not provided. Nothing here executes tutorial commands.</footer>'+extra+'</body></html>'
  full=self.site/path;full.parent.mkdir(parents=True,exist_ok=True);full.write_text(doc,encoding='utf-8')
 def index(self,path,title,items):
  body='<ul>'+''.join('<li><a href="'+relative(page_path(i['link']),Path(path))+'">'+html.escape(BeautifulSoup(i['title']['rendered'],'html.parser').get_text())+'</a></li>' for i in items)+'</ul>';self.page(path,title,body)
