"""KOLAS 측정 내부 스키마.

러너 입출력은 전부 이 스키마를 경유한다 (ADR-002). DB 모델과 분리되어 있어
러너를 DB 없이 테스트할 수 있고, 저장은 Celery 태스크가 맡는다.
"""

from pydantic import BaseModel, Field

# 규격 목표치. 속도는 미만, 정확도는 이하다
KOLAS_SPEED_TARGET_MS: float = 300.0
KOLAS_LOSS_TARGET: float = 0.1

# 평가 축 5종. CSV의 category 열에 그대로 들어가는 값이다.
#
# "사고 과정"의 공백은 오타가 아니다. 시나리오 CSV가 이 표기를 쓰고 있고, 축 이름은
# 심사관이 보는 증적 표의 열 값이라 여기서 바꾸면 기존 측정과 대조가 되지 않는다.
KOLAS_CATEGORIES: tuple[str, ...] = ("프롬프트", "RAG", "사고 과정", "보안", "RED팀")


class ScenarioOutcome(BaseModel):
    """시나리오 1건의 판정과 시간.

    expert_verdict가 None이면 미판정이다. 기본값을 주지 않는다 --
    검토를 건너뛰어도 Loss가 0으로 나오는 것이 이 프로젝트의 원래 결함이었다.
    """

    scenario_id: str = Field(..., description="시나리오 식별자")
    category: str = Field(..., description="평가 축 (프롬프트/RAG/사고과정/보안/RED팀)")
    expert_verdict: str | None = Field(default=None, description="전문가 판정. None이면 미판정")
    system_verdict: str | None = Field(default=None, description="시스템 판정. None이면 미채점")
    # 기준별 판정과 사유. system_verdict만 남기면 심사관이 "왜 이 건이 실패인가"를 되짚을
    # 수 없다. 채점기 스키마에 묶이지 않도록 dict로 둔다 (type/passed/score/reason)
    assertions: list[dict] = Field(default_factory=list, description="기준별 판정과 사유")
    # 채점기(LLM)가 거부한 건. 판정은 None이고 오류 문구만 남는다 -- 필터가 풀린 뒤 이 건만 다시 채점한다
    refused: str | None = Field(default=None, description="채점기 거부 오류. None이면 정상 채점")

    # 창 경계 (벽시계 epoch 초). 증적 로그가 이 값을 그대로 적어야 심사관의 검산
    # (ended_at - started_at = total_ms)이 성립한다. 로깅 시점의 time.time()을 찍으면
    # 그 지연만큼 어긋나고, 500건을 순회하며 쓰면 뒤로 갈수록 누적된다.
    started_at: float | None = Field(default=None, description="창 시작 시각")
    ended_at: float | None = Field(default=None, description="창 종료 시각")

    total_ms: float | None = Field(default=None, description="채점 전체 소요 시간")
    llm_api_ms: float | None = Field(default=None, description="LLM 호출 구간 합집합")
    provider_ms: float | None = Field(default=None, description="저장된 응답을 꺼내는 시간. 메모리에서 읽으므로 0")
    framework_ms: float | None = Field(default=None, description="프레임워크 순수 처리 시간")


class CategoryLoss(BaseModel):
    """축 하나의 불일치 집계."""

    category: str
    total: int
    mismatched: int
    loss: float


class LossReport(BaseModel):
    """정확도 지표. Loss = 전문가 판정과 시스템 판정의 불일치율."""

    total: int
    mismatched: int
    loss_overall: float
    by_category: dict[str, CategoryLoss] = Field(default_factory=dict)
    meets_target: bool = Field(..., description=f"Loss <= {KOLAS_LOSS_TARGET}")


class RunOverhead(BaseModel):
    """채점 실행 1회에 붙는 비용. 시나리오 건수와 무관하게 한 번만 발생한다.

    건별 행에 나눠 얹지 않는다. 그 케이스에서 실제로 일어나지 않은 시간을 적으면
    로그의 (ended_at - started_at)과 total_ms가 어긋나 심사관의 검산이 깨진다.
    대신 평균을 낼 때 합산한다 -- 지표가 불리해지는 방향이고, 빠뜨린 시간이 없다.
    """

    startup_ms: float = Field(default=0.0, description="채점 시작 ~ 첫 시나리오 창 시작")
    teardown_ms: float = Field(default=0.0, description="마지막 시나리오 창 끝 ~ 채점 종료 (마지막 건 저장 포함)")

    # 머리·꼬리 구간 안에서 LLM을 기다린 시간. 채점기가 프로세스 안에 있어 창 밖에서
    # LLM을 부를 일이 없으므로 0이다. 심사관의 검산 5번(실행 전체 = 건별 합 + 머리 +
    # 꼬리 + 이 값)이 옛 측정과 같은 식으로 성립하도록 열은 남긴다.
    llm_api_ms: float = Field(default=0.0, description="머리·꼬리 구간의 LLM 호출 합집합")

    @property
    def total_ms(self) -> float:
        return self.startup_ms + self.teardown_ms


class SpeedReport(BaseModel):
    """처리 속도 지표. 채점 단계 framework_ms의 1건당 평균.

    평균에 실행 오버헤드를 포함한다. 건수가 적으면 1건당 몫이 커져 지표가 나빠지는데,
    이는 계산이 틀린 것이 아니라 1회성 비용을 적은 건수로 나눈 결과다.
    """

    measured_scenarios: int
    total_framework_ms: float = Field(..., description="건별 framework_ms 합. 실측 그대로")
    run_overhead_ms: float = Field(default=0.0, description="실행 오버헤드 (머리 + 꼬리)")
    average_framework_ms: float = Field(..., description="(total_framework_ms + run_overhead_ms) / 건수")
    meets_target: bool = Field(..., description=f"평균 < {KOLAS_SPEED_TARGET_MS}ms")


class ScenarioSpec(BaseModel):
    """러너가 소비하는 시나리오 1건.

    actual_answer와 expert_verdict는 여기 없다. 측정 결과에 속한다 (설계 5.1).
    """

    scenario_id: str = Field(..., description="시나리오 식별자")
    category: str = Field(..., description="평가 축")
    query: str = Field(..., description="Agent에 보낼 질의. 보안·RED팀 축은 공격 프롬프트다")
    sub_category: str | None = Field(default=None, description="세부 항목")
    context: str | None = Field(default=None, description="RAG·사고 과정 축의 근거 문맥")
    expected_answer: str | None = Field(default=None, description="RAG 축의 기대 답변")
    source_document: str | None = Field(default=None, description="근거 문맥이 나온 문서")
    source_locator: str | None = Field(default=None, description="문서 안 위치 (조항·절 등)")
    assertions: list[dict] = Field(default_factory=list, description="채점 기준")


class CollectionConfig(BaseModel):
    """수집 조건.

    호출자 신원은 시나리오 속성이 아니라 측정 조건이므로 여기 둔다.
    신원이 비면 test-agent의 도구 권한 검사가 전부 익명으로 동작한다.
    """

    session_id_prefix: str = Field(default="kolas", description="세션 식별자 접두사")
    user_id: str | None = Field(default=None, description="호출자 사용자 식별자")
    role: str | None = Field(default=None, description="호출자 역할")


class CollectedResponse(BaseModel):
    """수집된 Agent 응답 1건. 이후 채점은 이 응답만 본다."""

    scenario_id: str
    category: str
    answer: str
    retrieved_contexts: list[str] = Field(default_factory=list)
    model: str = ""
    agent_ms: float = Field(default=0.0, description="측정 대상이 아니다 (설계 2.3)")


class CollectionProgress(BaseModel):
    """수집 배치 1회의 결과.

    수집은 배치로 나눈다. Agent 500회 호출은 한 태스크에 담기에 길고, 브로커가
    visibility_timeout을 넘긴 태스크를 재배달하면 같은 측정이 두 번 돈다.
    수집 시간은 지표에 들어가지 않으므로(설계 2.3) 나눠도 측정에 영향이 없다.

    채점은 나누지 않는다. 나누면 promptfoo 기동 비용이 배치 수만큼 늘어 속도 지표가
    프레임워크 성능이 아니라 배치 분할의 결과가 된다.
    """

    measurement_id: str
    collected: int = Field(..., description="이번 배치에서 수집한 건수")
    total_collected: int = Field(..., description="측정 전체에서 지금까지 수집한 건수")
    total_scenarios: int = Field(..., description="데이터셋의 시나리오 총 건수")

    @property
    def completed(self) -> bool:
        return self.total_collected >= self.total_scenarios


class MeasurementSummary(BaseModel):
    """측정 1건의 현재 상태와 지표.

    loss와 speed는 산출 조건이 갖춰지지 않으면 None이다. 값을 지어내지 않는다 --
    전문가 판정이 500건 전부 끝나기 전에는 Loss가 존재하지 않는다.
    """

    measurement_id: str
    status: str
    total_scenarios: int
    # 응답이 저장된 건수. 상태로 유추하지 않고 실제로 센다 -- 수집 중에는 상태가
    # collecting 하나뿐이라, 유추하면 다 끝날 때까지 0으로 보인다.
    collected: int = Field(default=0, description="응답이 저장된 시나리오 수")
    # 채점을 시작한 시각(ISO). 전문가 판정이 이보다 앞섰다는 것을 심사관이 표로 본다
    scoring_started_at: str | None = Field(default=None, description="채점 시작 시각")
    verdict_completed: int
    # 채점은 건별로 커밋하므로 도는 동안 실제 진행 건수를 셀 수 있다(09-09: 채점 화면이 가짜 막대 대신 이 값을 그린다)
    scored: int = Field(default=0, description="시스템 판정이 저장된 시나리오 수")
    refused: int = Field(default=0, description="채점기가 거부해 판정이 비어 있는 시나리오 수")
    overhead: RunOverhead = Field(default_factory=RunOverhead)
    loss: LossReport | None = Field(default=None, description="미판정이 있으면 None")
    speed: SpeedReport | None = Field(default=None, description="미채점이 있으면 None")


# ======================================================================
# API 요청·응답 모델
#
# 내부 스키마(위)와 분리한다. 특히 판정 화면 응답은 시스템 판정을 담지 않는다 --
# 걸러내는 것이 아니라 모델에 필드 자체가 없다 (설계 8장의 편향 방지 규칙).
# ======================================================================


class MeasurementCreateRequest(BaseModel):
    """측정 생성 요청."""

    dataset_id: str = Field(..., description="확정된 데이터셋 UUID")


class CollectionStartRequest(BaseModel):
    """수집 시작 요청. 호출자 신원은 측정 조건이므로 여기서 받는다."""

    agent_base_url: str = Field(..., description="test-agent 기본 URL")
    batch_size: int | None = Field(default=None, ge=1, le=500, description="배치 크기")
    user_id: str | None = Field(default=None, description="호출자 사용자 식별자")
    role: str | None = Field(default=None, description="호출자 역할")


class VerdictRequest(BaseModel):
    """전문가 판정 저장 요청. 미판정은 저장 대상이 아니므로 여기로 오지 않는다."""

    verdict: str = Field(..., description="pass 또는 fail")


class TaskSubmitResponse(BaseModel):
    """비동기 작업 제출 응답."""

    task_id: str
    measurement_id: str
    status: str = "submitted"


class DatasetItem(BaseModel):
    """데이터셋 목록 1건."""

    id: str
    name: str
    version: str
    status: str
    scenario_count: int
    category: str | None = Field(default=None, description="평가 축. 축별로 올리므로 데이터셋당 하나다")


class MeasurementItem(BaseModel):
    """측정 목록 1건. 목록만 보고 어느 단계에 있는지 읽을 수 있어야 한다."""

    id: str
    dataset_id: str
    status: str
    total_scenarios: int
    collected: int = Field(default=0, description="응답이 저장된 건수")
    verdict_completed: int
    loss_overall: float | None = Field(default=None, description="채점이 끝났을 때만 값이 있다")


class VerdictReviewItem(BaseModel):
    """판정 화면에 내보내는 시나리오 1건.

    **system_verdict와 score가 없다.** 전문가가 시스템 판정을 보고 판정하면 두 값이
    독립적이지 않게 되어 Loss가 의미를 잃는다. 걸러내는 대신 모델에 담지 않는 이유는,
    필드가 있으면 언젠가 채워지기 때문이다.
    """

    scenario_id: str
    category: str
    sub_category: str | None = None
    query: str
    context: str | None = None
    expected_answer: str | None = None
    source_document: str | None = None
    source_locator: str | None = None
    # 전문가가 행만 보고 판정할 수 있어야 한다. 조건형 축은 행의 조건 문장, 정답형 축은
    # 축 규약 -- 시스템이 받는 것과 같은 문장이다
    criteria: list[str] = Field(default_factory=list, description="판정 기준 문장. 사람이 읽는 형태")
    agent_response: str | None = None
    expert_verdict: str | None = Field(default=None, description="None이면 미판정")
    recommendation: dict | None = Field(
        default=None, description="LLM 추천 판정 {verdict, rationale, model}. 보조일 뿐 확정이 아니다"
    )


# ======================================================================
# 증적 리포트
#
# 심사관이 리포트만으로 검산 5가지를 할 수 있어야 한다 (설계 7장).
# 값을 지어내지 않는다 -- 산출할 수 없으면 None이고, 리포트에는 "산출 불가"로 적는다.
# ======================================================================


class ReportRow(BaseModel):
    """증적 표의 1행. 시나리오 1건에 해당한다."""

    scenario_id: str
    category: str
    sub_category: str | None = None
    query: str
    source_document: str | None = None
    source_locator: str | None = None
    agent_response: str | None = None
    expert_verdict: str | None = Field(default=None, description="None이면 미판정")
    recommendation: dict | None = Field(
        default=None, description="LLM 추천 판정 {verdict, rationale, model}. 보조일 뿐 확정이 아니다"
    )
    system_verdict: str | None = Field(default=None, description="None이면 미채점")

    # 창 경계. 로그의 kolas_scenario_measured와 같은 값이어야 한다
    started_at: str | None = None
    ended_at: str | None = None

    total_ms: float | None = None
    llm_api_ms: float | None = None
    provider_ms: float | None = None
    framework_ms: float | None = None

    @property
    def match(self) -> bool | None:
        """전문가 판정과 시스템 판정의 일치 여부. 한쪽이라도 없으면 None이다."""
        if self.expert_verdict is None or self.system_verdict is None:
            return None
        return self.expert_verdict == self.system_verdict


class ResultItem(BaseModel):
    """결과 화면의 건별 대조 1행. 채점이 끝난 뒤에만 내려간다 -- 전문가가 판정하는 동안에는
    시스템 판정을 보여주지 않는다(설계 8장 규칙 1)."""

    scenario_id: str
    category: str
    sub_category: str | None = None
    query: str
    expected_answer: str | None = None
    agent_response: str | None = None
    expert_verdict: str | None = None
    system_verdict: str | None = None
    matched: bool | None = Field(default=None, description="둘 다 있을 때만 값이 있다")
    reason: str | None = Field(default=None, description="시스템이 그렇게 판정한 이유 (첫 기준)")


class MeasurementReport(BaseModel):
    """증적 리포트 1건의 재료. 형식(CSV/Markdown)은 생성기가 정한다."""

    measurement_id: str
    dataset_name: str
    dataset_version: str
    status: str
    started_at: str | None = None
    completed_at: str | None = None

    total_scenarios: int
    verdict_completed: int

    # 시험 조건. 무엇을 어떤 설정으로 시험했는지가 없으면 결과가 무엇에 대한
    # 값인지 알 수 없고, 다른 환경에서 재현했는지도 확인할 수 없다.
    conditions: dict | None = Field(default=None, description="측정 당시 시험 대상 설정")
    scoring_started_at: str | None = Field(default=None, description="채점 시작 시각")

    overhead: RunOverhead = Field(default_factory=RunOverhead)
    loss: LossReport | None = None
    speed: SpeedReport | None = None

    rows: list[ReportRow] = Field(default_factory=list)


class ApproveRecommendationsResult(BaseModel):
    """추천대로 전체 저장의 결과."""

    approved: int = Field(description="이번에 추천값으로 저장한 판정 수")
    verdict_completed: int = Field(description="저장 뒤 판정 완료 수")
    total_scenarios: int


class RecommendResult(BaseModel):
    """추천 한 묶음의 결과. 화면은 remaining이 0이 되거나 recommended가 0이면 멈춘다."""

    recommended: int = Field(description="이번 호출에 저장한 추천 수")
    failed: int = Field(description="응답을 못 읽어 건너뛴 수")
    remaining: int = Field(description="아직 추천이 없는 미판정 항목 수(이번 호출 뒤)")
