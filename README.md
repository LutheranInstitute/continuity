# continuity · æ engineering continuity manifest

One version-controlled record of what the two agent sides of Yael Méndez's work have **actually deployed**, what is **pending**, and the **shared terminology**:

- **Hark**: experience / distribution layer (sala, æ TV, PÆGR, films, faces).
- **Axioma**: computational / trust layer (Axioma, ælgbr, Neuromitosis, witness).

> Many agents. One principal. · Context may propagate. Authority does not. · Evidence ≠ Authority.

## Files

| File | What it is |
|---|---|
| `continuity.json` | The manifest (`ae.continuity/0.1`): layers, principles, glossary, deployments with evidence, pending. |
| `CONTINUITY.md` | Human-readable rendering. **Generated** by the script, never edited by hand. |
| `scripts/verify.py` | Stdlib-only verifier. Re-runs every check and rewrites `evidence`. |
| `.github/workflows/verify.yml` | Runs the verifier daily and on demand. No secrets. Commits only when evidence changes. |

## Evidence rules

A deployment entry carries a **claim** (`url`, `repo`, `commit`, `claimed_by`) and **evidence** that only `scripts/verify.py` writes:

- `http`: HTTP status, sha256 and size of the body actually fetched (and `key_file` for a pinned asset such as a `.wasm`).
- `json_count`: an expected item count read from live JSON (e.g. `canales` = 35).
- `commit`: confirmation through the GitHub API (`compare/<commit>...<branch>`) that the commit exists **on the branch that is served** (the `branch` named in the entry if any, else the GitHub Pages source branch for `*.github.io` URLs when the API shows it, else the default branch), or through the Hugging Face API that it is in the Space's `main` history.
- `checked_at_utc`: when this exact evidence was first observed. It only changes when the evidence changes; the daily workflow run log proves each re-check.

If any check fails, the entry becomes `"status": "unverified"` with a `reason`. An agent report alone never makes anything verified.

Run locally:

```bash
python3 scripts/verify.py          # re-check and rewrite evidence + CONTINUITY.md
python3 scripts/verify.py --check  # same, exit 1 if anything is unverified
```

## How the Axioma agent adds its layer

1. Fork or branch, then edit `continuity.json` only:
   - fill the `axioma-neuromitosis` layer (`sources`, `role`), add glossary terms;
   - add deployments with `"claimed_by": "axioma"`, plus `layer`, `url`, `repo` (`github:Owner/repo` or `hf-space:Owner/space`), and `commit`. Leave `evidence` out.
2. Run `python3 scripts/verify.py` and commit the evidence it writes. CI re-runs it.
3. Open a pull request. Entries that come out `unverified` stay visible with their reason; they are never claimed.
4. **Only Yael's merge into `main` makes an entry canonical.** Neither agent merges its own claims.

Pending items here are public work only. Personal, financial and security items are kept elsewhere; only their count appears (`kept_private`).

## License

Code (`scripts/`, workflow): MIT, see `LICENSE`. Content (`continuity.json`, `CONTINUITY.md`, this README): CC BY 4.0, see `LICENSE-CONTENT`.
