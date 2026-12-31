# WebTrust web app and API, with the headless browser for script-built pages.
#   docker build -t webtrust . && docker run -p 8000:8000 webtrust
# Build without the browser (smaller image): docker build --build-arg RENDER=0 -t webtrust .
FROM python:3.12-slim
ARG RENDER=1
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    WEBTRUST_HOME=/tmp/webtrust \
    PYTHONUNBUFFERED=1
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN if [ "$RENDER" = "1" ]; then \
      apt-get update && apt-get install -y --no-install-recommends libatomic1 && rm -rf /var/lib/apt/lists/* && \
      pip install --no-cache-dir ".[web,render]" && python -m playwright install --with-deps chromium; \
    else \
      pip install --no-cache-dir ".[web]"; \
    fi
ENV WEBTRUST_RENDER=${RENDER}
EXPOSE 8000
USER nobody
CMD ["uvicorn", "webtrust.api:app", "--host", "0.0.0.0", "--port", "8000"]
