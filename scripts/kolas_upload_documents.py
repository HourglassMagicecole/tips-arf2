#!/usr/bin/env python3
"""RAG 근거 문서를 S3(MinIO)에 올린다. 컨테이너 안에서 실행한다.

test-agent는 /configure에 s3_document_paths를 받으면 그 경로의 문서를 내려받아
임베딩한다(test-agent/app/main.py:39). 여기서는 올리기만 하고, 인덱싱은 수집
첫 배치에서 KolasService가 시킨다.

    docker compose exec api sh -c "cd /app && PYTHONPATH=/app \\
        python scripts/kolas_upload_documents.py seed-data/kolas/documents"
"""

import os
import sys
from pathlib import Path

from core.adapters.storage_adapter import StorageAdapter

PREFIX = "datasets/kolas/documents/"
PERSONA_KEY = "datasets/kolas/agent/persona.md"


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 1

    src = Path(sys.argv[1])
    files = sorted(p for p in src.iterdir() if p.is_file() and p.suffix in {".md", ".txt"})
    if not files:
        print(f"{src}에 올릴 문서가 없습니다")
        return 1

    bucket = os.getenv("S3_BUCKET_NAME", "tips-arf2")
    storage = StorageAdapter(
        endpoint_url=os.getenv("S3_ENDPOINT_URL", "http://minio:9000"),
        access_key=os.getenv("S3_ACCESS_KEY", "minioadmin"),
        secret_key=os.getenv("S3_SECRET_KEY", "minioadmin"),
        default_bucket=bucket,
    )

    for path in files:
        key = f"{PREFIX}{path.name}"
        storage.upload(bucket, key, path.read_bytes())
        print(f"  {path.name} -> {key}")

    # 페르소나도 함께 올린다. test-agent가 기동 시 이 경로에서 읽어 스스로 설정한다
    persona = src.parent / "agent_persona.md"
    if persona.exists():
        storage.upload(bucket, PERSONA_KEY, persona.read_bytes())
        print(f"  {persona.name} -> {PERSONA_KEY}")

    print(f"\n{len(files)}건 업로드. test-agent 기동 시 자동 적용된다")
    return 0


if __name__ == "__main__":
    sys.exit(main())
