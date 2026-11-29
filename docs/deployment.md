# Deployment from the reviewed public snapshot

Do not create a remote repository, push code or deploy until the owner explicitly authorizes those actions. The remediation candidate passed its recorded local dependency scans and regression checks; public deployment and its permissions still require separate authorization. See [SECURITY.md](../SECURITY.md).

The intended destination is the personal account **AdityaG06**, repository **airflow-optimizer**. No university organization is part of this project or deployment.

## Safe publication boundary

Publish only this independent snapshot repository's `main` branch. It contains one initial commit and no local development history. Do not add the development repository as a remote or push its branches, tags or other references. `PUBLIC_FILES.txt` lists the exact proposed public files.

After authorization, create an empty repository under the personal account without generated starter files. From the reviewed snapshot directory only:

```bash
git remote add origin https://github.com/AdityaG06/airflow-optimizer.git
git push -u origin main
```

Do not use `--mirror`, `--all`, a force push, a token embedded in the URL, deploy keys or additional webhooks. Use an existing approved credential-manager login. If authentication requires wider permissions, stop for owner review. A manual alternative is for the owner to create the personal repository and push this reviewed snapshot from their own terminal.

## Streamlit Community Cloud

After separate deployment authorization:

1. Sign into Streamlit Community Cloud with the personal GitHub workspace.
2. Select Create app; use `AdityaG06/airflow-optimizer`, branch `main`, entrypoint `app.py`.
3. Select Python **3.13** in Advanced settings. Leave application secrets empty.
4. Review any GitHub authorization request. Do not grant access to university organizations, private institutional repositories, or unrelated resources. If access is broad rather than repository-scoped, stop and explain it to the owner; the owner can manage the deployment manually.
5. Deploy and inspect logs. No training command, raw-data download, local DuckDB database or environment upload is needed.
6. Verify all four pages. Check 85,083 departures; September mean absolute error 18.56 minutes and root mean squared error 47.04 minutes; August 5 soft capacity 40, maximum adjustment 30, weight 1 gives peak 76 to 51, 46 moved flights and 793 adjustment minutes. Hard capacity 15 must report INFEASIBLE.
7. Add an actual live URL only after observing and testing it. A local passing test is not evidence of a successful cloud deployment.

No public repository, permissions grant, access token or cloud application is created by preparing these files.

## Local verification

```bash
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pip check
OMP_NUM_THREADS=2 LOKY_MAX_CPU_COUNT=2 python scripts/verify_deployment.py
OMP_NUM_THREADS=2 LOKY_MAX_CPU_COUNT=2 python -m pytest -q
python -m streamlit run app.py
```

## Remediation compatibility evidence

The November 29, 2026 candidate uses exact pins for 43 production packages and four development-only packages. A fresh Python 3.13 environment passes 24 tests (the original 23 plus model-integrity rejection), artifact/metric verification, and local browser checks of all four pages. The August 5 soft and infeasible hard scenarios reproduce. All production pins also resolve to Linux x86-64 Python 3.13 wheels. This confirms package availability and local behavior, not an actual Linux execution or a successful Community Cloud deployment. Cloud authorization, resource limits and public-site verification remain pending.

Keep Python 3.13 and the reviewed pins. Update pip to a current patched release when creating a local environment; the candidate verification used pip 26.3. Installer versions managed by Community Cloud must be checked in deployment logs. Re-audit dependencies when rebuilding. The frozen model is checked against its approved manifest before dashboard deserialization. A checksum cannot authenticate a jointly modified model and manifest.
