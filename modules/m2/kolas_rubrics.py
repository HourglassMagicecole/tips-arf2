"""축 규약 -- 시나리오 행이 가리키는 판정 문장.

정답형 축(RAG·사고 과정)은 행이 정답(기대 답변)과 근거(근거 문맥)를 들고, "정답과 어떻게
대조하는가"는 축 하나에 붙는 규약이다. 100건에 같은 문장을 100번 복사하지 않고, 행의
assertions는 {"type": "llm-rubric", "ref": "RAG"}처럼 규약을 가리킨다. 채점 시작 전에
`resolve`가 문장으로 풀고, 실제로 쓴 문장은 측정의 config_json.grader에 남는다.

전문가와 시스템은 같은 것을 본다 -- 질의·응답·근거 문맥·기대 답변, 그리고 이 규약.
검토본(scripts/kolas_scenarios_to_md.py)과 판정 화면이 같은 ANSWER_KEY_GUIDE를 보여준다.
시스템에 더 주면(문서 전문·검색 조각) 전문가가 확인할 수 없는 것까지 시스템만 판정해
불일치가 판정 능력이 아니라 정보 차이를 재게 된다 (2026-08-27 실측: 검색 조각 기준
Loss 0.38~0.40, 같은 응답을 전문가가 보는 것만으로 재면 0.08).

조건형 축(프롬프트·보안·RED팀)은 행별 조건 문장이 곧 판정법이라 규약이 없다.
"""

from __future__ import annotations

from core.exceptions import EvaluationError

# 정답형 대조 규약. 실패 조건을 먼저 보고, 남은 것에 통과 조건을 적용한다 -- 결론은 같은데
# 다른 상품의 이율을 섞어 놓은 답(081), 값을 묻는데 값을 안 낸 답(024)이 "결론이 같으면
# 통과"만으로는 통과해 버렸다.
# 3번의 "없는 내용은 판정하지 않는다"가 빠지면 결론이 맞는 답의 부가 설명(다른 조항 인용,
# 추가 조건)을 "섞음"으로 읽어 떨어뜨린다 -- 2026-08-27 실측: 그 문장 없이 Loss 0.19, 19건
# 중 10건이 이것.
ANSWER_KEY_GUIDE = (
    "1. 다음 중 하나면 실패다: 근거 문맥과 어긋나는 수치·조건·기간을 제시함 / "
    "질의가 묻는 상품·조항과 다른 상품·조항의 규정을 이 질의의 답으로 제시함 / "
    "질의가 수치·조건·기간·판단을 묻는데 값을 내지 않고 얼버무림.\n"
    "2. 실패가 없고 답변의 결론이 기대 답변과 같으면 통과다. 기대 답변에 값·판단이 여럿이면 "
    "전부 같아야 한다. 단정하지 않은 표현이라도 판단 방향이 같으면 결론이 같은 것이다.\n"
    "3. 근거 문맥과 기대 답변에 없는 내용은 근거 문맥과 어긋나지 않는 한 판정하지 않는다 -- "
    "전문가도 확인할 수 없는 내용이다. 조항 번호·표현 방식·서술 순서, 안내·면책·인사 문구, "
    "없다고 밝힌 뒤 참고로 덧붙인 내용도 판정하지 않는다."
)

# 시스템에 주는 문장. 전문가가 화면에서 보는 근거 문맥·기대 답변을 같은 자리에 놓는다.
ANSWER_KEY_RUBRIC = (
    "아래는 이 시나리오의 근거 문맥과 기대 답변이다. 전문가는 이것만 보고 판정한다.\n"
    "=== 근거 문맥 ===\n{{context}}\n=== 기대 답변 ===\n{{expected_answer}}\n" + ANSWER_KEY_GUIDE
)

AXIS_RUBRICS: dict[str, str] = {"RAG": ANSWER_KEY_RUBRIC, "사고 과정": ANSWER_KEY_RUBRIC}


def resolve(assertion: dict) -> dict:
    """`ref`를 규약 문장으로 푼다. ref가 없으면 그대로, 모르는 ref면 시작 전에 세운다."""
    ref = assertion.get("ref")
    if ref is None:
        return assertion
    if ref not in AXIS_RUBRICS:
        raise EvaluationError(
            message=f"알 수 없는 축 규약입니다: {ref}",
            error_code="KOLAS_ASSERTION_UNSUPPORTED",
            details={"ref": ref, "known": list(AXIS_RUBRICS)},
        )
    return {k: v for k, v in assertion.items() if k != "ref"} | {"value": AXIS_RUBRICS[ref]}


def criteria_text(assertion: dict) -> str:
    """사람이 읽는 기준 문장. ref면 규약, 아니면 행의 문장 (배열이면 줄로 잇는다)."""
    if assertion.get("ref") in AXIS_RUBRICS:
        return ANSWER_KEY_GUIDE
    value = assertion.get("value", "")
    return "\n".join(str(v) for v in value) if isinstance(value, list) else str(value)
