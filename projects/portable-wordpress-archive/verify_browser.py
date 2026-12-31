"""Isolated existing Chrome; all page HTTP(S)/WS requests blocked. No normal profile."""
import base64,json,os,subprocess,sys,tempfile,time,uuid
from pathlib import Path
import requests,websocket
from bs4 import BeautifulSoup
site=Path(sys.argv[1]).resolve();out=Path(sys.argv[2]);profile=Path(tempfile.gettempdir())/('linuxsme-archive-browser-'+uuid.uuid4().hex)
chrome=os.environ.get('PORTABLE_ARCHIVE_CHROME',r'C:\Program Files\Google\Chrome\Application\chrome.exe')
if not Path(chrome).is_file():raise ValueError('Chrome not found. Set chrome_path in config.json to your reviewed installed Chrome executable.')
p=subprocess.Popen([chrome,'--headless=new','--disable-gpu','--no-first-run','--no-default-browser-check','--disable-background-networking','--remote-debugging-address=127.0.0.1','--remote-debugging-port=0','--user-data-dir='+str(profile),'about:blank'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
ws=None;seq=0;events=[];report={'passed':False,'pages':[],'videos':[],'external_runtime_attempts':[]}
try:
 for _ in range(150):
  if (profile/'DevToolsActivePort').exists():break
  time.sleep(.2)
 port=int((profile/'DevToolsActivePort').read_text().splitlines()[0]);tab=requests.get(f'http://127.0.0.1:{port}/json/list',timeout=10).json()[0];ws=websocket.create_connection(tab['webSocketDebuggerUrl'],timeout=90,suppress_origin=True)
 def c(method,params=None):
  global seq
  seq+=1;ws.send(json.dumps({'id':seq,'method':method,'params':params or {}}))
  while True:
   m=json.loads(ws.recv())
   if 'method' in m:events.append(m)
   if m.get('id')==seq:
    if 'error' in m:raise RuntimeError(m['error'])
    return m.get('result',{})
 def js(expr):
  r=c('Runtime.evaluate',{'expression':expr,'returnByValue':True,'awaitPromise':True})
  if r.get('exceptionDetails'):raise RuntimeError(r['exceptionDetails'])
  return r['result'].get('value')
 def nav(f):
  c('Page.navigate',{'url':f.as_uri()})
  for _ in range(200):
   time.sleep(.05)
   if js("document.readyState==='complete' && decodeURIComponent(location.href).toLowerCase()===decodeURIComponent("+json.dumps(f.as_uri())+").toLowerCase()"):return
  raise RuntimeError('Page load timeout '+str(f))
 c('Page.enable');c('Runtime.enable');c('Network.enable');c('Network.setCacheDisabled',{'cacheDisabled':True});c('Network.setBlockedURLs',{'urls':['http://*','https://*','ws://*','wss://*']});c('Emulation.setDeviceMetricsOverride',{'width':1280,'height':1000,'deviceScaleFactor':1,'mobile':False})
 for f in sorted(site.rglob('*.html')):
  nav(f);r=js("({title:document.title,images:document.images.length,badImages:[...document.images].filter(x=>!x.complete||!x.naturalWidth).map(x=>x.src),forms:document.querySelectorAll('form,iframe,object,embed').length})");r['page']=f.relative_to(site).as_posix();report['pages'].append(r)
  if r['badImages'] or r['forms']:raise RuntimeError('Offline image/active-element failure '+json.dumps(r))
 search=site/'search/index.html';nav(search)
 result=js("""(()=>{const d=JSON.parse(document.getElementById('search-data').textContent);let i=document.getElementById('archive-search');const q=d.some(x=>x.text.includes('groq'))?'groq':(d.length?d[0].title.toLocaleLowerCase():'');i.value=q;i.dispatchEvent(new Event('input'));return {query:q,expected:d.filter(x=>q.split(/\\s+/).filter(Boolean).every(t=>x.text.includes(t))).length,count:document.querySelectorAll('#search-results a').length,text:document.getElementById('search-count').textContent,links:[...document.querySelectorAll('#search-results a')].map(a=>a.href)}})()""");report['search']=result
 if result['count']!=min(50,result['expected']):raise RuntimeError('Local paginated search script failed')
 paging=js("""(()=>{let i=document.getElementById('archive-search');i.value='';i.dispatchEvent(new Event('input'));const all=JSON.parse(document.getElementById('search-data').textContent).length;const seen=[];let pages=0;do{seen.push(...[...document.querySelectorAll('#search-results a')].map(a=>a.href));pages++;let n=document.getElementById('search-next');if(!n||n.disabled)break;n.click()}while(pages<=Math.ceil(all/50)+1);return {total:all,seen:seen.length,unique:new Set(seen).size,pages,passed:seen.length===all&&new Set(seen).size===all}})()""");report['search_pagination']=paging
 if not paging['passed']:raise RuntimeError('Not all search results were reachable')
 for v in json.loads((site/'video-manifest.json').read_text()):
  url=(site/v['path']).as_uri();r=js("new Promise(resolve=>{let v=document.createElement('video');v.preload='auto';document.body.append(v);let timer=setTimeout(()=>resolve({error:'timeout'}),30000);v.onerror=()=>{clearTimeout(timer);resolve({error:'media error',code:v.error.code})};v.onloadedmetadata=()=>{let d=v.duration;v.onseeked=()=>{clearTimeout(timer);resolve({duration:d,seeked:v.currentTime,width:v.videoWidth,height:v.videoHeight});v.remove()};v.currentTime=Math.min(2,d/2)};v.src="+json.dumps(url)+"})");r['path']=v['path'];report['videos'].append(r)
  if 'error' in r or abs(r['duration']-v['duration_seconds'])>1 or r['width']<=0 or r['height']<=0:raise RuntimeError('Local MP4 validation failed '+json.dumps(r))
 screenshots=0
 candidates=['index.html']
 candidates=[x for x in candidates if (site/x).is_file()]
 for f in sorted(site.rglob('*.html')):
  rel=f.relative_to(site).as_posix()
  if rel not in candidates and len(candidates)<3:candidates.append(rel)
 for rel in candidates:
  for width in (1280,390):
   c('Emulation.setDeviceMetricsOverride',{'width':width,'height':1100,'deviceScaleFactor':1,'mobile':width==390});nav(site/rel);shot=c('Page.captureScreenshot',{'format':'png'});name=rel.replace('/','-')+'-'+str(width)+'.png';(out.parent/name).write_bytes(base64.b64decode(shot['data']));screenshots+=1
 for e in events:
  if e.get('method')=='Network.requestWillBeSent':
   u=e['params']['request']['url']
   if u.startswith(('http:','https:','ws:','wss:')):report['external_runtime_attempts'].append(u)
 if report['external_runtime_attempts']:raise RuntimeError('Page attempted external runtime request')
 report['passed']=True;report['summary']={'html_pages_loaded':len(report['pages']),'images_checked':sum(r['images'] for r in report['pages']),'mp4_metadata_and_seek_checks':len(report['videos']),'local_search_passed':True,'external_runtime_attempts':0,'http_https_ws_wss_blocked':True,'screenshots':screenshots,'all_search_results_reachable':paging['passed']}
except Exception as e:report['error']=str(e);raise
finally:
 out.write_text(json.dumps(report,ensure_ascii=False,indent=2).replace(site.as_uri(),'[ARCHIVE_ROOT]'),encoding='utf-8')
 if ws:ws.close()
 p.terminate()
 try:p.wait(timeout=10)
 except subprocess.TimeoutExpired:p.kill()
