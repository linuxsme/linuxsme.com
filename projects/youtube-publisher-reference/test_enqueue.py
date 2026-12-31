import json,tempfile,unittest
from pathlib import Path
import test_publisher as fixtures
from enqueue_job import enqueue
class QueueCase(fixtures.Case):
    def setUp(self):
        super().setUp();self.source=self.root/'reviewed.json';self.source.write_text(json.dumps(self.raw),encoding='utf-8');self.queue=self.root/'queue'
    def test_atomic_enqueue(self):
        self.assertTrue(enqueue(self.source,self.queue,self.media)['queued']);self.assertEqual(json.loads((self.queue/'post-42.json').read_text())['description'],self.raw['description']);self.assertEqual(list(self.queue.glob('*.pending')),[])
    def test_idempotent_enqueue(self):
        enqueue(self.source,self.queue,self.media);self.assertFalse(enqueue(self.source,self.queue,self.media)['queued'])
    def test_changed_queue_not_overwritten(self):
        enqueue(self.source,self.queue,self.media);before=(self.queue/'post-42.json').read_bytes();self.raw['title']='A changed title';self.source.write_text(json.dumps(self.raw))
        with self.assertRaises(ValueError):enqueue(self.source,self.queue,self.media)
        self.assertEqual((self.queue/'post-42.json').read_bytes(),before)
    def test_unverified_not_enqueued(self):
        self.raw['acceptance']['full_decode_passed']=False;self.source.write_text(json.dumps(self.raw))
        with self.assertRaises(ValueError):enqueue(self.source,self.queue,self.media)
        self.assertEqual(list(self.queue.glob('*.json')),[])
# Avoid counting inherited base tests twice in normal discovery.
for name in list(vars(fixtures.Case)):
    if name.startswith('test_'):setattr(QueueCase,name,None)
if __name__=='__main__':unittest.main(verbosity=2)
