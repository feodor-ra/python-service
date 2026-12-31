# syntax=docker/dockerfile:1
# Images are pinned by digest; the tag before `@` documents what the digest resolves to.
# Upgrade both together: `docker buildx imagetools inspect ghcr.io/astral-sh/uv:0.14.0-alpine`.
ARG UV_IMAGE=ghcr.io/astral-sh/uv:0.14.0-alpine@sha256:790caf542e4feafeaf2e0bfcd0167d41ab8ce2931b6f9e5aa7c600387555752c
ARG PYTHON_IMAGE=python:3.14-alpine@sha256:9d944bbbe74e157fd2489f44c5217fdf29c5edde90a11f1a99626570ae0ce193

FROM ${UV_IMAGE} AS uv

# Build the virtualenv once; the runtime targets below only copy it.
FROM ${PYTHON_IMAGE} AS builder
COPY --from=uv /usr/local/bin/uv /usr/local/bin/uvx /usr/local/bin/
WORKDIR /app
ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY src/ src/
RUN uv sync --locked --no-dev --no-editable

# Shared runtime: curl for HEALTHCHECK, unprivileged user, no configuration baked in.
FROM ${PYTHON_IMAGE} AS runtime
RUN apk add --no-cache curl
WORKDIR /app
COPY --from=builder /app/.venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
USER 10001:10001
ENTRYPOINT ["orders"]
CMD ["serve"]

# Local development and CI: the versioned defaults travel with the image, so `migrate` and tests
# run without a mounted file. Override values through env or `configuration.yaml`.
FROM runtime AS development
COPY --chown=10001:10001 configuration.default.yaml /app/configuration.default.yaml

# Production (the default target): the defaults file is explicitly removed from the image;
# every value comes from env, a mounted `configuration.yaml` or file secrets.
FROM runtime AS production
USER root
RUN rm -f /app/configuration.default.yaml
USER 10001:10001
