import json,os,subprocess,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import archive_common as c
from archive_videos import video_manifest
from verify_restore import verify_zip
from archive_verify import zip_verified

class PublicRelease(unittest.TestCase):
 def test_empty_video_manifest(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td)/'videos.json';p.write_text('[]');self.assertEqual(video_manifest({'videos_manifest':str(p)}),[])
 def test_valid_owner_video(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);mp4=p/'original.mp4';mp4.write_bytes(b'fixture-not-real-video')
   row=dict(source_url='https://example.com/a/',local_path='original.mp4',bytes=mp4.stat().st_size,sha256=c.digest(mp4),duration_seconds=1)
   manifest=p/'videos.json';manifest.write_text(json.dumps([row]))
   self.assertEqual(Path(video_manifest({'videos_manifest':str(manifest)})[0]['local_path']),mp4)
   row['sha256']='f'*64;manifest.write_text(json.dumps([row]))
   with self.assertRaisesRegex(ValueError,'SHA256 mismatch'):video_manifest({'videos_manifest':str(manifest)})
 def test_manifest_rejects_duplicates_and_external_articles(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);f=p/'a.mp4';f.write_bytes(b'a');m=p/'videos.json'
   row=dict(source_url='https://example.com/a/',local_path='a.mp4',bytes=1,sha256=c.digest(f),duration_seconds=1)
   m.write_text(json.dumps([row,row]))
   with self.assertRaises(ValueError):video_manifest({'videos_manifest':str(m)})
   row['source_url']='https://another.example/a/';m.write_text(json.dumps([row]))
   with self.assertRaises(ValueError):video_manifest({'videos_manifest':str(m)})
 def test_custom_site_configuration(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td)/'config.json';p.write_text(json.dumps(dict(site_url='https://owned.example',owned_asset_hosts=['media.owned.example'])))
   e=os.environ.copy();e['PORTABLE_ARCHIVE_CONFIG']=str(p)
   r=subprocess.run([sys.executable,'-c',"import archive_common as c;assert c.canonical_key('https://owned.example/post/')=='/post/';assert c.canonical_key('https://example.com/post/') is None;assert 'media.owned.example' in c.OWN;assert c.API=='https://owned.example/wp-json/wp/v2/'"],env=e,cwd=Path(__file__).parent,capture_output=True,text=True)
   self.assertEqual(r.returncode,0,r.stderr)
 def test_plain_permalinks_refused(self):
  with self.assertRaises(ValueError):c.page_path('https://example.com/?p=1')
 def test_restore_verification_and_corrupt_hash(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);s=p/'site';s.mkdir();(s/'index.html').write_text('<h1>Hello</h1>');z=p/'archive.zip';meta=zip_verified(s,z)
   self.assertEqual(verify_zip(z,meta['sha256']),3)
   with self.assertRaises(ValueError):verify_zip(z,'0'*64)
 def test_no_private_path_in_browser_report_source(self):
  text=(Path(__file__).parent/'verify_browser.py').read_text(encoding='utf-8-sig');self.assertIn('[ARCHIVE_ROOT]',text)
 def test_unsafe_site_configuration_refused(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td)/'config.json';p.write_text('{"site_url":"http://example.com"}');e=os.environ.copy();e['PORTABLE_ARCHIVE_CONFIG']=str(p)
   r=subprocess.run([sys.executable,'-c','import archive_common'],env=e,cwd=Path(__file__).parent,capture_output=True,text=True)
   self.assertNotEqual(r.returncode,0)
 def test_homepage_fallback_is_present(self):
  source=(Path(__file__).parent/'archive_builder.py').read_text(encoding='utf-8')
  self.assertIn("if not any(canonical_key(i['link'])=='/' for i in items):renderer.index('index.html'",source)
 def test_generated_page_collisions_are_refused(self):
  source=(Path(__file__).parent/'archive_builder.py').read_text(encoding='utf-8')
  self.assertIn('Published URL collides with a generated utility page',source)
if __name__=='__main__':unittest.main(verbosity=2)
