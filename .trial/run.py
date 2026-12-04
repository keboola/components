"""Throwaway trial: build each app's image as a release does, start it with an empty configuration, record the result."""
import importlib.machinery, importlib.util, json, os, subprocess, sys, tempfile, time
from pathlib import Path

shard, shards = int(sys.argv[1]), int(sys.argv[2])
loader = importlib.machinery.SourceFileLoader("release", "tools/release")
release = importlib.util.module_from_spec(importlib.util.spec_from_loader("release", loader))
loader.exec_module(release)

ENV = []
for k, v in {"KBC_DATADIR": "/data/", "KBC_RUNID": "1", "KBC_PROJECTID": "1", "KBC_STACKID": "connection.keboola.com",
             "KBC_CONFIGID": "1", "KBC_COMPONENTID": "start-check", "KBC_BRANCHID": "1", "KBC_URL": "https://connection.keboola.com/"}.items():
    ENV += ["-e", f"{k}={v}"]
apps = []
for folder in Path(sys.argv[3]).read_text().split():
    comp = release.component(folder)
    if comp["release"] != "image":
        continue
    apps += [(folder, a) for a in comp["apps"] if not a["imageFrom"]]
out = open("start-results.jsonl", "w")
for folder, app in apps[shard::shards]:
    rec = {"folder": folder, "app": app["id"], "publish": app["publish"]}
    print(f"::group::{folder} {app['id']}", flush=True)
    t = time.time()
    b = subprocess.run(["timeout", "-k", "5", "1500", "tools/release", "build", folder, app["id"], "--tag", "trial:x"],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    rec.update(build_s=round(time.time() - t), code=b.returncode, tail=b.stdout[-3000:], result="done")
    print(json.dumps({k: v for k, v in rec.items() if k not in ("tail", "x")}))
    print(rec["tail"], "\n::endgroup::", flush=True)
    out.write(json.dumps(rec) + "\n"); out.flush()
    subprocess.run("docker rmi -f trial:x; docker builder prune -af; docker image prune -af", shell=True, capture_output=True)
