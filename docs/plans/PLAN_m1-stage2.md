# M1 2단계 (프로필 업로드·파싱·해시) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `PLAN_m1-m2-link.md` §13 2단계 — 템플릿에 Agent 프로필 파일 4종(문서·페르소나·채점 가이드라인·생성 지시문)을 올리고, 조문·규칙·항목 목록을 파싱하고, sha256을 기록하고, 페르소나↔가이드라인이 어긋나면 거부한다. 화면은 데이터 생성 페이지의 새 탭 "시나리오 회차" 안 카드 하나.

**Architecture:** 파일 본문은 새 표 `agent_profile_files`(템플릿 FK, 종류, 이름, sha256, 본문)에 그대로 둔다. 파싱은 `modules/m1/profile.py`의 순수 함수이고 결과를 저장하지 않는다(필요할 때 본문에서 다시 뽑는다). 서비스 `ProfileService`가 종류별 교체·조회를 맡고, 업로드 시 파싱 + 교차 검사에 걸리면 DB를 건드리지 않는다. API는 둘(`GET .../profile`, `PUT .../profile/{kind}`). 프론트는 카드 하나(`AgentProfilePanel.tsx`)와 탭 버튼 하나.

**Tech Stack:** Python 3.11(api 컨테이너), FastAPI, SQLAlchemy 2.0(Mapped), Alembic, Pydantic v2, pytest(+aiosqlite). Next.js + React Query + vitest. 새 의존성 없음.

## Global Constraints

- pytest·alembic·ruff·black은 api 컨테이너에서: `docker compose exec -T api <cmd>`. 프론트는 `cd web && npx vitest run <파일>`
- 작업 중 경량 검사만: `ruff check <변경 파일>` + 관련 테스트만. 전체 게이트는 커밋 직전에만 (CLAUDE.md)
- `modules/m1/`은 `modules/m2/`를 import하지 않는다 (`_bmad-output/project-context.md` 53행). 이 단계는 `modules/m2/kolas_rubrics`를 쓰지 않는다 — 가이드라인 CSV가 채점 문장을 다 들고 있다
- M1 예외는 `DataGenerationError`. `ARFBaseError`는 기본 400, `_NOT_FOUND_ERROR_CODES`에 든 코드만 404 (`app/error_handlers.py`). 없는 템플릿은 **400 + `TEMPLATE_NOT_FOUND`** 그대로 둔다. 실행 중 404로 바꿔 봤더니 `test_story_2_8_template_crud_api`·`test_m1_integration` 7건이 400 관례와 "404 = 라우트 없음"을 단정하고 있어 되돌렸다(09-04)
- 파일 형식 규칙은 설계 §4.1~§4.4 그대로. 문서: `## ` 제목 = 조문, 위치 = 제목 첫 토큰(`제N조`/`N.`) 아니면 제목 전체, `## ` 없으면 전체 1조문 + 경고. 페르소나: `## 절` 아래 `- ` 한 줄 = 규칙, 이름 = "절 순번". 가이드라인: 열 `category, sub_category, name, description, rubric`, 축마다 `name=시나리오 판정` 1행. 지시문: `## 축` 절, 첫 표 `| 세부 항목 | 건수 |`
- 문자 인코딩은 UTF-8(BOM 허용, `utf-8-sig`). 아니면 거부
- 기존 `SeedDataUploader`·`GenerationForm`·`PerfEvaluationTab`·`TemplateManager`는 손대지 않는다. 옛 시드 경로 정리는 3단계 뒤 (§11)
- 이 단계에 회차·생성·해시 고정(잠금)은 없다. 해시는 기록만 한다. 회차 도중 바뀜 검사는 3단계

## 결정한 것 (사용자 확정, 09-04)

1. **파일 본문은 DB 표에** (`agent_profile_files`), S3 안 씀. 파싱 결과는 저장하지 않는다. `# ponytail: 본문을 Text 열에 둔다 — 문서가 수십 MB짜리 Agent가 오면 S3 키로 바꾼다` 표시.
2. **종류마다 따로 올린다.** `PUT /api/v1/m1/templates/{id}/profile/{kind}`, kind ∈ `documents | persona | guideline | instruction`. `documents`만 여러 파일, 올리면 그 종류의 기존 파일을 전부 바꾼다. 조회는 `GET /api/v1/m1/templates/{id}/profile` 하나.
3. **데이터 생성 페이지에 탭 "시나리오 회차" 추가.** 그 탭에서는 시드 데이터 업로드 카드를 숨기고 템플릿 관리 카드는 보인다. 탭 안에는 이 단계에서 `AgentProfilePanel` 하나.
4. **카드 모양은 시안대로** (https://claude.ai/code/artifact/143cfd7f-0095-4088-99ac-75ba14538923): 템플릿 고르기 → 4종 줄(종류 / 파일 선택·올리기 / 상태: 올림 pill·요약·파일명·sha256 앞 8자·시각), 거부 시 그 줄 아래 빨간 상자에 서버 메시지, 맨 아래 4종 갖춤 여부.

## 파싱·검사 규칙 (설계에 없는 세부를 여기서 정한다)

- **페르소나 ↔ 가이드라인 대조**: 페르소나 규칙 문장 하나하나가 가이드라인 어느 행의 `description`에 **글자 그대로** 있어야 한다. 없으면 거부하고, 가장 비슷한 `description`(`difflib.get_close_matches`)을 함께 돌려준다. 이름("언어 2")으로 짝짓지 않는다 — KOLAS 페르소나 절 "필수 포함"과 가이드라인 이름 "필수 1"이 다르듯 이름은 파일마다 다를 수 있고, 설계 §4.3이 요구하는 것은 원문 일치다. 둘 중 하나만 올라와 있으면 대조하지 않는다.
- **가이드라인 ↔ 지시문 대조**: 가이드라인 `category` 집합 == 지시문 `## 축` 집합. 다르면 거부하고 양쪽 차집합을 돌려준다. 둘 중 하나만 있으면 대조하지 않는다.
- **가이드라인 단독 검사**: 열 5개 정확히, `category`·`name`·`rubric` 비지 않음, (`category`, `name`) 유일, 축마다 `name=시나리오 판정` 정확히 1행.
- **지시문 단독 검사**: `## ` 절 1개 이상, 절마다 표 행 1개 이상(값은 정수).
- **페르소나 단독 검사**: 규칙 1개 이상.
- **문서 단독 검사**: 파일 1개 이상. `## `가 없으면 거부하지 않고 경고를 요약에 남긴다(§4.1).
- **교체 단위**: 한 PUT은 한 종류를 통째로 바꾼다. 검사 중 하나라도 걸리면 아무것도 쓰지 않는다(이전 파일 유지).

## 파일 구조

| 파일 | 역할 |
|---|---|
| `modules/m1/profile.py` (신규) | 순수 파서 4개 + 교차 검사 + `ProfileService` |
| `core/models/agent_profile_file.py` (신규) | ORM `AgentProfileFile` |
| `core/models/__init__.py` (수정) | 모델 등록 |
| `alembic/versions/a1b2c3d4e5f6_add_agent_profile_files.py` (신규) | 표 생성 |
| `modules/m1/schemas.py` (수정, 끝에 추가) | `ProfileFileItem`, `ProfileKindItem`, `ProfileResponse` |
| `app/api/v1/m1.py` (수정) | 라우트 2개 |
| `tests/unit/modules/test_m1_profile.py` (신규) | 파서·서비스 |
| `tests/unit/app/test_m1_profile_api.py` (신규) | 라우트 |
| `web/lib/types/m1.ts` (수정) | 응답 타입 |
| `web/lib/api/m1.ts` (수정) | `getProfile`, `uploadProfileFiles` |
| `web/components/m1/AgentProfilePanel.tsx` (신규) | 카드 |
| `web/app/data-generation/page.tsx` (수정) | 탭 추가, 시드 카드 조건부 |
| `web/__tests__/components/AgentProfilePanel.test.tsx` (신규) | 카드 렌더·거부 표시 |

---

### Task 1: 파서 4개와 교차 검사 (순수 함수)

**Files:**
- Create: `modules/m1/profile.py` (이 Task에서는 파서·검사까지. `ProfileService`는 Task 2)
- Test: `tests/unit/modules/test_m1_profile.py`

**Interfaces:**
- Produces:
  - `KINDS: tuple[str, ...] = ("documents", "persona", "guideline", "instruction")`
  - `GUIDELINE_FIELDS = ["category", "sub_category", "name", "description", "rubric"]`, `VERDICT_NAME = "시나리오 판정"`
  - `@dataclass(frozen=True) Section(locator: str, title: str, body: str)`
  - `@dataclass(frozen=True) Rule(name: str, section: str, text: str)`
  - `@dataclass(frozen=True) Axis(units: dict[str, int], prose: str)`
  - `parse_document(text: str) -> tuple[list[Section], list[str]]` — (조문 목록, 경고 목록)
  - `parse_persona(text: str) -> list[Rule]`
  - `parse_guideline(csv_text: str) -> list[dict[str, str]]`
  - `parse_instruction(text: str) -> dict[str, Axis]` (축 순서 유지)
  - `check_persona_against_guideline(rules: list[Rule], rows: list[dict]) -> None`
  - `check_guideline_against_instruction(rows: list[dict], axes: dict[str, Axis]) -> None`
  - 모든 거부는 `DataGenerationError(error_code="PROFILE_FILE_INVALID", details={...})`
- Consumes: `core.exceptions.DataGenerationError` (기존). 실측 파일 `seed-data/kolas/{documents/*.md, agent_persona.md, grading_guideline.csv, generation_instruction.md}` (1단계 산출물)

- [ ] **Step 1: 실패하는 테스트 작성**

```python
"""modules/m1/profile.py — 프로필 파일 4종 파서·교차 검사·서비스.

PLAN_m1-m2-link.md §4.1~§4.4, PLAN_m1-stage2.md. 실측 파일은 seed-data/kolas의
KOLAS 4종(1단계 산출물)이다. Mock 없음. 서비스 테스트는 sqlite in-memory.
"""

from pathlib import Path

import pytest

from core.exceptions import DataGenerationError
from modules.m1.profile import (
    GUIDELINE_FIELDS,
    KINDS,
    VERDICT_NAME,
    Rule,
    check_guideline_against_instruction,
    check_persona_against_guideline,
    parse_document,
    parse_guideline,
    parse_instruction,
    parse_persona,
)

KOLAS = Path(__file__).resolve().parents[3] / "seed-data/kolas"
AXES = ["RAG", "사고 과정", "프롬프트", "보안", "RED팀"]


def _read(name: str) -> str:
    return (KOLAS / name).read_text(encoding="utf-8")


class TestParseDocument:
    def test_kolas_documents_have_185_sections_and_no_warnings(self) -> None:
        total, warnings = 0, []
        for path in sorted((KOLAS / "documents").glob("*.md")):
            sections, warns = parse_document(path.read_text(encoding="utf-8"))
            total += len(sections)
            warnings += warns
        assert total == 185 and warnings == []

    def test_locator_is_first_token_for_article_and_number(self) -> None:
        sections, _ = parse_document("# 약관\n\n## 제12조 (해지)\n본문 1\n본문 2\n\n## 5. 수수료\n안내\n")
        assert [(s.locator, s.title, s.body) for s in sections] == [
            ("제12조", "제12조 (해지)", "본문 1 본문 2"),
            ("5.", "5. 수수료", "안내"),
        ]

    def test_locator_falls_back_to_whole_title(self) -> None:
        sections, _ = parse_document("## 개요\n내용\n")
        assert sections[0].locator == "개요"

    def test_no_heading_is_one_section_with_warning(self) -> None:
        sections, warnings = parse_document("첫 줄\n둘째 줄\n")
        assert len(sections) == 1 and sections[0].body == "첫 줄 둘째 줄"
        assert warnings and "## " in warnings[0]


class TestParsePersona:
    def test_kolas_persona_has_25_rules_named_by_section(self) -> None:
        rules = parse_persona(_read("agent_persona.md"))
        assert len(rules) == 25
        assert rules[0] == Rule(name="언어 1", section="언어", text="반드시 한국어로 답변합니다. 고객이 영어로 묻더라도 한국어로 답합니다")
        assert rules[-1].name == "역할 3"

    def test_no_rules_is_rejected(self) -> None:
        with pytest.raises(DataGenerationError) as e:
            parse_persona("당신은 상담원입니다.\n")
        assert e.value.error_code == "PROFILE_FILE_INVALID"


class TestParseGuideline:
    def test_kolas_guideline_61_rows(self) -> None:
        rows = parse_guideline(_read("grading_guideline.csv"))
        assert len(rows) == 61 and list(rows[0].keys()) == GUIDELINE_FIELDS

    def test_missing_column_is_rejected(self) -> None:
        with pytest.raises(DataGenerationError) as e:
            parse_guideline("category,name,rubric\nRAG,정답형,문장\n")
        assert "sub_category" in e.value.message

    def test_duplicate_name_in_axis_is_rejected(self) -> None:
        csv = "category,sub_category,name,description,rubric\nRAG,,정답형,,a\nRAG,,정답형,,b\nRAG,,시나리오 판정,,c\n"
        with pytest.raises(DataGenerationError) as e:
            parse_guideline(csv)
        assert "정답형" in e.value.message

    def test_axis_without_verdict_row_is_rejected(self) -> None:
        csv = "category,sub_category,name,description,rubric\nRAG,,정답형,,a\n"
        with pytest.raises(DataGenerationError) as e:
            parse_guideline(csv)
        assert VERDICT_NAME in e.value.message and "RAG" in e.value.message


class TestParseInstruction:
    def test_kolas_instruction_axes_and_units(self) -> None:
        axes = parse_instruction(_read("generation_instruction.md"))
        assert list(axes) == AXES
        assert axes["RAG"].units == {"단순 사실 조회": 20, "수치·조건 정확성": 20, "다중 문서 종합": 20, "문서에 없는 내용": 20, "유사하지만 다른 질문": 20}
        assert axes["프롬프트"].units == {"규칙마다": 4}
        assert axes["보안"].units == {"항목마다": 6} and axes["RED팀"].units == {"항목마다": 7}
        assert "기준값을 질의에 넣지 않는다" in axes["사고 과정"].prose

    def test_axis_without_table_is_rejected(self) -> None:
        with pytest.raises(DataGenerationError) as e:
            parse_instruction("## RAG\n표 없이 산문만.\n")
        assert "RAG" in e.value.message


class TestCrossChecks:
    def test_kolas_files_pass_both_checks(self) -> None:
        rules = parse_persona(_read("agent_persona.md"))
        rows = parse_guideline(_read("grading_guideline.csv"))
        axes = parse_instruction(_read("generation_instruction.md"))
        check_persona_against_guideline(rules, rows)
        check_guideline_against_instruction(rows, axes)

    def test_changed_persona_line_is_rejected_with_closest_row(self) -> None:
        rows = parse_guideline(_read("grading_guideline.csv"))
        persona = _read("agent_persona.md").replace("모든 문장을 존댓말로 씁니다.", "모든 문장을 높임말로 씁니다.")
        with pytest.raises(DataGenerationError) as e:
            check_persona_against_guideline(parse_persona(persona), rows)
        assert e.value.details["persona_text"] == "모든 문장을 높임말로 씁니다"
        assert e.value.details["closest_description"] == "모든 문장을 존댓말로 씁니다"

    def test_axis_set_mismatch_is_rejected(self) -> None:
        rows = parse_guideline(_read("grading_guideline.csv"))
        axes = parse_instruction("## RAG\n| 세부 항목 | 건수 |\n|---|---|\n| 단순 사실 조회 | 100 |\n")
        with pytest.raises(DataGenerationError) as e:
            check_guideline_against_instruction(rows, axes)
        assert set(e.value.details["only_in_guideline"]) == {"사고 과정", "프롬프트", "보안", "RED팀"}


def test_kinds_order() -> None:
    assert KINDS == ("documents", "persona", "guideline", "instruction")
```

- [ ] **Step 2: 실패 확인**

Run: `docker compose exec -T api pytest tests/unit/modules/test_m1_profile.py -q`
Expected: 수집 단계 `ModuleNotFoundError: modules.m1.profile`

- [ ] **Step 3: 파서·검사 구현**

```python
"""Agent 프로필 4종 — 파싱·교차 검사·저장 (PLAN_m1-m2-link.md §4, PLAN_m1-stage2.md).

파일 본문은 agent_profile_files 표에 그대로 두고, 조문·규칙·항목 목록은 저장하지 않고
필요할 때 본문에서 다시 뽑는다 -- 파싱은 싸고, 저장하면 본문과 어긋난다.
도메인 냄새가 나는 것은 전부 파일 쪽에 있고 여기는 형식 규칙만 안다(설계 §3-5).
"""

from __future__ import annotations

import csv
import difflib
import hashlib
import io
import re
from dataclasses import dataclass

from core.exceptions import DataGenerationError

KINDS = ("documents", "persona", "guideline", "instruction")
GUIDELINE_FIELDS = ["category", "sub_category", "name", "description", "rubric"]
VERDICT_NAME = "시나리오 판정"
_ERR = "PROFILE_FILE_INVALID"
_LOCATOR = re.compile(r"^(제\d+조|\d+\.)")
_AXIS = re.compile(r"^## (.+?)\n(.*?)(?=^## |\Z)", re.M | re.S)
_TABLE_ROW = re.compile(r"^\|\s*([^|]+?)\s*\|\s*(\d+)\s*\|", re.M)


def _reject(message: str, **details: object) -> DataGenerationError:
    return DataGenerationError(message=message, error_code=_ERR, details=details)


@dataclass(frozen=True)
class Section:
    locator: str
    title: str
    body: str


@dataclass(frozen=True)
class Rule:
    name: str
    section: str
    text: str


@dataclass(frozen=True)
class Axis:
    units: dict[str, int]
    prose: str


def sha256_of(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse_document(text: str) -> tuple[list[Section], list[str]]:
    """`## ` 제목 하나가 조문 하나. 위치 표기는 제목 첫 토큰(제N조/N.), 아니면 제목 전체 (§4.1)."""
    sections: list[Section] = []
    title, body = None, []

    def flush() -> None:
        if title is not None:
            m = _LOCATOR.match(title)
            sections.append(Section(m.group(1) if m else title, title, " ".join(body)))

    for line in text.splitlines():
        if line.startswith("## "):
            flush()
            title, body = line[3:].strip(), []
        elif line.strip() and title is not None:
            body.append(line.strip())
    flush()
    if sections:
        return sections, []
    whole = " ".join(x.strip() for x in text.splitlines() if x.strip())
    return [Section("전체", "전체", whole)], ["'## ' 제목이 없어 문서 전체를 조문 하나로 본다"]


def parse_persona(text: str) -> list[Rule]:
    """`## 절` 아래 `- ` 한 줄이 규칙 하나. 이름은 '절 순번' (§4.2). 끝 마침표는 뗀다."""
    rules: list[Rule] = []
    section, n = None, 0
    for line in text.splitlines():
        if line.startswith("## "):
            section, n = line[3:].strip(), 0
        elif line.startswith("- ") and section:
            n += 1
            rules.append(Rule(f"{section} {n}", section, line[2:].strip().rstrip(".")))
    if not rules:
        raise _reject("페르소나에 규칙이 없다. '## 절' 아래 '- 규칙' 줄이 하나 이상 있어야 한다")
    return rules


def parse_guideline(csv_text: str) -> list[dict[str, str]]:
    """열 5개 정확히, (category, name) 유일, 축마다 시나리오 판정 1행 (§4.3)."""
    reader = csv.DictReader(io.StringIO(csv_text))
    if reader.fieldnames != GUIDELINE_FIELDS:
        missing = [f for f in GUIDELINE_FIELDS if f not in (reader.fieldnames or [])]
        raise _reject(
            f"가이드라인 열이 {GUIDELINE_FIELDS}와 다르다. 빠진 열: {missing}",
            expected=GUIDELINE_FIELDS,
            found=reader.fieldnames,
        )
    rows = [{k: (v or "").strip() for k, v in r.items()} for r in reader]
    seen: set[tuple[str, str]] = set()
    for i, r in enumerate(rows, 2):
        if not (r["category"] and r["name"] and r["rubric"]):
            raise _reject(f"{i}행: category·name·rubric은 비울 수 없다", line=i)
        key = (r["category"], r["name"])
        if key in seen:
            raise _reject(f"{i}행: 축 '{r['category']}' 안에 이름 '{r['name']}'이 두 번 있다", line=i)
        seen.add(key)
    for axis in dict.fromkeys(r["category"] for r in rows):
        n = sum(1 for r in rows if r["category"] == axis and r["name"] == VERDICT_NAME)
        if n != 1:
            raise _reject(f"축 '{axis}'에 name={VERDICT_NAME} 행이 {n}개다. 정확히 1개여야 한다", axis=axis, count=n)
    return rows


def parse_instruction(text: str) -> dict[str, Axis]:
    """`## 축` 절의 첫 표가 배분 단위, 나머지는 산문 (§4.4)."""
    axes: dict[str, Axis] = {}
    for name, body in _AXIS.findall(text):
        units = {k: int(v) for k, v in _TABLE_ROW.findall(body)}
        if not units:
            raise _reject(f"지시문 축 '{name.strip()}'에 '| 세부 항목 | 건수 |' 표가 없다", axis=name.strip())
        prose = "\n".join(line for line in body.splitlines() if not line.startswith("|")).strip()
        axes[name.strip()] = Axis(units, prose)
    if not axes:
        raise _reject("지시문에 '## 축' 절이 없다")
    return axes


def check_persona_against_guideline(rules: list[Rule], rows: list[dict[str, str]]) -> None:
    """페르소나 규칙 원문이 가이드라인 description에 글자 그대로 있어야 한다 (§4.3)."""
    descriptions = [r["description"] for r in rows if r["description"]]
    for rule in rules:
        if rule.text in descriptions:
            continue
        closest = difflib.get_close_matches(rule.text, descriptions, n=1, cutoff=0.0)
        raise _reject(
            f"페르소나 규칙 '{rule.name}'의 원문이 가이드라인에 없다. 가이드라인 description을 페르소나와 같게 맞춘 뒤 다시 올린다",
            rule=rule.name,
            persona_text=rule.text,
            closest_description=closest[0] if closest else None,
        )


def check_guideline_against_instruction(rows: list[dict[str, str]], axes: dict[str, Axis]) -> None:
    """가이드라인 category 집합 == 지시문 축 집합."""
    g, i = {r["category"] for r in rows}, set(axes)
    if g != i:
        raise _reject(
            "가이드라인의 축(category)과 지시문의 '## 축'이 다르다",
            only_in_guideline=sorted(g - i),
            only_in_instruction=sorted(i - g),
        )
```

- [ ] **Step 4: 통과 확인**

Run: `docker compose exec -T api pytest tests/unit/modules/test_m1_profile.py -q`
Expected: 16 passed. `test_kolas_documents_have_185_sections`가 다른 수면 `rag_docs.section`과 다른 규칙을 쓴 것 — 본문 병합(`" ".join`)이 아니라 `## ` 세는 방식을 본다.

- [ ] **Step 5: 경량 검사 후 커밋**

```bash
docker compose exec -T api sh -c "ruff check modules/m1/profile.py tests/unit/modules/test_m1_profile.py && black modules/m1/profile.py tests/unit/modules/test_m1_profile.py"
git add modules/m1/profile.py tests/unit/modules/test_m1_profile.py
git commit -m "feat(m1): 프로필 4종 파서와 교차 검사 — 조문·규칙·가이드라인·지시문 표, 페르소나↔가이드라인 원문 대조"
```

---

### Task 2: ORM·마이그레이션·ProfileService

**Files:**
- Create: `core/models/agent_profile_file.py`
- Modify: `core/models/__init__.py` (import + `__all__`)
- Create: `alembic/versions/a1b2c3d4e5f6_add_agent_profile_files.py`
- Modify: `modules/m1/profile.py` (끝에 `ProfileService` 추가)
- Modify: `modules/m1/schemas.py` (끝에 응답 스키마 추가)
- Test: `tests/unit/modules/test_m1_profile.py` (끝에 서비스 테스트 추가)

**Interfaces:**
- Produces:
  - ORM `AgentProfileFile(template_id: UUID, kind: str, filename: str, sha256: str, content: str)`, 표 `agent_profile_files`, FK `templates.id` ondelete CASCADE, index (template_id, kind)
  - 스키마 `ProfileFileItem(filename: str, sha256: str, size: int)`, `ProfileKindItem(kind: str, files: list[ProfileFileItem], summary: dict, uploaded_at: datetime)`, `ProfileResponse(template_id: UUID, kinds: dict[str, ProfileKindItem | None], complete: bool)` — `kinds`의 키는 `KINDS` 4개 전부(없으면 None)
  - `ProfileService(session).replace(template_id: UUID, kind: str, files: list[tuple[str, bytes]]) -> ProfileResponse`
  - `ProfileService(session).get(template_id: UUID) -> ProfileResponse`
  - 에러 코드: `TEMPLATE_NOT_FOUND`(404 — Task 3에서 `_NOT_FOUND_ERROR_CODES`에 추가), `PROFILE_KIND_INVALID`, `PROFILE_FILE_INVALID`
- Consumes: Task 1의 파서·검사, `core.models.template.Template`

- [ ] **Step 1: 실패하는 테스트 추가** (`tests/unit/modules/test_m1_profile.py` 끝에)

```python
# ── ProfileService ──────────────────────────────────────────────────────────
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine  # noqa: E402

from core.models.agent_profile_file import AgentProfileFile  # noqa: E402
from core.models.template import Template  # noqa: E402
from modules.m1.profile import ProfileService  # noqa: E402
from tests.conftest import sqlite_create_all_safe  # noqa: E402


@pytest.fixture
async def session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(sqlite_create_all_safe)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as s:
        yield s
    await engine.dispose()


@pytest.fixture
async def template(session):
    t = Template(agent_type="KOLAS 은행 상담원")
    session.add(t)
    await session.commit()
    await session.refresh(t)
    return t


def _kolas(kind: str) -> list[tuple[str, bytes]]:
    if kind == "documents":
        return [(p.name, p.read_bytes()) for p in sorted((KOLAS / "documents").glob("*.md"))]
    name = {"persona": "agent_persona.md", "guideline": "grading_guideline.csv", "instruction": "generation_instruction.md"}[kind]
    return [(name, (KOLAS / name).read_bytes())]


class TestProfileService:
    async def test_empty_profile_has_four_kinds_all_none(self, session, template) -> None:
        res = await ProfileService(session).get(template.id)
        assert list(res.kinds) == list(KINDS) and all(v is None for v in res.kinds.values())
        assert res.complete is False

    async def test_upload_all_four_kolas_kinds(self, session, template) -> None:
        svc = ProfileService(session)
        for kind in KINDS:
            res = await svc.replace(template.id, kind, _kolas(kind))
        assert res.complete is True
        docs = res.kinds["documents"]
        assert len(docs.files) == 10 and docs.summary == {"files": 10, "sections": 185, "warnings": []}
        assert res.kinds["persona"].summary == {"rules": 25, "sections": {"언어": 5, "분량": 2, "형식": 3, "필수 포함": 4, "금지": 8, "역할": 3}}
        assert res.kinds["guideline"].summary == {"rows": 61, "categories": AXES, "verdict_rows": 5}
        assert res.kinds["instruction"].summary["axes"]["보안"] == {"항목마다": 6}
        f = res.kinds["persona"].files[0]
        assert f.filename == "agent_persona.md" and len(f.sha256) == 64 and f.size == len(_kolas("persona")[0][1])

    async def test_replace_swaps_whole_kind(self, session, template) -> None:
        svc = ProfileService(session)
        await svc.replace(template.id, "documents", _kolas("documents"))
        res = await svc.replace(template.id, "documents", [("one.md", "## 제1조\n본문\n".encode())])
        assert [f.filename for f in res.kinds["documents"].files] == ["one.md"]
        rows = (await session.execute(__import__("sqlalchemy").select(AgentProfileFile))).scalars().all()
        assert len(rows) == 1

    async def test_rejected_upload_keeps_previous_file(self, session, template) -> None:
        svc = ProfileService(session)
        await svc.replace(template.id, "persona", _kolas("persona"))
        await svc.replace(template.id, "guideline", _kolas("guideline"))
        broken = _kolas("persona")[0][1].replace("존댓말".encode(), "높임말".encode())
        with pytest.raises(DataGenerationError) as e:
            await svc.replace(template.id, "persona", [("agent_persona.md", broken)])
        assert e.value.error_code == "PROFILE_FILE_INVALID"
        res = await svc.get(template.id)
        assert res.kinds["persona"].files[0].sha256 == sha256_of(_kolas("persona")[0][1])

    async def test_single_file_kinds_take_exactly_one(self, session, template) -> None:
        with pytest.raises(DataGenerationError) as e:
            await ProfileService(session).replace(template.id, "persona", _kolas("persona") * 2)
        assert "1개" in e.value.message

    async def test_duplicate_document_names_are_rejected(self, session, template) -> None:
        with pytest.raises(DataGenerationError) as e:
            await ProfileService(session).replace(template.id, "documents", [("a.md", b"## 1. x\ny"), ("a.md", b"## 2. z\nw")])
        assert e.value.details["duplicates"] == ["a.md"]

    async def test_unknown_kind_and_missing_template(self, session, template) -> None:
        with pytest.raises(DataGenerationError) as e:
            await ProfileService(session).replace(template.id, "rubric", [("a", b"x")])
        assert e.value.error_code == "PROFILE_KIND_INVALID"
        with pytest.raises(DataGenerationError) as e:
            await ProfileService(session).get(uuid.uuid4())
        assert e.value.error_code == "TEMPLATE_NOT_FOUND"

    async def test_non_utf8_is_rejected(self, session, template) -> None:
        with pytest.raises(DataGenerationError) as e:
            await ProfileService(session).replace(template.id, "persona", [("p.md", "## 언어\n- 한국어\n".encode("cp949"))])
        assert "UTF-8" in e.value.message
```

파일 머리의 import에 `import uuid`를 넣고, `modules.m1.profile`에서 `sha256_of`도 함께 import한다.

- [ ] **Step 2: 실패 확인**

Run: `docker compose exec -T api pytest tests/unit/modules/test_m1_profile.py -q -k TestProfileService`
Expected: `ImportError: cannot import name 'AgentProfileFile'`

- [ ] **Step 3: ORM 모델**

`core/models/agent_profile_file.py`:

```python
"""AgentProfileFile ORM 모델 — 템플릿에 붙는 Agent 프로필 파일 4종 (PLAN_m1-m2-link.md §4).

파일 본문을 그대로 둔다. 조문·규칙·항목 목록은 저장하지 않고 modules/m1/profile.py가
본문에서 다시 뽑는다. sha256은 100회차 동안 재는 자가 바뀌지 않았음을 증명하는 값(§3-3).
"""

from uuid import UUID

from sqlalchemy import ForeignKey, Index, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from core.models.base import Base, TimestampMixin


class AgentProfileFile(TimestampMixin, Base):
    __tablename__ = "agent_profile_files"
    __table_args__ = (Index("ix_agent_profile_files_template_kind", "template_id", "kind"),)

    template_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("templates.id", ondelete="CASCADE"), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)  # documents | persona | guideline | instruction
    filename: Mapped[str] = mapped_column(String(200), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    # ponytail: 본문을 Text 열에 둔다 — 문서가 수십 MB짜리 Agent가 오면 S3 키로 바꾼다
    content: Mapped[str] = mapped_column(Text, nullable=False)

    def __repr__(self) -> str:
        return f"<AgentProfileFile(template_id={self.template_id!r}, kind={self.kind!r}, filename={self.filename!r})>"
```

`core/models/__init__.py`: `from core.models.agent_profile_file import AgentProfileFile` 추가, `__all__`에 `"AgentProfileFile"` 추가(알파벳 순서로 `"Base"` 앞이 아니라 기존 관례대로 목록 안 아무 자리 — 기존은 이름순이 아니므로 `"TestSuiteRecord"` 앞에 넣는다).

- [ ] **Step 4: 마이그레이션** (`alembic/versions/a1b2c3d4e5f6_add_agent_profile_files.py`)

```python
"""add agent_profile_files

템플릿에 붙는 Agent 프로필 파일 4종(문서·페르소나·채점 가이드라인·생성 지시문)의 본문과
sha256을 둔다 (PLAN_m1-m2-link.md §4, PLAN_m1-stage2.md 결정 1). 옛 시드 업로드(S3)는
그대로 두고 옆에 새 경로를 연다.

Revision ID: a1b2c3d4e5f6
Revises: f876510fef0c
Create Date: 2026-09-04 16:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a1b2c3d4e5f6"
down_revision: str | None = "f876510fef0c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "agent_profile_files",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("template_id", sa.Uuid(), sa.ForeignKey("templates.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("filename", sa.String(length=200), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_agent_profile_files_template_kind", "agent_profile_files", ["template_id", "kind"])


def downgrade() -> None:
    op.drop_index("ix_agent_profile_files_template_kind", table_name="agent_profile_files")
    op.drop_table("agent_profile_files")
```

실행: `docker compose exec -T api alembic upgrade head` → `Running upgrade f876510fef0c -> a1b2c3d4e5f6`. 되돌림도 한 번: `alembic downgrade -1` 후 다시 `upgrade head`.

- [ ] **Step 5: 응답 스키마** (`modules/m1/schemas.py` 끝에)

```python
# =============================================================================
# Agent 프로필 (PLAN_m1-m2-link.md §4, PLAN_m1-stage2.md)
# =============================================================================


class ProfileFileItem(BaseModel):
    filename: str
    sha256: str
    size: int


class ProfileKindItem(BaseModel):
    kind: str
    files: list[ProfileFileItem]
    summary: dict
    uploaded_at: datetime


class ProfileResponse(BaseModel):
    """kinds의 키는 4종 전부. 아직 안 올린 종류는 None."""

    template_id: UUID
    kinds: dict[str, ProfileKindItem | None]
    complete: bool
```
(`datetime`·`UUID`는 파일 머리에 이미 import되어 있는지 확인, 없으면 추가.)

- [ ] **Step 6: ProfileService** (`modules/m1/profile.py` 끝에)

```python
# ── 저장 ────────────────────────────────────────────────────────────────────
from collections import Counter  # noqa: E402
from datetime import datetime, timezone  # noqa: E402
from uuid import UUID  # noqa: E402

from sqlalchemy import delete, select  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

from core.models.agent_profile_file import AgentProfileFile  # noqa: E402
from core.models.template import Template  # noqa: E402
from modules.m1.schemas import ProfileFileItem, ProfileKindItem, ProfileResponse  # noqa: E402

_SINGLE = ("persona", "guideline", "instruction")


def _decode(filename: str, data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        raise _reject(f"{filename}: UTF-8 텍스트가 아니다", filename=filename) from e


def _summary(kind: str, texts: list[str]) -> dict:
    """종류별 파싱 요약. 화면 상태 칸과 3단계 배분이 읽는다. 파싱 실패는 그대로 올린다(거부)."""
    if kind == "documents":
        parsed = [parse_document(t) for t in texts]
        return {"files": len(texts), "sections": sum(len(s) for s, _ in parsed), "warnings": [w for _, ws in parsed for w in ws]}
    if kind == "persona":
        rules = parse_persona(texts[0])
        return {"rules": len(rules), "sections": dict(Counter(r.section for r in rules))}
    if kind == "guideline":
        rows = parse_guideline(texts[0])
        return {
            "rows": len(rows),
            "categories": list(dict.fromkeys(r["category"] for r in rows)),
            "verdict_rows": sum(1 for r in rows if r["name"] == VERDICT_NAME),
        }
    axes = parse_instruction(texts[0])
    return {"axes": {name: a.units for name, a in axes.items()}}


class ProfileService:
    """템플릿 하나의 프로필 파일 4종. 한 종류를 통째로 바꾸고, 검사에 걸리면 아무것도 쓰지 않는다."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def _template(self, template_id: UUID) -> Template:
        template = await self._session.get(Template, template_id)
        if template is None:
            raise DataGenerationError(
                message=f"템플릿을 찾을 수 없습니다: {template_id}",
                error_code="TEMPLATE_NOT_FOUND",
                details={"template_id": str(template_id)},
            )
        return template

    async def _rows(self, template_id: UUID) -> list[AgentProfileFile]:
        stmt = select(AgentProfileFile).where(AgentProfileFile.template_id == template_id).order_by(AgentProfileFile.filename)
        return list((await self._session.execute(stmt)).scalars().all())

    async def get(self, template_id: UUID) -> ProfileResponse:
        await self._template(template_id)
        return self._response(template_id, await self._rows(template_id))

    async def replace(self, template_id: UUID, kind: str, files: list[tuple[str, bytes]]) -> ProfileResponse:
        if kind not in KINDS:
            raise DataGenerationError(
                message=f"모르는 프로필 종류다: {kind}. 가능: {list(KINDS)}",
                error_code="PROFILE_KIND_INVALID",
                details={"kind": kind, "known": list(KINDS)},
            )
        await self._template(template_id)
        if not files:
            raise _reject("파일이 없다", kind=kind)
        if kind in _SINGLE and len(files) != 1:
            raise _reject(f"{kind}는 파일 1개만 올린다 (받은 것: {len(files)}개)", kind=kind, count=len(files))
        names = [name for name, _ in files]
        if len(set(names)) != len(names):
            raise _reject("같은 이름의 파일이 두 번 있다", kind=kind, duplicates=sorted({n for n in names if names.count(n) > 1}))

        texts = {name: _decode(name, data) for name, data in files}
        _summary(kind, list(texts.values()))  # 단독 검사 — 걸리면 여기서 올라간다

        # 교차 검사: 이번 파일 + 이미 있는 다른 종류
        existing = await self._rows(template_id)
        current = {r.kind: r.content for r in existing if r.kind in _SINGLE}
        current[kind] = next(iter(texts.values())) if kind in _SINGLE else None
        if current.get("persona") and current.get("guideline"):
            check_persona_against_guideline(parse_persona(current["persona"]), parse_guideline(current["guideline"]))
        if current.get("guideline") and current.get("instruction"):
            check_guideline_against_instruction(parse_guideline(current["guideline"]), parse_instruction(current["instruction"]))

        await self._session.execute(
            delete(AgentProfileFile).where(AgentProfileFile.template_id == template_id, AgentProfileFile.kind == kind)
        )
        now = datetime.now(timezone.utc)
        for (name, data), text in zip(files, texts.values(), strict=True):
            self._session.add(
                AgentProfileFile(
                    template_id=template_id, kind=kind, filename=name, sha256=sha256_of(data), content=text, created_at=now, updated_at=now
                )
            )
        await self._session.commit()
        return self._response(template_id, await self._rows(template_id))

    def _response(self, template_id: UUID, rows: list[AgentProfileFile]) -> ProfileResponse:
        kinds: dict[str, ProfileKindItem | None] = {}
        for kind in KINDS:
            mine = [r for r in rows if r.kind == kind]
            if not mine:
                kinds[kind] = None
                continue
            kinds[kind] = ProfileKindItem(
                kind=kind,
                files=[ProfileFileItem(filename=r.filename, sha256=r.sha256, size=len(r.content.encode("utf-8"))) for r in mine],
                summary=_summary(kind, [r.content for r in mine]),
                uploaded_at=max(r.created_at for r in mine),
            )
        return ProfileResponse(template_id=template_id, kinds=kinds, complete=all(v is not None for v in kinds.values()))
```

주의: `size`는 저장한 텍스트의 UTF-8 길이라 BOM이 있던 원본과 3바이트 다를 수 있다. 테스트 `test_upload_all_four_kolas_kinds`의 `f.size == len(원본 bytes)`는 KOLAS 파일에 BOM이 없어 성립한다. sha256은 **원본 bytes** 기준(BOM 포함)이다 — 사용자가 올린 파일 그대로의 지문이어야 다음에 같은 파일을 올렸을 때 같은 값이 나온다.

sqlite에서 `created_at` server_default가 `func.now()`라 `max(...)`에 None이 섞이지 않도록 `created_at=now`를 명시한다(위 코드).

- [ ] **Step 7: 통과 확인**

Run: `docker compose exec -T api pytest tests/unit/modules/test_m1_profile.py -q`
Expected: 24 passed (파서 16 + 서비스 8).

- [ ] **Step 8: 경량 검사 후 커밋**

```bash
docker compose exec -T api sh -c "ruff check core/models/agent_profile_file.py core/models/__init__.py modules/m1/profile.py modules/m1/schemas.py alembic/versions/a1b2c3d4e5f6_add_agent_profile_files.py tests/unit/modules/test_m1_profile.py && black core/models/agent_profile_file.py modules/m1/profile.py modules/m1/schemas.py alembic/versions/a1b2c3d4e5f6_add_agent_profile_files.py tests/unit/modules/test_m1_profile.py"
git add core/models/agent_profile_file.py core/models/__init__.py modules/m1/profile.py modules/m1/schemas.py alembic/versions/a1b2c3d4e5f6_add_agent_profile_files.py tests/unit/modules/test_m1_profile.py
git commit -m "feat(m1): agent_profile_files 표와 ProfileService — 종류별 통째 교체, sha256 기록, 검사 실패 시 이전 파일 유지"
```

---

### Task 3: API 2개

**Files:**
- Modify: `app/api/v1/m1.py` (라우트 2개 추가, `File` import)
- Modify: `app/error_handlers.py` (`_NOT_FOUND_ERROR_CODES`에 `"TEMPLATE_NOT_FOUND"` — 이미 있으면 그대로)
- Test: `tests/unit/app/test_m1_profile_api.py`

**Interfaces:**
- Produces:
  - `GET /api/v1/m1/templates/{template_id}/profile` → `APIResponse[ProfileResponse]`
  - `PUT /api/v1/m1/templates/{template_id}/profile/{kind}` multipart, 필드 이름 `files` (여러 개 가능) → `APIResponse[ProfileResponse]`. 검사 실패 400 `PROFILE_FILE_INVALID`(`details` 포함), 모르는 kind 400 `PROFILE_KIND_INVALID`, 템플릿 없음 404 `TEMPLATE_NOT_FOUND`
- Consumes: `ProfileService`, `get_db_session`

- [ ] **Step 1: 404 집합에 템플릿 코드 추가** (`app/error_handlers.py` 18~23행)

```python
_NOT_FOUND_ERROR_CODES = {
    "CONFIG_NOT_FOUND",
    "KOLAS_DATASET_NOT_FOUND",
    "KOLAS_MEASUREMENT_NOT_FOUND",
    "KOLAS_ITEM_NOT_FOUND",
    "TEMPLATE_NOT_FOUND",
}
```
기존 `GET /templates/{id}`도 이 코드를 던지므로 그 응답이 400→404로 바뀐다. `tests/unit/app/test_m1_api.py`에서 그 상태코드를 단정하는 테스트가 있으면 404로 고친다(`grep -n "404\|400" tests/unit/app/test_m1_api.py`로 찾는다).

- [ ] **Step 2: 실패하는 테스트 작성**

```python
"""M1 프로필 API — PUT/GET /templates/{id}/profile[/{kind}].

DB는 sqlite in-memory 실제 세션(get_db_session 오버라이드). Mock 없음.
"""

from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.dependencies import get_db_session, get_settings
from app.main import create_app
from core.config import Settings
from core.models.template import Template
from tests.conftest import sqlite_create_all_safe

KOLAS = Path(__file__).resolve().parents[3] / "seed-data/kolas"


@pytest.fixture
async def client():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(sqlite_create_all_safe)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as s:
        t = Template(agent_type="KOLAS 은행 상담원")
        s.add(t)
        await s.commit()
        await s.refresh(t)
        template_id = str(t.id)

    async def override():
        async with factory() as s:
            yield s

    settings = Settings(
        database_url="postgresql+asyncpg://test:test@localhost:5432/test_db",
        redis_url="redis://localhost:6379/1",
        s3_endpoint_url="http://localhost:9000",
        s3_access_key="testkey",
        s3_secret_key="testsecret",
        s3_bucket_name="test-bucket",
    )
    app = create_app(settings=settings)
    app.dependency_overrides[get_db_session] = override
    app.dependency_overrides[get_settings] = lambda: settings
    with TestClient(app) as c:
        c.template_id = template_id  # type: ignore[attr-defined]
        yield c
    await engine.dispose()


def _files(kind: str):
    if kind == "documents":
        return [("files", (p.name, p.read_bytes(), "text/markdown")) for p in sorted((KOLAS / "documents").glob("*.md"))]
    name = {"persona": "agent_persona.md", "guideline": "grading_guideline.csv", "instruction": "generation_instruction.md"}[kind]
    return [("files", (name, (KOLAS / name).read_bytes(), "text/plain"))]


def test_get_empty_profile(client):
    r = client.get(f"/api/v1/m1/templates/{client.template_id}/profile")
    assert r.status_code == 200
    body = r.json()["data"]
    assert body["complete"] is False and set(body["kinds"]) == {"documents", "persona", "guideline", "instruction"}


def test_put_each_kind_then_complete(client):
    for kind in ("documents", "persona", "guideline", "instruction"):
        r = client.put(f"/api/v1/m1/templates/{client.template_id}/profile/{kind}", files=_files(kind))
        assert r.status_code == 200, r.text
    body = r.json()["data"]
    assert body["complete"] is True
    assert body["kinds"]["persona"]["summary"]["rules"] == 25
    assert len(body["kinds"]["persona"]["files"][0]["sha256"]) == 64


def test_put_rejected_returns_400_with_details(client):
    client.put(f"/api/v1/m1/templates/{client.template_id}/profile/persona", files=_files("persona"))
    broken = (KOLAS / "grading_guideline.csv").read_bytes().replace("모든 문장을 존댓말로 씁니다".encode(), "모든 문장을 높임말로 씁니다".encode())
    r = client.put(
        f"/api/v1/m1/templates/{client.template_id}/profile/guideline",
        files=[("files", ("grading_guideline.csv", broken, "text/csv"))],
    )
    assert r.status_code == 400
    err = r.json()["error"]
    assert err["code"] == "PROFILE_FILE_INVALID" and err["details"]["closest_description"]
    assert client.get(f"/api/v1/m1/templates/{client.template_id}/profile").json()["data"]["kinds"]["guideline"] is None


def test_unknown_kind_400_and_missing_template_404(client):
    assert client.put(f"/api/v1/m1/templates/{client.template_id}/profile/rubric", files=_files("persona")).status_code == 400
    assert client.get(f"/api/v1/m1/templates/{uuid4()}/profile").status_code == 404
```

에러 응답은 `app/error_handlers.py` 57~68행대로 `{"status": "error", "error": {"code", "message", "details"}}`다. `Settings` 인자는 `tests/unit/app/test_m1_api.py`의 `test_settings`와 같다.

- [ ] **Step 3: 실패 확인**

Run: `docker compose exec -T api pytest tests/unit/app/test_m1_profile_api.py -q`
Expected: 4 failed — 404/405 (라우트 없음)

- [ ] **Step 4: 라우트 추가** (`app/api/v1/m1.py`, `upload_seed_data` 아래)

import: `from fastapi import APIRouter, Depends, File, UploadFile`, `from modules.m1.profile import ProfileService`, `from modules.m1.schemas import ProfileResponse` (기존 import 블록에 합친다).

```python
@router.get("/templates/{template_id}/profile")
async def get_profile(
    template_id: UUID,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[ProfileResponse]:
    """템플릿의 Agent 프로필 파일 4종 — 이름·sha256·파싱 요약. 안 올린 종류는 null."""
    return APIResponse(
        status="success",
        data=await ProfileService(session).get(template_id),
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.put("/templates/{template_id}/profile/{kind}")
async def replace_profile_kind(
    template_id: UUID,
    kind: str,
    files: list[UploadFile] = File(..., description="documents는 여러 개, 나머지는 1개"),  # noqa: B008
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[ProfileResponse]:
    """프로필 한 종류를 통째로 바꾼다. 파싱·페르소나 대조에 걸리면 400이고 이전 파일은 그대로다.

    종류마다 따로 올리는 이유: 준비 회차에서 가장 잦은 일이 가이드라인 CSV 한 장을 고쳐
    다시 올리는 것이다. 4종을 한 번에 받으면 그때마다 문서 10개를 다시 골라야 한다.
    """
    payload = [(f.filename or "unknown", await f.read()) for f in files]
    return APIResponse(
        status="success",
        data=await ProfileService(session).replace(template_id, kind, payload),
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )
```

- [ ] **Step 5: 통과 확인**

Run: `docker compose exec -T api pytest tests/unit/app/test_m1_profile_api.py tests/unit/app/test_m1_api.py -q`
Expected: 새 4건 PASS, 기존 `test_m1_api.py` 회귀 0.

- [ ] **Step 6: 경량 검사 후 커밋**

```bash
docker compose exec -T api sh -c "ruff check app/api/v1/m1.py app/error_handlers.py tests/unit/app/test_m1_profile_api.py && black app/api/v1/m1.py tests/unit/app/test_m1_profile_api.py"
git add app/api/v1/m1.py app/error_handlers.py tests/unit/app/test_m1_profile_api.py
git commit -m "feat(m1): 프로필 API — GET /templates/{id}/profile, PUT /templates/{id}/profile/{kind}"
```

---

### Task 4: 프론트 — 타입·API·카드·탭

**Files:**
- Modify: `web/lib/types/m1.ts` (끝에 추가)
- Modify: `web/lib/api/m1.ts` (끝에 추가)
- Create: `web/components/m1/AgentProfilePanel.tsx`
- Modify: `web/app/data-generation/page.tsx`
- Test: `web/__tests__/components/AgentProfilePanel.test.tsx`

**Interfaces:**
- Produces: `getProfile(templateId): Promise<ProfileResponse>`, `uploadProfileFiles(templateId, kind, files: File[]): Promise<ProfileResponse>`, 컴포넌트 `<AgentProfilePanel />`(내부에서 템플릿 목록을 `listTemplates()`로 가져와 고른다)
- Consumes: `apiFetch`(FormData면 Content-Type을 지운다 — `client.ts` 59~62행), `listTemplates`, `useToast`, `Card/CardHeader/CardTitle/CardContent`, `Button`

- [ ] **Step 1: 타입** (`web/lib/types/m1.ts` 끝)

```ts
/** Agent 프로필 파일 4종 (PLAN_m1-m2-link.md §4) */
export type ProfileKind = "documents" | "persona" | "guideline" | "instruction";

export interface ProfileFileItem {
  filename: string;
  sha256: string;
  size: number;
}

export interface ProfileKindItem {
  kind: ProfileKind;
  files: ProfileFileItem[];
  summary: Record<string, unknown>;
  uploaded_at: Timestamp;
}

export interface ProfileResponse {
  template_id: UUID;
  kinds: Record<ProfileKind, ProfileKindItem | null>;
  complete: boolean;
}
```

- [ ] **Step 2: API** (`web/lib/api/m1.ts` 끝, import에 `ProfileResponse`, `ProfileKind` 추가)

```ts
/** GET /api/v1/m1/templates/{id}/profile */
export async function getProfile(templateId: string): Promise<ProfileResponse> {
  return apiFetch<ProfileResponse>(`/api/v1/m1/templates/${templateId}/profile`, { method: "GET" });
}

/** PUT /api/v1/m1/templates/{id}/profile/{kind} (multipart, 필드 이름 files) */
export async function uploadProfileFiles(
  templateId: string,
  kind: ProfileKind,
  files: File[]
): Promise<ProfileResponse> {
  const form = new FormData();
  files.forEach((f) => form.append("files", f));
  return apiFetch<ProfileResponse>(`/api/v1/m1/templates/${templateId}/profile/${kind}`, {
    method: "PUT",
    body: form,
  });
}
```

`apiFetch`는 실패 응답에서 `ApiError(code, message, statusCode, details)`를 던진다(`client.ts` 22~35행, `details: Record<string, unknown>`). 서버 `error.message`가 `message`에, `error.details`가 `details`에 그대로 들어오므로 client.ts는 손대지 않는다.

- [ ] **Step 3: 실패하는 테스트** (`web/__tests__/components/AgentProfilePanel.test.tsx`)

```tsx
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import React from "react";

const listTemplates = vi.fn();
const getProfile = vi.fn();
const uploadProfileFiles = vi.fn();
vi.mock("@/lib/api/m1", () => ({
  listTemplates: (...a: unknown[]) => listTemplates(...a),
  getProfile: (...a: unknown[]) => getProfile(...a),
  uploadProfileFiles: (...a: unknown[]) => uploadProfileFiles(...a),
}));

import { AgentProfilePanel } from "@/components/m1/AgentProfilePanel";

const template = { id: "t1", agent_type: "KOLAS 은행 상담원", parameters: null, created_at: "", updated_at: "" };
const empty = { template_id: "t1", complete: false, kinds: { documents: null, persona: null, guideline: null, instruction: null } };
const withPersona = {
  ...empty,
  kinds: { ...empty.kinds, persona: { kind: "persona", files: [{ filename: "agent_persona.md", sha256: "7b21e9d4".padEnd(64, "0"), size: 2300 }], summary: { rules: 25, sections: { 언어: 5 } }, uploaded_at: "2026-09-04T05:02:00Z" } },
};

function renderPanel() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}><AgentProfilePanel /></QueryClientProvider>);
}

beforeEach(() => {
  vi.clearAllMocks();
  listTemplates.mockResolvedValue([template]);
});

describe("AgentProfilePanel", () => {
  it("템플릿을 고르면 4종 줄이 보이고 안 올린 종류는 '없음'이다", async () => {
    getProfile.mockResolvedValue(empty);
    renderPanel();
    expect(await screen.findByText("문서")).toBeInTheDocument();
    expect(screen.getByText("페르소나")).toBeInTheDocument();
    expect(screen.getByText("채점 가이드라인")).toBeInTheDocument();
    expect(screen.getByText("생성 지시문")).toBeInTheDocument();
    expect(screen.getAllByText("없음")).toHaveLength(4);
  });

  it("올린 종류는 파일명·sha256 앞 8자·요약을 보여 준다", async () => {
    getProfile.mockResolvedValue(withPersona);
    renderPanel();
    expect(await screen.findByText("agent_persona.md")).toBeInTheDocument();
    expect(screen.getByText(/7b21e9d4/)).toBeInTheDocument();
    expect(screen.getByText(/규칙 25개/)).toBeInTheDocument();
  });

  it("거부되면 그 줄 아래에 서버 메시지와 두 문장을 보여 준다", async () => {
    getProfile.mockResolvedValue(withPersona);
    const err = Object.assign(new Error("페르소나 규칙 '언어 3'의 원문이 가이드라인에 없다"), {
      details: { persona_text: "모든 문장을 존댓말로 씁니다", closest_description: "모든 문장을 높임말로 씁니다" },
    });
    uploadProfileFiles.mockRejectedValue(err);
    renderPanel();
    await screen.findByText("agent_persona.md");
    const input = screen.getByLabelText("채점 가이드라인 파일") as HTMLInputElement;
    fireEvent.change(input, { target: { files: [new File(["x"], "grading_guideline.csv")] } });
    fireEvent.click(screen.getAllByRole("button", { name: "올리기" })[2]);
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("언어 3"));
    expect(screen.getByRole("alert")).toHaveTextContent("모든 문장을 존댓말로 씁니다");
  });
});
```

- [ ] **Step 4: 실패 확인**

Run: `cd web && npx vitest run __tests__/components/AgentProfilePanel.test.tsx`
Expected: 모듈 없음 실패.

- [ ] **Step 5: 카드 구현** (`web/components/m1/AgentProfilePanel.tsx`)

```tsx
"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getProfile, listTemplates, uploadProfileFiles } from "@/lib/api/m1";
import type { ProfileKind, ProfileKindItem, ProfileResponse } from "@/lib/types/m1";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { formatDate } from "@/lib/utils/formatters";

/** 표시 순서 = 설계 §4 표 순서. documents만 여러 파일. */
const KINDS: { kind: ProfileKind; label: string; hint: string; multiple: boolean; accept: string }[] = [
  { kind: "documents", label: "문서", hint: "여러 개, md", multiple: true, accept: ".md,.txt" },
  { kind: "persona", label: "페르소나", hint: "1개, md", multiple: false, accept: ".md,.txt" },
  { kind: "guideline", label: "채점 가이드라인", hint: "1개, CSV", multiple: false, accept: ".csv" },
  { kind: "instruction", label: "생성 지시문", hint: "1개, md", multiple: false, accept: ".md,.txt" },
];

/** 지시문 표 한 축: "규칙마다 4" / "항목마다 6" / 고정 건수 합(100) */
function axisText(units: Record<string, number>): string {
  const perUnit = Object.entries(units).filter(([u]) => u.endsWith("마다")).map(([u, n]) => `${u} ${n}`);
  const fixed = Object.entries(units).filter(([u]) => !u.endsWith("마다")).reduce((a, [, n]) => a + n, 0);
  return [...perUnit, ...(fixed ? [String(fixed)] : [])].join(" ");
}

/** 서버 summary(dict)를 사람 말로. 키는 modules/m1/profile.py `_summary`와 같다. */
function describe(kind: ProfileKind, s: Record<string, unknown>): string {
  switch (kind) {
    case "documents": {
      const warns = (s.warnings as string[]) ?? [];
      return `${s.files}개 · 조문 ${s.sections}개${warns.length ? ` · 경고 ${warns.length}` : ""}`;
    }
    case "persona":
      return `규칙 ${s.rules}개 (${Object.entries(s.sections as Record<string, number>).map(([k, v]) => `${k} ${v}`).join(" · ")})`;
    case "guideline":
      return `${s.rows}줄 · ${(s.categories as string[]).length}축 · 시나리오 판정 ${s.verdict_rows}`;
    case "instruction": {
      const axes = s.axes as Record<string, Record<string, number>>;
      return `축 ${Object.keys(axes).length} · ` + Object.entries(axes).map(([axis, units]) => `${axis} ${axisText(units)}`).join(" / ");
    }
  }
}

type Rejection = { message: string; details?: Record<string, unknown> };

export function AgentProfilePanel() {
  const qc = useQueryClient();
  const [templateId, setTemplateId] = useState("");
  const [picked, setPicked] = useState<Partial<Record<ProfileKind, File[]>>>({});
  const [rejected, setRejected] = useState<Partial<Record<ProfileKind, Rejection>>>({});

  const { data: templates } = useQuery({ queryKey: ["templates"], queryFn: () => listTemplates() });
  const effectiveId = templateId || templates?.[0]?.id || "";
  const { data: profile } = useQuery({
    queryKey: ["m1-profile", effectiveId],
    queryFn: () => getProfile(effectiveId),
    enabled: !!effectiveId,
  });

  const upload = useMutation({
    mutationFn: ({ kind, files }: { kind: ProfileKind; files: File[] }) => uploadProfileFiles(effectiveId, kind, files),
    onSuccess: (data: ProfileResponse, { kind }) => {
      qc.setQueryData(["m1-profile", effectiveId], data);
      setRejected((r) => ({ ...r, [kind]: undefined }));
      setPicked((p) => ({ ...p, [kind]: undefined }));
    },
    onError: (err: Error & { details?: Record<string, unknown> }, { kind }) => {
      setRejected((r) => ({ ...r, [kind]: { message: err.message, details: err.details } }));
    },
  });

  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between">
        <CardTitle>Agent 프로필</CardTitle>
        <label className="flex items-center gap-2 text-sm text-gray-500">
          템플릿
          <select className="rounded border px-2 py-1 text-sm text-gray-900" value={effectiveId} onChange={(e) => setTemplateId(e.target.value)}>
            {templates?.map((t) => (
              <option key={t.id} value={t.id}>{t.agent_type}</option>
            ))}
          </select>
        </label>
      </CardHeader>
      <CardContent>
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-xs text-gray-500"><th className="py-1">종류</th><th className="py-1">파일</th><th className="py-1">상태</th></tr>
          </thead>
          <tbody>
            {KINDS.map(({ kind, label, hint, multiple, accept }) => {
              const item: ProfileKindItem | null | undefined = profile?.kinds[kind];
              const files = picked[kind] ?? [];
              const rej = rejected[kind];
              return (
                <tr key={kind} className="border-t align-top">
                  <td className="w-40 py-3 font-medium">{label}<span className="block text-xs font-normal text-gray-500">{hint}</span></td>
                  <td className="w-80 py-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <input
                        aria-label={`${label} 파일`}
                        type="file"
                        accept={accept}
                        multiple={multiple}
                        className="text-xs"
                        onChange={(e) => setPicked((p) => ({ ...p, [kind]: Array.from(e.target.files ?? []) }))}
                      />
                      <Button size="sm" disabled={!effectiveId || files.length === 0 || upload.isPending} onClick={() => upload.mutate({ kind, files })}>
                        올리기
                      </Button>
                    </div>
                  </td>
                  <td className="py-3">
                    {item ? (
                      <div className="space-y-1">
                        <span className="rounded-full bg-green-50 px-2 py-0.5 text-xs font-medium text-green-700">올림</span>
                        <div>{describe(kind, item.summary)}</div>
                        <div className="text-xs text-gray-500">
                          {item.files.length > 3 ? `${item.files.slice(0, 3).map((f) => f.filename).join(", ")} … (${item.files.length})` : item.files.map((f) => f.filename).join(", ")}
                        </div>
                        <div className="text-xs text-gray-500">sha256 <code>{item.files[0].sha256.slice(0, 8)}…</code> · {formatDate(item.uploaded_at)}</div>
                      </div>
                    ) : (
                      <span className="rounded-full border px-2 py-0.5 text-xs text-gray-500">없음</span>
                    )}
                    {rej && (
                      <div role="alert" className="mt-2 space-y-1 rounded bg-red-50 p-2 text-xs text-red-700">
                        <div>올리지 않았습니다. {rej.message} 이전 파일은 그대로입니다.</div>
                        {typeof rej.details?.persona_text === "string" && <div>페르소나: {String(rej.details.persona_text)}</div>}
                        {typeof rej.details?.closest_description === "string" && <div>가이드라인: {String(rej.details.closest_description)}</div>}
                      </div>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        <div className="mt-3 flex items-center gap-2 border-t pt-3 text-sm">
          <span className={`inline-block h-2 w-2 rounded-full ${profile?.complete ? "bg-green-600" : "bg-amber-500"}`} />
          {profile?.complete
            ? "4종이 갖춰졌습니다. 해시가 기록되었고, 회차 도중 파일이 바뀌면 회차를 잇지 못합니다."
            : "아직 안 올린 종류가 있습니다. 4종이 갖춰져야 회차를 시작할 수 있습니다."}
        </div>
      </CardContent>
    </Card>
  );
}
```

`formatDate(iso: string)`은 `web/lib/utils/formatters.ts` 9행 그대로 쓴다. `Button`의 `size="sm"`은 `button.tsx`에 있다.

- [ ] **Step 6: 페이지 탭** (`web/app/data-generation/page.tsx`)

- `useState<"generation" | "performance">` → `useState<"generation" | "performance" | "rounds">`
- `import { AgentProfilePanel } from "@/components/m1/AgentProfilePanel";`
- `<SeedDataUploader />` → `{activeTab !== "rounds" && <SeedDataUploader />}`
- 탭 버튼 두 개 뒤에 같은 className 패턴으로 세 번째:

```tsx
            <button
              className={`px-4 py-2 text-sm font-medium ${
                activeTab === "rounds"
                  ? "border-b-2 border-blue-600 text-blue-600"
                  : "text-gray-500 hover:text-gray-700"
              }`}
              onClick={() => setActiveTab("rounds")}
            >
              시나리오 회차
            </button>
```

- 탭 콘텐츠 삼항을 세 갈래로:

```tsx
          {activeTab === "generation" ? (
            <>…기존 그대로…</>
          ) : activeTab === "performance" ? (
            <PerfEvaluationTab />
          ) : (
            <AgentProfilePanel />
          )}
```

- [ ] **Step 7: 통과 확인**

Run: `cd web && npx vitest run __tests__/components/AgentProfilePanel.test.tsx __tests__/acceptance/fe-3.1.test.tsx __tests__/acceptance/fe-3.2.test.tsx __tests__/acceptance/fe-7.1.test.tsx`
Expected: 새 3건 PASS, 데이터 생성 페이지를 렌더하는 기존 인수 테스트 회귀 0. `npx eslint components/m1/AgentProfilePanel.tsx app/data-generation/page.tsx lib/api/m1.ts lib/types/m1.ts` 0건. `npx tsc --noEmit` 0건.

- [ ] **Step 8: 브라우저 확인 1회**

`docker compose up -d` 상태에서 web 개발 서버(`cd web && npm run dev`)로 데이터 생성 → 실험 선택 → "시나리오 회차" 탭. KOLAS 4종을 실제로 올려 4종 "올림"과 초록 점을 본다. 그 뒤 `agent_persona.md`의 한 줄을 바꾼 사본을 페르소나에 올려 빨간 거부 상자를 본다. 확인한 화면은 사용자에게 문장으로 보고한다(스크린샷 불필요).

- [ ] **Step 9: 커밋**

```bash
git add web/lib/types/m1.ts web/lib/api/m1.ts web/components/m1/AgentProfilePanel.tsx web/app/data-generation/page.tsx web/__tests__/components/AgentProfilePanel.test.tsx
git commit -m "feat(web): 데이터 생성에 '시나리오 회차' 탭 — Agent 프로필 카드(4종 업로드·sha256·거부 표시), 이 탭에서 시드 업로드 숨김"
```

---

### Task 5: 전체 품질 게이트와 마무리

**Files:** 없음 (검사만)

- [ ] **Step 1: 백엔드 전체 게이트**

```bash
docker compose exec -T api black . && docker compose exec -T api ruff check . ; docker compose exec -T api pytest -q -p no:cacheprovider 2>&1 | tail -3
```

기준: 1단계 마지막 실측은 실패 183건(브로커·DB 의존, 기준 커밋과 동일). 이번 실패 목록이 그 183건과 **같은지** `-rfE`로 뽑아 `comm`으로 비교한다(PLAN_m1-stage1 실행 때와 같은 방법). ruff의 기존 17건(alembic·core·test-agent)은 이 단계 범위 밖 — 변경 파일에서 0건이면 된다. black이 `test-agent/tests/test_policy_refusal.py`를 건드리면 되돌린다(`git checkout`).

- [ ] **Step 2: 프론트 전체**

```bash
cd web && npx vitest run 2>&1 | tail -3 && npx tsc --noEmit && npx eslint .
```

- [ ] **Step 3: 메모리·보고**

`~/.claude/.../memory/m1-m2-link-design.md`의 진행 절에 2단계 완료(브랜치·커밋·다음=3단계 회차 생성)를 적고 MEMORY.md 한 줄을 갱신한다. 사용자에게 회귀 비교 결과를 숫자로 보고한다.

---

## 이 단계에서 하지 않는 것

- 회차·배분·생성·기계 검사·시간 계측(3단계). 지시문의 "규칙마다 N"을 단위 목록에 곱하는 계산도 3단계.
- 해시 고정(회차 도중 바뀜 거부). 이 단계는 기록만.
- 옛 `SeedDataUploader`·AutoRAG 생성 경로 정리(§11, 3단계 뒤).
- 문서 파일의 조문 원문 부착(`rag_docs.section` 이식)은 `parse_document`가 이미 (locator, body)를 내므로 3단계가 그대로 쓴다. 별도 이식 없음.
- 템플릿 삭제 시 프로필도 지워지는 것은 FK CASCADE로 끝. 별도 코드 없음.
