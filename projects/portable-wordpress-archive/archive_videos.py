"""Validated owner-supplied MP4s. Never downloads from YouTube or reads SSH keys."""
import json,math,re
from pathlib import Path
from archive_common import canonical_key,digest

def video_manifest(config):
    name=config.get('videos_manifest')
    if not name:return []
    manifest=Path(name)
    rows=json.loads(manifest.read_text(encoding='utf-8-sig'))
    if not isinstance(rows,list):raise ValueError('Video manifest must be a JSON list')
    seen=set();result=[]
    for value in rows:
        if not isinstance(value,dict) or set(value)!={'source_url','local_path','bytes','sha256','duration_seconds'}:raise ValueError('Use exactly the five documented video fields')
        key=canonical_key(value['source_url'])
        if key is None or key in seen:raise ValueError('Video article must belong to the site; one original per article')
        seen.add(key);path=Path(value['local_path'])
        if not path.is_absolute():path=manifest.parent/path
        path=path.resolve()
        if not path.is_file() or path.suffix.lower()!='.mp4':raise ValueError('Supplied local MP4 is missing')
        if type(value['bytes']) is not int or value['bytes']<=0 or path.stat().st_size!=value['bytes']:raise ValueError('Video size mismatch')
        if not isinstance(value['sha256'],str) or not re.fullmatch('[a-f0-9]{64}',value['sha256']) or digest(path)!=value['sha256']:raise ValueError('Video SHA256 mismatch')
        duration=value['duration_seconds']
        if type(duration) not in (int,float) or not math.isfinite(duration) or duration<=0:raise ValueError('Supply a positive finite duration in seconds')
        result.append(dict(value,local_path=str(path)))
    return result
