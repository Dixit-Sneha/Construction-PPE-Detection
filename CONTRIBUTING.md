# Contributing to SiteGuard

Thank you for considering contributing to **SiteGuard – AI-Based Construction Site PPE Compliance and Spatial Safety Monitoring**.

## How to Contribute

### Reporting Issues

If you find a bug or have a suggestion for an improvement, please open an issue in the repository's issue tracker with:
- A clear description of the issue or improvement.
- Steps to reproduce the issue (if applicable).
- Relevant logs or screenshots (with all secrets and credentials redacted).

### Submitting a Pull Request

1. Fork the repository.
2. Create a feature branch (`git checkout -b feature/your-change`).
3. Make your changes and commit them with clear messages.
4. Ensure all tests (`pytest tests/ -q`), linter (`ruff check`), and security checks (`bandit -r app/ -ll`) pass.
5. Submit a pull request describing your changes and test verification.

### Code of Conduct

Please follow our [Code of Conduct](CODE_OF_CONDUCT.md).

### Style Guide

- Follow `ruff` / PEP 8 rules configured in [pyproject.toml](pyproject.toml).
- Keep all secrets out of code, notebooks, frontend assets, and commits.
- Update documentation and tests alongside code changes.
