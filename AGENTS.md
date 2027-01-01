# Madurai Land Intelligence

## Workflow

- Audit first and report the baseline and discrepancies. Then build the requested change.
- Stop with a walkthrough of what changed, what you verified, and what remains open.
- Never remove or loosen tests. Never push. Merge only when the project owner explicitly says to merge.
- Commit each task on its own feature or fix branch.
- Commit all finished work before ending a task and keep it; do not revert or discard changes unless I ask. Leave no uncommitted work without saying why.
- Do not add dependencies without approval.
- Set `RAPIDFUZZ_IMPLEMENTATION=python` for project commands.
- Claim only checks you performed. Say when a browser or other tool is unavailable and which checks remain unverified.

## Data and privacy

- Root `dev.db` SHA-256 baseline after the city-scope migration is
  `124C0F521FF35EA4BAE2E8439937A4A246A24309CF570558630C53805418CB9C`.
  Record and obtain approval for any future change to this baseline.

- Never present synthetic data as real. Preserve source, date, and verification labels.
- Never store or log owner names.
- Do not bypass captchas or scrape in violation of site terms.
- Never invent legal, tax, or building-rule values. Keep unverified values labelled as unverified.
- Back up the root `dev.db` before work. Record its SHA-256 before and after. Its hash must stay unchanged without approval.
- Run database-backed tests and browser checks on temporary copies. Set `DATABASE_URL` explicitly before starting the API for browser checks.

## Interface

- Use `frontend/src/styles/tokens.css`, `frontend/src/ui`, and the forest-and-sand palette.
- No purple gradients, glass effects, glowing blobs, emoji icons, or filler text.
- Every screen needs loading, empty, error, and offline states. Verify keyboard use and a 400 px viewport.

## Verified PowerShell commands

From the repository root, prepare the temporary copy and run the checks in the same shell.

```powershell
git branch -avv
git status --short --branch
git log -15 --oneline --decorate
git merge-base --is-ancestor feature/plan-editor main
Get-FileHash -LiteralPath dev.db -Algorithm SHA256

$env:RAPIDFUZZ_IMPLEMENTATION = 'python'
$env:PYTHONDONTWRITEBYTECODE = '1'
$auditDir = Join-Path ([IO.Path]::GetTempPath()) ('mli-check-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $auditDir | Out-Null
$auditDb = Join-Path $auditDir 'dev.db'
Copy-Item -LiteralPath dev.db -Destination $auditDb -ErrorAction Stop
$env:DATABASE_URL = 'sqlite:///' + ($auditDb.Replace('\', '/'))

.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
.\.venv\Scripts\python.exe scripts/smoke_test.py
Push-Location frontend
npm.cmd run test:unit
npm.cmd run build -- --outDir (Join-Path $auditDir 'dist') --configLoader runner
Pop-Location

Get-FileHash -LiteralPath dev.db -Algorithm SHA256
```

Pytest and the smoke script each create their own temporary SQLite copy. The frontend checks require no database and the build writes to the temporary directory. On `57c6a0d`, the baseline was 747 pytest passes, 112 frontend unit passes, a successful build, and 13/13 smoke checks.
