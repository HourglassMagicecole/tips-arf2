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
    title: str | None = None
    body: list[str] = []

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
    # 텍스트로 바로 들어와도 BOM(Excel용)을 걷는다 — 서비스 경로는 utf-8-sig로 디코딩하지만 스크립트·테스트는 아니다
    reader = csv.DictReader(io.StringIO(csv_text.lstrip("\ufeff")))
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
            f"페르소나 규칙 '{rule.name}'의 원문이 가이드라인에 없다. "
            "가이드라인 description을 페르소나와 같게 맞춘 뒤 다시 올린다",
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
        return {
            "files": len(texts),
            "sections": sum(len(s) for s, _ in parsed),
            "warnings": [w for _, ws in parsed for w in ws],
        }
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
        stmt = (
            select(AgentProfileFile)
            .where(AgentProfileFile.template_id == template_id)
            .order_by(AgentProfileFile.filename)
        )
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
            raise _reject(
                "같은 이름의 파일이 두 번 있다", kind=kind, duplicates=sorted({n for n in names if names.count(n) > 1})
            )

        texts = [_decode(name, data) for name, data in files]
        _summary(kind, texts)  # 단독 검사 — 걸리면 여기서 올라간다

        # 교차 검사: 이번 파일 + 이미 있는 다른 종류
        existing = await self._rows(template_id)
        current = {r.kind: r.content for r in existing if r.kind in _SINGLE}
        if kind in _SINGLE:
            current[kind] = texts[0]
        if current.get("persona") and current.get("guideline"):
            check_persona_against_guideline(parse_persona(current["persona"]), parse_guideline(current["guideline"]))
        if current.get("guideline") and current.get("instruction"):
            check_guideline_against_instruction(
                parse_guideline(current["guideline"]), parse_instruction(current["instruction"])
            )

        await self._session.execute(
            delete(AgentProfileFile).where(AgentProfileFile.template_id == template_id, AgentProfileFile.kind == kind)
        )
        now = datetime.now(timezone.utc)
        for (name, _data), text in zip(files, texts, strict=True):
            self._session.add(
                AgentProfileFile(
                    template_id=template_id,
                    kind=kind,
                    filename=name,
                    # 해시는 읽어 들인 텍스트 기준 — Excel용 BOM을 붙여도 같은 파일로 본다(회차·계획의 해시 고정에 영향 없음)
                    sha256=sha256_of(text.encode("utf-8")),
                    content=text,
                    created_at=now,
                    updated_at=now,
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
                files=[
                    ProfileFileItem(filename=r.filename, sha256=r.sha256, size=len(r.content.encode("utf-8")))
                    for r in mine
                ],
                summary=_summary(kind, [r.content for r in mine]),
                uploaded_at=max(r.created_at for r in mine),
            )
        return ProfileResponse(
            template_id=template_id, kinds=kinds, complete=all(v is not None for v in kinds.values())
        )
