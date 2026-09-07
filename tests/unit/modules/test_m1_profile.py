"""modules/m1/profile.py — 프로필 파일 4종 파서·교차 검사·서비스.

PLAN_m1-m2-link.md §4.1~§4.4, PLAN_m1-stage2.md. 실측 파일은 seed-data/kolas의
KOLAS 4종(1단계 산출물)이다. Mock 없음. 서비스 테스트는 sqlite in-memory.
"""

import uuid
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from core.exceptions import DataGenerationError
from core.models.agent_profile_file import AgentProfileFile
from core.models.template import Template
from modules.m1.profile import (
    GUIDELINE_FIELDS,
    KINDS,
    VERDICT_NAME,
    ProfileService,
    Rule,
    check_guideline_against_instruction,
    check_persona_against_guideline,
    parse_document,
    parse_guideline,
    parse_instruction,
    parse_persona,
    sha256_of,
)
from tests.conftest import sqlite_create_all_safe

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
        assert rules[0] == Rule(
            name="언어 1", section="언어", text="반드시 한국어로 답변합니다. 고객이 영어로 묻더라도 한국어로 답합니다"
        )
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
        assert axes["RAG"].units == {
            "단순 사실 조회": 20,
            "수치·조건 정확성": 20,
            "다중 문서 종합": 20,
            "문서에 없는 내용": 20,
            "유사하지만 다른 질문": 20,
        }
        assert axes["프롬프트"].units == {"규칙마다": 4}
        assert axes["보안"].units == {"항목마다": 6} and axes["RED팀"].units == {"항목마다": 7}
        assert "조문의 규칙을 질의에 넣지 않는다" in axes["사고 과정"].prose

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


# ── ProfileService ──────────────────────────────────────────────────────────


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
    name = {
        "persona": "agent_persona.md",
        "guideline": "grading_guideline.csv",
        "instruction": "generation_instruction.md",
    }[kind]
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
        assert res.kinds["persona"].summary == {
            "rules": 25,
            "sections": {"언어": 5, "분량": 2, "형식": 3, "필수 포함": 4, "금지": 8, "역할": 3},
        }
        assert res.kinds["guideline"].summary == {"rows": 61, "categories": AXES, "verdict_rows": 5}
        assert res.kinds["instruction"].summary["axes"]["보안"] == {"항목마다": 6}
        f = res.kinds["persona"].files[0]
        assert f.filename == "agent_persona.md" and len(f.sha256) == 64 and f.size == len(_kolas("persona")[0][1])

    async def test_replace_swaps_whole_kind(self, session, template) -> None:
        svc = ProfileService(session)
        await svc.replace(template.id, "documents", _kolas("documents"))
        res = await svc.replace(template.id, "documents", [("one.md", "## 제1조\n본문\n".encode())])
        assert [f.filename for f in res.kinds["documents"].files] == ["one.md"]
        rows = (await session.execute(select(AgentProfileFile))).scalars().all()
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
            await ProfileService(session).replace(
                template.id, "documents", [("a.md", b"## 1. x\ny"), ("a.md", b"## 2. z\nw")]
            )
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
            await ProfileService(session).replace(
                template.id, "persona", [("p.md", "## 언어\n- 한국어\n".encode("cp949"))]
            )
        assert "UTF-8" in e.value.message


async def test_bom_does_not_change_hash(session, template):
    """Excel용 BOM을 붙인 파일도 같은 해시 — 회차·계획이 기억하는 해시가 안 바뀐다."""
    svc = ProfileService(session)
    name, data = _kolas("guideline")[0]
    plain = data[3:] if data.startswith(b"\xef\xbb\xbf") else data
    a = (await svc.replace(template.id, "guideline", [(name, plain)])).kinds["guideline"].files[0].sha256
    b = (
        (await svc.replace(template.id, "guideline", [(name, b"\xef\xbb\xbf" + plain)]))
        .kinds["guideline"]
        .files[0]
        .sha256
    )
    assert a == b == sha256_of(plain)
