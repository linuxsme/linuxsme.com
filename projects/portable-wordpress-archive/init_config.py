"""Create NEW local configuration. Refuses overwriting an existing config."""
import argparse,json,urllib.parse
from pathlib import Path

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--site',required=True);p.add_argument('--output',required=True)
    p.add_argument('--api-base');p.add_argument('--wordpress-com-site')
    p.add_argument('--asset-host',action='append',default=[])
    p.add_argument('--chrome',default=r'C:\Program Files\Google\Chrome\Application\chrome.exe')
    a=p.parse_args();here=Path(__file__).resolve().parent;cfg=here/'config.json'
    site=a.site.rstrip('/');u=urllib.parse.urlsplit(site)
    if u.scheme!='https' or not u.hostname or u.path or u.query or u.fragment or u.username or u.password:raise ValueError('Use an HTTPS origin with pretty permalinks')
    if not Path(a.chrome).is_file():raise ValueError('Chrome executable not found; pass --chrome')
    value=dict(site_url=site,api_base=a.api_base or site+'/wp-json/wp/v2/',output_root=str(Path(a.output).resolve()),owned_asset_hosts=a.asset_host,videos_manifest=str(here/'videos.json'),chrome_path=str(Path(a.chrome).resolve()),browser_timeout_seconds=1800,monitoring=dict(grace_hours=24,stale_after_days=9,slow_build_seconds=7200),retention=dict(mode='preview-only',recent_successes=8,monthly_periods=12,review_failed_after_days=30))
    if a.wordpress_com_site:value['wordpress_com_site']=a.wordpress_com_site
    with cfg.open('x',encoding='utf-8') as out:json.dump(value,out,indent=2)
    print('Created config.json. Review it before the first build.')
if __name__=='__main__':main()
