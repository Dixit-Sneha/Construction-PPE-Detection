# Installation & Deployment Guide — SiteGuard

## 1. Prerequisites & System Requirements

### Software Requirements
- **Minimum:** Python `3.11+` (tested on `3.12.4`), `pip`, `git`.
- **Recommended:** Python `3.12`, virtual environment (`.venv`), CPU supporting AVX2 (for ONNX Runtime) or NVIDIA CUDA GPU (`CUDAExecutionProvider`).
- **Linux/Docker System Libraries (OpenCV):** `libgl1`, `libglib2.0-0` (handled automatically in [docker/Dockerfile](../docker/Dockerfile)).
- **Browser Support:** Any modern Chromium, Firefox, or Edge browser for Live Monitor and HTML `<dialog>` onboarding controls.

---

## 2. Local Development Installation

### Windows (PowerShell)
```powershell
git clone https://github.com/Dixit-Sneha/Construction-PPE-Detection.git
cd Construction-PPE-Detection

python -m venv .venv
.\.venv\Scripts\Activate.ps1

pip install --upgrade pip
pip install -r requirements/dev.txt

Copy-Item .env.example .env
```

### Linux / macOS
```bash
git clone https://github.com/Dixit-Sneha/Construction-PPE-Detection.git
cd Construction-PPE-Detection

python3 -m venv .venv
source .venv/bin/activate

pip install --upgrade pip
pip install -r requirements/dev.txt

cp .env.example .env
```

---

## 3. Model Setup & Optional ONNX Export

SiteGuard ships with `Model/ppe.pt`, `Model/ppe.onnx`, `yolo11n-pose.pt`, and `Model/yolo11n-pose.onnx`. If you retrain or replace `.pt` checkpoints, regenerate the `.onnx` artifacts cleanly via:

```bash
python scripts/export_onnx.py --weights Model/ppe.pt --output Model/ppe.onnx
python scripts/export_onnx.py --weights yolo11n-pose.pt --output Model/yolo11n-pose.onnx
```

---

## 4. Database & User Provisioning

Database tables initialize automatically on first server startup via `init_db()` (`app/db/session.py`), creating SQLite (`ppe_detection.db`) or migrating additive columns on PostgreSQL.

Before enabling authentication (`AUTH_ENABLED=true` in `.env`), create Argon2id user accounts cleanly without storing plaintext passwords in `.env`:

```bash
python -m scripts.create_user --username admin --role admin --prompt-password
python -m scripts.create_user --username supervisor --role supervisor --prompt-password
python -m scripts.create_user --username viewer --role viewer --prompt-password
```

---

## 5. Running the Application & Verifying Tests

```bash
# Start backend + web UI locally
uvicorn app.main:app --host 127.0.0.1 --port 8000

# Run full automated unit, integration & security test suite
pytest tests/ -q

# Optional lint & static security scan
ruff check app/ tests/ scripts/
bandit -r app/ -ll
```

Open `http://127.0.0.1:8000` (unauthenticated sessions redirect cleanly to `/login` when `AUTH_ENABLED=true`).

---

## 6. Docker Deployment

Production compose ([docker-compose.yml](../docker-compose.yml)) starts a non-root SiteGuard container (`APP_ENV=prod`, `AUTH_ENABLED=true`) backed by PostgreSQL 16:

```bash
# Required before running docker compose: export strong secrets in environment or .env
# JWT_SECRET_KEY (>=32 chars), POSTGRES_PASSWORD, CAMERA_CREDENTIALS_KEY
docker compose up --build -d
```
