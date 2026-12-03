"""PR'ların CI durumunu gösterir; başarısız işlerin günlüğünden ilgili satırları basar.
Kullanım: python ci.py <pr> [<pr> ...] [--log]"""

import json
import re
import subprocess
import sys
import urllib.error
import urllib.request

out = subprocess.run(
    ["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n", capture_output=True, text=True, check=True
).stdout
tok = next(line.split("=", 1)[1] for line in out.splitlines() if line.startswith("password="))
H = {"Authorization": f"Bearer {tok}", "User-Agent": "mindex-cli", "Accept": "application/vnd.github+json"}
API = "https://api.github.com/repos/recepbulbul/Mindex/"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):  # type: ignore[no-untyped-def]
        return None


def get(u: str):  # type: ignore[no-untyped-def]
    return json.load(urllib.request.urlopen(urllib.request.Request(API + u, headers=H)))


def job_log(job_id: int) -> str:
    try:
        urllib.request.build_opener(NoRedirect).open(urllib.request.Request(API + f"actions/jobs/{job_id}/logs", headers=H))
    except urllib.error.HTTPError as e:
        if e.code in (301, 302):
            return urllib.request.urlopen(e.headers["Location"]).read().decode("utf-8", "replace")
        raise
    return ""


for pr in [a for a in sys.argv[1:] if a.isdigit()]:
    d = get(f"pulls/{pr}")
    print(f"#{pr} {d['state']} mergeable={d.get('mergeable')} {d.get('mergeable_state')}")
    for c in get(f"commits/{d['head']['sha']}/check-runs")["check_runs"]:
        print("   ", c["name"], "|", c["status"], c["conclusion"])
        if "--log" in sys.argv and c["conclusion"] == "failure":
            lines = [line[29:] for line in job_log(c["id"]).splitlines()]
            hits = [i for i, line in enumerate(lines) if re.search(r"Error|FAILED|failed|\d+ passed|flaky|✘", line)]
            for i in hits[:45]:
                print("       ", lines[i][:230].encode("ascii", "replace").decode())
