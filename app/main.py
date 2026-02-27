"""FastAPI 애플리케이션 진입점.

Story 1.2에서 본격적으로 구현.
현재는 docker compose up 시 기동 확인용 최소 앱만 제공.
"""

from fastapi import FastAPI

app = FastAPI(
    title="tips-arf2",
    description="AI Agent 신뢰성 평가 및 최적화 프레임워크",
    version="0.1.0",
)


@app.get("/health")
async def health_check() -> dict:
    """헬스체크 엔드포인트."""
    return {"status": "ok"}
