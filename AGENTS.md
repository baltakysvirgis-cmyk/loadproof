# LoadProof: project instructions

Repo: https://github.com/baltakysvirgis-cmyk/loadproof (branch `main`, collaborator access, not an IceFrosst repo).
CASSINI Hackathon Kaunas, Challenge 3 (crime / fraud). "Banks audit money. We audit wood."
Satellite ledger (Sentinel-2/1) vs paperwork ledger (waybills) → RED / YELLOW / GREEN verdict per forest plot.
Read `README.md` and `TEAM_UPDATE.md` for details.

## Stack and layout
Python (Streamlit dashboard), PowerShell demo script, C++ Arduino sketches (`hardware/`), static HTML (`static/flows.html`).
Verdict engine `ledger.py`, wood wallet `wallet.py`, UI `app.py`, satellite `satellite.py`/`sentinel1.py`, trade `trade.py`, flows `flows.py`.
Data: `data/` (synthetic + real), `cache/` (offline satellite results; the demo must run from it with no downloads).

## Commands (Windows PowerShell)
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe make_sample_data.py          # synthetic plots A-D + waybills
.\.venv\Scripts\python.exe ledger.py                    # print all verdicts (core check)
.\.venv\Scripts\python.exe wallet.py                    # balances + hash-chain status
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 0.0.0.0   # http://localhost:8501/?demo=1
.\run_demo.ps1                                          # full 3-minute demo
```
There is no test suite, linter or CI. Deterministic gates: `python -m py_compile <changed .py>`, `python ledger.py`,
`python wallet.py` (expected: LT1 RED, balance -1,153 m³, chain intact), and for UI changes a live Streamlit run
plus desktop and mobile screenshots (`skills/anthropic/webapp-testing`).

## Invariants (do not break)
- Plots A-D and all waybills are SYNTHETIC and must stay labelled so; only LT1 is real satellite data.
- Yield is always a range (200-350 m³/ha), never one number. Wallet deposit = cut ha × 350 m³/ha.
- Demo works offline from `cache/` and `data/`; never add a network call to the demo path.
- Wallet ledger stays SHA-256 hash-chained; the forgery toggle must still break the chain.
- Country/trade results are "leads, not proof".
- `hardware/loadtag_kineis` transmits to a satellite: never make it send more than the existing caps (5 repeats, max 10 per boot).

## Mixed model usage (Claude + Codex)
Handled automatically by the `agent-router` extension; do not hand-edit agent `model:` lines.
- Orchestrator (main session): Claude Fable 5.2. Plans, writes task cards, integrates.
- Workers / explorers: Claude Sonnet 5.5 by default; Codex `gpt-6-luna` only when Claude quota is low and Codex has plenty.
- Reviewer: always the other lab, so Codex `gpt-6.1-sol` while the orchestrator is Claude. Required for changes to the
  verdict rules (`ledger.py`), wallet/hash chain (`wallet.py`), and anything under `hardware/loadtag_kineis`.
- Suggested split: Claude does UI/Streamlit/pitch copy and data plumbing; Codex reviews rule logic, math (capacity, ha × m³/ha,
  dB thresholds) and the C++ sketches. Check with `/router`.
- Run only affected checks, not everything. Never send email on behalf of the team without explicit owner approval.

## Git rules for this repo
- Teammates push to `main` too: `git fetch` and fast-forward before editing; never force-push or rewrite history.
- Commit small, validated changes with clear messages; push only when the owner says so (shared hackathon repo).
- Synced between the main PC and the Omarchy laptop by `project-sync` (registered in `~/.pi/agent/projects.json`;
  `bin/projects-sync.mjs` allows the `baltakysvirgis-cmyk` owner). The sync fast-forwards and pushes commits, never forces.
