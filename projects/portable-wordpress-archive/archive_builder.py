"""Weekly public-content preservation. Failed candidates never replace the last good build."""
import argparse,datetime as dt,json,os,re,shutil,subprocess,sys,time,traceback,uuid
from pathlib import Path
if __name__=='__main__' and '--config' in sys.argv:
 os.environ['PORTABLE_ARCHIVE_CONFIG']=str(Path(sys.argv[sys.argv.index('--config')+1]).resolve())
from archive_common import *
from archive_assets import Assets,accepted_videos
from archive_html import Renderer
from archive_verify import validate,zip_verified
from archive_monitor import accepted_snapshot,storage_preflight,growth_report,publish_health
HERE=Path(__file__).parent
ALIASES={} # Site-specific aliases must not leak into another owner's archive.
def stable_inventory(data):
 # WP Post Series generates fresh PHP uniqid IDs per REST render. Ignore ONLY these suffixes.
 clean=json.loads(json.dumps(data))
 for i in clean:
  if isinstance(i.get('content'),dict):i['content']['rendered']=re.sub(r'(collapsible-series-[a-z0-9-]+?)[a-f0-9]{13}(?=-posts|[\x22\x27])',r'\1ARCHIVE-DYNAMIC-ID',i['content'].get('rendered',''))
 return clean

def build(cfg,resume=None):
 started=dt.datetime.now(IST);clock_start=time.perf_counter();timings={}
 root=Path(cfg['output_root']);root.mkdir(parents=True,exist_ok=True);now=dt.datetime.now(IST);bid=resume or now.strftime('%Y-%m-%d-%H%M%S')+'-'+uuid.uuid4().hex[:6];folder=within(root/'builds'/bid,root/'builds');site=folder/'site'
 if resume and (folder/'result.json').exists():raise ValueError('Refuse overwriting an accepted candidate')
 site.mkdir(parents=True,exist_ok=bool(resume))
 print('BUILD',bid,flush=True)
 if shutil.disk_usage(root).free<2*1024**3:raise ValueError('Need at least2GiB free for this preservation build')
 items=[];counts={};categories=[]
 for kind in ('posts','pages','categories'):
  data,counts[kind]=enumerate_api(kind)
  previous=folder/('public-'+kind+'.json')
  if resume and (not previous.exists() or stable_inventory(json.loads(previous.read_text(encoding='utf-8-sig')))!=stable_inventory(data)):raise ValueError('Public inventory changed; do not resume this candidate')
  save_json(previous,data)
  if kind=='categories':categories=data
  else:
   for i in data:
    if i.get('status')!='publish' or i.get('content',{}).get('protected') or i.get('password'):raise ValueError('Unexpected nonpublic item refused')
    i['_kind']=kind;items.append(i)
 print('INVENTORY',json.dumps(counts),flush=True)
 timings['inventory_seconds']=round(time.perf_counter()-clock_start,3)
 previous=accepted_snapshot(root) if (root/'latest-success.json').exists() else None
 preflight=storage_preflight(root,counts);save_json(folder/'capacity-preflight.json',preflight)
 print('CAPACITY',json.dumps(preflight),flush=True)
 asset_start=time.perf_counter()
 mapping={};taken=set()
 for i in items:
  if canonical_key(i['link']) is None:raise ValueError('Inventory item is outside configured site')
  path=page_path(i['link'])
  if str(path).lower() in taken:raise ValueError('Case-insensitive content path collision')
  taken.add(str(path).lower());mapping[canonical_key(i['link'])]=path;mapping['id:'+str(i['id'])]=path
 for c in categories:
  if canonical_key(c['link']) is None:raise ValueError('Category is outside configured site')
  mapping[canonical_key(c['link'])]=page_path(c['link'])
 extra={'/articles/':'articles/index.html','/pages/':'pages/index.html','/categories/':'categories/index.html','/videos/':'videos/index.html','/search/':'search/index.html','/sitemap/':'sitemap/index.html'}
 for k,v in extra.items():mapping[k]=Path(v)
 mapping.setdefault('/',Path('index.html'))
 reserved={'articles/index.html','pages/index.html','categories/index.html','videos/index.html'}
 if any(page_path(i['link']).as_posix() in reserved for i in items):raise ValueError('Published URL collides with a generated utility page; review/adapt output paths before archiving')
 aliases=[]
 for old,slug in ALIASES.items():
  matches=[i for i in items if i['slug']==slug]
  if not matches:
   aliases.append(dict(original=old,scope='Known archive-only alias not applied: target is no longer in public inventory'));continue
  if len(matches)!=1:raise ValueError('Ambiguous verified archive-only alias')
  mapping[old]=page_path(matches[0]['link']);aliases.append(dict(original=old,target=matches[0]['link'],scope='Archive-only known historical typo correction; WordPress unchanged'))
 assets=Assets(root,site,cfg);videos={};video_rows=[]
 for v in accepted_videos(cfg):
  key=canonical_key(v['source_url'])
  if key not in mapping:raise ValueError('Accepted video article no longer public: '+v['source_url'])
  path=assets.home_video(v);videos[key]=path;video_rows.append({k:v[k] for k in ('source_url','bytes','sha256','duration_seconds')}|{'path':path.as_posix()})
 for i in items:
  if i.get('featured_media'):
   try:
    media,_=api_json('media/'+str(i['featured_media']))
    if media.get('id')!=i['featured_media'] or not media.get('source_url'):raise ValueError('Featured media mismatch')
    i['_featured_url']=media['source_url'];i['_featured_alt']=media.get('alt_text','')
   except urllib.error.HTTPError as error:
    if error.code not in (401,403) or not WP_COM_SITE:raise
    # WordPress.com public v1.1 metadata fallback is opt-in, not authentication.
    with open_public('https://public-api.wordpress.com/rest/v1.1/sites/'+str(WP_COM_SITE)+'/posts/'+str(i['id'])) as res:
     raw=res.read(20*1024*1024+1)
     if len(raw)>20*1024*1024:raise ValueError('Oversized featured metadata')
     meta=json.loads(raw)
    if (meta.get('post_thumbnail') or {}).get('ID')!=i['featured_media'] or not meta.get('featured_image'):raise ValueError('Featured-image metadata mismatch')
    i['_featured_url']=meta['featured_image'];i['_featured_alt']=''
 timings['video_and_featured_metadata_seconds']=round(time.perf_counter()-asset_start,3);render_start=time.perf_counter()
 renderer=Renderer(site,assets,mapping,videos,bid);(site/'assets/css').mkdir(parents=True,exist_ok=True);(site/'assets/js').mkdir(parents=True,exist_ok=True)
 if not (HERE/'site.css').stat().st_size or not (HERE/'search.js').stat().st_size:raise ValueError('Required offline CSS/search source is empty')
 copy_file(HERE/'site.css',site/'assets/css/site.css');copy_file(HERE/'search.js',site/'assets/js/search.js')
 if not any(canonical_key(i['link'])=='/' for i in items):renderer.index('index.html','Archived website - published content',items)
 for i in items:
  if canonical_key(i['link']) is None:raise ValueError('Inventory item is outside configured site')
  path=page_path(i['link']);title=BeautifulSoup(i['title']['rendered'],'html.parser').get_text()
  if canonical_key(i['link']) in ('/search/','/sitemap/'):continue
  body=renderer.content(i,path);renderer.page(path,title,body,source=i['link']);print('RENDER',i['id'],flush=True)
 for kind in ('posts','pages'):renderer.index('articles/index.html' if kind=='posts' else 'pages/index.html','Published articles' if kind=='posts' else 'Published pages',[i for i in items if i['_kind']==kind])
 renderer.index('sitemap/index.html','Offline sitemap - all public articles and pages',items)
 catbody='<ul>'
 for c in categories:
  path=page_path(c['link']);members=[i for i in items if c['id'] in i.get('categories',[])];renderer.index(path,c['name'],members);catbody+='<li><a href="'+relative(path,Path('categories/index.html'))+'">'+html.escape(c['name'])+'</a></li>'
 renderer.page('categories/index.html','Categories',catbody+'</ul>')
 video_body='<ul>'+''.join('<li><a href="'+relative(mapping[canonical_key(v['source_url'])],Path('videos/index.html'))+'">'+html.escape(v['source_url'].rstrip('/').split('/')[-1])+'</a> - local MP4</li>' for v in video_rows)+'</ul>';renderer.page('videos/index.html','Preserved companion videos',video_body)
 search=[]
 for i in items:
  title=BeautifulSoup(i['title']['rendered'],'html.parser').get_text();text=title+' '+BeautifulSoup(i['content']['rendered'],'html.parser').get_text(' ',strip=True);search.append(dict(title=title,text=text.lower(),href=relative(page_path(i['link']),Path('search/index.html'))))
 data=json.dumps(search,ensure_ascii=False).replace('<','\\u003c');extra='<script id="search-data" type="application/json">'+data+'</script><script src="'+relative(Path('assets/js/search.js'),Path('search/index.html'))+'"></script>'
 renderer.page('search/index.html','Search the offline archive','<label for="archive-search">Search words</label><input id="archive-search" type="search"><p id="search-count"></p><ul id="search-results"></ul><noscript>JavaScript is disabled. Use the complete <a href="../sitemap/index.html">article and page index</a>.</noscript>',extra=extra)
 save_json(site/'inventory.json',[{k:i.get(k) for k in ('id','link','slug','date','modified','_kind')} for i in items]);save_json(site/'asset-manifest.json',list(assets.rows.values()));save_json(site/'video-manifest.json',video_rows);save_json(site/'preservation-report.json',renderer.preservation);save_json(site/'conversion-notes.json',dict(changes=renderer.notes,internal_aliases=aliases,special_pages=['Search form replaced with local search','Empty dynamic sitemap replaced with complete local index'],responsive_images='Primary image preserved locally; remote srcsets removed',style='Content-first neutral design; not theme pixel reproduction'))
 (site/'README.txt').write_text((HERE/'ARCHIVE-README.txt').read_text(encoding='utf-8-sig'),encoding='utf-8')
 timings['render_and_download_seconds']=round(time.perf_counter()-render_start,3);verify_start=time.perf_counter()
 browser_timeout=int(cfg.get('browser_timeout_seconds',1800))
 if not 60<=browser_timeout<=7200:raise ValueError('Browser verification timeout must be60..7200seconds')
 browser_env=os.environ.copy();browser_env['PORTABLE_ARCHIVE_CHROME']=cfg.get('chrome_path',r'C:\Program Files\Google\Chrome\Application\chrome.exe')
 static=validate(site);subprocess.run([sys.executable,'-X','utf8',str(HERE/'verify_browser.py'),str(site),str(folder/'browser-report.json')],check=True,timeout=browser_timeout,env=browser_env,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
 browser=json.loads((folder/'browser-report.json').read_text());assert browser['passed']
 timings['static_and_browser_verification_seconds']=round(time.perf_counter()-verify_start,3);zip_start=time.perf_counter()
 save_json(site/'browser-report.json',browser);zipinfo=zip_verified(site,folder/('linuxsme-static-'+bid+'.zip'))
 timings['zip_and_hash_verification_seconds']=round(time.perf_counter()-zip_start,3)
 growth=growth_report(site,root,counts,assets.rows,started,preflight,previous);growth['elapsed_seconds']=round(time.perf_counter()-clock_start,3);growth['stage_seconds']=timings;growth['zip_bytes']=zipinfo['bytes'];growth['browser_timeout_seconds']=browser_timeout
 save_json(folder/'growth-report.json',growth)
 result=dict(status='success',build_id=bid,created_ist=now.isoformat(),site=str(site),counts=counts,assets=len(assets.rows),videos=len(video_rows),static_validation=static,browser_validation=browser['summary'],zip=zipinfo,growth=growth)
 save_json(folder/'result.json',result)
 launch='<!doctype html><meta charset="utf-8"><title>Open Portable website archive</title><h1>Portable website latest verified archive</h1><p><a href="builds/'+bid+'/site/index.html">Open the complete offline site</a></p><p>Built '+now.isoformat()+'; all content and media are in the build folder.</p><p><a href="builds/'+bid+'/linuxsme-static-'+bid+'.zip">Open the complete portable ZIP (extract before browsing)</a></p>'
 temp=root/'OPEN-LATEST.tmp';temp.write_text(launch,encoding='utf-8');os.replace(temp,root/'OPEN-LATEST.html');save_json(root/'latest-success.json',result);save_json(root/'last-run.json',result);publish_health(cfg);return result
def main():
 parser=argparse.ArgumentParser();parser.add_argument('--config',required=True);parser.add_argument('--due-only',action='store_true');parser.add_argument('--resume-build');args=parser.parse_args();cfg=json.loads(Path(args.config).read_text(encoding='utf-8-sig'));root=Path(cfg['output_root']);root.mkdir(parents=True,exist_ok=True)
 if args.due_only and (root/'latest-success.json').exists():
  last=json.loads((root/'latest-success.json').read_text());now=dt.datetime.now(IST);sunday=(now-dt.timedelta(days=(now.weekday()+1)%7)).replace(hour=9,minute=0,second=0,microsecond=0)
  if now<sunday:sunday-=dt.timedelta(days=7)
  if dt.datetime.fromisoformat(last['created_ist'])>=sunday:print('Not due; last verified snapshot covers the latest Sunday09:00IST');return 0
 # OS byte-range locking is released even if the process is terminated. No stale lock deletion.
 import msvcrt
 with (root/'build.lock').open('a+b') as lock:
  lock.seek(0);lock.write(b'0');lock.flush();lock.seek(0)
  try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
  except OSError:print('Another archive build owns the lock');return 0
  try:
   result=build(cfg,args.resume_build);print(json.dumps(result,ensure_ascii=False),flush=True);return 0
  except Exception as e:
   save_json(root/'last-run.json',dict(status='failed',at_ist=dt.datetime.now(IST).isoformat(),error=str(e),latest_good_retained=(root/'latest-success.json').exists()));traceback.print_exc();return 1
  finally:lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)
if __name__=='__main__':sys.exit(main())
