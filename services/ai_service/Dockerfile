FROM python:3.12-slim AS builder

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    librdkafka-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir --user torch --extra-index-url https://download.pytorch.org/whl/cpu

COPY requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt


FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    librdkafka1 \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd -r -g 10001 appuser \
    && useradd -r -u 10001 -g appuser -d /home/appuser appuser \
    && mkdir -p /home/appuser /opt/hf-cache \
    && chown -R appuser:appuser /home/appuser /opt/hf-cache

COPY --from=builder --chown=appuser:appuser /root/.local /home/appuser/.local

ENV PATH=/home/appuser/.local/bin:$PATH
ENV HF_HOME=/opt/hf-cache

USER appuser
RUN --mount=type=secret,id=hf_token,uid=10001 \
    HF_TOKEN="$(grep -m1 '^HF_TOKEN=' /run/secrets/hf_token | cut -d= -f2- | tr -d '\r"')" \
    python -c "from huggingface_hub import snapshot_download; snapshot_download('meta-llama/Llama-Prompt-Guard-2-22M')"

USER root
COPY . .
RUN chown -R appuser:appuser /app
USER appuser

ENV HF_HUB_OFFLINE=1

EXPOSE 9000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "9000"]