ARG PYTHON_IMAGE=public.ecr.aws/docker/library/python:3.13.12-slim@sha256:f1927c75e81efd1e091dbd64b6c0ecaa5630b38635a3d1c04034ac636e1f94c8
FROM ${PYTHON_IMAGE}
USER root
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/src
WORKDIR /app
COPY requirements.txt ./
RUN --mount=type=cache,target=/root/.cache/pip pip install -r requirements.txt \
    && (id agent || useradd --uid 10001 --create-home agent) \
    && mkdir -p data/knowledge data/memory data/runtime data/demo \
    && chown -R agent:agent data
COPY src ./src
COPY rules ./rules
COPY mcp_pins.json ./mcp_pins.json
USER agent
ENTRYPOINT ["python", "-m", "project.cli"]
