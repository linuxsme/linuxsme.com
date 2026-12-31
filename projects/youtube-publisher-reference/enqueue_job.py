from pathlib import Path
import argparse,json,os,tempfile
from youtube_publisher import read_json,validate_job,Invalid

def enqueue(source,queue,media_root):
    if queue.is_symlink():raise Invalid('Linked queue directory')
    queue.mkdir(parents=True,exist_ok=True)
    raw=read_json(source)
    validate_job(raw,media_root)
    # Store original reviewed metadata, NOT the generated publisher-marker description.
    payload=(json.dumps(raw,indent=2,ensure_ascii=False)+'\n').encode('utf-8')
    destination=queue/(raw['job_key']+'.json')
    if destination.exists():
        if destination.is_symlink() or destination.read_bytes()!=payload:
            raise Invalid('Existing queued job differs; review it rather than overwrite')
        return {'job_key':raw['job_key'],'queued':False,'already_present':True}
    name=None
    try:
        with tempfile.NamedTemporaryFile(dir=queue,prefix='.enqueue-',suffix='.pending',delete=False) as f:
            name=Path(f.name);f.write(payload);f.flush();os.fsync(f.fileno())
        # Atomic exclusive publication on a local filesystem supporting hard links.
        os.link(name,destination)
    finally:
        if name is not None and name.exists():name.unlink()
    return {'job_key':raw['job_key'],'queued':True,'upload_performed':False}

def main():
    parser=argparse.ArgumentParser(description='Validate and atomically enqueue an already accepted video; no OAuth or network.')
    parser.add_argument('--manifest',type=Path,required=True)
    parser.add_argument('--queue',type=Path,required=True)
    parser.add_argument('--media-root',type=Path,required=True)
    args=parser.parse_args()
    try:print(json.dumps(enqueue(args.manifest,args.queue,args.media_root),indent=2));return 0
    except (Invalid,OSError):print('Queue validation or exclusive publication failed; nothing was uploaded.');return 2
if __name__=='__main__':raise SystemExit(main())
