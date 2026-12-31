import json,sys,unittest
from pathlib import Path
here=Path(__file__).resolve().parent;sys.path.insert(0,str(here))
suite=unittest.TestSuite(unittest.defaultTestLoader.discover(str(here),pattern=pattern) for pattern in ['test_archive.py','test_improvements.py','test_public_release.py'])
result=unittest.TextTestRunner(verbosity=2).run(suite)
report=dict(tests=result.testsRun,failures=len(result.failures),errors=len(result.errors),passed=result.wasSuccessful())
(here/'test-results.json').write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report));raise SystemExit(0 if report['passed'] else 1)
