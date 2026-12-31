"""Packaged offline regressions; no network, FFmpeg or TTS service required."""
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from parser import parse_html,verify_preservation
from renderer import Renderer,wrap_exact
from builder import split_tts,duration,timestamp

HTML="<article><h1>Test</h1><h2>Commands</h2><p>Keep all explanations.</p><pre>echo $HOME  \n\n</pre></article>"

class OfflineTests(unittest.TestCase):
    def test_title(self):
        self.assertEqual(parse_html(HTML).title,"Test")
    def test_exact_code(self):
        self.assertEqual(parse_html(HTML).slides[-1].code_block,"echo $HOME  \n\n")
    def test_missing_article(self):
        with self.assertRaises(ValueError): parse_html("<p>Not an article</p>")
    def test_empty_article(self):
        with self.assertRaises(ValueError): parse_html("<article></article>")
    def test_lossless_long_prose(self):
        r=Renderer();text="word "*2000
        self.assertEqual("".join(wrap_exact(text,r.text_font,1640)),text)
    def test_pagination(self):
        a=parse_html(HTML.replace("Keep all explanations.","Complete explanation. "*1000))
        self.assertTrue(verify_preservation(a,Renderer().paginate(a.slides))["passed"])
    def test_missing_font(self):
        with self.assertRaises(ValueError): Renderer("not-a-real-font.ttf")
    def test_real_png(self):
        r=Renderer();slides=r.paginate(parse_html(HTML).slides)
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/"sample.png";r.render(slides[-1],len(slides)-1,len(slides),p)
            with Image.open(p) as image: self.assertEqual(image.size,(1920,1080))
    def test_unicode_tts_chunks(self):
        text="café 世界 🐍 "*500;parts=split_tts(text,100)
        self.assertEqual("".join(parts),text)
        self.assertTrue(all(len(p.encode())<=100 for p in parts))
    def test_duration(self):
        with patch("builder.run",return_value='{"format":{"duration":"1.5"}}'):
            self.assertEqual(duration(Path("audio.mp3")),1.5)
    def test_invalid_duration(self):
        with patch("builder.run",return_value='{"format":{"duration":"nan"}}'):
            with self.assertRaises(RuntimeError): duration(Path("audio.mp3"))
    def test_timestamp(self):
        self.assertEqual(timestamp(102.9),"01:42")

if __name__=="__main__": unittest.main(verbosity=2)
