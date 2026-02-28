# Story 1.4 스토리 파일 리뷰 요청 (v2)

## v1 리뷰 결과 대응 (7건 → 수정 4건, 거부 1건, 기록 2건)

| # | 심각도 | 이슈 | 판정 | 조치 |
|---|--------|------|------|------|
| 1 | H | FR-M1-006 AC2 auto-filtering 미반영 | **거부** | 스키마 정의 Story 범위 밖. auto-filtering은 M1 서비스 로직 (Story 2.x) |
| 2 | H | `__all__` export 수 불일치 (17→18, 19→20) | **수용** | 수정 완료 (line 364, 423) |
| 3 | M | Task 1.3 tags Optional → list[str] | **수용** | 수정 완료 (line 200) |
| 4 | M | Optional[float] → float \| None | **수용** | 수정 완료 (line 227) |
| 5 | M | WeakPoint/SuggestedTestCase 누락 필드 테스트 | **수용** | 수정 완료 (line 308, 310) |
| 6 | L | 테스트 파일 분리 vs 1:1 | **기록** | 4모듈 분리 유지 (적합한 선택) |
| 7 | L | Section 3.3 → 3.4 | **기록** | 수정 완료 (line 557) |

## 리뷰 대상
- **스토리 파일**: `_bmad-output/implementation-artifacts/1-4-internal-standard-schemas.md`

## 참조 문서
- epics.md, architecture.md, prd.md, project-context.md (경로 동일)
