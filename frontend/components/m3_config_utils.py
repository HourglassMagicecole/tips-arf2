"""M3 최적화 페이지의 session_state 변환 유틸리티."""

from __future__ import annotations

from typing import Any

_RETRIEVAL_RECOMMENDATION_METRICS = ("context_precision", "context_recall", "context_f1", "ndcg")
_GENERATION_RECOMMENDATION_METRICS = ("answer_relevancy", "faithfulness")


def normalize_node_selections(raw: Any) -> dict[str, dict[str, list[dict[str, Any]]]]:
    """여러 형태의 node selection 데이터를 UI 내부 표준 구조로 정규화한다."""
    normalized: dict[str, dict[str, list[dict[str, Any]]]] = {}

    if isinstance(raw, dict):
        items = raw.items()
    elif isinstance(raw, list):
        items = ((item.get("node_type", ""), item) for item in raw if isinstance(item, dict))
    else:
        return normalized

    for node_type, value in items:
        if not node_type:
            continue

        modules: list[dict[str, Any]] = []
        if isinstance(value, dict):
            if isinstance(value.get("modules"), list):
                for module in value["modules"]:
                    if not isinstance(module, dict):
                        continue
                    module_type = str(module.get("module_type", "")).strip()
                    if not module_type:
                        continue
                    modules.append(
                        {
                            "module_type": module_type,
                            "parameters": dict(module.get("parameters", {})),
                        }
                    )
            else:
                module_type = str(value.get("module_type", "")).strip()
                if module_type:
                    modules.append(
                        {
                            "module_type": module_type,
                            "parameters": dict(value.get("parameters", {})),
                        }
                    )

        if modules:
            normalized[node_type] = {"modules": modules}

    return normalized


def serialize_node_selections(node_selections: Any) -> list[dict[str, Any]]:
    """UI 내부 node selection dict를 API 요청용 list 구조로 직렬화한다."""
    normalized = normalize_node_selections(node_selections)
    return [
        {
            "node_type": node_type,
            "modules": [
                {
                    "module_type": module["module_type"],
                    "parameters": dict(module.get("parameters", {})),
                }
                for module in selection["modules"]
            ],
        }
        for node_type, selection in normalized.items()
        if selection["modules"]
    ]


def build_node_widget_state_updates(node_selections: Any) -> dict[str, Any]:
    """불러온 설정을 Streamlit widget key들에 반영하기 위한 업데이트 dict를 만든다."""
    updates: dict[str, Any] = {}
    normalized = normalize_node_selections(node_selections)

    for node_type, selection in normalized.items():
        updates[f"m3_node_{node_type}_include"] = True
        updates[f"m3_node_{node_type}_modules"] = [module["module_type"] for module in selection["modules"]]
        for module in selection["modules"]:
            module_type = module["module_type"]
            for param_name, value in module.get("parameters", {}).items():
                updates[f"m3_param_{node_type}_{module_type}_{param_name}"] = value

    return updates


def build_candidate_summary_rows(node_selections: Any) -> list[dict[str, Any]]:
    """선택된 노드별 후보 수와 모듈 목록을 화면 표시용으로 요약한다."""
    normalized = normalize_node_selections(node_selections)
    rows: list[dict[str, Any]] = []

    for node_type, selection in normalized.items():
        modules = selection.get("modules", [])
        if not modules:
            continue

        module_types = [str(module.get("module_type", "")) for module in modules if module.get("module_type")]
        rows.append(
            {
                "node_type": node_type,
                "candidate_count": len(module_types),
                "module_types": ", ".join(module_types),
            }
        )

    return rows


def build_auto_recommendation_rows(
    aggregate_metrics: dict[str, Any] | None,
    *,
    threshold: float = 0.7,
) -> list[dict[str, Any]]:
    """M2 aggregate_metrics를 바탕으로 화면 표시용 자동 추천 대상을 만든다."""
    if not isinstance(aggregate_metrics, dict) or not aggregate_metrics:
        return []

    rows: list[dict[str, Any]] = []

    retrieval_hits = [
        f"{metric_name}={score:.2f}"
        for metric_name in _RETRIEVAL_RECOMMENDATION_METRICS
        if isinstance((score := aggregate_metrics.get(metric_name)), (int, float)) and score < threshold
    ]
    if retrieval_hits:
        rows.append(
            {
                "focus_area": "retrieval",
                "recommended_nodes": ["retrieval"],
                "trigger_metrics": ", ".join(retrieval_hits),
                "source": f"M2 aggregate_metrics (< {threshold:.2f})",
            }
        )

    generation_hits = [
        f"{metric_name}={score:.2f}"
        for metric_name in _GENERATION_RECOMMENDATION_METRICS
        if isinstance((score := aggregate_metrics.get(metric_name)), (int, float)) and score < threshold
    ]
    if generation_hits:
        rows.append(
            {
                "focus_area": "generation",
                "recommended_nodes": ["prompt_maker", "generator"],
                "trigger_metrics": ", ".join(generation_hits),
                "source": f"M2 aggregate_metrics (< {threshold:.2f})",
            }
        )

    return rows


def parse_search_candidates(raw: str, fixed_value: Any) -> list[Any]:
    """쉼표 구분 문자열을 탐색 후보 리스트로 파싱한다."""
    candidate_tokens = [token.strip() for token in str(raw).split(",") if token.strip()]
    if not candidate_tokens:
        return []

    sample_value = fixed_value[0] if isinstance(fixed_value, list) and fixed_value else fixed_value
    parsed_values: list[Any] = []
    for token in candidate_tokens:
        if isinstance(sample_value, bool):
            parsed_values.append(token.lower() in {"true", "1", "yes", "y"})
        elif isinstance(sample_value, int) and not isinstance(sample_value, bool):
            parsed_values.append(int(float(token)))
        elif isinstance(sample_value, float):
            parsed_values.append(float(token))
        else:
            parsed_values.append(token)
    return parsed_values


def resolve_parameter_input(fixed_value: Any, candidate_input: str) -> Any:
    """고정값과 탐색 후보 입력을 하나의 파라미터 값으로 정리한다."""
    candidates = parse_search_candidates(candidate_input, fixed_value)
    return candidates if candidates else fixed_value


def format_parameter_value(value: Any) -> str:
    """파라미터 값을 화면 표시용 문자열로 변환한다."""
    if isinstance(value, list):
        return ", ".join(str(item) for item in value)
    return str(value)


def split_metric_scores(
    metric_scores: dict[str, float],
    objective_metric_names: list[str] | None,
) -> tuple[dict[str, float], dict[str, float]]:
    """Trial 메트릭을 최종 평가용/참고용으로 분리한다."""
    if not metric_scores:
        return {}, {}

    objective_metric_set = set(objective_metric_names or [])
    objective_scores: dict[str, float] = {}
    reference_scores: dict[str, float] = {}

    for metric_name, score in metric_scores.items():
        if metric_name in objective_metric_set:
            objective_scores[metric_name] = score
        else:
            reference_scores[metric_name] = score

    return objective_scores, reference_scores


def format_metric_scores(metric_scores: dict[str, float]) -> str:
    """메트릭 dict를 화면 표시용 문자열로 변환한다."""
    if not metric_scores:
        return "-"
    return ", ".join(f"{metric_name}={score:.4f}" for metric_name, score in sorted(metric_scores.items()))


def get_pipeline_contract_warning(node_selections: Any) -> str | None:
    """현재 선택이 실행 계약을 위반하면 사용자용 경고 문구를 반환한다."""
    normalized = normalize_node_selections(node_selections)
    active_node_types = set(normalized)

    if "generator" in active_node_types and "prompt_maker" not in active_node_types:
        return "generator를 사용하려면 prompt_maker 노드를 함께 선택해주세요."

    retrieval_modules = {
        str(module.get("module_type", "")).strip()
        for module in normalized.get("retrieval", {}).get("modules", [])
        if module.get("module_type")
    }
    hybrid_modules = retrieval_modules & {"hybrid_rrf", "hybrid_cc"}
    if hybrid_modules and not {"bm25", "vectordb"}.issubset(retrieval_modules):
        hybrid_label = ", ".join(sorted(hybrid_modules))
        return f"{hybrid_label}를 사용하려면 retrieval 노드에서 bm25와 vectordb를 함께 선택해주세요."

    post_retrieve_node_types = sorted(
        active_node_types & {"passage_augmenter", "passage_reranker", "passage_filter", "passage_compressor"}
    )
    if post_retrieve_node_types and not hybrid_modules:
        return (
            f"{', '.join(post_retrieve_node_types)} 노드를 사용하려면 "
            "retrieval 노드에 hybrid_rrf 또는 hybrid_cc를 포함해주세요."
        )

    return None
