"""RAG 판 탐색 계획 제안기 — M2 실패를 갈래로 갈라 8노드 후보를 채운다 (PLAN §14).

LLM 트랙 제안기(variant_suggester)와 같은 틀이되 손잡이가 다르다: 지시 문구 대신
파이프라인 노드별 모듈·파라미터 후보를 낸다.
    1. 검색 누락 갈래는 규칙(retrieval_miss.classify_retrieval)이 먼저 가른다 — 호출자가 `retrieval` 키로 붙인다.
    2. 나머지 실패 + "고를 수 있는 표"(레지스트리에서 is_available인 모듈만, 로컬 모델 내려받는 것 제외)를
       LLM(채점기 모델)에 넘겨 원인 갈래와 노드별 후보(모듈·파라미터 값 목록·근거 세기)를 받는다.
    3. 규칙이 표에 없는 이름을 버리고, 기본값을 채우고, 기준 구성(vectordb top_k 5·fstring·openai_llm 운영 모델)을
       보장하고, 조합 수를 세어 100을 넘으면 근거 약한 후보부터 뺀다. 모자라면 안내만 (2026-09-03 사용자 결정).

조합 세는 규칙 = 서버 전개(service._build_combination_requests) 기준: 파라미터 값 목록은 `expand_parameter_grid`가
값마다 모듈 항목 하나로 펴서 전부 KOLAS 채점기가 판정한다 (AutoRAG 노드 내 자체 지표 선택에 맡기지 않는다 —
2026-09-03 사용자 결정). 조합 수 = Π_노드 Σ_후보 Π_파라미터 값 개수.

사용 규칙:
    - 외부 라이브러리 직접 import 금지 (LLM 호출은 llm_call로 주입, 레지스트리 표는 candidate_table로 주입)
    - 모든 예외는 OptimizationError
    - modules/m2/ import 절대 금지
"""

from __future__ import annotations

import json
from collections.abc import Callable
from itertools import product

from core.exceptions import OptimizationError
from modules.m3.retrieval_miss import RETRIEVAL_MISSING
from modules.m3.schemas import ModuleSelection, NodeSelection, PipelineConfigRequest
from modules.m3.variant_suggester import TARGET_COMBOS, _first_json

_LLM_CAUSES = ("instruction", "format", "reasoning")
# 갈래 → (RAG 노드 손잡이, 근거 세기). 형식 갈래도 프롬프트 틀로 다룬다 (RAG 판에는 verbosity가 없다)
_BRANCH_KNOBS: dict[str, tuple[str, str]] = {
    "retrieval_miss": ("retrieval", "strong"),
    "instruction": ("prompt_maker", "strong"),
    "format": ("prompt_maker", "medium"),
    "reasoning": ("generator", "weak"),
}
_STRENGTHS = ("strong", "medium", "weak")
_STRENGTH_RANK = {"strong": 2, "medium": 1, "weak": 0, "baseline": -1}  # baseline은 LLM 세기를 덮지 않는다
# is_available이어도 표에서 빼는 모듈 (2026-09-03 사용자 결정: 키 있고 가벼운 것만)
#   flashrank_reranker: 로컬 모델 내려받음 — 조합당 74초 기준을 크게 늘린다
#   llama_index_llm: gpt-5.6 계열 토큰 표 등록(autorag_adapter)이 openai_llm 경로에만 검증됨 (PLAN §12 전제 7)
#   chat_fstring: 프롬프트를 [{role, content}] 목록으로 받아야 자리표시가 채워진다 — 레지스트리 기본값(문자열)이면
#                 {query}가 글자 그대로 남아 0/100 (2026-09-03 판 a4c78710 실측)
#   rankgpt·refine·tree_summarize: 조합당 +40초(2026-09-03 실측)라 기준 138초에 얹으면 3분(조합당 속도 목표)에 걸린다.
#                 통과율도 안 올랐다(rankgpt 87·refine 81 vs 기준 91). 폼에서 직접 고르는 건 가능(배지로 경고)
EXCLUDED_MODULES: set[tuple[str, str]] = {
    ("passage_reranker", "flashrank_reranker"),
    ("generator", "llama_index_llm"),
    ("prompt_maker", "chat_fstring"),
    ("passage_reranker", "rankgpt"),
    ("passage_compressor", "refine"),
    ("passage_compressor", "tree_summarize"),
}
# 생성 모델 후보 (LLM 트랙 화면과 같은 결정, 2026-09-03): 5.6-sol은 재검토 추천기와 같은 모델, 5.5는 정책 거부, 5.2는 느림
GENERATOR_MODELS = ("gpt-5.6-luna", "gpt-5.4-mini")
_ALLOWED_VALUES: dict[tuple[str, str, str], tuple] = {("generator", "openai_llm", "llm"): GENERATOR_MODELS}
# 손잡이가 아닌 파라미터 — 기본값 하나로 고정. prompt 글은 화면 값을 쓰고(2026-09-03), batch는 동시성이라 품질과 무관
_FIXED_PARAMS = {"prompt", "batch"}
# 기준 구성 번역본 (PLAN §12): 항상 후보에 남겨 같은 날 기준선이 된다. prompt 글은 손대지 않는다(화면 값 그대로)
BASELINE: dict[str, tuple[str, dict]] = {
    "retrieval": ("vectordb", {"top_k": 5}),
    "prompt_maker": ("fstring", {}),
    "generator": ("openai_llm", {}),  # llm은 baseline_model로 채운다
}


def baseline_combo(template: PipelineConfigRequest, baseline_model: str) -> PipelineConfigRequest:
    """기준 구성 조합 하나(BASELINE + 레지스트리 기본값, generator는 운영 모델) — RAG 판의 기본 반복용."""
    from modules.m3.pipeline_registry import PipelineNodeRegistry

    nodes = []
    for node_type, (module_type, overrides) in BASELINE.items():
        params = dict(PipelineNodeRegistry.get_module_info(node_type, module_type).default_parameters)
        params.update(overrides)
        if node_type == "generator":
            params["llm"] = baseline_model
        nodes.append(
            NodeSelection(node_type=node_type, modules=[ModuleSelection(module_type=module_type, parameters=params)])
        )
    return template.model_copy(update={"nodes": nodes})


SECONDS_PER_COMBO = 74.3  # PLAN §12 실측 (100건 기준)
# generator 밖에서 LLM을 부르는 모듈 — 조합당 더 드는 시간(초). 2026-09-03 실측(100건 · hybrid k5 · fstring · luna,
# 기준 138초 대비, 판 1개씩): query_decompose +4, rankgpt +40, refine +38. hyde·multi_query는 query_decompose와,
# tree_summarize는 refine과 호출 패턴이 같아 같은 값을 둔다(미실측). 근거가 weak면 규칙이 뺀다
SLOW_MODULE_SECONDS: dict[tuple[str, str], int] = {
    ("query_expansion", "query_decompose"): 10,
    ("query_expansion", "hyde"): 10,
    ("query_expansion", "multi_query_expansion"): 10,
    ("passage_reranker", "rankgpt"): 40,
    ("passage_compressor", "refine"): 40,
    ("passage_compressor", "tree_summarize"): 40,
}
_HYBRID = {"hybrid_rrf", "hybrid_cc"}
_MIDDLE_NODES = {"passage_augmenter", "passage_reranker", "passage_filter", "passage_compressor"}

SUGGESTION_SYSTEM_PROMPT = (
    "당신은 RAG 파이프라인으로 답하는 AI 상담원의 평가 실패를 분석하는 전문가다. 아래 실패들은 모두 근거 조문을 "
    "검색으로 받았거나 조문 참조가 없는 건이다 — 검색 누락은 이미 걸러졌고 그 건수는 따로 알려 준다.\n"
    "규칙:\n"
    "1. 실패마다 원인을 하나로 가른다: instruction(조문을 받고도 잘못 적용·유보 — 프롬프트 틀로 고칠 수 있음), "
    "format(분량·형식), reasoning(추론 깊이 — 생성 모델).\n"
    "2. 주어진 '고를 수 있는 표'의 노드·모듈·파라미터 이름만 써서 8노드 각각의 후보를 낸다. 후보 하나 = 모듈 하나 + "
    "파라미터별 시험할 값 목록. 표에 없는 이름은 버려진다. 파라미터 값은 표의 기본값을 포함해 2~4개로 촘촘히 낸다. "
    "노드를 탐색하지 않을 거면 그 노드는 아예 적지 않는다 — pass_* 모듈은 표에 없고 내면 버려진다. "
    "prompt_maker의 prompt 글과 generator의 batch는 손잡이가 아니다(고정된다) — 모듈·모델만 고른다.\n"
    "표에 '느림: LLM 호출'이 붙은 모듈은 조합마다 시간·비용이 더 든다 — 실패가 직접 가리킬 때(strong·medium)만 낸다.\n"
    "3. 후보마다 근거 세기를 붙인다: strong(실패 여러 건이 직접 가리킴), medium(한두 건), weak(짐작). "
    "근거가 된 실패 시나리오 ID를 전부 적는다. 검색 누락 건수가 많으면 retrieval 후보(모듈·top_k)가 strong이다.\n"
    "4. 목표 조합 수는 100이다. 조합 수 = 노드별 (후보마다 파라미터 값 개수의 곱을 더한 값)을 노드끼리 곱한 것. "
    "넘치면 규칙이 weak부터 뺀다.\n"
    '5. 출력은 JSON 객체만: {"causes": [{"scenario_id": ID, "cause": "instruction|format|reasoning", "note": 한 문장}], '
    '"nodes": [{"node_type": 노드, "candidates": [{"module_type": 모듈, "parameters": {이름: [값, ...]}, '
    '"strength": "strong|medium|weak", "based_on": [시나리오 ID], "rationale": 한 문장}]}]}'
)


def candidate_table(registry_nodes: dict[str, list]) -> dict[str, dict[str, dict]]:
    """레지스트리 응답(nodes: 노드 → ModuleInfo 목록)에서 고를 수 있는 표를 만든다: 노드 → 모듈 → 기본 파라미터."""
    table: dict[str, dict[str, dict]] = {}
    for node_type, modules in registry_nodes.items():
        picked = {}
        for m in modules:
            info = m if isinstance(m, dict) else m.model_dump()
            module_type = info["module_type"]
            # pass_*는 "노드 없음"과 같은 파이프라인 — 후보로 내면 중간 노드 취급돼 retrieval에 hybrid를 강제할 뿐이다
            if not info.get("is_available", True) or (node_type, module_type) in EXCLUDED_MODULES:
                continue
            if module_type.startswith("pass_"):
                continue
            picked[info["module_type"]] = dict(info.get("default_parameters") or {})
        if picked:
            table[node_type] = picked
    return table


def build_rag_prompt(
    category: str, failures: list[dict], table: dict[str, dict[str, dict]], *, missing_count: int = 0
) -> str:
    """실패 건 + 고를 수 있는 표를 LLM 입력으로 편다."""
    lines = [f"평가 축: {category}", f"검색 누락(규칙 판별) {missing_count}건은 제외됨", f"실패 {len(failures)}건:", ""]
    for f in failures:
        lines.append(f"### {f['scenario_id']}")
        lines.append(f"질의: {f.get('query', '')}")
        lines.append(f"판정 기준: {f.get('criteria', '')}")
        if f.get("evidence"):
            lines.append(f"근거 조문: {f['evidence']}")
        if f.get("retrieved_contexts"):
            lines.append("받은 청크:")
            lines.extend(f"- {chunk}" for chunk in f["retrieved_contexts"])
        lines.append(f"응답: {f.get('answer', '')}")
        if f.get("reason"):
            lines.append(f"채점 이유: {f['reason']}")
        lines.append("")
    lines.append("고를 수 있는 표 (노드 → 모듈: 기본 파라미터):")
    for node_type, modules in table.items():
        lines.append(f"- {node_type}")
        for module_type, params in modules.items():
            slow = SLOW_MODULE_SECONDS.get((node_type, module_type))
            tag = f"  (느림: LLM 호출, 조합당 +{slow}초)" if slow else ""
            lines.append(f"  - {module_type}: {json.dumps(params, ensure_ascii=False)}{tag}")
    for (node_type, module_type, key), allowed in _ALLOWED_VALUES.items():
        lines.append(f"{node_type}.{module_type}.{key} 허용값: {', '.join(allowed)}")
    lines.append("")
    lines.append("각 실패의 cause와 노드별 후보를 위 JSON 객체 형식으로 내라.")
    return "\n".join(lines)


def parse_rag_response(text: str) -> dict:
    """본문의 첫 JSON을 {"causes": [...], "nodes": [...]}로 정규화·검증한다. 파라미터 값은 목록으로 통일."""
    value = _first_json(text)
    fail = OptimizationError(
        message="제안 응답에서 올바른 JSON(causes·nodes)을 찾지 못했습니다",
        error_code="KOLAS_RAG_SUGGEST_PARSE_FAILED",
        details={"text_head": text[:200]},
    )
    if not isinstance(value, dict):
        raise fail
    causes = value.get("causes") or []
    nodes = value.get("nodes") or []
    if not all(isinstance(c, dict) and c.get("scenario_id") and c.get("cause") in _LLM_CAUSES for c in causes):
        raise fail
    out_nodes = []
    for node in nodes:
        if not isinstance(node, dict) or not node.get("node_type"):
            raise fail
        cands = []
        for c in node.get("candidates") or []:
            if not isinstance(c, dict) or not c.get("module_type") or c.get("strength") not in _STRENGTHS:
                raise fail
            params = c.get("parameters") or {}
            if not isinstance(params, dict):
                raise fail
            cands.append(
                {
                    "module_type": c["module_type"],
                    "parameters": {k: list(v) if isinstance(v, list) else [v] for k, v in params.items()},
                    "strength": c["strength"],
                    "based_on": list(c.get("based_on") or []),
                    "rationale": str(c.get("rationale") or ""),
                }
            )
        out_nodes.append({"node_type": node["node_type"], "candidates": cands})
    return {
        "causes": [
            {"scenario_id": c["scenario_id"], "cause": c["cause"], "note": str(c.get("note") or "")} for c in causes
        ],
        "nodes": out_nodes,
    }


def _candidate_size(c: dict) -> int:
    size = 1
    for values in c["parameters"].values():
        size *= max(len(values), 1)
    return size


def count_combos(nodes: list[dict]) -> int:
    """서버 전개와 같은 셈: 중간 노드가 있으면 retrieval은 hybrid 후보만 센다(없으면 1 — 빌더가 hybrid를 주입)."""
    has_middle = any(n["node_type"] in _MIDDLE_NODES and n["candidates"] for n in nodes)
    total = 1
    for node in nodes:
        cands = node["candidates"]
        if node["node_type"] == "retrieval" and has_middle:
            cands = [c for c in cands if c["module_type"] in _HYBRID]
            if not cands:
                continue
        if not cands:
            continue
        total *= sum(_candidate_size(c) for c in cands)
    return total


def _merge_into(node_cands: list[dict], cand: dict) -> None:
    """같은 모듈이 이미 있으면 값을 합친다(순서 보존·중복 제거), 세기는 더 강한 쪽."""
    for existing in node_cands:
        if existing["module_type"] != cand["module_type"]:
            continue
        for k, values in cand["parameters"].items():
            merged = list(existing["parameters"].get(k, []))
            merged.extend(v for v in values if v not in merged)
            existing["parameters"][k] = merged
        if _STRENGTH_RANK[cand["strength"]] > _STRENGTH_RANK[existing["strength"]]:
            existing["strength"] = cand["strength"]
        existing["based_on"] = list(dict.fromkeys([*existing["based_on"], *cand["based_on"]]))
        if cand["rationale"] and cand["rationale"] not in existing["rationale"]:
            existing["rationale"] = f"{existing['rationale']} / {cand['rationale']}".strip(" /")
        return
    node_cands.append(cand)


def _fit_to_target(nodes: list[dict], notes: list[str]) -> list[dict]:
    """100 넘침만 처리: weak → medium(같은 세기면 근거 적은 순) 후보를 빼고, 그래도 넘치면 strong 후보의 값 끝을 잘라."""
    deferred: list[dict] = []
    while count_combos(nodes) > TARGET_COMBOS:
        removable = [
            (n, c)
            for n in nodes
            for c in n["candidates"]
            if c["strength"] in ("weak", "medium") and not c.get("_baseline_values")
        ]
        if removable:
            node, cand = min(removable, key=lambda nc: (_STRENGTH_RANK[nc[1]["strength"]], len(nc[1]["based_on"])))
            node["candidates"].remove(cand)
            deferred.append({"node_type": node["node_type"], **cand})
            continue
        trimmable = [(c, k) for n in nodes for c in n["candidates"] for k, v in c["parameters"].items() if len(v) > 1]
        if not trimmable:
            break
        cand, key = max(trimmable, key=lambda ck: len(ck[0]["parameters"][ck[1]]))
        baseline_values = cand.get("_baseline_values", {}).get(key, [])
        values = cand["parameters"][key]
        droppable = [v for v in values if v not in baseline_values]
        if not droppable:
            break
        values.remove(droppable[-1])
        notes.append(f"{cand['module_type']}.{key} 값 {droppable[-1]}을(를) 잘랐다 (조합 수 목표 초과)")
    if deferred:
        notes.append(
            f"후보 {len(deferred)}개를 보류했다 (근거 약한 순) — 폼에서 다시 켤 수 있고 조합 수는 그때 다시 센다"
        )
    return deferred


def _keep_allowed_values(node_type: str, module_type: str, params: dict, notes: list[str]) -> bool:
    """허용값 목록이 있는 파라미터는 그 안의 값만 남긴다. 하나도 안 남으면 False(후보를 버린다 — 기준 구성이 운영 모델을 채운다)."""
    for (nt, mt, key), allowed in _ALLOWED_VALUES.items():
        if (nt, mt) != (node_type, module_type) or key not in params:
            continue
        kept = [v for v in params[key] if v in allowed]
        if len(kept) < len(params[key]):
            notes.append(f"{mt}.{key}에서 허용값 밖({', '.join(map(str, set(params[key]) - set(kept)))})을 뺐다")
        if not kept:
            return False
        params[key] = kept
    return True


def _estimate_seconds(plan_nodes: list[dict], total_combos: int, notes: list[str]) -> float:
    """조합 수 × 실측 기준에, 느린 모듈이 든 조합마다 가중치를 더한다 (그 후보가 든 조합 수 = 전체 × 후보 크기/노드 합)."""
    seconds = total_combos * SECONDS_PER_COMBO
    for node in plan_nodes:
        node_total = sum(_candidate_size(c) for c in node["candidates"]) or 1
        for cand in node["candidates"]:
            extra = SLOW_MODULE_SECONDS.get((node["node_type"], cand["module_type"]))
            if extra:
                share = total_combos * _candidate_size(cand) / node_total
                seconds += share * extra
                notes.append(
                    f"{node['node_type']}/{cand['module_type']}은(는) 느림(LLM 호출) — 조합당 약 +{extra}초(실측)"
                )
    return seconds


def build_rag_plan(
    *,
    missing: list[str],
    causes: list[dict],
    nodes: list[dict],
    table: dict[str, dict[str, dict]],
    baseline_model: str,
) -> dict:
    """갈래표 + 검증·기본값·기준 구성 보장 + 조합 세기 + 100 넘침 처리."""
    branches: list[dict] = []
    if missing:
        branches.append({"cause": "retrieval_miss", "scenario_ids": list(missing), "notes": []})
    for cause in _LLM_CAUSES:
        picked = [c for c in causes if c["cause"] == cause]
        if picked:
            branches.append(
                {
                    "cause": cause,
                    "scenario_ids": [c["scenario_id"] for c in picked],
                    "notes": [c["note"] for c in picked if c["note"]],
                }
            )
    for branch in branches:
        branch["knob"], branch["strength"] = _BRANCH_KNOBS[branch["cause"]]

    notes: list[str] = []
    by_node: dict[str, list[dict]] = {}
    for node in nodes:
        modules = table.get(node["node_type"])
        if modules is None:
            notes.append(f"표에 없는 노드 {node['node_type']}를 버렸다")
            continue
        for cand in node["candidates"]:
            if cand["module_type"].startswith("pass_"):
                continue  # 노드 없음과 같다 — 조용히 버린다
            defaults = modules.get(cand["module_type"])
            if defaults is None:
                notes.append(f"{node['node_type']}에 없는 모듈 {cand['module_type']}을(를) 버렸다")
                continue
            params = {k: list(v) for k, v in cand["parameters"].items() if k in defaults}
            for k, default in defaults.items():
                params.setdefault(k, [default])
            for key in _FIXED_PARAMS & params.keys():
                params[key] = [defaults[key]]
            if _keep_allowed_values(node["node_type"], cand["module_type"], params, notes):
                _merge_into(by_node.setdefault(node["node_type"], []), {**cand, "parameters": params})

    # 기준 구성 보장 — 같은 날 기준선. 기준값은 뒤의 자르기에서도 살아남는다
    for node_type, (module_type, overrides) in BASELINE.items():
        defaults = table.get(node_type, {}).get(module_type)
        if defaults is None:
            notes.append(f"기준 구성 {node_type}/{module_type}이(가) 표에 없어 보장하지 못했다")
            continue
        params = {k: [default] for k, default in defaults.items()}
        params.update({k: [v] for k, v in overrides.items()})
        if node_type == "generator":
            params["llm"] = [baseline_model]
        baseline = {
            "module_type": module_type,
            "parameters": params,
            "strength": "baseline",
            "based_on": [],
            "rationale": "기준 구성 (같은 날 기준선)",
        }
        cands = by_node.setdefault(node_type, [])
        _merge_into(cands, baseline)
        merged = next(c for c in cands if c["module_type"] == module_type)
        merged["_baseline_values"] = {k: list(v) for k, v in params.items()}

    # 검색 후보의 근거는 규칙이 가른 검색 누락 건이다 — LLM은 그 건들을 보지 못했으니 여기서 채운다
    for cand in by_node.get("retrieval", []):
        if not cand["based_on"] and cand["strength"] != "baseline":
            cand["based_on"] = list(missing)

    # 느린 모듈(LLM 호출)은 근거가 weak면 조합 수와 무관하게 뺀다 — 시간·비용만 늘고 실패가 가리키지 않는다
    deferred: list[dict] = []
    for node_type, cands in by_node.items():
        for cand in list(cands):
            if (node_type, cand["module_type"]) in SLOW_MODULE_SECONDS and cand["strength"] == "weak":
                cands.remove(cand)
                deferred.append({"node_type": node_type, **cand})
                notes.append(f"{node_type}/{cand['module_type']}은(는) 느림(LLM 호출)인데 근거가 약해 보류했다")

    plan_nodes = [{"node_type": nt, "candidates": cands} for nt, cands in by_node.items() if cands]
    deferred += _fit_to_target(plan_nodes, notes)
    plan_nodes = [
        n for n in plan_nodes if n["candidates"]
    ]  # 보류로 비어 버린 노드는 뺀다 (화면에서 빈 노드가 켜지지 않게)
    for node in plan_nodes:
        for c in node["candidates"]:
            c.pop("_baseline_values", None)
            for values in c["parameters"].values():
                if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in values):
                    values.sort()
    for d in deferred:
        d.pop("_baseline_values", None)

    estimated = count_combos(plan_nodes)
    estimated_seconds = _estimate_seconds(plan_nodes, estimated, notes)
    notes.insert(0, f"예상 조합 수 {estimated} (목표 {TARGET_COMBOS}) · 예상 소요 약 {estimated_seconds / 60:.0f}분")
    if estimated < TARGET_COMBOS:
        notes.append("목표에 못 미치면 근거가 강한 노드부터 값을 촘촘히 한다 (예: retrieval top_k에 6·12 추가)")
    if any(n["node_type"] in _MIDDLE_NODES for n in plan_nodes):
        notes.append(
            "중간 노드(증강·재정렬·필터·압축)가 있으면 retrieval은 hybrid 후보만 조합이 된다 (빌더 규칙) — "
            "기준 구성(vectordb 단독)은 이 판에 못 들어가니, 같은 날 기준선이 필요하면 중간 노드를 끄고 돌린다"
        )
    return {
        "branches": branches,
        "nodes": plan_nodes,
        "deferred": deferred,
        "estimated_combo_count": estimated,
        "estimated_seconds": estimated_seconds,
        "notes": notes,
    }


def suggest_rag_plan(
    category: str,
    failures: list[dict],
    *,
    table: dict[str, dict[str, dict]],
    llm_call: Callable[[str, str], str],
    baseline_model: str,
) -> dict:
    """실패 건(각각 `retrieval` 판별 결과 포함)으로 RAG 탐색 계획을 만든다. llm_call(system, user) -> text 주입."""
    if not failures:
        raise OptimizationError(
            message="제안의 근거가 될 실패 건이 없습니다",
            error_code="KOLAS_SUGGEST_NO_FAILURES",
            details={"category": category},
        )
    missing = [f["scenario_id"] for f in failures if f.get("retrieval") == RETRIEVAL_MISSING]
    to_llm = [f for f in failures if f.get("retrieval") != RETRIEVAL_MISSING]
    parsed = parse_rag_response(
        llm_call(SUGGESTION_SYSTEM_PROMPT, build_rag_prompt(category, to_llm, table, missing_count=len(missing)))
    )
    return build_rag_plan(
        missing=missing, causes=parsed["causes"], nodes=parsed["nodes"], table=table, baseline_model=baseline_model
    )


def expand_parameter_grid(pipeline: PipelineConfigRequest) -> PipelineConfigRequest:
    """파라미터 값 목록을 값마다 모듈 항목 하나로 편다 — 전부 KOLAS 채점기가 판정하게 (RAG 판 시작 시 적용)."""
    nodes = []
    for node in pipeline.nodes:
        modules: list[ModuleSelection] = []
        for m in node.modules:
            keys = list(m.parameters)
            lists = [v if isinstance(v, list) else [v] for v in m.parameters.values()]
            for values in product(*lists) if keys else [()]:
                modules.append(
                    ModuleSelection(module_type=m.module_type, parameters=dict(zip(keys, values, strict=True)))
                )
        nodes.append(NodeSelection(node_type=node.node_type, modules=modules))
    return pipeline.model_copy(update={"nodes": nodes})
