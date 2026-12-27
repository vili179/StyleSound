FROM python:3.13-slim AS build
RUN pip install --no-cache-dir uv==0.9.*
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-default-groups --no-install-project
COPY src src
RUN uv sync --locked --no-default-groups --no-editable

# The final image holds no PyTorch and no training code: the model runs on ONNX Runtime.
FROM python:3.13-slim
RUN useradd --create-home app
WORKDIR /app
COPY --from=build /app/.venv .venv
COPY models/garments.onnx models/
COPY scripts/load_songs.py scripts/
ENV PATH=/app/.venv/bin:$PATH
RUN mkdir data && chown app data
USER app
EXPOSE 8000
CMD ["uvicorn", "--factory", "stylesound.api:from_environment", "--host", "0.0.0.0", "--port", "8000"]
