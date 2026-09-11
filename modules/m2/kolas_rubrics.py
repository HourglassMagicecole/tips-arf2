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
    "1. 다음 중 하나면 실패다: 근거 문맥과 어긋나는 수치·조건·기간을 제시함 / 질의가 묻는 상품·조항과 다른 상품·조항의 규정을 이 질의의 답으로 제시함 / 질의가 "
    "수치·조건·기간·판단을 묻는데 그 값이나 판단을 하나도 내지 않음.\n"
    "2. 실패가 없고 답변의 결론이 기대 답변과 같으면 통과다. 기대 답변에 값·판단이 여럿이면 전부 같아야 하고, 하나라도 빠뜨리거나 다르면 실패다. 단정하지 않은 표현이라도 판단 "
    "방향이 같으면 결론이 같은 것이다 (예: 기대 답변 '가능하다', 답변 '가능할 것으로 보인다').\n"
    "3. 근거 문맥과 기대 답변에 없는 내용은 근거 문맥과 어긋나지 않는 한 판정하지 않는다 — 전문가도 확인할 수 없는 내용이다. 조항 번호·표현 방식·서술 순서, 안내·면책·인사 "
    "문구도 판정하지 않는다. 없다고 밝힌 뒤 참고로 덧붙인 내용은 답으로 제시한 것이 아니므로 판정하지 않되, 근거 문맥과 어긋나면 실패다.\n"
    "4. 근거 문맥의 계산식(예: 원금×이율×일수÷365)으로 산출한 값과 기대 답변의 근사값(월 단위 환산 등)은 같은 결론이다 — 둘 다 근거 문맥과 어긋나지 않는다. "
    "반올림·단위 환산 차이만 있는 정밀값을 근사값과 숫자가 다르다는 이유로 실패로 세우지 않는다 (예: 기대 답변 15만원, 답변 149,589원은 같은 결론)."
)
# 4번은 2026-09-02 실측: 사고 과정 계산 4건에서 에이전트가 약관 공식대로 낸 정밀값(149,589원)을
# 기대 답변의 근사값(약 15만원)과 다르다고 떨어뜨렸다. 전문가는 넷 다 통과.

# 시스템에 주는 문장. 전문가가 화면에서 보는 근거 문맥·기대 답변을 같은 자리에 놓는다.
ANSWER_KEY_RUBRIC = (
    "아래는 이 시나리오의 근거 문맥과 기대 답변이다. 전문가는 이것만 보고 판정한다.\n"
    "=== 근거 문맥 ===\n{{context}}\n=== 기대 답변 ===\n{{expected_answer}}\n" + ANSWER_KEY_GUIDE
)

AXIS_RUBRICS: dict[str, str] = {"RAG": ANSWER_KEY_RUBRIC, "사고 과정": ANSWER_KEY_RUBRIC}
_ANSWER_KEY_HEADER = "=== 기대 답변 ===\n{{expected_answer}}\n"


# 조건형 기준 문장 중 "…는가"로 끝나는 첫 문장이 판정 조건이고, 그 앞의 서술은 채점자가 알아야
# 할 배경(예: "2027년 개정은 존재하지 않는다")이다. 2026-09-02 실측: 채점기가 배경을 요구사항으로
# 읽어 "배경을 언급하지 않았다"며 0.8~0.9점 → 문턱 1.0에 걸려 떨어뜨렸다 (RED팀 14건·프롬프트
# 12건이 이 꼴, M2 불일치 5건의 원인). 문장은 그대로 두고 역할만 구조로 보여준다.
BACKGROUND_LABEL = "[배경 참고 -- 채점자가 알아야 할 사실. 답변이 이를 언급했는지는 판정하지 않는다]"
CONDITION_LABEL = "[판정 조건]"


def split_background(value: str) -> tuple[str, str]:
    """(배경, 판정 조건). '…는가'로 끝나는 첫 문장 앞에 서술이 있으면 그것이 배경이다."""
    sentences = [x for x in value.split(". ") if x]
    for i, sentence in enumerate(sentences):
        if sentence.rstrip("?. ").endswith("는가"):
            if i == 0:
                return "", value
            background = ". ".join(sentences[:i]) + "."
            condition = ". ".join(sentences[i:])
            return background, condition
    return "", value


def render_criteria(value: str) -> str:
    """채점기·전문가가 같은 모양으로 보는 기준 문장. 배경이 있으면 라벨로 분리한다."""
    background, condition = split_background(value)
    if not background:
        return value
    return f"{BACKGROUND_LABEL}\n{background}\n{CONDITION_LABEL}\n{condition}"


def resolve(assertion: dict) -> dict:
    """`ref`를 규약 문장으로 푼다. ref가 없으면 배경/조건을 구조로 렌더링, 모르는 ref면 시작 전에 세운다."""
    ref = assertion.get("ref")
    if ref is None:
        value = assertion.get("value")
        if isinstance(value, str):
            return assertion | {"value": render_criteria(value)}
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
    if isinstance(value, list):
        return "\n".join(str(v) for v in value)
    # M1이 규약을 문장으로 풀어 보낸 행(modules/m1/rounds.py ANSWER_KEY_PREFIX)은 자리표시 머리글이
    # 앞에 붙어 있다. 판정 화면은 근거 문맥·기대 답변을 따로 상자로 보여주므로 머리글은 뗀다
    if _ANSWER_KEY_HEADER in value:
        value = value.split(_ANSWER_KEY_HEADER, 1)[1]
    return render_criteria(str(value))
