import json,tempfile,unittest,urllib.parse
from pathlib import Path
from unittest.mock import patch
import archive_common as common
import archive_builder as builder
from archive_html import Renderer
from archive_verify import validate,zip_verified
class TestArchive(unittest.TestCase):
 def test_pagination_over100(self):
  def api(u):
   page=int(urllib.parse.parse_qs(urllib.parse.urlsplit(u).query)['page'][0]);rows=[{'id':i} for i in range(1,101)] if page==1 else [{'id':101}];return rows,{'X-WP-Total':'101','X-WP-TotalPages':'2'}
  with patch.object(common,'api_json',side_effect=api):rows,meta=common.enumerate_api('posts')
  self.assertEqual(len(rows),101);self.assertEqual(meta['pages_fetched'],2)
 def test_duplicate_pagination_refused(self):
  with patch.object(common,'api_json',return_value=([{'id':1},{'id':1}],{'X-WP-Total':'2','X-WP-TotalPages':'1'})):
   with self.assertRaises(ValueError):common.enumerate_api('posts')
 def test_path_escape(self):
  for u in ['https://example.com/../x/','https://example.com/%2e%2e/x/','https://example.com/a%5cb/']:
   with self.assertRaises(ValueError):common.page_path(u)
 def test_private_http_refused(self):
  with self.assertRaises(ValueError):common.check_url('http://example.com/a')
  with patch.object(common.socket,'getaddrinfo',return_value=[(2,1,6,'',('127.0.0.1',443))]):
   with self.assertRaises(ValueError):common.check_url('https://example.org/a')
 def test_exact_code_table_and_active_removal(self):
  raw='<p>Unicode: ÃƒÆ’Ã†â€™Ãƒâ€šÃ‚Â ÃƒÆ’Ã¢â‚¬Å¡Ãƒâ€šÃ‚Â°ÃƒÆ’Ã¢â‚¬Å¡Ãƒâ€šÃ‚Â¤ÃƒÆ’Ã†â€™Ãƒâ€šÃ‚Â ÃƒÆ’Ã¢â‚¬Å¡Ãƒâ€šÃ‚Â±ÃƒÆ’Ã‚Â¢ÃƒÂ¢Ã¢â‚¬Å¡Ã‚Â¬Ãƒâ€šÃ‚Â ÃƒÆ’Ã†â€™Ãƒâ€šÃ‚Â ÃƒÆ’Ã¢â‚¬Å¡Ãƒâ€šÃ‚Â°ÃƒÆ’Ã¢â‚¬Å¡Ãƒâ€šÃ‚Â²ÃƒÆ’Ã†â€™Ãƒâ€šÃ‚Â ÃƒÆ’Ã¢â‚¬Å¡Ãƒâ€šÃ‚Â±ÃƒÆ’Ã¢â‚¬Å¡Ãƒâ€šÃ‚ÂÃƒÆ’Ã†â€™Ãƒâ€šÃ‚Â ÃƒÆ’Ã¢â‚¬Å¡Ãƒâ€šÃ‚Â°ÃƒÆ’Ã‚Â¢ÃƒÂ¢Ã¢â‚¬Å¡Ã‚Â¬ÃƒÂ¢Ã¢â€šÂ¬Ã‚ÂÃƒÆ’Ã†â€™Ãƒâ€šÃ‚Â ÃƒÆ’Ã¢â‚¬Å¡Ãƒâ€šÃ‚Â±ÃƒÆ’Ã¢â‚¬Å¡Ãƒâ€šÃ‚Â &amp; symbols</p><pre><code> a &lt; b\n\tprint("ÃƒÆ’Ã†â€™Ãƒâ€ Ã¢â‚¬â„¢ÃƒÆ’Ã¢â‚¬Å¡Ãƒâ€šÃ‚Â©")\n</code></pre><table><tr><td> A </td><td>ÃƒÆ’Ã†â€™Ãƒâ€ Ã¢â‚¬â„¢ÃƒÆ’Ã¢â‚¬Å¡Ãƒâ€šÃ‚Â©</td></tr></table><script>BAD()</script><p onclick="BAD()">Keep me</p>'
  r=Renderer('.',None,{'/a/':Path('a/index.html')},{},'test');i={'id':1,'link':'https://example.com/a/','content':{'rendered':raw}}
  output=r.content(i,Path('a/index.html'));self.assertEqual(common.metrics(raw),common.metrics(output));self.assertNotIn('onclick',output);self.assertNotIn('<script',output);self.assertIn('ÃƒÆ’Ã†â€™Ãƒâ€šÃ‚Â ÃƒÆ’Ã¢â‚¬Å¡Ãƒâ€šÃ‚Â°ÃƒÆ’Ã¢â‚¬Å¡Ãƒâ€šÃ‚Â¤ÃƒÆ’Ã†â€™Ãƒâ€šÃ‚Â ÃƒÆ’Ã¢â‚¬Å¡Ãƒâ€šÃ‚Â±ÃƒÆ’Ã‚Â¢ÃƒÂ¢Ã¢â‚¬Å¡Ã‚Â¬Ãƒâ€šÃ‚Â ÃƒÆ’Ã†â€™Ãƒâ€šÃ‚Â ÃƒÆ’Ã¢â‚¬Å¡Ãƒâ€šÃ‚Â°ÃƒÆ’Ã¢â‚¬Å¡Ãƒâ€šÃ‚Â²ÃƒÆ’Ã†â€™Ãƒâ€šÃ‚Â ÃƒÆ’Ã¢â‚¬Å¡Ãƒâ€šÃ‚Â±ÃƒÆ’Ã¢â‚¬Å¡Ãƒâ€šÃ‚ÂÃƒÆ’Ã†â€™Ãƒâ€šÃ‚Â ÃƒÆ’Ã¢â‚¬Å¡Ãƒâ€šÃ‚Â°ÃƒÆ’Ã‚Â¢ÃƒÂ¢Ã¢â‚¬Å¡Ã‚Â¬ÃƒÂ¢Ã¢â€šÂ¬Ã‚ÂÃƒÆ’Ã†â€™Ãƒâ€šÃ‚Â ÃƒÆ’Ã¢â‚¬Å¡Ãƒâ€šÃ‚Â±ÃƒÆ’Ã¢â‚¬Å¡Ãƒâ€šÃ‚Â',output)
 def test_missing_video_fails(self):
  from archive_assets import accepted_videos
  with tempfile.TemporaryDirectory() as td:
   manifest=Path(td)/'videos.json';manifest.write_text('[{"source_url":"https://example.com/a/","local_path":"missing.mp4","bytes":1,"sha256":"'+'a'*64+'","duration_seconds":1}]')
   with self.assertRaises(ValueError):accepted_videos({'videos_manifest':str(manifest)})

 def test_relative_internal_anchor(self):
  r=Renderer('.',None,{'/a/':Path('a/index.html')},{},'test');self.assertEqual(r.link('https://example.com/a/#one',Path('b/index.html')),'../a/index.html#one')
 def test_validation_and_zip(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);site=root/'site';site.mkdir();(site/'index.html').write_text('<a href="other.html#one">Other</a><a href="https://example.com">Reference</a>');(site/'other.html').write_text('<h2 id="one">One</h2>')
   self.assertTrue(validate(site)['passed']);self.assertTrue(zip_verified(site,root/'test.zip')['all_member_hashes_match'])
   (site/'index.html').write_text('<img src="https://example.com/a.jpg">')
   with self.assertRaises(ValueError):validate(site)
 def test_failure_retains_previous_good(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);config=root/'config.json';config.write_text(json.dumps({'output_root':tmp}));latest=root/'latest-success.json';latest.write_text('{"old":true}');(root/'OPEN-LATEST.html').write_text('OLD')
   with patch.object(builder,'build',side_effect=ValueError('simulated failure')),patch('sys.argv',['archive_builder','--config',str(config)]):self.assertEqual(builder.main(),1)
   self.assertEqual(latest.read_text(),'{"old":true}');self.assertEqual((root/'OPEN-LATEST.html').read_text(),'OLD');self.assertEqual(json.loads((root/'last-run.json').read_text())['status'],'failed')
 def test_private_content_refused(self):
  with tempfile.TemporaryDirectory() as tmp:
   cfg={'output_root':tmp}
   data=[{'id':1,'status':'private','content':{'rendered':'SECRET'}}]
   with patch.object(builder,'enumerate_api',return_value=(data,{'total':1})),patch.object(builder.shutil,'disk_usage',return_value=type('Space',(),{'free':10*1024**3})()):
    with self.assertRaisesRegex(ValueError,'nonpublic'):builder.build(cfg)
 def test_changed_totals_refused(self):
  calls=[([{'id':i} for i in range(100)],{'X-WP-Total':'101','X-WP-TotalPages':'2'}),([{'id':100}],{'X-WP-Total':'102','X-WP-TotalPages':'2'})]
  with patch.object(common,'api_json',side_effect=calls):
   with self.assertRaisesRegex(ValueError,'Inventory changed'):common.enumerate_api('posts')
 def test_svg_self_contained_css(self):
  from archive_assets import Assets
  with tempfile.TemporaryDirectory() as tmp:
   svg=Path(tmp)/'a.svg';svg.write_text('<svg xmlns="http://www.w3.org/2000/svg"><style>.a{fill:red;marker-end:url(#arrow)}</style><path class="a"/></svg>');Assets.check_svg(svg)
   for bad in ['<script>bad()</script>','<style>@import "https://example.org/a.css";</style>','<style>.a{fill:url(https://example.org/a.svg)}</style>','<path onclick="bad()"/>']:
    svg.write_text('<svg xmlns="http://www.w3.org/2000/svg">'+bad+'</svg>')
    with self.assertRaises(ValueError):Assets.check_svg(svg)
 def test_malformed_svg_repair_retains_original(self):
  from archive_assets import Assets
  from archive_common import digest
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);a=Assets(root,root/'site',{});svg=root/'a.svg';raw=b'<svg xmlns="http://www.w3.org/2000/svg"><text>Review & version</text></svg>';svg.write_bytes(raw);r=a.prepare_svg(svg,'abc');self.assertEqual(r['ampersands_escaped'],1);self.assertEqual((root/'cache/abc.original.bin').read_bytes(),raw);self.assertIn('&amp;',svg.read_text());self.assertEqual(r['original_sha256'],digest(root/'cache/abc.original.bin'))
 def test_pdf_object_local_link_not_downloaded_twice(self):
  class FakeAssets:
   def __init__(self):self.calls=[]
   def get(self,url,kind):self.calls.append(url);return Path('assets/downloads/test.pdf')
  a=FakeAssets();r=Renderer('.',a,{'/a/':Path('a/index.html')},{},'test');i={'id':1,'link':'https://example.com/a/','content':{'rendered':'<object data="https://example.com/original.pdf"></object>'}};output=r.content(i,Path('a/index.html'));self.assertEqual(a.calls,['https://example.com/original.pdf']);self.assertIn('../assets/downloads/test.pdf',output)
 def test_series_random_ids_normalized_but_content_not_ignored(self):
  a=[{'content':{'rendered':'<input id="collapsible-series-mcp6b2272d1bbbaa"><p>Keep this text</p>'}}];b=[{'content':{'rendered':'<input id="collapsible-series-mcp6b22763cd163e"><p>Keep this text</p>'}}]
  self.assertEqual(builder.stable_inventory(a),builder.stable_inventory(b));b[0]['content']['rendered']=b[0]['content']['rendered'].replace('Keep','Change');self.assertNotEqual(builder.stable_inventory(a),builder.stable_inventory(b))
 def test_atomic_copy_overwrites_destination_not_source(self):
  with tempfile.TemporaryDirectory() as tmp:
   a=Path(tmp)/'source';b=Path(tmp)/'dest';a.write_bytes(b'SOURCE');b.write_bytes(b'OLD');common.copy_file(a,b);self.assertEqual(a.read_bytes(),b'SOURCE');self.assertEqual(b.read_bytes(),b'SOURCE')
   with self.assertRaises(ValueError):common.copy_file(a,a)
if __name__=='__main__':unittest.main(verbosity=2)
