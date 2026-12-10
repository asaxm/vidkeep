"""Set the site's access code without the hosting dashboard: writes only a scrypt hash to
app/access_code.scrypt (the plain code is never stored). Commit and push to deploy.

    python scripts/set_access_code.py            # prompts for the code
    python scripts/set_access_code.py --off      # remove the gate file (ACCESS_CODE env applies again)
"""
import getpass
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.config import ACCESS_CODE_HASH_FILE  # noqa: E402
from app.main import check_code_hash, hash_code  # noqa: E402

if "--off" in sys.argv:
    if os.path.exists(ACCESS_CODE_HASH_FILE):
        os.remove(ACCESS_CODE_HASH_FILE)
    print("access code file removed")
    sys.exit(0)
code = (os.environ.get("NEW_ACCESS_CODE") or getpass.getpass("New access code: ")).strip()
if len(code) < 4:
    sys.exit("too short")
h = hash_code(code)
assert check_code_hash(code, h)
with open(ACCESS_CODE_HASH_FILE, "w", encoding="ascii") as fh:
    fh.write(h + "\n")
print("written", ACCESS_CODE_HASH_FILE)
