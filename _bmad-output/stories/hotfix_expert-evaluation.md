# Hotfix: 전문가 평가 UI (NFR-P04)

## 문제
NFR-P04 (테스트 정확도 Loss ≤ 0.1, 전문가 수동 평가 대비 오류율)를 측정하려면
전문가가 Agent 응답을 직접 Pass/Fail 판정하는 기능이 필요하다.
현재는 자동 평가만 존재하여 NFR-P04 측정이 불가능하다.

## 사용자 요구 흐름
1. **전문가 평가 먼저**: 질문 + Agent 응답 + 기대 응답을 보여주고, 건별로 Pass/Fail 판정
2. **자동 평가 실행**: 같은 케이스에 RAGAS 메트릭 자동 평가 (기존 기능)
3. **비교 대시보드**: 전문가 판정 vs 자동 판정 불일치율 = NFR-P04 Loss

## 변경 범위

### 프론트엔드 (`frontend/pages/3_test_evaluation.py`)

현재 탭 구조: `["품질 평가", "보안 테스트 (RED팀)"]`
→ 변경: `["전문가 평가", "자동 평가", "보안 테스트 (RED팀)"]`

#### 탭 1: 전문가 평가 (신규)
- TestSuite가 선택된 상태에서 "전문가 평가 시작" 버튼 클릭
- 건별로 카드 표시:
  - **질문** (query)
  - **Agent 응답** (test-agent /chat 호출 결과)
  - **기대 응답** (expected_answer)
  - **Pass / Fail 버튼** 2개
- 모든 건 판정 완료 시 `st.session_state["m2_expert_results"]`에 저장
  - 형식: `[{"testcase_id": str, "query": str, "actual_response": str, "expected_response": str, "expert_judgment": bool}, ...]`
- session_state key: `m2_expert_results`, `m2_expert_current_index`

#### 탭 2: 자동 평가 (기존 "품질 평가" 탭, 그대로 유지)
- 기존 로직 변경 없음

#### 탭 3: 보안 테스트 (기존 그대로)

#### 비교 대시보드 (탭 아래에 표시)
- `m2_expert_results`와 `m2_evaluation_result` 둘 다 존재할 때만 표시
- 비교 테이블: TestCase ID | 전문가 판정 | 자동 판정 | 일치 여부
- NFR-P04 Loss = 불일치 건수 / 전체 건수
- Loss 수치를 `st.metric`으로 표시 (0.1 이하면 "충족", 초과면 "미충족")

### 백엔드 변경 없음
- Agent 응답은 프론트엔드에서 직접 test-agent /chat 호출 (기존 패턴)
- 전문가 판정은 session_state에만 저장 (DB 저장 불필요 — 일회성 비교 목적)
- 자동 평가는 기존 API 그대로 사용

## AC (Acceptance Criteria)

- AC-1: "전문가 평가" 탭에서 TestSuite의 각 케이스에 대해 질문/Agent응답/기대응답이 표시된다
- AC-2: 각 케이스에 Pass/Fail 버튼이 있고 클릭 시 판정이 저장된다
- AC-3: 모든 건 판정 완료 후 결과 요약이 표시된다
- AC-4: 전문가 평가 + 자동 평가 결과가 모두 있을 때 비교 대시보드가 표시된다
- AC-5: NFR-P04 Loss 수치가 계산되어 충족/미충족이 표시된다
- AC-6: 기존 자동 평가, 보안 테스트 기능에 회귀 없음

## 테스트

- 전문가 평가 탭 렌더링 테스트 (AppTest)
- 비교 대시보드 계산 로직 테스트
- 기존 테스트 회귀 없음 확인
