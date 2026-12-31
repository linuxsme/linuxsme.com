"""Create one Linux-only disposable fixture; never enroll an existing path."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

CONTENT = b"managed=true\nchannel=stable\n"

def baseline(root):
    return {"drift_root": str(root), "expected_sha256": hashlib.sha256(CONTENT).hexdigest()}

def main():
    if sys.platform != "linux":
        raise SystemExit("Run this helper on your disposable Linux controller.")
    state = Path("fixture.json")
    if state.exists():
        raise SystemExit("fixture.json already exists; do not overwrite the original baseline.")
    root = Path(tempfile.mkdtemp(prefix="linuxsme-drift.", dir="/tmp"))
    target = root / "app.conf"
    with target.open("xb") as stream:
        stream.write(CONTENT)
    os.chmod(target, 0o640)
    with state.open("x", encoding="utf-8") as stream:
        json.dump(baseline(root), stream, indent=2)
    print("Created one sandbox; baseline saved in fixture.json.")

if __name__ == "__main__":
    main()
