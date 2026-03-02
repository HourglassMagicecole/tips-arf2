# 코드 리뷰 요청 — Story 4.5 v1

## Story 정보
- **Story**: 4.5 — M3 시각화 대시보드 (Streamlit UI)
- **AC**: 4건 (설정 폼/시작 버튼/진행 상태, Trial 비교 차트, 파라미터 영향도, 인터랙티브 차트/YAML 다운로드)
- **TEA 점수**: 93/100 A, Approve

## 변경 파일 목록

### 신규 파일
| 파일 | 설명 | 줄 수 |
|------|------|-------|
| `frontend/pages/4_optimization.py` | M3 Streamlit 페이지 (설정 폼, 진행 상태, 결과 대시보드) | ~300 |
| `tests/unit/frontend/test_api_client_m3.py` | M3ApiClient 단위 테스트 (19건) | ~250 |
| `tests/unit/frontend/test_charts_m3.py` | M3 차트 함수 단위 테스트 (15건) | ~200 |

### 수정 파일
| 파일 | 변경 내용 |
|------|-----------|
| `frontend/api_client.py` | M3ApiClient 클래스 추가 (8개 메서드, timeout 30/300초) |
| `frontend/components/charts.py` | 3개 차트 함수 추가 (trial_comparison, parameter_impact, improvement_gauge) |

### 인수 테스트 (기존 — Step 1.5에서 생성)
| 파일 | 테스트 수 |
|------|-----------|
| `tests/acceptance/test_story_4_5_m3_api_client.py` | 23 |
| `tests/acceptance/test_story_4_5_optimization_ui.py` | 16 |
| `tests/acceptance/test_story_4_5_charts.py` | 19 |
| `tests/acceptance/test_story_4_5_dashboard.py` | 20 |

## 변경 의도
1. **M3ApiClient**: Streamlit에서 FastAPI M3 엔드포인트를 호출하는 HTTP 클라이언트. _BaseApiClient 상속, 최적화 장시간 소요 고려하여 read timeout 300초
2. **4_optimization.py**: M3 최적화 Streamlit 페이지. 파이프라인 설정 폼, 메트릭 선택, 최적화 시작/폴링, 결과 대시보드
3. **차트 함수**: Plotly 기반 3개 차트 — 노드별 비교(grouped bar), 파라미터 영향도(bar/heatmap), 개선율 게이지(indicator)
4. **H-2 해결**: OptimizationReportResponse에 Trial 목록 없어 node_configs 기반 차트로 재설계

## 품질 검사 결과
- **테스트**: 3576 passed, 88.58% cov
- **린트**: ruff PASS
- **TEA 검토**: 93/100 A, Approve (P0/P1 없음)

## 검증 포인트
- [ ] fatal_implications #9: Streamlit에서 DB/S3 직접 접근 없는가
- [ ] session_state 키가 m3_ 접두사를 사용하는가 (AI-P1)
- [ ] M3ApiClient가 _BaseApiClient를 상속하고 기존 패턴을 따르는가
- [ ] download_optimization_yaml의 에러 처리가 _handle_response와 일관적인가
- [ ] 차트 함수가 Plotly Figure를 반환하고 빈 데이터 처리가 적절한가
- [ ] 진행 상태 폴링 패턴이 Streamlit 동기 모델에 적합한가

## AC 범위 테이블 (AI-P3)
| AC | 검증 대상 | 테스트 파일 |
|----|-----------|-------------|
| AC-1 | 설정 폼 + 시작 버튼 + 진행 상태 | test_story_4_5_optimization_ui.py (16건) |
| AC-2 | Trial 비교 메트릭 차트 | test_story_4_5_charts.py (7건) + test_story_4_5_dashboard.py (2건) |
| AC-3 | 파라미터 영향도 시각화 | test_story_4_5_charts.py (5건) + test_story_4_5_dashboard.py (1건) |
| AC-4 | 인터랙티브 차트 + YAML 다운로드 | test_story_4_5_dashboard.py (13건) |

## 참조 문서
- 스토리 파일: `_bmad-output/implementation-artifacts/4-5-m3-dashboard.md`
- 아키텍처: `_bmad-output/planning-artifacts/architecture.md`
- 프로젝트 규칙: `_bmad-output/project-context.md`
- TEA 리뷰: `.team/reports/tea/4-5_review.md`
- Dev 보고서: `.team/reports/dev/4-5.md`
