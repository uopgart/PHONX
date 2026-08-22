# --- Stage 1: fetch the official mtg (MTProto proxy) release binary ---
FROM debian:bookworm-slim AS mtg

ARG MTG_VERSION=2.2.8
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates \
    && curl -sL "https://github.com/9seconds/mtg/releases/download/v${MTG_VERSION}/mtg-${MTG_VERSION}-linux-amd64.tar.gz" \
       -o /tmp/mtg.tar.gz \
    && tar -xzf /tmp/mtg.tar.gz -C /tmp \
    && mv /tmp/mtg-${MTG_VERSION}-linux-amd64/mtg /usr/local/bin/mtg \
    && chmod +x /usr/local/bin/mtg \
    && apt-get purge -y curl && rm -rf /var/lib/apt/lists/* /tmp/*

# --- Stage 2: the panel itself ---
FROM python:3.11-slim

# mtg binary
COPY --from=mtg /usr/local/bin/mtg /usr/local/bin/mtg
RUN chmod +x /usr/local/bin/mtg

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY panel ./panel

# Railway attaches a volume here if you add one (recommended so proxies survive redeploys)
RUN mkdir -p /data

ENV PANEL_DB_PATH=/data/panel.db
ENV PYTHONUNBUFFERED=1

EXPOSE 8000

CMD ["uvicorn", "panel.main:app", "--host", "0.0.0.0", "--port", "8000"]
