# `orders` service instructions

This runnable FastAPI, FastStream, and Alembic example demonstrates `python-service` in one installable package. Adapt individual patterns rather than copying it as a production template.

- Process roles: `orders serve` (HTTP on `api`), `orders consume` (messages and health on `consumer`, a separate listener section), and `orders migrate` (one-shot). There is no outbox runner: the service writes `OutboxRow` in the order transaction but does not publish it. Read the skill for publication rules.
- Consumer contract: the order transition is one conditional `UPDATE … WHERE status = 'created'`, so concurrent deliveries process once. FastStream validates the body itself under manual ACK; there is no custom decoder yet, and an invalid body is logged with a traceback and left unacknowledged. Follow the skill's decode rule when adding one.
- Required integrations: a database for `serve`; a database and NATS for `consume`. Core NATS has no durable redelivery. Spies verify the `ack`/`reject` contract, not a live broker.
- Apply [`python-service`](../SKILL.md) to changes here. When a skill rule affects this example, update the example and run `just lint test build` from this directory.
- Documentation language: English for `README.md`, docstrings, and other service documentation, including later changes.
- Keep `pre-commit-config.yaml` identical to `../assets/pre-commit-config.yaml`. It is a template for services at their repository root. For this nested example, run the working hooks from the repository root: `uv run --project skills/python-service/reference --locked pre-commit run --all-files`.
- Tests are colocated as `<module>.test.py` and collected by `pytest-dotted`. Shared fixtures live in `conftest.py`; no external services are required.
- Keep this file current using [AGENTS.md and docs](../references/architecture.md#agentsmd-and-docs). There is no `docs/` directory yet: the main processing rule, writing `OutboxRow` in the order transaction, is covered in [Persistence and outbox](../references/persistence.md).
