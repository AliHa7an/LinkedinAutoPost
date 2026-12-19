"""Check LINKEDIN_ACCESS_TOKEN is valid and track when it expires (no manual dates).

LinkedIn self-serve tokens last 60 days. We store a short fingerprint of the secret (never the
token) with the day it was first seen; a new fingerprint means a renewed token, so expiry resets.
Prints GitHub outputs: valid=true/false, days_left=N, expires_on=YYYY-MM-DD, changed=true/false.
"""
import hashlib
import json
import os
from datetime import date, timedelta

import requests

from common import ROOT, today_pkt

STATE = ROOT / "data" / "token.json"


def out(**kw):
    path = os.environ.get("GITHUB_OUTPUT")
    for k, v in kw.items():
        print(f"{k}={v}")
        if path:
            with open(path, "a") as f:
                f.write(f"{k}={v}\n")


token = os.environ.get("LINKEDIN_ACCESS_TOKEN", "").strip()
fp = hashlib.sha256(token.encode()).hexdigest()[:10] if token else ""
code = 0
if token:
    try:
        code = requests.get("https://api.linkedin.com/v2/userinfo",
                            headers={"Authorization": f"Bearer {token}"}, timeout=30).status_code
    except requests.RequestException as e:
        print(f"network error: {e}")
valid = code == 200
state = json.loads(STATE.read_text()) if STATE.exists() else {}
changed = bool(fp) and state.get("fingerprint") != fp
if changed:
    today = date.fromisoformat(today_pkt())
    state = {"fingerprint": fp, "first_seen": today.isoformat(),
             "expires_on": (today + timedelta(days=60)).isoformat()}
    STATE.write_text(json.dumps(state, indent=2) + "\n")
exp = state.get("expires_on", "")
days = (date.fromisoformat(exp) - date.fromisoformat(today_pkt())).days if exp else -1
print(f"LinkedIn token: HTTP {code} (fingerprint {fp or 'none'}), expires {exp or 'unknown'} ({days} days left)")
out(valid=str(valid).lower(), days_left=days, expires_on=exp, changed=str(changed).lower())
