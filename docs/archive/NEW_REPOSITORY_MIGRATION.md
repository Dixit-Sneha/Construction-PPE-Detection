# New GitHub Repository Migration Guide

This guide documents a safe, auditable process for migrating **SiteGuard** to a fresh GitHub repository when you are ready. **Do not run destructive Git commands without first creating a full backup.**

---

## 1. Fresh Git History vs. Preserving Existing History

| Approach | Pros | Cons / Risks |
|---|---|---|
| **Option A: Fresh Single Initial Commit (Recommended for clean Capstone Repo)** | Excludes early upstream `.env` commit (`106cde5`) and prior notebook Roboflow key from history; clean commit log for SiteGuard | Loses granular commit history unless archived locally |
| **Option B: Preserve Existing History + Rewrite (`git filter-repo`)** | Retains commit-by-commit authorship timeline | Requires rewriting SHAs (`git filter-repo`) to purge `.env` and historical notebook secrets before pushing |

> **License Requirement (Either Option):** Keep [LICENSE](../../LICENSE) (`Copyright (c) 2025 Ansari Majid Ali`) and [docs/UPSTREAM_ATTRIBUTION.md](UPSTREAM_ATTRIBUTION.md) in the new repository to comply with the MIT License.

---

## 2. Step-by-Step Safe Migration Procedure

### Step 1: Create a Full Local Backup
Copy the entire workspace (including `.git` and `.env`) to a separate backup folder outside the project before changing anything:
```powershell
Copy-Item -Recurse "C:\Users\tarun.dixit\Downloads\Construction-PPE-Detection" "C:\Users\tarun.dixit\Downloads\SiteGuard-Backup-$(Get-Date -Format 'yyyyMMdd')"
```

### Step 2: Verify Secrets & Hygiene Before Migration
1. Confirm `.env` and `*.db` are ignored:
   ```powershell
   git check-ignore -v .env ppe_detection.db
   ```
2. Verify `.env.example` contains placeholders only and zero real passwords/tokens.
3. Run tests and security checks:
   ```powershell
   .\.venv\Scripts\pytest.exe tests/ -q
   .\.venv\Scripts\bandit.exe -r app/ -ll
   .\.venv\Scripts\pip-audit.exe -r requirements/base.txt
   ```
4. Confirm `LICENSE` and `docs/UPSTREAM_ATTRIBUTION.md` are present and accurate.

### Step 3: Create the New Empty Repository on GitHub
- Go to GitHub -> **New Repository** (e.g., `siteguard-ppe-monitoring`).
- **Do not** initialize it with a README, `.gitignore`, or License on GitHub (so you avoid merge conflicts on first push).

### Step 4: Initialize & Push (Only When Ready)

#### If Choosing Option A (Fresh History from Clean Working Tree)
Perform this in a **separate clean export folder** (copied without `.git`, `.env`, `.venv`, `*.db`, `violation_frames/`, `uploads/`) so your current local `.git` backup stays untouched:
```powershell
# Inside the clean staging copy (NOT your original backup):
git init -b main
git status                  # Verify .env, .venv, *.db, violation_frames/, uploads/ are NOT listed
git add .
git commit -m "Initial commit: SiteGuard PPE Compliance & Spatial Safety Monitoring"
git remote add origin https://github.com/<your-username>/<new-repo>.git
git push -u origin main
```

#### If Choosing Option B (Keep History on Existing Repo)
1. Purge `.env` and historical secret blobs first using `git filter-repo` (never push `106cde5` or uncleaned notebook history to a public repo).
2. Update remotes:
   ```powershell
   git remote remove upstream   # optional, if detaching from upstream tracking
   git remote set-url origin https://github.com/<your-username>/<new-repo>.git
   git push -u origin main
   ```

---

## 3. Post-Creation GitHub Security Configuration

Immediately after creating the new GitHub repository:
1. **Enable Secret Scanning & Push Protection**: Repository **Settings -> Code security and analysis -> Secret scanning** & **Push protection**.
2. **Enable Dependabot Alerts & Security Updates**: Already configured in [.github/dependabot.yml](../../.github/dependabot.yml).
3. **Enable Branch Protection on `main`**: Require pull requests and CI status checks ([.github/workflows/ci.yml](../../.github/workflows/ci.yml)) before merging.
4. **Rotate Previously Exposed Credentials**: Ensure the Roboflow API key removed from `ppe-detection.ipynb` and any credentials ever stored in historical `.env` commits are rotated/revoked.
