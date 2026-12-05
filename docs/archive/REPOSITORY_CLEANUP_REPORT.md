# Repository Cleanup Report — SiteGuard

**Project:** SiteGuard – AI-Based Construction Site PPE Compliance and Spatial Safety Monitoring  
**Workspace Root:** `Construction-PPE-Detection` (in-place cleanup; no new clone or nested repo created)

---

## 1. Scope & Files Inspected

A full recursive inspection was performed across:
- Root project & governance files: `README.md`, `LICENSE`, `SECURITY.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `PRODUCT.md`, `DESIGN.md`, `pyproject.toml`, `.env.example`, `.gitignore`, `.dockerignore`, `requirements.txt`, `yolo_env.yml`, `webcam.py`, `ppe-detection.ipynb`
- Application code: `app/main.py`, `app/core/*.py`, `app/api/routes/*.py`, `app/camera/*.py`, `app/alerts/*.py`, `app/db/*.py`, `app/schemas/*.py`, `app/static/*`
- Deployment & CI: `docker/Dockerfile`, `docker/Dockerfile.dev`, `docker-compose.yml`, `docker-compose.dev.yml`, `.github/workflows/ci.yml`, `.github/workflows/build.yml`, `.github/ISSUE_TEMPLATE/*`, `.github/PULL_REQUEST_TEMPLATE.md`
- Tests, scripts & docs: `tests/**`, `scripts/**`, `docs/**`
- Binary/model & media metadata: `Model/ppe.pt`, `Model/ppe.onnx`, `Visuals/*`, `test_assets/*`
- Git configuration & commit history: branch (`main`), remotes (`origin`, `upstream`), staged/unstaged changes, and commit history

---

## 2. Original Author References, Branding & Personal Contact Findings

| File / Location | Finding | Action Taken |
|---|---|---|
| `LICENSE` | `Copyright (c) 2025 Ansari Majid Ali` (MIT License) | **Preserved verbatim** (legally required by MIT License) |
| `README.md` | `# 🦺 Construction Safety Detection`, upstream PR badge (`Ansarimajid/Construction-PPE-Detection/pulls`), upstream `git clone` URL, outdated v2.0 config/API/tree | **Updated in-place** to SiteGuard identity, neutral clone placeholder, accurate v3.0 architecture/API, and MIT attribution link |
| `CONTRIBUTING.md` | `# Contributing to Construction Safety Detection` and upstream issue tracker URL (`github.com/Ansarimajid/Construction-PPE-Detection/issues`) | **Updated in-place** to `SiteGuard` and neutral repository issue tracker guidance |
| `CODE_OF_CONDUCT.md` | Personal email `ansmajidali@gmail.com` in Enforcement section (line 63) | **Replaced** with `<project-conduct-contact>`; preserved Contributor Covenant v2.0 attribution |
| `SECURITY.md` | Personal email `ansmajidali@gmail.com` as vulnerability contact | **Replaced** with GitHub Security Advisories & `<security-contact-email>` placeholder; linked `docs/SECURITY.md` |
| `pyproject.toml` | `name = "construction-ppe-detection"`, old description | **Updated** to `name = "siteguard"` and full SiteGuard identity description |
| `.github/workflows/build.yml` | Docker build tag `ppe-detection:latest` | **Updated** to `siteguard:latest` |
| `app/main.py`, `app/core/report_generator.py`, `app/static/index.html`, `PRODUCT.md`, `DESIGN.md`, `docs/CAPSTONE_ARCHITECTURE_AND_METHODOLOGY.md` | Minor title variations (`Construction Safety & PPE Intelligence API`, `AI Vision Safety Platform v3.0`, etc.) | **Standardized** to SiteGuard identity |
| `ppe-detection.ipynb` (`metadata.colab.provenance`) | Reference to public `roboflow-ai/notebooks` template | **Preserved** as harmless public provenance; note added in `docs/UPSTREAM_ATTRIBUTION.md` |
| `Model/ppe.pt` (`train_args`) | Generic Colab paths (`/content/drive/MyDrive/Sem-VI/Exp2/...`), no personal email/keys | **Left untouched** (binary weights preserved) |

---

## 3. Secret & Credential Findings (Redacted)

| Location | Finding | Action Taken |
|---|---|---|
| `ppe-detection.ipynb` (Cell 19) | Hardcoded third-party Roboflow `api_key` string in active tracked notebook | **Removed** and replaced with `os.environ.get("ROBOFLOW_API_KEY", "<YOUR_ROBOFLOW_API_KEY>")`. **Recommend rotating/revoking** that Roboflow key if it belongs to an active workspace. |
| Git History (`commit 106cde5`) & `HEAD` (`62ea1e4`) | `.env` was committed in early upstream commit `106cde5` and remains in `HEAD`; working index currently has `D .env` staged to untrack it | Preserved Git history and staged `D .env` untouched per instructions. `.env` is confirmed ignored by `.gitignore` (`git check-ignore -v .env`). |
| Local `.env` (untracked) | Contains local dev `AUTH_ENABLED=true`, generated `JWT_SECRET_KEY`, and placeholder email lines | Left local-only on disk and ignored by Git. |
| `.env.example` | Safe empty/example placeholders only | Verified clean. |
| Frontend (`app/static/*`) | Zero hardcoded credentials, tokens, or `localStorage` secret storage | Verified clean. |

---

## 4. Attribution Preserved & Why

- **`LICENSE`**: Retained `MIT License` and `Copyright (c) 2025 Ansari Majid Ali` untouched, as required by MIT redistribution/modification terms.
- **`docs/UPSTREAM_ATTRIBUTION.md`**: Added consolidated record distinguishing inherited upstream modules from newly authored SiteGuard components.
- **`CODE_OF_CONDUCT.md`**: Retained Contributor Covenant v2.0 attribution block.

---

## 5. Git History & Remote Findings

- **Branch**: `main`
- **Remotes**:
  - `origin`: `https://github.com/Dixit-Sneha/Construction-PPE-Detection.git`
  - `upstream`: `https://github.com/Ansarimajid/Construction-PPE-Detection.git`
- **Historical Commits**:
  - Upstream commits (`534db65` through `2dedf6e`) include author names/emails (`Ansari Majid Ali`, `Ansarimajid`, `ansmajidali@gmail.com`, `taznoboys@gmail.com`) and commit `106cde5` (`Update With Mail Alert` touching `.env`).
  - Local fork commits (`8c72903`, `62ea1e4`) show `Sneha Dixit` (`dixitsneha101@gmail.com` / noreply).
- **Important**: Removing secrets from active files does **not** purge them from existing Git commit history (`106cde5`, `62ea1e4`, etc.). See `docs/NEW_REPOSITORY_MIGRATION.md` before pushing to a new public repository.

---

## 6. Verification Results (Post-Cleanup)

- `pytest tests/ -q`: **76 passed** (unit + integration + security suites)
- `ruff check`: **All checks passed** on active Python code & scripts
- `bandit -r app/ -ll -q`: **0 Medium/High issues**
- `git diff --check`: **Passed** (no whitespace/conflict markers)
- `git check-ignore -v .env`: Confirmed `.env` is ignored

---

## 7. Outstanding Manual Actions

1. **Roboflow Key Rotation**: Rotate or revoke the Roboflow API key previously stored in `ppe-detection.ipynb` Cell 19 (and still present in prior Git commits).
2. **Historical `.env` / Git History Decision**: Decide before migrating to a new public GitHub repo whether to start with a clean fresh commit history (while keeping `LICENSE` + `docs/UPSTREAM_ATTRIBUTION.md`) or rewrite history with `git filter-repo` so neither historical `.env` nor the historical notebook key are exposed.
3. **Contact Placeholders**: Fill in your chosen maintainer contact / security advisory preference in `SECURITY.md` and `CODE_OF_CONDUCT.md` when ready to publish.
4. **Remote Migration**: Follow [docs/NEW_REPOSITORY_MIGRATION.md](NEW_REPOSITORY_MIGRATION.md) when you are ready to create and push to your new GitHub repository.
