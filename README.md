# python-service

An agent skill for creating, extending, and reviewing Python services with FastAPI HTTP APIs, FastStream consumers, and a separate transactional outbox provider. It defines architecture and verification criteria rather than generating the same scaffold for every project.

## Install

Clone the private repository with an authorized account and register `skills/python-service` as an Agent Skill. For Freehand:

```bash
git clone git@github.com:feodor-ra/python-service.git
ln -s "$PWD/python-service/skills/python-service" "$HOME/.freehand/skills/python-service"
```

Invoke `/python-service` and start with [SKILL.md](skills/python-service/SKILL.md). Install the whole skill directory so its supporting files are available.

The reference guides show individual techniques, not complete applications. `skills/python-service/assets/` provides tool configuration templates. The [`pytest-dotted`](https://pypi.org/project/pytest-dotted/) test dependency collects colocated `<module>.test.py` files.

## Reference service

[`skills/python-service/reference/`](skills/python-service/reference/) contains the complete `orders` example (FastAPI, FastStream, Alembic). Agents consult it when applying the skill; run it locally from that directory. It targets 100% application line and branch coverage, clean Ruff, `ty`, and Import Linter checks, and verified wheel and Docker builds. Its [AGENTS.md](skills/python-service/reference/AGENTS.md) describes its limits, including Core NATS and no outbox runner.

The CI and hook templates in `assets/` assume the service is at the repository root. The nested example uses this repository's [CI](.github/workflows/reference.yaml) and [hooks](.pre-commit-config.yaml), which run tools from the reference directory. Run the hooks from the repository root with `uv run --project skills/python-service/reference --locked pre-commit run --all-files`.
