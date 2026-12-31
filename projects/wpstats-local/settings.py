"""Non-secret settings. This tutorial intentionally targets IST reporting/scheduling."""
import json
from pathlib import Path
CONFIG = Path(__file__).with_name('config.json')
def read_config():
    if not CONFIG.is_file(): return {'site_id': '123456', 'client_id': '12345'}
    data=json.loads(CONFIG.read_text(encoding='utf-8-sig'))
    if not isinstance(data,dict): raise ValueError('config.json must be an object')
    for key in ('site_id','client_id'):
        value=str(data.get(key,''))
        if not value.isascii() or not value.isdigit() or int(value)<=0:
            raise ValueError(key+' must be a positive numeric ID')
    return data
SETTINGS=read_config()
SITE=str(SETTINGS['site_id'])
CLIENT_ID=str(SETTINGS['client_id'])
def require_config():
    if not CONFIG.is_file(): raise ValueError('Copy config.example.json to config.json and set YOUR site_id and client_id first.')
