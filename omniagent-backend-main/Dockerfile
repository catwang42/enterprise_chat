# Stage 1: Build stage
FROM 288440521858.dkr.ecr.ap-southeast-1.amazonaws.com/docker.io/python:3.11-slim-bookworm AS builder

# System build and runtime dependencies (includes nginx + weasyprint deps)
# Playwright/Chromium system libraries are installed here so they are picked
# up by the Stage 2 wildcard COPY of /usr/lib/*-linux-gnu — no extra COPY
# instructions needed.  Without these, headless_shell crashes at launch with
# "error while loading shared libraries: libnspr4.so".
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
    gcc \
    g++ \
    libpq-dev \
    python3-dev \
    nginx \
    libpango-1.0-0 \
    libpangocairo-1.0-0 \
    libcairo2 \
    libcairo2-dev \
    libgdk-pixbuf-2.0-0 \
    libffi-dev \
    shared-mime-info \
    fontconfig \
    fonts-liberation \
    libnspr4 \
    libnss3 \
    libatk1.0-0 \
    libatk-bridge2.0-0 \
    libcups2 \
    libdrm2 \
    libxkbcommon0 \
    libxcomposite1 \
    libxdamage1 \
    libxfixes3 \
    libxrandr2 \
    libgbm1 \
    libasound2 \
    tesseract-ocr \
    tesseract-ocr-eng && \
    mkdir -p /var/log/nginx /var/lib/nginx/body /run/nginx && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/*

# Copy poetry metadata
COPY pyproject.toml pyproject.toml
COPY poetry.lock poetry.lock

# Install poetry, supervisor and project dependencies (main only)
RUN pip install --no-cache-dir --upgrade pip poetry supervisor ddtrace uv && \
    poetry config virtualenvs.create false && \
    poetry install --only main

# Stage 2: Distroless runtime
FROM 288440521858.dkr.ecr.ap-southeast-1.amazonaws.com/distroless-python3-debian12-llmkit:1.0.0

WORKDIR /app
ENV BG_JOB_ISOLATED_LOOPS=true
LABEL framework="llm-kit"

# Copy system libraries
COPY --from=builder /usr/lib/*-linux-gnu /usr/lib/

# Copy WeasyPrint runtime data (fonts, MIME database, fontconfig)
COPY --from=builder /usr/share/fonts /usr/share/fonts
COPY --from=builder /etc/fonts /etc/fonts
COPY --from=builder /usr/share/mime /usr/share/mime

# Copy Python and required libraries
COPY --from=builder /usr/local/lib/libpython3.11.so.1.0 /usr/local/lib/libpython3.11.so.1.0
COPY --from=builder /usr/local/lib/python3.11 /usr/local/lib/python3.11

# Copy poetry files from builder stage
COPY --from=builder pyproject.toml /app/pyproject.toml

# Copy the dependencies from the correct location
COPY --from=builder /usr/local/bin /usr/local/bin

# Copy system binaries needed for library discovery (ctypes.util.find_library)
COPY --from=builder /sbin/ldconfig /sbin/ldconfig
COPY --from=builder /etc/ld.so.cache /etc/ld.so.cache

# Tesseract OCR binary and English language data (for scanned PDF page extraction)
COPY --from=builder /usr/bin/tesseract /usr/bin/tesseract
COPY --from=builder /usr/share/tesseract-ocr /usr/share/tesseract-ocr
ENV TESSDATA_PREFIX=/usr/share/tesseract-ocr/5/tessdata

# Nginx runtime
COPY --from=builder /usr/sbin/nginx /usr/sbin/nginx
COPY --from=builder /etc/nginx /etc/nginx
COPY --from=builder /var/lib/nginx /var/lib/nginx
COPY --from=builder /var/log/nginx /var/log/nginx
COPY --from=builder /run/nginx /run/nginx

# Copy application source
COPY tests tests
COPY Makefile Makefile
COPY configs configs
COPY scripts scripts
COPY app app
COPY databases databases
COPY nginx.conf /etc/nginx/nginx.conf
COPY supervisord.conf /etc/supervisor/conf.d/supervisord.conf

# Expose ports (8088: nginx, 8089: FastAPI)
EXPOSE 8088 8089

ENTRYPOINT ["/usr/local/bin/supervisord", "-c", "/etc/supervisor/conf.d/supervisord.conf"]
