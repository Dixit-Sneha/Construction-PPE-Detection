# Development Roadmap — SiteGuard

Summary of prioritized technical milestones detailed in [architecture/IMPROVEMENT_ROADMAP.md](architecture/IMPROVEMENT_ROADMAP.md):

1. **Field Validation & Model Retraining**: Annotate a multi-site construction test benchmark to publish empirical `mAP@50`, Precision, Recall, and F1 curves across lighting/occlusion conditions.
2. **Perspective Homography Calibration**: Add 4-point ground-plane transformation per camera to convert 2D proximity margins into real-world meter thresholds.
3. **Formal Database Migrations**: Bootstrap an `alembic/` revision history synced with `app/db/models.py` for zero-downtime PostgreSQL schema upgrades.
4. **Asynchronous Alert Workers & Redis State**: Offload SMTP/webhook notifications from capture loops to dedicated workers and externalize live stream metrics/rate limits into Redis for multi-worker horizontal scaling.
5. **Frontend Hardening & Automated UI E2E**: Bundle compiled Tailwind CSS + local chart assets to remove `'unsafe-inline'` CSP directives, and add headless Playwright E2E regression tests covering admin onboarding, zone drawing, and login/logout flows.
