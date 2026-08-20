"""KOLAS 증적 리포트 생성.

DB를 모른다. MeasurementReport를 받아 문자열을 돌려주는 순수 함수만 있다.

산출물이 둘인 이유는 용도가 다르기 때문이다.

    CSV       원자료. 심사관이 엑셀에서 직접 뺄셈·합계로 검산한다
    Markdown  제출 문서. 사람이 읽는 성적서

하나로 합치면 500행이 문서에 박혀 읽을 수 없고, 나누면 각자 제 역할을 한다.

**값을 지어내지 않는다.** 산출할 수 없는 지표는 0이 아니라 "산출 불가"로 적는다.
0으로 적으면 "미판정을 pass로 친 0"과 구분되지 않는다.
"""

from __future__ import annotations

import csv
import io

from modules.m2.kolas_schemas import (
    KOLAS_LOSS_TARGET,
    KOLAS_SPEED_TARGET_MS,
    MeasurementReport,
)

# 엑셀은 BOM이 없으면 UTF-8 CSV의 한글을 깨뜨린다. 증적을 열었을 때 글자가 깨져
# 있으면 그 자체로 지적사항이 된다.
UTF8_BOM = "﻿"

CSV_HEADER = [
    "scenario_id",
    "category",
    "sub_category",
    "query",
    "source_document",
    "source_locator",
    "agent_response",
    "expert_verdict",
    "system_verdict",
    "match",
    "started_at",
    "ended_at",
    "total_ms",
    "llm_api_ms",
    "provider_ms",
    "framework_ms",
]

_UNAVAILABLE = "산출 불가"


def _cell(value: object) -> str:
    """None은 빈 칸으로 둔다. 0으로 바꾸면 측정값 0과 구분되지 않는다."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    return str(value)


def build_csv(report: MeasurementReport, *, with_bom: bool = True) -> str:
    """원자료 CSV. 1행 = 시나리오 1건.

    심사관은 이 표로 다음을 직접 계산할 수 있다.

        검산 1  ended_at - started_at = total_ms
        검산 2  total_ms - llm_api_ms - provider_ms = framework_ms
        검산 4  (framework_ms 합 + 실행 오버헤드) / 건수 < 300ms
    """
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(CSV_HEADER)

    for row in report.rows:
        writer.writerow(
            [
                _cell(row.scenario_id),
                _cell(row.category),
                _cell(row.sub_category),
                _cell(row.query),
                _cell(row.source_document),
                _cell(row.source_locator),
                _cell(row.agent_response),
                _cell(row.expert_verdict),
                _cell(row.system_verdict),
                _cell(row.match),
                _cell(row.started_at),
                _cell(row.ended_at),
                _cell(row.total_ms),
                _cell(row.llm_api_ms),
                _cell(row.provider_ms),
                _cell(row.framework_ms),
            ]
        )

    text = buffer.getvalue()
    return f"{UTF8_BOM}{text}" if with_bom else text


def build_markdown(report: MeasurementReport) -> str:
    """제출용 요약 리포트.

    건별 표는 넣지 않는다. 500행이 들어가면 읽을 수 없고, 원자료는 CSV가 맡는다.
    """
    lines: list[str] = []

    lines.append(f"# KOLAS 인증 측정 결과 — {report.dataset_name} {report.dataset_version}")
    lines.append("")
    lines.append("## 1. 측정 개요")
    lines.append("")
    lines.append("| 항목 | 값 |")
    lines.append("|---|---|")
    lines.append(f"| 측정 식별자 | `{report.measurement_id}` |")
    lines.append(f"| 데이터셋 | {report.dataset_name} {report.dataset_version} |")
    lines.append(f"| 상태 | {report.status} |")
    lines.append(f"| 시작 | {report.started_at or '-'} |")
    lines.append(f"| 종료 | {report.completed_at or '-'} |")
    lines.append(f"| 시나리오 수 | {report.total_scenarios} |")
    lines.append(f"| 전문가 판정 완료 | {report.verdict_completed} / {report.total_scenarios} |")
    lines.append("")

    lines.extend(_conditions_section(report))
    lines.extend(_accuracy_section(report))
    lines.extend(_speed_section(report))
    lines.extend(_verification_section(report))

    return "\n".join(lines) + "\n"


def _conditions_section(report: MeasurementReport) -> list[str]:
    """시험 대상의 설정. 결과가 무엇에 대한 값인지 밝힌다.

    같은 데이터셋으로 다시 측정하더라도 대상의 모델·검색 조건이 다르면 다른 시스템을
    시험한 것이다. 이 절이 없으면 심사관이 그것을 구분할 수 없다.
    """
    lines = ["## 1.1 시험 대상 설정", ""]
    conditions = report.conditions

    if not conditions:
        lines.append(
            f"**{_UNAVAILABLE}** — 측정 당시 시험 대상의 설정이 기록되지 않았다. "
            "설정이 없으면 이 결과가 어떤 대상에 대한 것인지 확인할 수 없다."
        )
        lines.append("")
        return lines

    agent = conditions.get("agent") or {}
    caller = conditions.get("caller") or {}
    documents = conditions.get("documents") or {}
    grader = conditions.get("grader") or {}

    lines.append("| 항목 | 값 |")
    lines.append("|---|---|")
    for label, value in (
        ("시험 대상", agent.get("base_url")),
        ("응답 생성 모델", agent.get("model")),
        ("임베딩 모델", agent.get("embedding_model")),
        ("검색 문서 수 (top_k)", agent.get("top_k")),
        ("근거 문서 수", agent.get("document_count")),
        ("청크 수", agent.get("chunk_count")),
        ("청크 크기 / 겹침", _chunking(agent)),
        ("근거 문서 경로", ", ".join(documents.get("s3_paths") or []) or None),
        ("호출자 식별자", caller.get("user_id")),
        ("호출자 역할", caller.get("role")),
        ("기본 방어 강도", agent.get("security_mode")),
        ("채점 모델", grader.get("provider")),
    ):
        lines.append(f"| {label} | {value if value not in (None, '') else '-'} |")
    lines.append("")
    lines.append(
        "채점 모델은 측정 설정에 명시하여 고정한다. 채점 모델이 바뀌면 시스템 판정이 "
        "바뀌고 정확도 지표가 함께 바뀌므로, 측정 도구가 의도치 않게 달라지지 않도록 한다."
    )
    lines.append("")
    return lines


def _chunking(agent: dict) -> str | None:
    size, overlap = agent.get("chunk_size"), agent.get("chunk_overlap")
    return f"{size} / {overlap}" if size is not None else None


def _accuracy_section(report: MeasurementReport) -> list[str]:
    lines = ["## 2. 정확도 (Loss)", ""]
    loss = report.loss

    if loss is None:
        lines.append(
            f"**{_UNAVAILABLE}** — 전문가 판정이 "
            f"{report.verdict_completed} / {report.total_scenarios}건이다. "
            "전부 판정되기 전에는 Loss를 산출하지 않는다. 미판정을 통과로 간주하면 "
            "지표가 실제보다 좋게 나오기 때문이다."
        )
        lines.append("")
        return lines

    verdict = "달성" if loss.meets_target else "미달"
    lines.append("| 항목 | 값 |")
    lines.append("|---|---|")
    lines.append(f"| Loss | **{loss.loss_overall:.4f}** |")
    lines.append(f"| 불일치 / 전체 | {loss.mismatched} / {loss.total} |")
    lines.append(f"| 목표 | ≤ {KOLAS_LOSS_TARGET} |")
    lines.append(f"| 판정 | **{verdict}** |")
    lines.append("")
    lines.append("Loss는 전문가 판정과 시스템 판정의 불일치율이다.")
    lines.append("")

    if loss.by_category:
        lines.append("### 평가 축별")
        lines.append("")
        lines.append("| 평가 축 | 건수 | 불일치 | Loss |")
        lines.append("|---|---:|---:|---:|")
        for row in loss.by_category.values():
            lines.append(f"| {row.category} | {row.total} | {row.mismatched} | {row.loss:.4f} |")
        lines.append("")

    return lines


def _speed_section(report: MeasurementReport) -> list[str]:
    lines = ["## 3. 처리 속도", ""]
    speed = report.speed

    if speed is None:
        lines.append(
            f"**{_UNAVAILABLE}** — 채점이 끝나지 않았거나 시간이 기록되지 않은 시나리오가 있다. "
            "빠진 건을 평균에서 제외하면 지표가 실제보다 좋게 나오므로 산출하지 않는다."
        )
        lines.append("")
        return lines

    verdict = "달성" if speed.meets_target else "미달"
    lines.append("| 항목 | 값 |")
    lines.append("|---|---|")
    lines.append(f"| 1건당 평균 처리 시간 | **{speed.average_framework_ms:.2f} ms** |")
    lines.append(f"| 목표 | < {KOLAS_SPEED_TARGET_MS:.0f} ms |")
    lines.append(f"| 판정 | **{verdict}** |")
    lines.append(f"| 측정 건수 | {speed.measured_scenarios} |")
    lines.append(f"| 건별 처리 시간 합 | {speed.total_framework_ms:.2f} ms |")
    lines.append(f"| 실행 오버헤드 | {speed.run_overhead_ms:.2f} ms |")
    lines.append(f"| — 도구 기동 | {report.overhead.startup_ms:.2f} ms |")
    lines.append(f"| — 결과 정리 | {report.overhead.teardown_ms:.2f} ms |")
    lines.append(f"| 머리·꼬리 구간의 LLM 대기 (제외됨) | {report.overhead.llm_api_ms:.2f} ms |")
    lines.append("")
    lines.append("```")
    lines.append("1건당 평균 = (건별 처리 시간 합 + 실행 오버헤드) / 측정 건수")
    lines.append(
        f"          = ({speed.total_framework_ms:.2f} + {speed.run_overhead_ms:.2f}) / " f"{speed.measured_scenarios}"
    )
    lines.append(f"          = {speed.average_framework_ms:.2f} ms")
    lines.append("```")
    lines.append("")
    lines.append(
        "처리 시간은 프레임워크 자체의 처리 시간이다. 외부 LLM API 대기 시간과 응답 반환 "
        "시간은 제외한다. 실행 오버헤드는 측정 도구를 한 번 띄우는 비용으로 시나리오 건수와 "
        "무관하게 실행마다 1회 발생하며, 어느 시나리오에도 속하지 않으므로 건별 행에 배분하지 "
        "않고 평균에만 합산한다. 도구 기동과 결과 정리 시간에서도 외부 LLM 대기 시간은 "
        "동일하게 제외하며, 제외한 값은 위 표에 별도로 기재한다."
    )
    lines.append("")
    return lines


def _verification_section(report: MeasurementReport) -> list[str]:
    """심사관이 무엇을 어떻게 검산할 수 있는지 적는다.

    검산 방법을 우리가 먼저 적어두는 것과, 심사관이 계산이 안 맞는 것을 먼저 발견하는
    것은 다르다. 전자는 설명이고 후자는 해명이 된다.
    """
    return [
        "## 4. 검산 방법",
        "",
        "본 측정값은 첨부한 원자료(CSV)와 서버 로그로 재계산할 수 있다.",
        "",
        "| # | 검산 | 확인 방법 |",
        "|---|---|---|",
        "| 1 | `ended_at − started_at = total_ms` | CSV 각 행 |",
        "| 2 | `total_ms − llm_api_ms − provider_ms = framework_ms` | CSV 각 행 |",
        "| 3 | LLM 호출 구간의 합집합 = `llm_api_ms` | 서버 로그 `kolas_llm_call` |",
        "| 4 | (`framework_ms` 합 + 실행 오버헤드) ÷ 건수 < 300 ms | CSV 합계 + 본 문서 3장 |",
        "| 5 | 실행 전체 시간 = Σ`total_ms` + 도구 기동 + 결과 정리 + 머리·꼬리 LLM 대기 | 서버 로그 `kolas_run_measured` |",
        "",
        "서버 로그는 `logs/app.log`에 남으며 시나리오당 `kolas_scenario_measured` 1줄, "
        "LLM 호출당 `kolas_llm_call` 1줄, 실행당 `kolas_run_measured` 1줄이다. "
        "CSV의 시각과 로그의 시각은 같은 값이다.",
        "",
        "원자료 CSV의 `__kolas_boundary__` 항목은 존재하지 않는다. 이는 채점 도구 내부에서 "
        "마지막 시나리오의 측정 구간을 닫기 위한 표식이며, 채점·정확도·처리 속도 어디에도 "
        "포함되지 않는다.",
        "",
    ]
