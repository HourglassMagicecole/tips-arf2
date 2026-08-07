# ==================================
# Stage 1: Node.js + Promptfoo 설치
# ==================================
FROM node:20-slim AS node-base
# arm64(Apple Silicon)에는 better-sqlite3 prebuilt 바이너리가 없어 node-gyp 소스 빌드가 필요하다
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 \
    make \
    g++ \
    && rm -rf /var/lib/apt/lists/*
RUN npm install -g promptfoo@0.120.25

# ==================================
# Stage 2: Python 런타임 + Node.js 복사
# ==================================
FROM python:3.11-slim AS runtime

# Node.js 런타임과 Promptfoo 복사
COPY --from=node-base /usr/local/bin/node /usr/local/bin/node
COPY --from=node-base /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s /usr/local/lib/node_modules/promptfoo/dist/src/main.js /usr/local/bin/promptfoo \
    && chmod +x /usr/local/bin/promptfoo

# 시스템 의존성 설치
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Python 의존성 설치
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 애플리케이션 코드 복사
COPY . .

# FastAPI 서버 실행
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
