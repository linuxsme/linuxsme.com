import json, time
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise HTTPError(req.full_url, code, 'redirect refused', headers, fp)

def probe(url, allowed_urls):
    if url not in allowed_urls:
        raise ValueError('URL is not explicitly approved')
    start = time.monotonic()
    try:
        req = Request(url, headers={'User-Agent':'LinuxSME-Health-Lab/1.0'})
        with build_opener(NoRedirect).open(req, timeout=3) as response:
            status = response.status
        outcome = 'http-200' if status == 200 else 'unexpected-status'
    except HTTPError as error:
        status, outcome = error.code, 'http-error-or-redirect'
        error.close()
    except (URLError, OSError, TimeoutError):
        status, outcome = None, 'connection-error'
    return {'status':status,'outcome':outcome,
            'elapsed_ms':round((time.monotonic()-start)*1000,2)}

if __name__ == '__main__':
    url='http://127.0.0.1:8008/'
    print(json.dumps(probe(url,{url}),indent=2))
