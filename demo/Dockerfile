# syntax=docker/dockerfile:1
# Images are pinned by digest; the tag before `@` documents what the digest resolves to.
# Upgrade both together: `docker buildx imagetools inspect ghcr.io/astral-sh/uv:0.14.0-alpine`.
ARG UV_IMAGE=ghcr.io/astral-sh/uv:0.14.0-alpine@sha256:790caf542e4feafeaf2e0bfcd0167d41ab8ce2931b6f9e5aa7c600387555752c
ARG PYTHON_IMAGE=python:3.14-alpine@sha256:9d944bbbe74e157fd2489f44c5217fdf29c5edde90a11f1a99626570ae0ce193

FROM ${UV_IMAGE} AS uv

# ── Production venv: runtime dependencies only, the project installed from its wheel (tests are
# excluded from the wheel, so they never enter this environment). ─────────────────────────────
FROM ${PYTHON_IMAGE} AS builder
COPY --from=uv /usr/local/bin/uv /usr/local/bin/uvx /usr/local/bin/
WORKDIR /app
ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY src/ src/
RUN uv sync --locked --no-dev --no-editable

# ── Development venv: dependency groups `dev` and `test` (ruff, ty, pytest, import-linter,
# pre-commit) plus the project in editable mode, which points at /app/src. ─────────────────────
FROM builder AS builder-dev
COPY conftest.py Justfile pre-commit-config.yaml configuration.default.yaml ./
RUN uv sync --locked

# ── Shared runtime: curl for HEALTHCHECK, unprivileged user, no configuration baked in. ────────
FROM ${PYTHON_IMAGE} AS runtime
RUN apk add --no-cache curl
WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
USER 10001:10001
ENTRYPOINT ["orders"]
CMD ["serve"]

# Production: only the venv. Tests, conftest, sources and the defaults file
# are explicitly removed so a future `.dockerignore` change cannot leak them silently.
FROM runtime AS production
COPY --from=builder --chown=10001:10001 /app/.venv /app/.venv
USER root
RUN find /app -name '*.test.py' -delete && rm -f /app/conftest.py /app/configuration.default.yaml
USER 10001:10001

# Local development and CI: the editable project with its tests and tooling, plus the versioned
# defaults, so lint, tests and `migrate` run inside the container without mounted files. The
# working directory is the user's writable HOME because the tools cache into it (ruff, ty,
# import-linter, coverage, pre-commit); production keeps its root-owned read-only tree.
FROM runtime AS development
USER root
# `just` runs the same recipes as on the host and they call `uv`: bash comes from apk (version pinned
# by the base image's Alpine release), uv is the same digest-pinned binary the builders used.
RUN apk add --no-cache bash just
COPY --from=uv /usr/local/bin/uv /usr/local/bin/uvx /usr/local/bin/
COPY --from=builder-dev /app/.venv /app/.venv
COPY pyproject.toml uv.lock conftest.py Justfile pre-commit-config.yaml configuration.default.yaml ./
COPY factories/ factories/
COPY src/ src/
RUN chown -R 10001:10001 /app
ENV HOME=/app
USER 10001:10001
