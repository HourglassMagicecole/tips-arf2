# ==================================
# Python 런타임
# ==================================
# promptfoo(node) 단계는 2026-09-11 제거 — 옛 M2 평가 경로 전용이었고 인증 흐름은 쓰지 않는다 (이미지 -1.5GB)
FROM python:3.11-slim AS runtime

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
