FROM python:3.13-slim AS build
RUN pip install --no-cache-dir uv==0.9.*
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-default-groups --no-install-project
COPY src src
RUN uv sync --locked --no-default-groups --no-editable

# The final image holds no PyTorch and no training code: the model runs on ONNX Runtime.
FROM python:3.13-slim AS web
RUN useradd --create-home app
WORKDIR /app
COPY --from=build /app/.venv .venv
COPY models/garments.onnx models/extras.onnx models/
COPY scripts/load_songs.py scripts/
# Requests already run side by side in worker processes, so extra threads inside each one
# only compete for the same cores. See the speed section of docs/evaluation.md.
ENV PATH=/app/.venv/bin:$PATH MODEL_THREADS=1 OPENBLAS_NUM_THREADS=1 WEB_CONCURRENCY=4
RUN mkdir data && chown app data
USER app
EXPOSE 8000
# The first start fills an empty database; later starts skip that and serve at once.
CMD ["sh", "-c", "python scripts/load_songs.py --if-empty && exec uvicorn --factory stylesound.api:from_environment --host 0.0.0.0 --port ${PORT:-8000}"]

# The public demo: the same app with its database inside, because free hosted databases expire.
# The songs are loaded while the image is built. Nothing a visitor does has to survive a restart.
FROM web AS demo
USER root
RUN apt-get update \
    && apt-get install --yes --no-install-recommends postgresql-17 \
    && rm -rf /var/lib/apt/lists/*
COPY --chmod=755 deploy/demo.sh /usr/local/bin/demo
USER app
ENV PATH=/usr/lib/postgresql/17/bin:$PATH PGDATA=/home/app/postgres LC_ALL=C.UTF-8
# Small enough to share 512 MB with the models. The data can be rebuilt, so it skips fsync.
RUN initdb --auth=trust --encoding=UTF8 >/dev/null \
    && printf '%s\n' "listen_addresses = ''" "unix_socket_directories = '/tmp'" \
        "max_connections = 20" "shared_buffers = 16MB" "fsync = off" >> "$PGDATA/postgresql.conf" \
    && pg_ctl start --wait --log /tmp/postgres.log \
    && createdb --host /tmp stylesound \
    && DATABASE_URL="postgresql:///stylesound?host=/tmp" python scripts/load_songs.py \
    && psql --host /tmp stylesound --command "VACUUM ANALYZE" \
    && pg_ctl stop --wait \
    && rm data/*
CMD ["demo"]
