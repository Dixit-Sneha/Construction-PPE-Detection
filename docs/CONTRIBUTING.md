# Contributing Guide — SiteGuard

Thank you for contributing to **SiteGuard**. For general code of conduct standards, see [CODE_OF_CONDUCT.md](../CODE_OF_CONDUCT.md) and root [CONTRIBUTING.md](../CONTRIBUTING.md).

---

## 1. Contribution Workflow

1. **Fork** the repository on GitHub (`https://github.com/Dixit-Sneha/Construction-PPE-Detection`).
2. **Clone** your fork locally and create a focused branch:
   ```bash
   git checkout -b feat/your-feature-name
   ```
3. **Set Up Development Environment**:
   ```bash
   python -m venv .venv
   pip install -r requirements/dev.txt
   cp .env.example .env
   ```
4. **Implement & Add Tests**: Follow clean separation of concerns, keep credentials/SSRF safeguards intact, and add unit or integration tests in `tests/`.
5. **Verify Before Opening a Pull Request**:
   ```bash
   pytest tests/ -q
   ruff check app/ tests/ scripts/
   bandit -r app/ -ll
   ```
6. **Open a Pull Request** filling out [.github/PULL_REQUEST_TEMPLATE.md](../.github/PULL_REQUEST_TEMPLATE.md). Never commit `.env`, database files, uploaded media, or secrets.

---

## 2. Reporting Issues & Proposing Features

- **Bug Reports**: Use [.github/ISSUE_TEMPLATE/bug_report.md](../.github/ISSUE_TEMPLATE/bug_report.md) with reproduction steps, environment details, and redacted logs.
- **Feature Requests**: Use [.github/ISSUE_TEMPLATE/feature_request.md](../.github/ISSUE_TEMPLATE/feature_request.md).
- **Security Vulnerabilities**: Report privately per [SECURITY.md](../SECURITY.md) (`dixitsneha101@gmail.com`) rather than opening public issues.
