"""Verify a saved ZIP and optionally restore it into a NEW folder. Never executes content."""
import argparse,hashlib,json,ntpath,zipfile
from pathlib import Path,PurePosixPath
from archive_common import digest
from archive_verify import validate

def verify_zip(path,expected):
    if digest(path)!=expected.lower():raise ValueError('Whole ZIP SHA256 mismatch')
    with zipfile.ZipFile(path) as z:
        names=[i.filename for i in z.infolist()]
        if len(names)!=len(set(n.lower() for n in names)):raise ValueError('Duplicate/case-colliding ZIP members')
        for info in z.infolist():
            parts=PurePosixPath(info.filename).parts
            if not parts or parts[0]!='site' or '..' in parts or '\\' in info.filename or ':' in info.filename or info.is_dir() or ((info.external_attr>>16)&0o170000)==0o120000:raise ValueError('Unsafe ZIP member')
        if z.testzip() is not None:raise ValueError('ZIP CRC check failed')
        rows=json.loads(z.read('site/file-manifest.json'));seen=set()
        for row in rows:
            name='site/'+row['path']
            if name in seen:raise ValueError('Duplicate manifest row')
            seen.add(name)
            with z.open(name) as stream:actual=hashlib.file_digest(stream,'sha256').hexdigest()
            if z.getinfo(name).file_size!=row['bytes'] or actual!=row['sha256']:raise ValueError('Manifest mismatch: '+name)
        if set(names)!=seen|{'site/file-manifest.json','site/SHA256SUMS'}:raise ValueError('Manifest/member set differs')
    return len(names)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--zip',required=True);p.add_argument('--sha256',required=True);p.add_argument('--restore-to');a=p.parse_args()
    members=verify_zip(a.zip,a.sha256)
    result=dict(passed=True,members=members,whole_zip_sha256_exact=True,crc_and_member_hashes_exact=True)
    if a.restore_to:
        target=Path(a.restore_to).resolve()
        if target.exists():raise ValueError('Restore target exists; use a new empty path')
        target.mkdir(parents=True)
        with zipfile.ZipFile(a.zip) as z:z.extractall(target)
        result['static_validation']=validate(target/'site',write_report=False)
        result['restored_to']=str(target)
    print(json.dumps(result,indent=2))
if __name__=='__main__':main()
