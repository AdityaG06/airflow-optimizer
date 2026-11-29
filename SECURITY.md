# Dependency remediation and artifact trust

**Local release-candidate audit: November 29, 2026. Publication and deployment remain unauthorized.** Known-advisory scans are evidence about the versions checked at that time, not a guarantee that software has no vulnerabilities.

## Dependency changes and compatibility

| Package | Previous | Candidate | Original relationship / scope | Reason |
|---|---|---|---|---|
| Pillow | 12.3.0 | 13.0.0 | Transitive through Streamlit / production | Fix 42 advisory identifiers |
| protobuf | 6.31.1 | 6.33.5 | Transitive through OR-Tools and Streamlit / production | Fix recursion bypass |
| pyarrow | 22.0.0 | 23.0.1 | Direct / production | Fix reported Arrow C++ memory-safety advisory |
| pytest | 9.0.1 | 9.0.3 | Direct / development only | Fix local temporary-directory vulnerability |
| Streamlit | 1.56.0 | 1.67.0 | Direct / production | First reviewed release permitting Pillow 13 |
| OR-Tools | 9.14.6206 | 9.15.6755 | Direct / production | Permits patched protobuf 6.33.5; stays on major version 9 |

Pillow and protobuf are now explicit runtime security constraints, even though they were originally transitive. The 43-package production closure is pinned in `requirements.txt`; the four additional test-only packages are pinned separately in `requirements-dev.txt`. Resolving the closure introduces the newer Streamlit server dependencies; no unrelated new application feature is enabled. The optional Streamlit agent endpoint is explicitly disabled. No advisory exclusions or ignore flags are used.

The two major-version transitions were reviewed rather than accepted blindly. [Pillow 13 release notes](https://pillow.readthedocs.io/en/stable/releasenotes/13.0.0.html) remove deprecated image APIs and Python 3.10 support; this Python 3.13 application calls none of those image APIs and accepts no image uploads. [Arrow 23.0.1](https://github.com/apache/arrow/releases/tag/apache-arrow-23.0.1) is the smallest reported patched Arrow line; reading the existing Parquet and the complete numerical checks pass. Streamlit 1.67's package metadata admits Pillow 13; earlier reviewed versions through 1.66 do not. OR-Tools 9.15 admits protobuf 6.33.x; 9.14 does not. The established solver equations, settings, model bytes, scikit-learn version and all data artifacts remain unchanged.

The fresh resolved production scan reported no known advisories, but its resolver omitted `packaging`. A second exact-pin scan explicitly checked **all 43 production packages**, including `packaging`, with zero advisories. A separate development-only scan checked all four additional packages with zero advisories. The installed-environment scan checked 48 packages (43 production, four development-only and pip 26.3) with zero advisories and no skipped packages. A fresh installation resolution and `pip check` also pass. The exact-pin scan warned that package hashes would improve installation reproducibility: pins fix versions, but this bundle does not enforce wheel hashes. Runtime artifact SHA-256 checks are separate from package supply-chain verification.

The previous 48 records represent **45 unique advisory identifiers**, because Arrow, pytest and protobuf each appear twice under alias records. Severity from their canonical GitHub/OSV advisory records: **5 critical, 26 high and 14 moderate**. The separate old installer scan had six additional pip identifiers; pip is not a deployment requirement, and the fresh verifier uses patched pip 26.3. All original 45 identifiers and aliases are retained below rather than suppressed.

### Application exposure review

- Pillow: the app has no image-upload or arbitrary image-decoding interface. Framework usage is still covered by the upgrade; this does not establish reachability of every advisory.
- protobuf: no application call to `json_format.ParseDict` was found. Framework and solver usage still warrant the patched dependency.
- Arrow: the advisory describes a C++ IPC pre-buffering API not exposed through Python bindings. This app reads a fixed Parquet file. The flagged version was upgraded despite that narrower exposure.
- pytest: the affected temporary-directory behavior is confined to local testing, not the web runtime. It was patched rather than ignored.

## Model serialization

Python pickle can execute code and must be treated as trusted executable content. The dashboard loads only the fixed repository-owned `artifacts/phase3/model.pkl`. It accepts no path, URL or model upload. Before deserialization, the dashboard checks the bytes' size and SHA-256 against the approved fixed `artifacts/deployment_manifest.json`, then deserializes **those same bytes**. A regression test corrupts a same-size artifact and proves deserialization is never called. No model was retrained or regenerated.

Approved model SHA-256: `e9c51df091f6d6e2c35734c590f8d9389e5a096e3272c9878c9aeb5f585f0e66`.

The deployment verifier also validates all artifact hashes before its fixed local load. Offline training commands create and evaluate their own pickle; they are operator tools, not web endpoints. The frozen model has been compared by hash to the approved original, inspected statically, and evaluated on all September records with unchanged metrics. A checksum is **not a signature**: an attacker able to replace both the model and repository manifest can defeat it. Protect repository write access and review artifact updates. Do not accept third-party model replacements.

## Static analysis findings retained

Bandit reports 114 findings without suppression: 105 low-severity test assertions, four low-severity pickle imports, four medium-severity pickle loads and one medium-severity formatted SQL query. Assertions are intended pytest checks; tests must not run with Python optimization. The pickle sites are the fixed hash-verified dashboard/verifier loads, the offline training evaluator, and its regression test. The SQL identifiers come from a hard-coded feature allowlist and split parameters, with no widget-controlled identifier. These are reviewed trust boundaries, not a clean static-scanner result. Their retained risk is documented here instead of hidden with ignore annotations.

## Application and privacy boundaries

Widgets select known pages, dates from bundled data, bounded planning numbers and enumerated settings. No arbitrary web file loading, model-path control, upload widget, shell/subprocess execution, `eval` or `exec` was found. HTML styling strings contain fixed labels and numeric results, not user-entered HTML. Ingestion and training remain explicit offline commands, never startup downloads or fits. Production source is not a shell execution service. Streamlit telemetry is disabled; the platform's own operational logging and authentication would need review at deployment.

The 42 selected files were scanned as raw contents; decoded Parquet text fields and schema metadata, pickle strings and globals, and PNG metadata were inspected separately. Screenshots show only the app. The dataset has 85,083 public aviation records and 14 expected flight/lineage fields, without passenger, staff, university, credential or private-contact fields. Raw BTS archives, local databases, environments, secrets, reports and caches are excluded. Public documentation contains no local user paths or private emails. The only commit identity is the owner's settings-verified GitHub noreply identity, in a separate one-commit repository; original development history is preserved locally and not copied.

No GitHub organization access, credentials, token, remote repository or deployment is created by this audit. Publishing is intended only for personal account `AdityaG06` and repository `airflow-optimizer`, after explicit authorization. No software license has been chosen on the owner's behalf; visibility alone grants no general code-reuse license.

## Original advisory register

Relationships in this table describe the **previous** requirements. Candidate versions and scope are in the change table above. Each candidate version now returns zero advisory records in the recorded fresh scan. Patched versions below are the advisory database's reported fix branches. Severity is canonical GHSA/OSV, which may differ from vendor wording.

| Package / affected version | Identifier and aliases | Severity | Original relationship / scope | Reported patched version(s) |
|---|---|---|---|---|
| pillow 12.3.0 | [CVE-2026-112390](https://github.com/advisories/GHSA-22hg-r758-rrw9); GHSA-22hg-r758-rrw9 | HIGH | transitive / production | 13.0.0 |
| pillow 12.3.0 | [CVE-2026-112391](https://github.com/advisories/GHSA-254f-3936-288h); GHSA-254f-3936-288h | MODERATE | transitive / production | 13.0.0 |
| pillow 12.3.0 | [CVE-2026-112393](https://github.com/advisories/GHSA-332p-7hrc-92wf); GHSA-332p-7hrc-92wf | CRITICAL | transitive / production | 13.0.0 |
| pillow 12.3.0 | [CVE-2026-112395](https://github.com/advisories/GHSA-462x-pgg6-55fp); GHSA-462x-pgg6-55fp | MODERATE | transitive / production | 13.0.0 |
| pillow 12.3.0 | [CVE-2026-112399](https://github.com/advisories/GHSA-5xm2-6676-qcp9); GHSA-5xm2-6676-qcp9 | HIGH | transitive / production | 13.0.0 |
| pillow 12.3.0 | [CVE-2026-112400](https://github.com/advisories/GHSA-65qm-jvmh-6pqg); GHSA-65qm-jvmh-6pqg | HIGH | transitive / production | 13.0.0 |
| pillow 12.3.0 | [CVE-2026-112401](https://github.com/advisories/GHSA-74r2-7ff9-mjj2); GHSA-74r2-7ff9-mjj2 | MODERATE | transitive / production | 13.0.0 |
| pillow 12.3.0 | [CVE-2026-112404](https://github.com/advisories/GHSA-c6hw-5grf-ff96); GHSA-c6hw-5grf-ff96 | HIGH | transitive / production | 13.0.0 |
| pillow 12.3.0 | [CVE-2026-112406](https://github.com/advisories/GHSA-f2g6-542v-9j58); GHSA-f2g6-542v-9j58 | HIGH | transitive / production | 13.0.0 |
| pillow 12.3.0 | [CVE-2026-112891](https://github.com/advisories/GHSA-fc9g-5qg7-mf45); GHSA-fc9g-5qg7-mf45 | MODERATE | transitive / production | 13.0.0 |
| pillow 12.3.0 | [CVE-2026-112892](https://github.com/advisories/GHSA-gg2r-wvfm-q9rx); GHSA-gg2r-wvfm-q9rx | HIGH | transitive / production | 13.0.0 |
| pillow 12.3.0 | [CVE-2026-112893](https://github.com/advisories/GHSA-j4m9-6w36-pw47); GHSA-j4m9-6w36-pw47 | HIGH | transitive / production | 13.0.0 |
| pillow 12.3.0 | [CVE-2026-112894](https://github.com/advisories/GHSA-jg86-v3jv-hrpm); GHSA-jg86-v3jv-hrpm | HIGH | transitive / production | 13.0.0 |
| pillow 12.3.0 | [CVE-2026-112895](https://github.com/advisories/GHSA-p4wg-p73j-c528); GHSA-p4wg-p73j-c528 | HIGH | transitive / production | 13.0.0 |
| pillow 12.3.0 | [CVE-2026-112897](https://github.com/advisories/GHSA-q45j-58j2-45rg); GHSA-q45j-58j2-45rg | HIGH | transitive / production | 13.0.0 |
| pillow 12.3.0 | [CVE-2026-112899](https://github.com/advisories/GHSA-vx6w-vv9f-6gvg); GHSA-vx6w-vv9f-6gvg | MODERATE | transitive / production | 13.0.0 |
| pillow 12.3.0 | [CVE-2026-112900](https://github.com/advisories/GHSA-w889-685w-c8fh); GHSA-w889-685w-c8fh | CRITICAL | transitive / production | 13.0.0 |
| pillow 12.3.0 | [CVE-2026-128066](https://github.com/advisories/GHSA-wqgw-9xfh-qf2g); GHSA-wqgw-9xfh-qf2g | MODERATE | transitive / production | 13.0.0 |
| pillow 12.3.0 | [CVE-2026-128067](https://github.com/advisories/GHSA-xcvg-w56q-r89m); GHSA-xcvg-w56q-r89m | HIGH | transitive / production | 13.0.0 |
| pillow 12.3.0 | [CVE-2026-96638](https://github.com/advisories/GHSA-24rc-8hj2-v98c); GHSA-24rc-8hj2-v98c | MODERATE | transitive / production | 13.0.0 |
| pillow 12.3.0 | [CVE-2026-96640](https://github.com/advisories/GHSA-mrfp-p49p-3hf2); GHSA-mrfp-p49p-3hf2 | HIGH | transitive / production | 13.0.0 |
| pillow 12.3.0 | [CVE-2026-96778](https://github.com/advisories/GHSA-g7cr-3p24-7wf7); GHSA-g7cr-3p24-7wf7 | HIGH | transitive / production | 13.0.0 |
| pillow 12.3.0 | [GHSA-78g4-xqwv-q3g8](https://github.com/advisories/GHSA-78g4-xqwv-q3g8);  | HIGH | transitive / production | 13.0.0 |
| pillow 12.3.0 | [PYSEC-2026-4326](https://github.com/advisories/GHSA-27h8-gf7j-v5hc); CVE-2026-112392; GHSA-27h8-gf7j-v5hc | HIGH | transitive / production | 13.0.0 |
| pillow 12.3.0 | [PYSEC-2026-4327](https://github.com/advisories/GHSA-4558-3h8r-v8xp); CVE-2026-112394; GHSA-4558-3h8r-v8xp | MODERATE | transitive / production | 13.0.0 |
| pillow 12.3.0 | [PYSEC-2026-4328](https://github.com/advisories/GHSA-4rr5-89j8-mwwm); GHSA-4rr5-89j8-mwwm; CVE-2026-112396 | MODERATE | transitive / production | 13.0.0 |
| pillow 12.3.0 | [PYSEC-2026-4329](https://github.com/advisories/GHSA-58r4-6rv3-gfh8); CVE-2026-112397; GHSA-58r4-6rv3-gfh8 | HIGH | transitive / production | 13.0.0 |
| pillow 12.3.0 | [PYSEC-2026-4330](https://github.com/advisories/GHSA-5x8w-8jj5-q52h); GHSA-5x8w-8jj5-q52h; CVE-2026-112398 | CRITICAL | transitive / production | 13.0.0 |
| pillow 12.3.0 | [PYSEC-2026-4331](https://github.com/advisories/GHSA-7mwm-ghpf-9vrm); GHSA-7mwm-ghpf-9vrm; CVE-2026-112402 | HIGH | transitive / production | 13.0.0 |
| pillow 12.3.0 | [PYSEC-2026-4332](https://github.com/advisories/GHSA-8g5g-8vmr-9782); GHSA-8g5g-8vmr-9782; CVE-2026-112403 | CRITICAL | transitive / production | 13.0.0 |
| pillow 12.3.0 | [PYSEC-2026-4333](https://github.com/advisories/GHSA-cp9v-662q-vvx9); GHSA-cp9v-662q-vvx9; CVE-2026-112405 | HIGH | transitive / production | 13.0.0 |
| pillow 12.3.0 | [PYSEC-2026-4334](https://github.com/advisories/GHSA-pchr-8j38-3x4p); CVE-2026-112896; GHSA-pchr-8j38-3x4p | HIGH | transitive / production | 13.0.0 |
| pillow 12.3.0 | [PYSEC-2026-4335](https://github.com/advisories/GHSA-xgh8-jp6q-p5x8); CVE-2026-112901; GHSA-xgh8-jp6q-p5x8 | MODERATE | transitive / production | 13.0.0 |
| pillow 12.3.0 | [PYSEC-2026-4336](https://github.com/advisories/GHSA-654x-cwwv-5j9c); GHSA-654x-cwwv-5j9c; CVE-2026-114501 | MODERATE | transitive / production | 13.0.0 |
| pillow 12.3.0 | [PYSEC-2026-4337](https://github.com/advisories/GHSA-p8hx-v2p6-rp84); GHSA-p8hx-v2p6-rp84; CVE-2026-96636 | MODERATE | transitive / production | 13.0.0 |
| pillow 12.3.0 | [PYSEC-2026-4338](https://github.com/advisories/GHSA-g842-9rc4-69pw); GHSA-g842-9rc4-69pw; CVE-2026-96637 | HIGH | transitive / production | 13.0.0 |
| pillow 12.3.0 | [PYSEC-2026-4339](https://github.com/advisories/GHSA-v9pv-5gc8-w2m6); CVE-2026-96639; GHSA-v9pv-5gc8-w2m6 | CRITICAL | transitive / production | 13.0.0 |
| pillow 12.3.0 | [PYSEC-2026-4340](https://github.com/advisories/GHSA-4rm8-3hmm-39fg); CVE-2026-96641; GHSA-4rm8-3hmm-39fg | MODERATE | transitive / production | 13.0.0 |
| pillow 12.3.0 | [PYSEC-2026-4341](https://github.com/advisories/GHSA-3j72-p6qg-6xp7); CVE-2026-96642; GHSA-3j72-p6qg-6xp7 | HIGH | transitive / production | 13.0.0 |
| pillow 12.3.0 | [PYSEC-2026-4342](https://github.com/advisories/GHSA-g4qv-2jxx-769h); GHSA-g4qv-2jxx-769h; CVE-2026-96643 | HIGH | transitive / production | 13.0.0 |
| pillow 12.3.0 | [PYSEC-2026-4343](https://github.com/advisories/GHSA-9v9v-9qvf-h2hj); CVE-2026-96644; GHSA-9v9v-9qvf-h2hj | HIGH | transitive / production | 13.0.0 |
| pillow 12.3.0 | [PYSEC-2026-4363](https://github.com/advisories/GHSA-xvh5-g6gv-559v); GHSA-xvh5-g6gv-559v; CVE-2026-112902 | HIGH | transitive / production | 13.0.0 |
| protobuf 6.31.1 | [PYSEC-2026-1805](https://github.com/advisories/GHSA-7gcm-g887-7qv7); CVE-2026-0994; GHSA-7gcm-g887-7qv7 | HIGH | transitive / production | 5.29.6; 6.33.5 |
| pyarrow 22.0.0 | [PYSEC-2026-113](https://github.com/advisories/GHSA-rgxp-2hwp-jwgg); GHSA-rgxp-2hwp-jwgg; CVE-2026-25087 | HIGH | direct / production | 23.0.1 |
| pytest 9.0.1 | [PYSEC-2026-1845](https://github.com/advisories/GHSA-6w46-j5rx-g56g); CVE-2025-71176; GHSA-6w46-j5rx-g56g | MODERATE | direct / development only | 9.0.3 |
