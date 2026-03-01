# Story 2.7: M1 Streamlit UI 페이지

Status: done

## Story

As a AI Agent 개발자,
I want Streamlit 기반 합성데이터 생성 페이지에서 직관적으로 테스트케이스를 생성하고 관리할 수 있기를,
So that CLI 없이 웹 UI로 전체 M1 워크플로우를 수행할 수 있다.

## Acceptance Criteria (BDD)

### AC-1: 생성 조건 입력 폼

**Given** M1 UI 페이지(`frontend/pages/2_data_generation.py`)가 구현되었을 때
**When** 사용자가 페이지에 접속하면
**Then** 템플릿 선택(Agent 유형별 드롭다운)이 가능하다
**And** 테스트 타입 선택(testing/training/security — TestType enum 값과 일치하는 소문자 사용)이 가능하다
**And** 시드 데이터 입력(텍스트 입력 + 파일 업로드)이 가능하다
**And** 도메인 조건 설정(카테고리 선택 + 텍스트 입력)이 가능하다
**And** 실험 선택/생성(기존 실험 선택 드롭다운 + "새 실험 생성" 버튼)이 가능하다
**And** TestSuite 이름 입력(필수)이 가능하다
**And** 생성 조건(질문 수, 난이도 분포)을 설정하는 폼이 제공된다

### AC-2: 생성 실행 및 진행률 표시

**Given** 생성 조건이 입력된 상태에서
**When** "생성 시작" 버튼을 클릭하면
**Then** `st.progress` 또는 `st.spinner`로 진행률이 표시된다
**And** FastAPI 백엔드에 HTTP 요청을 보내 생성 작업을 트리거한다
**And** 배치 생성 시 Celery 비동기 작업의 진행률을 polling으로 실시간 조회한다

### AC-3: 생성 결과 확인 및 M2 전달

**Given** 생성이 완료되었을 때
**When** 결과를 확인하면
**Then** `st.dataframe`으로 각 테스트케이스의 품질 검증 결과(PASSED/FAILED)가 테이블로 표시된다
**And** "테스트 실행으로 전달" 버튼으로 검증 통과 TestSuite를 M2에 전달할 수 있다
**And** 전달 결과(원본/전달/제외 건수)가 화면에 표시된다

### AC-4: FastAPI HTTP 클라이언트 통신

**Given** Streamlit이 FastAPI와 통신할 때
**When** `frontend/api_client.py`의 HTTP 클라이언트를 사용하면
**Then** 모든 M1 관련 API 호출이 이 클라이언트를 통해 이루어진다
**And** Streamlit에서 DB/S3에 직접 접근하지 않는다

**커버하는 요구사항:** PRD UI/UX Streamlit 페이지(합성데이터 생성), FR-M1-009, fatal_implications #9

---

## Tasks / Subtasks

### Task 1: M1 API 클라이언트 구현 (AC: #4)

`frontend/api_client.py`에 M1 관련 HTTP 호출 메서드를 추가한다.

- [x] Task 1.1: `frontend/api_client.py` — M1ApiClient 클래스 구현
  - httpx 동기 클라이언트 사용 (Streamlit은 동기 실행 모델)
  - 기본 base_url: `http://localhost:8000` (환경 변수 `API_BASE_URL`로 설정 가능)
  - 메서드 목록:
    - `list_templates(agent_type: str | None = None) -> dict` — GET /api/v1/m1/templates
    - `get_template(template_id: str) -> dict` — GET /api/v1/m1/templates/{template_id}
    - `generate_test_cases(request: dict) -> dict` — POST /api/v1/m1/generate
    - `upload_seed_data(file_content: bytes, filename: str) -> dict` — POST /api/v1/m1/seed-data (multipart/form-data)
    - `validate_test_cases(request: dict) -> dict` — POST /api/v1/m1/validate
    - `start_batch_generation(request: dict) -> dict` — POST /api/v1/m1/batch
    - `get_batch_progress(task_id: str) -> dict` — GET /api/v1/m1/batch/{task_id}/progress
    - `transfer_to_m2(request: dict) -> dict` — POST /api/v1/transfer/testcases
    - `list_experiments() -> dict` — GET /api/v1/experiments
    - `create_experiment(name: str) -> dict` — POST /api/v1/experiments (body: {"name": name})
  - 에러 처리:
    - httpx.HTTPStatusError 발생 시:
      1. 응답 body를 JSON으로 파싱 시도
      2. 성공 시: APIResponse 에러 형식의 message 추출 → ApiClientError raise
      3. JSON 파싱 실패 시 (non-JSON 응답): 원본 HTTPStatusError의 str(e)를 message로 사용 → ApiClientError raise
    - ApiClientError 클래스는 api_client.py 내에 정의 (간단한 Exception 서브클래스)
    - 페이지 코드에서 try/except ApiClientError로 `st.error(e.message)` 표시
  - 타임아웃 설정: 기본 30초, 생성/배치 요청은 120초

- [x] Task 1.2: 단위 테스트 — `tests/unit/frontend/test_api_client.py` 신규 생성
  - 각 메서드별 정상 응답 테스트 (httpx Mock 사용)
  - HTTP 에러 응답 시 예외 처리 테스트
  - 타임아웃 설정 검증
  - base_url 환경 변수 오버라이드 테스트
  - list_experiments / create_experiment 메서드 테스트
  - Mock 범위: httpx.Client → Mock 허용 (외부 HTTP 호출)

---

### Task 1.5: 간이 실험 관리 API (AC: #1 — experiment_id 수집 지원)

기존 Experiment 모델(Story 1.5에서 구현 완료)을 활용하여 최소한의 CRUD API를 추가한다.

- [x] Task 1.5.1: `app/api/v1/experiments.py` — 실험 관리 엔드포인트 신규 생성
  - `GET /api/v1/experiments` — 실험 목록 조회 (id, name, created_at). APIResponse[ExperimentListResponse] 반환
  - `POST /api/v1/experiments` — 실험 생성 (name 필수). APIResponse[ExperimentResponse] 반환
  - 라우터 등록: `app/main.py`에 experiments 라우터 추가

- [x] Task 1.5.2: `core/schemas/experiment.py` — 실험 스키마 신규 생성 (또는 기존 파일에 추가)
  - ExperimentResponse(id: UUID, name: str, created_at: datetime)
  - ExperimentListResponse(experiments: list[ExperimentResponse], total: int)
  - ExperimentCreateRequest(name: str) — min_length=1, max_length=255

- [x] Task 1.5.3: 단위 테스트 — `tests/unit/app/test_experiments_api.py`
  - GET /api/v1/experiments 정상 조회 테스트
  - POST /api/v1/experiments 생성 테스트
  - 빈 이름 입력 시 422 에러 테스트

**참고**: Experiment 모델은 Story 1.5에서 이미 구현됨 (core/models/experiment.py). ORM 모델을 직접 사용하여 간단한 CRUD만 추가.

---

### Task 2: 데이터 생성 페이지 구현 (AC: #1, #2, #3)

`frontend/pages/2_data_generation.py` 페이지를 구현한다.

- [x] Task 2.1: 페이지 레이아웃 및 생성 조건 입력 폼 (AC: #1)
  - `st.set_page_config(page_title="합성데이터 생성", layout="wide")`
  - `st.title("합성데이터 생성")`
  - `st.form("generation_form")` 내부에 아래 위젯 배치:
    - **실험 선택/생성**:
      - `st.selectbox("기존 실험 선택", options=experiments_list)` — api_client.list_experiments()로 목록 조회. format_func으로 "이름 (ID)" 형식 표시
      - "새 실험 생성" 버튼 (st.form 밖에 배치): `st.text_input("실험 이름")` + `st.button("새 실험 생성")` → api_client.create_experiment(name) 호출 → 성공 시 st.rerun()으로 목록 새로고침
      - BatchGenerationRequest, TransferTestCasesRequest에 필수
    - **TestSuite 이름**: `st.text_input("TestSuite 이름", placeholder="예: 역량진단_testing_v1")` — 필수 입력. 빈 값이면 폼 제출 시 `st.warning("TestSuite 이름을 입력해주세요")` 표시하고 중단
    - **템플릿 선택**: `st.selectbox` — API에서 가져온 템플릿 목록 (Agent 유형별 필터링)
    - **Agent 유형 필터**: `st.selectbox` — agent_type 필터 (전체/역량진단/상담/학습멘토 등)
    - **테스트 타입**: `st.multiselect` — testing, training, security 중 선택 (TestType enum 소문자 값) (기본: testing)
    - **시드 데이터**:
      - `st.file_uploader`는 **폼 밖**에 배치 (Streamlit의 st.form 내 file_uploader 제한 회피)
      - 파일 업로드 시 즉시 `api_client.upload_seed_data()` 호출 → s3_path를 `st.session_state["seed_data_path"]`에 저장
      - 폼 내부에는 `st.text_area("시드 데이터 (텍스트 입력)", ...)` 만 배치
      - 폼 제출 시: session_state에 s3_path가 있으면 사용, 없으면 텍스트 입력을 upload
    - **도메인 조건**: `st.selectbox` (카테고리) + `st.text_area` (도메인 설명)
    - **질문 수**: `st.number_input` (min=1, max=1000, default=50)
    - **난이도 분포**: `st.slider` 3개 (easy/medium/hard, 합이 1.0)
    - **언어**: `st.selectbox` ("ko", "en")
    - `st.form_submit_button("생성 시작")`

- [x] Task 2.2: 생성 실행 및 진행률 표시 (AC: #2)
  - 폼 제출 시 시드 데이터 경로 확보:
    1. **파일 업로드 + 텍스트 입력 모두 있는 경우**: 파일 업로드를 우선 사용하고 텍스트는 무시 (`st.info("파일 업로드가 우선 적용됩니다. 텍스트 입력은 무시됩니다.")`)
    2. **파일 업로드만 있는 경우**: `api_client.upload_seed_data(file_content, filename)` 호출 → s3_path 획득
    3. **텍스트 입력만 있는 경우**: 텍스트를 bytes로 변환 → `api_client.upload_seed_data(text.encode("utf-8"), "seed_text.txt")` 호출 → s3_path 획득
    4. **둘 다 없는 경우**: `st.warning("시드 데이터를 입력하거나 파일을 업로드해주세요")` 표시하고 생성 중단
  - s3_path 확보 후 생성 실행:
    1. 단건 생성 (테스트 타입 1개 선택): `st.spinner("테스트케이스 생성 중...")`으로 `api_client.generate_test_cases()` 호출
    2. 배치 생성 (테스트 타입 2개 이상 선택 시):
       - `api_client.start_batch_generation()` 호출
       - `st.progress()` 바 + polling 루프: `api_client.get_batch_progress(task_id)` 주기적 호출
       - 완료 시 결과 표시
  - 결과를 `st.session_state["generation_result"]`에 저장

- [x] Task 2.3: 결과 테이블 및 M2 전달 (AC: #3)
  - `st.session_state["generation_result"]`에 데이터가 있을 때:
    - `st.subheader("생성 결과")`
    - `st.dataframe()` — TestCase 목록을 DataFrame으로 표시
      - 컬럼: id, query (입력), test_type, validation_status, difficulty
      - validation_status 컬럼에 색상 표시 (PASSED: 초록, FAILED: 빨강, PENDING: 회색)
    - 요약 통계: `st.metric()`으로 전체/PASSED/FAILED 건수 표시
    - "품질 검증 실행" 버튼: PENDING 상태인 케이스에 대해 `api_client.validate_test_cases()` 호출
    - "테스트 실행으로 전달" 버튼:
      - `api_client.transfer_to_m2()` 호출
      - 결과: `st.success(f"M2로 {total_passed}건 전달 완료 (원본 {total_received}건 중 {total_excluded}건 제외)")`

- [x] Task 2.4: `st.session_state` 상태 관리
  - 주요 state 키:
    - `generation_result`: 생성 결과 (TestCase 목록)
    - `batch_task_id`: 배치 작업 ID (진행 중일 때)
    - `selected_template`: 선택된 템플릿 정보
    - `validation_result`: 품질 검증 결과
    - `transfer_result`: M2 전달 결과
  - 페이지 새로고침 시에도 state 유지

---

### Task 3: 단위 테스트 (AC: #1~#4)

- [x] Task 3.1: `tests/unit/frontend/test_api_client.py` (Task 1.2에서 작성)
  - M1ApiClient 메서드별 테스트 (8개 메서드)
  - 정상 응답 / 에러 응답 / 타임아웃 테스트

- [x] Task 3.2: `tests/unit/frontend/test_data_generation_page.py` (선택 — 통합 테스트 성격)
  - Streamlit 페이지 테스트는 frontend/ 커버리지 제외 대상이므로 선택적
  - 다만, 핵심 데이터 변환 로직(DataFrame 변환, 난이도 분포 합계 검증 등)은 별도 유틸 함수로 분리하여 테스트 가능하게 설계

---

### Task 4: 전체 품질 검사 (AC: #1~#4)

- [x] Task 4.1: 린트 + 포매팅 검사
  ```bash
  black .
  ruff check .
  ```

- [x] Task 4.1.1: fatal_implications #9 준수 검증
  - frontend/ 디렉토리 내 모든 .py 파일에서 아래 import가 없는지 확인:
    - `from core.database`, `from core.adapters`, `from core.models`, `import sqlalchemy`, `import boto3`
  - 검증 명령:
    ```bash
    grep -r "from core\.\(database\|adapters\|models\)" frontend/ ; grep -r "import \(sqlalchemy\|boto3\)" frontend/
    ```
  - `;`으로 분리하여 첫 번째 결과와 관계없이 두 번째도 실행
  - 두 명령 모두 출력이 없으면 통과. 하나라도 출력이 있으면 위반
  - 위반 발견 시: 해당 import를 api_client.py HTTP 호출로 교체해야 함

- [x] Task 4.2: 전체 테스트 + 커버리지 실행
  ```bash
  pytest --cov=app --cov=core --cov=modules --cov-report=term-missing
  ```
  - 기존 Story 1.1~2.6 테스트 리그레션 없음 확인
  - 커버리지 80% 이상 유지 확인
  - 참고: frontend/ 디렉토리는 커버리지 측정 대상에서 제외

### Review Follow-ups (AI)

- [x] [AI-Review][HIGH] AC-1 BDD에 `experiment_id`, `suite_name` 입력 요구를 명시해 Task 2.1/Change Log와 일치시킬 것 — AC-1에 And 절 2개 추가 완료
- [x] [AI-Review][HIGH] `experiment_id` 기본값 `uuid4()` 전략을 재설계할 것 — Task 1.5(간이 실험 관리 API) 추가 + Task 2.1 폼을 selectbox/create로 교체 + Dev Notes 갱신 완료
- [x] [AI-Review][MEDIUM] fatal_implications #9 검증 명령을 수정할 것 — `&&`를 `;`으로 교체하여 두 번째 검사 항상 실행되도록 수정 완료
- [x] [AI-Review][MEDIUM] `st.file_uploader`를 폼 내부에 둘지 외부에 둘지 단일 방향으로 정리할 것 — 폼 밖 배치로 통일. Task 2.1 + 설계 결정 #3 모두 갱신 완료
- [x] [AI-Review][MEDIUM] `ApiClientError` 처리에서 비-APIResponse 오류 fallback 로직을 명시할 것 — Task 1.1 에러 처리 규칙 + Dev Notes _handle_response 코드에 non-JSON fallback 추가 완료

---

## Dev Notes

### Architecture Notes

#### ADR-001: 모듈러 모놀리스 — 의존성 방향

이 Story의 의존성:
```
frontend/pages/2_data_generation.py
  → frontend/api_client.py (M1ApiClient — HTTP 클라이언트)
    → HTTP → app/api/v1/m1.py (FastAPI 엔드포인트)
    → HTTP → app/api/v1/transfer.py (FastAPI 엔드포인트)
```

**핵심**: Streamlit은 FastAPI의 외부 클라이언트이다. DB/S3에 직접 접근하지 않고, 오직 HTTP API를 통해서만 백엔드와 통신한다 (fatal_implications #9).

#### ADR-009: Streamlit 프론트엔드 아키텍처

- Streamlit과 FastAPI는 별도 프로세스로 실행된다
- Streamlit → FastAPI 간 통신은 REST API (HTTP/JSON)만 허용
- Streamlit은 상태를 `st.session_state`로 관리한다
- Streamlit에서 SQLAlchemy, boto3 등을 직접 import하지 않는다

### 기존 FastAPI 엔드포인트 (M1 관련, Story 2.1~2.6에서 구현 완료)

| 메서드 | 경로 | 설명 | 스키마 |
|--------|------|------|--------|
| GET | `/api/v1/m1/templates` | 템플릿 목록 조회 | → `APIResponse[TemplateListResponse]` |
| GET | `/api/v1/m1/templates/{template_id}` | 템플릿 상세 | → `APIResponse[TemplateResponse]` |
| POST | `/api/v1/m1/generate` | 테스트케이스 생성 | `GenerationRequest` → `APIResponse[GenerationResponse]` |
| POST | `/api/v1/m1/seed-data` | 시드 데이터 업로드 | `UploadFile` → `APIResponse[dict]` (s3_path 반환) |
| POST | `/api/v1/m1/validate` | 품질 검증 | `ValidateRequest` → `APIResponse[ValidationResult]` |
| POST | `/api/v1/m1/batch` | 배치 생성 시작 | `BatchGenerationRequest` → `APIResponse[BatchGenerationResponse]` |
| GET | `/api/v1/m1/batch/{task_id}/progress` | 배치 진행률 | → `APIResponse[BatchProgressResponse]` |
| POST | `/api/v1/transfer/testcases` | M2 전달 | `TransferTestCasesRequest` → `APIResponse[TransferTestCasesResponse]` |

### 핵심 Pydantic 스키마 (api_client에서 JSON으로 주고받음)

#### GenerationRequest (POST /api/v1/m1/generate)
```python
{
    "template_id": "uuid",
    "test_type": "testing",  # testing | training | security
    "num_questions": 50,     # 1~1000
    "difficulty_distribution": {"easy": 0.3, "medium": 0.5, "hard": 0.2},  # 합 1.0
    "domain": "금융",         # 선택
    "domain_description": "금융 상품 추천 도메인",  # 선택
    "seed_data_path": "datasets/{uuid}/file.txt",
    "language": "ko"
}
```

#### BatchGenerationRequest (POST /api/v1/m1/batch)
```python
{
    "experiment_id": "uuid",
    "suite_name": "TestSuite 이름",
    "items": [
        {
            "template_id": "uuid",
            "test_type": "testing",
            "num_questions": 50,
            "seed_data_path": "datasets/{uuid}/file.txt",
            ...
        }
    ]
}
```

#### TransferTestCasesRequest (POST /api/v1/transfer/testcases)
```python
{
    "experiment_id": "uuid",
    "suite_name": "M2 전달용 TestSuite",
    "test_cases": [...]  # TestCase 객체 배열
}
```

#### BatchProgressResponse (GET /api/v1/m1/batch/{task_id}/progress)
```python
{
    "task_id": "celery-task-id",
    "status": "PROGRESS",  # PENDING | STARTED | PROGRESS | SUCCESS | FAILURE
    "completed_items": 3,
    "total_items": 10,
    "progress_percent": 30.0,
    "result": null,  # SUCCESS 시 BatchResultResponse
    "error": null     # FAILURE 시 에러 메시지
}
```

### Streamlit 컴포넌트 사용 가이드

#### st.form — 폼 제출 패턴
```python
with st.form("generation_form"):
    # 위젯들 배치 (st.selectbox, st.number_input 등)
    template = st.selectbox("템플릿", options=template_names)
    num_questions = st.number_input("질문 수", min_value=1, max_value=1000, value=50)
    submitted = st.form_submit_button("생성 시작")

if submitted:
    # 폼 제출 후 처리 로직
    with st.spinner("생성 중..."):
        result = api_client.generate_test_cases(request)
```

st.form은 내부의 모든 위젯 입력을 모아서 submit 버튼 클릭 시 한번에 처리한다. 이렇게 하면 위젯 값이 바뀔 때마다 Streamlit이 전체 스크립트를 재실행하는 것을 방지한다.

**주의**: `st.form` 내부에서는 `st.button`을 사용할 수 없다. 반드시 `st.form_submit_button`을 사용해야 한다. `st.file_uploader`는 `st.form` 내부에서 제약이 있으므로, 폼 밖에서 처리한다 (설계 결정 #3 참조).

#### st.selectbox / st.multiselect — 드롭다운/다중 선택
```python
agent_type = st.selectbox(
    "Agent 유형",
    options=["전체", "역량진단", "상담", "학습멘토"],
    index=0,
)

test_types = st.multiselect(
    "테스트 타입",
    options=["testing", "training", "security"],
    default=["testing"],
)
```

#### st.file_uploader — 파일 업로드
```python
uploaded_file = st.file_uploader(
    "시드 데이터 파일",
    type=["txt", "pdf", "md", "json"],
    help="텍스트, PDF, 마크다운, JSON 파일 지원",
)
if uploaded_file is not None:
    file_content = uploaded_file.read()
    result = api_client.upload_seed_data(file_content, uploaded_file.name)
    seed_data_path = result["data"]["s3_path"]
```

#### st.number_input / st.slider — 숫자 입력
```python
num_questions = st.number_input(
    "생성할 질문 수",
    min_value=1, max_value=1000, value=50, step=10,
)

# 난이도 분포 슬라이더 (3개를 합산하여 1.0이 되도록 UI에서 안내)
easy = st.slider("쉬운 난이도 비율", 0.0, 1.0, 0.3, 0.05)
medium = st.slider("보통 난이도 비율", 0.0, 1.0, 0.5, 0.05)
hard = st.slider("어려운 난이도 비율", 0.0, 1.0, 0.2, 0.05)
```

#### st.progress / st.spinner — 진행률 표시
```python
# 단건 생성: spinner
with st.spinner("테스트케이스 생성 중..."):
    result = api_client.generate_test_cases(request)

# 배치 생성: progress bar + polling
import time

progress_bar = st.progress(0, text="배치 생성 준비 중...")
while True:
    progress = api_client.get_batch_progress(task_id)
    percent = progress["data"]["progress_percent"] / 100.0
    status = progress["data"]["status"]
    progress_bar.progress(percent, text=f"진행률: {progress['data']['progress_percent']}%")
    if status in ("SUCCESS", "FAILURE"):
        break
    time.sleep(2)  # 2초 간격 polling
```

#### st.dataframe — 데이터 테이블
```python
import pandas as pd

df = pd.DataFrame([
    {
        "ID": str(tc["id"])[:8],
        "질문": tc["input"]["query"][:50],
        "테스트 타입": tc["test_type"],
        "검증 상태": tc["validation_status"],
        "난이도": tc.get("metadata", {}).get("difficulty", "-"),
    }
    for tc in test_cases
])
st.dataframe(df, use_container_width=True)
```

#### st.session_state — 상태 관리
```python
# 초기화
if "generation_result" not in st.session_state:
    st.session_state["generation_result"] = None

# 값 저장
st.session_state["generation_result"] = result

# 값 읽기
if st.session_state["generation_result"] is not None:
    # 결과 표시 로직
```

#### st.metric — 요약 통계
```python
col1, col2, col3 = st.columns(3)
col1.metric("전체", total)
col2.metric("통과 (PASSED)", passed, delta=None)
col3.metric("실패 (FAILED)", failed, delta=None)
```

### httpx 동기 클라이언트 패턴 (api_client.py)

Streamlit은 기본적으로 동기 실행 모델이므로 `httpx.Client` (동기)를 사용한다.

```python
import httpx
import os


class ApiClientError(Exception):
    """API 호출 실패 시 raise되는 커스텀 예외.
    페이지 코드에서 try/except ApiClientError로 잡아 st.error(e.message) 표시.
    """
    def __init__(self, message: str, status_code: int):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


class M1ApiClient:
    def __init__(self):
        self.base_url = os.getenv("API_BASE_URL", "http://localhost:8000")
        self.client = httpx.Client(
            base_url=self.base_url,
            timeout=httpx.Timeout(30.0, read=120.0),  # 생성 요청은 오래 걸릴 수 있음
        )

    def _handle_response(self, response: httpx.Response) -> dict:
        """공통 응답 처리: raise_for_status + JSON 파싱.
        HTTPStatusError 발생 시 APIResponse 에러 형식에서 message를 추출하여
        ApiClientError로 변환한다. non-JSON 응답에도 안전하게 처리한다.
        """
        try:
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as e:
            try:
                body = e.response.json()
                msg = body.get("error", {}).get("message", str(e))
            except Exception:
                msg = str(e)
            raise ApiClientError(msg, e.response.status_code) from e

    def list_templates(self, agent_type: str | None = None) -> dict:
        params = {}
        if agent_type and agent_type != "전체":
            params["agent_type"] = agent_type
        response = self.client.get("/api/v1/m1/templates", params=params)
        return self._handle_response(response)

    def generate_test_cases(self, request: dict) -> dict:
        response = self.client.post("/api/v1/m1/generate", json=request)
        return self._handle_response(response)

    def upload_seed_data(self, file_content: bytes, filename: str) -> dict:
        files = {"file": (filename, file_content)}
        response = self.client.post("/api/v1/m1/seed-data", files=files)
        return self._handle_response(response)
```

### Technical Requirements

#### Streamlit 멀티페이지 구조

Streamlit은 `pages/` 디렉토리 내 파일명 앞의 숫자로 사이드바 순서를 결정한다:
- `1_dashboard.py` → 첫 번째
- `2_data_generation.py` → 두 번째 (이 Story)
- `3_test_evaluation.py` → 세 번째
- ...

#### 환경 변수

| 변수 | 기본값 | 설명 |
|------|--------|------|
| `API_BASE_URL` | `http://localhost:8000` | FastAPI 백엔드 주소 |

#### 난이도 분포 합계 검증

UI에서 난이도 슬라이더 3개의 합이 1.0이 되어야 한다. GenerationRequest의 `difficulty_distribution` 필드 validator가 합계를 검증하지만, UI에서도 경고를 표시해야 한다:

```python
total = easy + medium + hard
if abs(total - 1.0) > 0.01:
    st.warning(f"난이도 분포 합이 1.0이어야 합니다 (현재: {total:.2f})")
```

#### 단건 vs 배치 생성 분기

- 테스트 타입 1개 선택 → 단건 생성 (`POST /api/v1/m1/generate`)
- 테스트 타입 2개 이상 선택 → 배치 생성 (`POST /api/v1/m1/batch`)
  - 각 테스트 타입별로 BatchItemRequest 생성
  - Celery 비동기 작업 → polling으로 진행률 추적

#### experiment_id / suite_name 처리

GenerationRequest에는 experiment_id가 없지만, BatchGenerationRequest와 TransferTestCasesRequest에는 experiment_id(UUID)와 suite_name(str)이 필수다.

**experiment_id 수집 전략**:
- Task 1.5에서 간이 실험 관리 API(GET 목록 + POST 생성)를 추가한다
- Task 2.1 폼에서 `st.selectbox`로 기존 실험을 선택하거나, "새 실험 생성" 버튼으로 새 실험을 만든다
- experiment_id를 uuid4()로 자동 생성하면 안 됨 — 백엔드(app/api/v1/m1.py:226, modules/m1/service.py:347)에서 DB 존재 검증을 수행하므로 존재하지 않는 ID는 거부됨

**suite_name**: `st.text_input("TestSuite 이름")` — 필수 입력. 빈 값이면 폼 제출을 차단하고 경고 표시

단건 생성 시에도 experiment_id와 suite_name을 session_state에 저장하여, 후속 M2 전달(TransferTestCasesRequest) 시 사용

### Project Structure Notes

```
app/
└── api/
    └── v1/
        └── experiments.py          <- 신규 생성 (간이 실험 관리 API)

core/
└── schemas/
    └── experiment.py               <- 신규 생성 (실험 스키마)

frontend/
├── app.py                          <- 기존 (수정 불필요)
├── api_client.py                   <- 신규 생성 (M1ApiClient)
└── pages/
    └── 2_data_generation.py        <- 신규 생성 (M1 UI 페이지)

tests/
└── unit/
    ├── app/
    │   └── test_experiments_api.py  <- 신규 생성 (실험 API 단위 테스트)
    └── frontend/
        ├── __init__.py             <- 신규 생성
        └── test_api_client.py      <- 신규 생성 (M1ApiClient 단위 테스트)
```

#### 파일별 상세

| 파일 | 상태 | 설명 |
|------|------|------|
| `app/api/v1/experiments.py` | **신규** | 간이 실험 관리 API (GET 목록 + POST 생성) |
| `core/schemas/experiment.py` | **신규** | 실험 스키마 (ExperimentResponse, ExperimentListResponse, ExperimentCreateRequest) |
| `frontend/api_client.py` | **신규** | M1 관련 FastAPI HTTP 클라이언트. httpx.Client 동기 방식 |
| `frontend/pages/2_data_generation.py` | **신규** | M1 합성데이터 생성 Streamlit 페이지 |
| `tests/unit/app/test_experiments_api.py` | **신규** | 실험 API 단위 테스트 |
| `tests/unit/frontend/__init__.py` | **신규** | 테스트 패키지 초기화 |
| `tests/unit/frontend/test_api_client.py` | **신규** | api_client 단위 테스트 |

### References

| 문서 | 경로 | 참조 섹션 |
|------|------|----------|
| architecture.md | `_bmad-output/planning-artifacts/architecture.md` | ADR-001 (모듈러 모놀리스), ADR-009 (Streamlit 프론트엔드) |
| project-context.md | `_bmad-output/project-context.md` | Section 6 (Streamlit 프론트엔드 구조), Section 2.3 (모듈 간 통신) |
| epics.md | `_bmad-output/planning-artifacts/epics.md` | Story 2.7 AC |
| CLAUDE.md | `CLAUDE.md` (프로젝트 루트) | fatal_implications #9 (Streamlit DB/S3 직접 접근 금지) |
| Story 2.1 | `_bmad-output/implementation-artifacts/2-1-autorag-adapter.md` | AutoRAGAdapter 구현 |
| Story 2.2 | `_bmad-output/implementation-artifacts/2-2-agent-templates.md` | TemplateService, 템플릿 API |
| Story 2.3 | `_bmad-output/implementation-artifacts/2-3-llm-synthetic-testcase-generation.md` | M1Service.generate_test_cases |
| Story 2.4 | `_bmad-output/implementation-artifacts/2-4-ragas-quality-validation.md` | M1Validator, 품질 검증 |
| Story 2.5 | `_bmad-output/implementation-artifacts/2-5-batch-generation.md` | BatchGeneration, Celery 비동기 |
| Story 2.6 | `_bmad-output/implementation-artifacts/2-6-m2-testsuite-transfer-api.md` | Transfer API, M2 전달 |
| M1 API (m1.py) | `app/api/v1/m1.py` | 기존 M1 엔드포인트 전체 |
| Transfer API | `app/api/v1/transfer.py` | POST /testcases 엔드포인트 |
| M1 스키마 | `modules/m1/schemas.py` | GenerationRequest, BatchGenerationRequest, TransferTestCasesRequest 등 |
| TestCase 스키마 | `core/schemas/test_case.py` | TestCase, TestType, ValidationStatus |

### Previous Story Intelligence

#### Story 2.6 (Transfer API) 학습 사항
- Transfer API는 동기 처리 (LLM 미호출)
- PASSED 필터링은 서비스 레이어에서 수행
- TransferTestCasesResponse에 total_received/total_passed/total_excluded 포함 → UI에서 "N건 중 M건 전달" 표시에 활용
- experiment_id 존재 확인 필요 — DB에서 조회

#### Story 2.5 (배치 생성) 학습 사항
- 배치 생성은 Celery 비동기 작업 → task_id로 진행률 polling
- BatchProgressResponse: status (PENDING/STARTED/PROGRESS/SUCCESS/FAILURE), progress_percent, result
- polling 엔드포인트: GET /api/v1/m1/batch/{task_id}/progress
- SUCCESS 시 result 필드에 BatchResultResponse 포함

#### Story 2.2 (템플릿) 학습 사항
- GET /api/v1/m1/templates?agent_type=역량진단 — Agent 유형으로 필터링 가능
- TemplateResponse: id, name, agent_type, category, prompt_template, parameters, is_default, created_at, updated_at
- TemplateListResponse: templates (목록), total (건수)

#### Story 2.3 (단건 생성) 학습 사항
- GenerationRequest: template_id, test_type, num_questions, difficulty_distribution, seed_data_path 등
- GenerationResponse: test_cases (TestCase 배열), total_generated, generation_time_seconds
- test_type은 Enum: TESTING, TRAINING, SECURITY

### 설계 결정 사항

1. **httpx 동기 클라이언트 사용**: Streamlit은 동기 실행 모델이므로 `httpx.Client`를 사용한다. `httpx.AsyncClient`가 아님.
   - 이유: Streamlit 스크립트는 위에서 아래로 순차 실행됨
   - 이유: async/await를 쓰려면 `asyncio.run()` 래핑이 필요하여 불필요한 복잡도 증가

2. **api_client.py를 별도 모듈로 분리**: 페이지 파일(2_data_generation.py)에서 직접 httpx를 호출하지 않고, api_client.py에 메서드를 모아 재사용성을 높인다.
   - 이유: 향후 다른 페이지(3_test_evaluation.py, 4_optimization.py)에서도 api_client를 재사용
   - 이유: 테스트하기 쉬움 (api_client만 Mock하면 페이지 로직 테스트 가능)

3. **폼 내 file_uploader 제한 회피**: st.file_uploader는 st.form 내에서 제약이 있다. 파일 업로드를 폼 밖에서 처리한다 (Task 2.1에서 결정됨). s3_path를 session_state에 저장한 후, 폼 제출 시 해당 경로를 사용한다.

4. **단건 vs 배치 자동 분기**: 테스트 타입 1개 → 단건, 2개 이상 → 배치로 자동 분기한다.
   - 이유: 단건 생성은 동기 응답으로 즉시 결과를 받을 수 있어 사용자 경험이 좋음
   - 이유: 배치는 Celery 비동기 + polling이 필요하여 테스트 타입이 많을 때만 사용

5. **frontend/ 커버리지 제외**: `pytest --cov=app --cov=core --cov=modules`로 측정하므로 frontend/는 제외 대상이다. 다만 api_client.py의 HTTP 호출 로직은 `tests/unit/frontend/test_api_client.py`에서 테스트한다.

6. **polling 간격 2초**: 배치 진행률 polling은 2초 간격으로 설정한다. 너무 짧으면 서버 부하, 너무 길면 UX 저하.

### fatal_implications Compliance

| # | 규칙 | 이 Story에서의 적용 | 위반 위험 |
|---|------|-------------------|----------|
| 1 | `modules/`에서 외부 라이브러리 직접 import 금지 | 이 Story는 modules/ 변경 없음. frontend/만 수정 | 없음 |
| 2 | 모듈 간 직접 import 금지 | 이 Story는 modules/ 변경 없음 | 없음 |
| 3 | 내부 스키마 없이 외부 데이터 형식 전달 금지 | API 통신은 JSON. 기존 Pydantic 스키마를 JSON으로 직렬화/역직렬화 | 자동 준수 |
| 4 | Celery 작업에 대용량 데이터 직접 전달 금지 | 이 Story에서 Celery 직접 호출 없음. API를 통해 간접 호출 | 없음 |
| 5 | ARFBaseError 계층 사용 필수 | 이 Story는 백엔드 예외 변경 없음 | 없음 |
| 6 | LLMCostTracker 없이 LLM API 호출 금지 | LLM API 직접 호출 없음. API를 통해 간접 호출 | 없음 |
| 7 | Mock으로 내부 모듈 테스트 금지 | httpx.Client만 Mock (외부 HTTP). 내부 모듈 Mock 없음 | 준수 필수 |
| 8 | MinIO Python SDK 사용 금지 | S3 접근 없음 (API 경유) | 없음 |
| 9 | **Streamlit에서 DB/S3 직접 접근 금지** | **핵심 — 반드시 준수**. 모든 데이터 접근은 api_client.py → HTTP API 경유. frontend/에서 SQLAlchemy, boto3, core.database, core.adapters를 import하면 안 됨 | **핵심 위험** |
| 10 | 테스트 없이 코드 커밋 금지 | api_client.py 단위 테스트 필수 | 준수 필수 |

### 이 Story의 범위와 후속 Story 관계

| 이 Story에서 하는 것 | 하지 않는 것 (후속 Story) |
|---------------------|-------------------------|
| `frontend/api_client.py` M1 HTTP 클라이언트 구현 | M2/M3 HTTP 클라이언트 — Story 3.5, 4.7 |
| `frontend/pages/2_data_generation.py` 페이지 구현 | `3_test_evaluation.py` — Story 3.5 (평가 결과 대시보드 M2 Streamlit UI) |
| 템플릿 선택, 생성 조건 입력 폼 | 대시보드 (`1_dashboard.py`) — Story 5.1 |
| 단건/배치 생성 실행 + 진행률 | 설정 페이지 (`5_settings.py`) — 별도 Story |
| 결과 테이블 (st.dataframe) | 차트/시각화 (st.plotly_chart 등) — 후속 |
| "테스트 실행으로 전달" 버튼 (Transfer API) | M2 평가 실행 UI — Story 3.5 |
| api_client 단위 테스트 | E2E Streamlit 테스트 — Epic 완료 시 |

### Epic 1 회고 액션 아이템 반영

| ID | 항목 | Story 2.7 적용 |
|----|------|---------------|
| AI-P2 | 인수 테스트 파일 분할 (AC 3+이면 분할, 300줄 이하) | AC 4개이므로 파일 분할 검토. AC-1,2 (폼+생성)와 AC-3,4 (결과+클라이언트)로 2개 파일 분할 가능 |
| AI-P3 | Dev 자기 검증에 lifespan 통합 확인 | 이 Story는 FastAPI 라우터 변경 없음. lifespan 확인 불필요 |
| AI-C1 | 외부 라이브러리 API 조사를 SM Step 1에서 수행 | Streamlit/httpx API 조사 완료: st.form, st.selectbox, st.multiselect, st.file_uploader, st.progress, st.spinner, st.dataframe, st.session_state, st.metric, httpx.Client 동기 패턴 |
| AI-C2 | 어댑터 패턴 검증 첫 번째 항목 | Step 3 코드 리뷰 체크리스트 첫 항목: "frontend/에서 SQLAlchemy, boto3, core.database, core.adapters를 직접 import하지 않는가?" |
| AI-C3 | TEA 스코어 90 이상 유지 | Step 2.5 TEA 리뷰 시 확인 |

---

## Dev Agent Record

### Agent Model Used
Claude Opus 4.6 (Dev Amelia)

### Debug Log References
- ruff 린트 2건 수정 (unused import `patch` in test, SIM102 nested if in page)

### Completion Notes List
- Task 1 (api_client): 10개 메서드 + _handle_response 패턴 + ApiClientError
- Task 1.5 (experiments API): GET/POST /api/v1/experiments + 스키마 + 라우터 등록
- Task 2 (페이지): 폼, 파일 업로드, 단건/배치 분기, polling, 결과 표시, M2 전달
- Task 3 (테스트): api_client 18개 + experiments API 5개 = 23개 단위 테스트
- Task 4 (품질 검사): lint PASS, 1973/1975 PASS (2 기존 Docker 실패), 커버리지 95.81%

### File List
| 파일 | 상태 | 설명 |
|------|------|------|
| `frontend/api_client.py` | **신규** | M1ApiClient + ApiClientError |
| `frontend/pages/2_data_generation.py` | **신규** | M1 합성데이터 생성 Streamlit 페이지 |
| `core/schemas/experiment.py` | **신규** | ExperimentResponse, ExperimentListResponse, ExperimentCreateRequest |
| `app/api/v1/experiments.py` | **신규** | GET/POST /api/v1/experiments |
| `app/api/router.py` | **수정** | experiments 라우터 등록 추가 |
| `tests/unit/frontend/test_api_client.py` | **신규** | api_client 단위 테스트 18개 |
| `tests/unit/app/test_experiments_api.py` | **신규** | experiments API 단위 테스트 5개 |
| `tests/acceptance/test_story_2_7_api_client.py` | **신규** | 인수 테스트 33개 (AC-4, Task 1.5, DI) |
| `tests/acceptance/test_story_2_7_data_generation_page.py` | **신규** | 인수 테스트 27개 (AC-1, AC-2, AC-3) |
| `tests/unit/frontend/__init__.py` | **신규** | 테스트 패키지 초기화 |

### Implementation Plan

Task 1 (api_client) -> Task 1.5 (실험 API) -> Task 2 (페이지 구현) -> Task 3 (테스트) -> Task 4 (품질 검사)

### Senior Developer Review (AI)

- Reviewer: 병희
- Date: 2026-03-01
- Outcome: Changes Requested

#### High

1. AC-1이 v2 핵심 요구인 `experiment_id/suite_name`을 BDD에 포함하지 않아 승인 기준이 불완전함 (`_bmad-output/implementation-artifacts/2-7-m1-streamlit-ui.md:13`).
2. `experiment_id`를 임의 UUID 기본값으로 수집하는 설계는 실제 백엔드 검증과 충돌함. `/api/v1/m1/batch`와 M2 전달 로직 모두 DB 존재 검증을 수행하므로 실패 가능성이 높음 (`_bmad-output/implementation-artifacts/2-7-m1-streamlit-ui.md:92`, `app/api/v1/m1.py:226`, `modules/m1/service.py:347`).

#### Medium

1. fatal_implications #9 검증 커맨드가 `&&` 체인으로 되어 있어 두 번째 금지 패턴 검사가 누락될 수 있음 (`_bmad-output/implementation-artifacts/2-7-m1-streamlit-ui.md:166`).
2. 파일 업로드 UX 지침이 문서 내부에서 충돌함: Task 2.1은 form 내부 배치, 설계 결정 #3은 form 외부 권장을 제시하여 구현 판단이 분기됨 (`_bmad-output/implementation-artifacts/2-7-m1-streamlit-ui.md:91`, `_bmad-output/implementation-artifacts/2-7-m1-streamlit-ui.md:568`).
3. API 클라이언트 오류 처리 명세가 APIResponse JSON 구조만 전제함. 비정형/비JSON 응답 처리 방어 규칙이 없어 런타임 오류 위험이 남음 (`_bmad-output/implementation-artifacts/2-7-m1-streamlit-ui.md:69`, `_bmad-output/implementation-artifacts/2-7-m1-streamlit-ui.md:427`).

## Change Log

| 날짜 | 변경 내용 |
|------|----------|
| 2026-03-01 | Story 2.7 스토리 파일 초기 생성 (SM 작성) |
| 2026-03-01 | 외부 리뷰 v1 CR(H:3, M:3) 6건 수정 — (1) Task 2.2 텍스트 입력→API 경로 추가, (2) Task 2.1에 experiment_id/suite_name 필드 추가 + Dev Notes 갱신, (3) AC-1/Task 2.1 test_type 소문자 통일, (4) 범위 테이블 Story 3.7→3.5 정정, (5) Task 4에 fatal_implications #9 검증 게이트 추가, (6) API client 에러 처리 ApiClientError 패턴 명확화 |
| 2026-03-01 | Senior Developer Review (AI) v2 수행: Changes Requested (H:2, M:3). Review Follow-ups (AI) 5건 추가, Status를 in-progress로 변경 |
| 2026-03-01 | 외부 리뷰 v2 CR(H:2, M:3) 5건 수정 — (1) AC-1 BDD에 실험 선택/생성, TestSuite 이름 And절 추가, (2) experiment_id uuid4() 제거 → Task 1.5 간이 실험 관리 API 추가 + selectbox/create 흐름으로 교체, (3) grep 검증 명령 &&→; 수정, (4) file_uploader 폼 밖 배치로 통일, (5) ApiClientError non-JSON fallback 추가. Status를 ready-for-dev로 변경 |
| 2026-03-01 | Dev 구현 완료: Task 1(api_client 10메서드) + Task 1.5(experiments API GET/POST) + Task 2(Streamlit 페이지) + Task 3(단위 테스트 23개) + Task 4(lint PASS, 1973 PASS/2 기존 Docker FAIL, 커버리지 95.81%). 인수 테스트 60/60 PASS. Status를 review로 변경 |
