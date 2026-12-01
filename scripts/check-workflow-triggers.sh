#!/usr/bin/env bash
# check-workflow-triggers.sh: no GitHub workflow here may deploy or publish on its own.
#
# OWNER 2026-12-01: "ensure the github actions don't auto-deploy like they used to, do it on
# manual trigger" (OPS-RELEASE-SYNC-VERSIONS-1). Rules (s1-chat's reading, not owner-set):
#   1. A deploy/publish workflow takes workflow_dispatch and nothing else. Deploy/publish =
#      file name containing deploy, publish or release, or a body (comments stripped) that runs
#      `npm publish`, `twine upload`, `uv publish`, `gh release create` or `docker push`.
#   2. No other workflow (fan-out, test, CI) calls or dispatches anything: no `gh workflow run`,
#      no `.../dispatches` API call, no dispatch action, no reusable `uses: ./.github/workflows/`.
#   3. No workflow anywhere takes `workflow_run` or `workflow_call` (chains are how a push turns
#      into a deploy).
# Prints one line per workflow:  NO-AUTO-DEPLOY: <repo>: <workflow>: on=<triggers> class=<c> OK|FAIL
# Usage: scripts/check-workflow-triggers.sh [repo-root]   Exit 0 = all OK, 1 = a FAIL, 2 = unusable.
set -euo pipefail
ROOT="$(cd "${1:-$(dirname "${BASH_SOURCE[0]}")/..}" && pwd)"
exec python3 - "$ROOT" <<'PY'
import pathlib, re, sys
try:
    import yaml
except ImportError:
    print("check-workflow-triggers: PyYAML missing; cannot check (refusing)", file=sys.stderr)
    sys.exit(2)

import subprocess
root = pathlib.Path(sys.argv[1])
top = subprocess.run(["git", "-C", str(root), "rev-parse", "--show-toplevel"], capture_output=True, text=True).stdout.strip()
url = (subprocess.run(["git", "-C", str(root), "remote", "get-url", "origin"], capture_output=True, text=True).stdout.strip()
       if top and pathlib.Path(top).resolve() == root.resolve() else "")
name = re.sub(r"\.git$", "", url.rstrip("/").split("/")[-1].split(":")[-1]) if url else root.name
wfs = sorted(p for p in (root / ".github/workflows").glob("*") if p.suffix in (".yml", ".yaml"))
PUBLISH_NAME = re.compile(r"deploy|publish|release", re.I)
PUBLISH_BODY = re.compile(r"npm\s+publish|twine\s+upload|uv\s+publish|gh\s+release\s+create|docker\s+push")
CALLS = re.compile(r"gh\s+workflow\s+run|/dispatches\b|createWorkflowDispatch|createDispatchEvent|"
                   r"repository-dispatch@|workflow-dispatch@|uses:\s*\./\.github/workflows/")
bad = 0
for wf in wfs:
    text = wf.read_text()
    body = "\n".join(l for l in text.splitlines() if not l.lstrip().startswith("#"))
    try:
        on = yaml.load(text, Loader=yaml.BaseLoader).get("on")
    except Exception as e:  # unparseable = cannot prove it is manual
        print(f"NO-AUTO-DEPLOY: {name}: {wf.name}: on=? class=? FAIL unparseable ({e})"); bad += 1; continue
    trig = sorted(on) if isinstance(on, dict) else ([on] if isinstance(on, str) else list(on or []))
    cls = "deploy-publish" if (PUBLISH_NAME.search(wf.name) or PUBLISH_BODY.search(body)) else "other"
    why = []
    if cls == "deploy-publish" and trig != ["workflow_dispatch"]:
        why.append("deploy/publish workflow must be workflow_dispatch only")
    if cls == "other":
        m = CALLS.search(body)
        if m:
            why.append(f"calls or dispatches a workflow ({m.group(0).strip()})")
    chain = [t for t in trig if t in ("workflow_run", "workflow_call")]
    if chain:
        why.append(f"chained trigger {','.join(chain)}")
    print(f"NO-AUTO-DEPLOY: {name}: {wf.name}: on={','.join(trig) or '-'} class={cls} "
          + ("OK" if not why else "FAIL " + "; ".join(why)))
    bad += bool(why)
if not wfs:
    print(f"NO-AUTO-DEPLOY: {name}: (no workflows) OK")
sys.exit(1 if bad else 0)
PY
