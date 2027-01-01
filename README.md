# python-service

An agent skill for building, extending, and reviewing layered Python services. It covers FastAPI HTTP APIs, FastStream message consumers, Typer commands, and a separate transactional outbox process when reliable event publication is required. It is a development standard with reusable templates and a runnable example, not a service generator or a production stack.

## Install and use

From the project where you want to use the skill, run:

```bash
npx skills add git@github.com:feodor-ra/python-service.git --skill python-service
```

The repository is private, so your GitHub SSH credentials need read access. The [Skills CLI](https://github.com/vercel-labs/skills) handles agent selection and installation paths. Once installed, ask your agent to use `python-service` for a concrete task, for example: “Use `python-service` to add an HTTP endpoint to this service.”

## How the files fit together

| Path under [`skills/python-service/`](skills/python-service/) | Role |
| --- | --- |
| [`SKILL.md`](skills/python-service/SKILL.md) | The workflow: scope the task, choose the relevant guides, implement, and verify. For new services it also records the chosen documentation language in the service's `AGENTS.md`. |
| [`references/`](skills/python-service/references/) | Topic guides that define the rules. The agent opens the guides for the boundaries it is changing, not every guide on every task. |
| [`assets/`](skills/python-service/assets/) | Starting points for Python packaging, `just`, pre-commit, CI, Docker, and Compose. Adapt them to the service's name, dependencies, and process roles. |
| [`reference/`](skills/python-service/reference/) | The runnable `orders` example. Guides link to relevant implementation files and tests so the agent can see how a rule works before adapting it. Copy individual patterns, not the whole example. |

The guides divide the rules by boundary:

| Guide | Open it when working on |
| --- | --- |
| [Architecture](skills/python-service/references/architecture.md) | Layer ownership, allowed imports, Python file layout, and project instructions. |
| [Settings and DI](skills/python-service/references/settings-di.md) | Configuration precedence, typed integration settings, and resource lifecycles. |
| [Providers](skills/python-service/references/providers.md) | HTTP and message contracts, API versions and errors, subscriptions, and health checks. |
| [Persistence](skills/python-service/references/persistence.md) | Transaction boundaries, Alembic migrations, redelivery, and outbox publication. |
| [Tooling](skills/python-service/references/tooling.md) | Colocated tests and factories, locked dependencies, CI, wheels, and containers. |

If an example and a guide disagree, follow the guide. For a new service, use the templates in `assets/`; the repository-root [CI workflow](.github/workflows/reference.yaml) and [pre-commit config](.pre-commit-config.yaml) are wired specifically to the nested `orders` example.

## What the architecture gives you

- **Business logic you can call directly.** A public use case is a typed function. HTTP and broker adapters connect it to their transports, dependencies own connections, and the use case owns the transaction. The same behavior can be called from another provider or tested without starting a server. [Architecture](skills/python-service/references/architecture.md)
- **Explicit contracts and startup requirements.** Strict payload models reject extra fields and unintended coercion. Typed settings separate enabled and disabled integrations so each process can check its requirements before it opens resources. Liveness and readiness distinguish a running process from one ready to serve traffic. [Providers](skills/python-service/references/providers.md) · [Settings and DI](skills/python-service/references/settings-di.md)
- **Reliable event publication without assuming exactly-once delivery.** The transactional outbox commits required events with the business change, then publishes them from a separate process. Retries keep the same event ID; consumers still need idempotency. Services that do not need those guarantees can omit the outbox. [Persistence](skills/python-service/references/persistence.md#outbox)
- **Checks that match what you ship.** Colocated tests exercise behavior without external services. Type and import checks make interface and layer violations visible. Locked dependencies, wheel smoke tests, and separate development and production images help catch packaging mistakes that would pass in a checkout. [Tooling](skills/python-service/references/tooling.md)

## Run the example

From the repository root, with Python 3.14, `uv`, and `just` available:

```bash
cd skills/python-service/reference
just sync
just lint test build
```

The example covers FastAPI, FastStream, and Alembic. Its tests do not require external services. It uses Core NATS, writes outbox rows with orders, and does **not** run an outbox publisher. See its [AGENTS.md](skills/python-service/reference/AGENTS.md) for process commands and limitations.
