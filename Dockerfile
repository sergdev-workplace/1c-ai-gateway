FROM python:3.12-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1
RUN pip install --no-cache-dir uv==0.12.21
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev && \
    useradd --system --create-home demo && \
    install -d -o demo -g demo /data
COPY onec_demo onec_demo
USER demo
