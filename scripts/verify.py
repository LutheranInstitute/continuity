#!/usr/bin/env python3
"""Re-run every evidence check in continuity.json and render CONTINUITY.md.

Stdlib only. No secrets: GITHUB_TOKEN is used if present (only to raise the
GitHub API rate limit), never required. A deployment is "verified" only if
every check it declares passes in this run; otherwise "unverified" + reason.
Files are rewritten only when evidence changed (timestamps alone don't count),
so the daily workflow commits only on change.
Usage: python3 scripts/verify.py [--check]   (--check: exit 1 if anything unverified)
       python3 scripts/verify.py --status    (read continuity.json only, no network; exit 1 if anything unverified)
"""
import hashlib, json, os, sys, time, urllib.request, urllib.error
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANIFEST = os.path.join(ROOT, "continuity.json")
RENDER = os.path.join(ROOT, "CONTINUITY.md")
UA = "ae-continuity-verify/0.1 (+https://github.com/LutheranInstitute/continuity)"
NOW = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
_cache = {}

def fetch(url, api=False, tries=3):
    if url in _cache: return _cache[url]
    h = {"User-Agent": UA}
    if api and "api.github.com" in url:
        h["Accept"] = "application/vnd.github+json"
        if os.environ.get("GITHUB_TOKEN"): h["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    last = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=30) as r:
                res = (r.status, r.read(), r.geturl())
                _cache[url] = res; return res
        except urllib.error.HTTPError as e:
            res = (e.code, e.read() or b"", url)
            if e.code < 500: _cache[url] = res; return res
            last = res
        except Exception as e:
            last = (0, str(e).encode(), url)
        time.sleep(2 * (i + 1))
    return last

def sha(b): return hashlib.sha256(b).hexdigest()

def check_http(url):
    st, body, final = fetch(url)
    ev = {"url": url, "status": st, "sha256": sha(body) if st == 200 else None, "bytes": len(body) if st == 200 else None}
    if final != url: ev["final_url"] = final
    return ev, (None if st == 200 else f"HTTP {st} for {url}")

def dig(o, path):
    for k in path.split("."): o = o[k]
    return o

def check_json_count(url, spec):
    st, body, _ = fetch(url)
    try:
        n = len(dig(json.loads(body.decode("utf-8-sig")), spec["key"]))
    except Exception as e:
        return {"key": spec["key"], "count": None}, f"could not read {spec['key']} from {url}: {e}"
    ev = {"key": spec["key"], "count": n, "expected": spec["equals"]}
    return ev, (None if n == spec["equals"] else f"{spec['key']} has {n}, expected {spec['equals']}")

def check_commit(repo, commit, url="", branch=None):
    kind, name = repo.split(":", 1)
    if kind == "github":
        st, body, _ = fetch(f"https://api.github.com/repos/{name}", api=True)
        if st != 200: return {"repo": repo}, f"GitHub API {st} reading {name}"
        default, basis = json.loads(body)["default_branch"], "default branch"
        if branch:
            default, basis = branch, "branch named in the manifest"
        elif ".github.io/" in url or not url.startswith("https://github.com/"):
            st, body, _ = fetch(f"https://api.github.com/repos/{name}/pages", api=True)
            if st == 200 and json.loads(body).get("source", {}).get("branch"):
                default, basis = json.loads(body)["source"]["branch"], "GitHub Pages source branch"
        st, body, _ = fetch(f"https://api.github.com/repos/{name}/compare/{commit}...{default}", api=True)
        if st != 200: return {"repo": repo, "branch": default}, f"commit {commit} not found in {name} (API {st})"
        c = json.loads(body)
        on = c.get("status") in ("ahead", "identical")
        ev = {"repo": repo, "sha": c["base_commit"]["sha"], "branch": default, "branch_basis": basis,
              "on_branch": on, "branch_head": c["commits"][-1]["sha"] if c.get("commits") else c["base_commit"]["sha"],
              "api": f"https://api.github.com/repos/{name}/compare/{commit}...{default}"}
        return ev, (None if on else f"commit {commit} exists but is not on {default} (compare status {c.get('status')})")
    if kind == "hf-space":
        api = f"https://huggingface.co/api/spaces/{name}"
        st, body, _ = fetch(api)
        if st != 200: return {"repo": repo}, f"HF API {st} reading {name}"
        st, body, _ = fetch(f"{api}/commits/main")
        if st != 200: return {"repo": repo}, f"HF commits API {st} for {name}"
        ids = [c["id"] for c in json.loads(body)]
        hit = next((i for i in ids if i.startswith(commit)), None)
        ev = {"repo": repo, "sha": hit, "branch": "main", "branch_basis": "Space main", "on_branch": bool(hit),
              "branch_head": ids[0] if ids else None, "api": f"{api}/commits/main"}
        return ev, (None if hit else f"commit {commit} not in the recent history of {name}@main")
    return {"repo": repo}, f"unknown repo kind {kind}"

def verify(dep):
    ev, reasons = {}, []
    def run(key, res):
        e, why = res; ev[key] = e
        if why: reasons.append(why)
    if dep.get("url"): run("http", check_http(dep["url"]))
    if dep.get("key_file"): run("key_file", check_http(dep["key_file"]))
    if dep.get("json_count"): run("json_count", check_json_count(dep["url"], dep["json_count"]))
    if dep.get("commit") and dep.get("repo"): run("commit", check_commit(dep["repo"], dep["commit"], dep.get("url", ""), dep.get("branch")))
    ev["status"] = "unverified" if reasons else "verified"
    if reasons: ev["reason"] = "; ".join(reasons)
    return ev

def strip_time(o):
    if isinstance(o, dict): return {k: strip_time(v) for k, v in o.items() if k != "checked_at_utc"}
    if isinstance(o, list): return [strip_time(v) for v in o]
    return o

def render(d):
    L = [f"# {d['title']}", "", f"_Generated by `scripts/verify.py` from `continuity.json` ({d['schema']}). Do not edit by hand._", "",
         f"**Principal:** {d['principal']}  ", f"**Canonical rule:** {d['canonical_rule']}  ", f"**Evidence rule:** {d['evidence_rule']}", "", "## Principles", ""]
    L += [f"- {p['text']}" for p in d["principles"]]
    L += ["", "## Layers", "", "| # | Layer | Role | Owner | Status |", "|---|---|---|---|---|"]
    L += [f"| {i} | {l['name']} | {l['role']} | {l['owner']} | {l['status']} |" for i, l in enumerate(d["layers"], 1)]
    ok = [x for x in d["deployments"] if x.get("evidence", {}).get("status") == "verified"]
    L += ["", f"## Deployments · {len(ok)} verified / {len(d['deployments'])}", "",
          "| id | layer | claimed by | status | url | commit | sha256 (body or key file) | checked (UTC) |", "|---|---|---|---|---|---|---|---|"]
    for x in d["deployments"]:
        e = x.get("evidence", {}); c = e.get("commit", {})
        h = (e.get("key_file") or e.get("http") or {}).get("sha256") or ""
        st = e.get("status", "unchecked") + (f" — {e['reason']}" if e.get("reason") else "")
        if e.get("json_count", {}).get("count") is not None: st += f" ({e['json_count']['key']}={e['json_count']['count']})"
        L.append(f"| {x['id']} | {x['layer']} | {x['claimed_by']} | {st} | {x.get('url','')} | {(c.get('sha') or x.get('commit',''))[:12]} | {h[:16]}… | {e.get('checked_at_utc','')} |")
    L += ["", "## Pending (public work only)", ""]
    for p in d["pending"]:
        extra = f" · deadline {p['deadline']}" if p.get("deadline") else ""
        if "count" in p: extra += f" · count {p['count']} (live)"
        L.append(f"- **{p['id']}** ({p['layer']}, waits on {p['waits_on']}): {p['text']}{extra}")
    L += ["", f"Kept private: {d['kept_private']['count']} item(s). {d['kept_private']['note']}", "", "## Glossary", ""]
    L += [f"- **{k}**: {v}" for k, v in d["glossary"].items()]
    return "\n".join(L) + "\n"

def status_only():
    d = json.load(open(MANIFEST, encoding="utf-8"))
    bad = [(x["id"], x.get("evidence", {}).get("reason", "no evidence")) for x in d["deployments"] if x.get("evidence", {}).get("status") != "verified"]
    for i, r in bad: print(f"unverified {i}  ({r})")
    print(f"{len(d['deployments'])-len(bad)} verified, {len(bad)} unverified (from continuity.json)")
    sys.exit(1 if bad else 0)

def main():
    if "--status" in sys.argv: return status_only()
    old = json.load(open(MANIFEST, encoding="utf-8"))
    d = json.loads(json.dumps(old))
    for dep in d["deployments"]:
        ev = verify(dep); prev = dep.get("evidence")
        ev["checked_at_utc"] = prev["checked_at_utc"] if prev and strip_time(prev) == strip_time(ev) else NOW
        dep["evidence"] = ev
        print(f"{ev['status']:10} {dep['id']}" + (f"  ({ev['reason']})" if ev.get("reason") else ""))
    for p in d["pending"]:
        if p.get("count_from"):
            st, body, _ = fetch(p["count_from"]["url"])
            try: p["count"] = dig(json.loads(body.decode("utf-8-sig")), p["count_from"]["path"])
            except Exception: p["count"] = None
    changed = strip_time(old) != strip_time(d) or not os.path.exists(RENDER)
    text = render(d)
    if changed or open(RENDER, encoding="utf-8").read() != text:
        with open(MANIFEST, "w", encoding="utf-8") as f: json.dump(d, f, ensure_ascii=False, indent=2); f.write("\n")
        with open(RENDER, "w", encoding="utf-8") as f: f.write(text)
        print("evidence changed: files rewritten")
    else:
        print("no evidence change")
    bad = [x["id"] for x in d["deployments"] if x["evidence"]["status"] != "verified"]
    print(f"{len(d['deployments'])-len(bad)} verified, {len(bad)} unverified")
    if "--check" in sys.argv and bad: sys.exit(1)

if __name__ == "__main__":
    main()
