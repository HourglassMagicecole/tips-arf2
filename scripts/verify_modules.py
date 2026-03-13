#!/usr/bin/env python3
"""M3 모듈 호환성 점검 스크립트.

Worker 컨테이너 내부에서 실행:
  docker compose exec worker python /app/scripts/verify_modules.py \\
      --qa-path /app/autorag/.../qa_data.parquet \\
      --corpus-path /app/autorag/.../corpus_data.parquet

기존 QA/corpus 데이터를 사용하여 각 노드의 모든 모듈을
개별로 테스트하고, AutoRAG v0.3.21 호환성 결과를 리포트한다.

옵션:
  --create-data   최소 테스트 데이터 자동 생성 (기존 데이터 불필요)
  --timeout N     모듈당 타임아웃 초 (기본 300)
  --nodes N1,N2   특정 노드만 테스트 (쉼표 구분)
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time

import pandas as pd
import yaml

# ── 파이프라인 구조 ────────────────────────────────────────────

# AutoRAG v0.3.21 노드 라인 구조:
#   retrieve_node_line: query_expansion → retrieval (lexical/semantic/hybrid)
#   post_retrieve_node_line: passage_augmenter → reranker → filter →
#                            compressor → prompt_maker → generator

RETRIEVE_NODES = {"query_expansion", "retrieval"}
POST_RETRIEVE_ORDER = [
    "passage_augmenter",
    "passage_reranker",
    "passage_filter",
    "passage_compressor",
    "prompt_maker",
    "generator",
]

# retrieval 모듈 → AutoRAG 실제 노드 타입 매핑
RETRIEVAL_MODULE_NODE_MAP = {
    "bm25": "lexical_retrieval",
    "vectordb": "semantic_retrieval",
    "hybrid_rrf": "hybrid_retrieval",
    "hybrid_cc": "hybrid_retrieval",
}
RETRIEVAL_NODE_ORDER = ("lexical_retrieval", "semantic_retrieval", "hybrid_retrieval")

RETRIEVAL_DUMMY_METRICS = ["retrieval_f1"]
GENERATION_DUMMY_METRICS = ["bleu"]

HYBRID_MODULES = {"hybrid_rrf", "hybrid_cc"}


# ── 베이스라인 (정상 동작 확인된 최소 모듈) ────────────────────

# BM25만 사용하면 컬럼명이 _lexical 접미사 → 중간 노드의 drop()이 실패
# hybrid_rrf 경유 시 표준 컬럼명(retrieved_contents 등)으로 출력됨
BASELINE_RETRIEVAL_SIMPLE = [
    {"module_type": "bm25", "top_k": 3},
]
BASELINE_RETRIEVAL_HYBRID = [
    {"module_type": "bm25", "top_k": 3},
    {"module_type": "vectordb", "top_k": 3, "embedding_model": "openai"},
    {"module_type": "hybrid_rrf", "top_k": 3},
]

BASELINE = {
    "query_expansion": {"module_type": "pass_query_expansion"},
    "retrieval": BASELINE_RETRIEVAL_SIMPLE,
    "prompt_maker": {
        "module_type": "fstring",
        "prompt": (
            "Read the passages and answer the query.\n\n" "Query: {query}\n\nPassage: {retrieved_contents}\n\nAnswer: "
        ),
    },
    "generator": {"module_type": "openai_llm", "llm": "gpt-4o-mini", "batch": 1},
}

# 중간 노드(augmenter, reranker, filter, compressor)는
# hybrid_retrieval 경유로 표준 컬럼명이 필요
MIDDLE_NODES = {
    "passage_augmenter",
    "passage_reranker",
    "passage_filter",
    "passage_compressor",
}

# prompt_maker 중 표준 컬럼(retrieved_ids, retrieve_scores)을 직접 참조하는 모듈
PROMPT_MAKER_NEEDS_STANDARD_COLUMNS = {
    "long_context_reorder",  # assert "retrieve_scores" in columns
    "window_replacement",  # previous_result["retrieved_ids"]
}


# ── 테스트 대상 모듈 정의 ──────────────────────────────────────

MODULES_TO_TEST = {
    "query_expansion": [
        {"module_type": "pass_query_expansion"},
        {"module_type": "query_decompose", "llm": "openai", "temperature": 0.7},
        {"module_type": "hyde", "llm": "openai", "max_token": 64},
        {"module_type": "multi_query_expansion", "llm": "openai", "temperature": 0.7},
    ],
    "retrieval": [
        {"module_type": "bm25", "top_k": 3},
        {"module_type": "vectordb", "top_k": 3, "embedding_model": "openai"},
        {"module_type": "hybrid_rrf", "top_k": 3},
        {"module_type": "hybrid_cc", "top_k": 3},
    ],
    "passage_augmenter": [
        {"module_type": "pass_passage_augmenter", "top_k": 3},
        {"module_type": "prev_next_augmenter", "num_prev": 1, "num_next": 1, "top_k": 3},
    ],
    "passage_reranker": [
        {"module_type": "pass_reranker", "top_k": 3},
        {"module_type": "monot5", "top_k": 3},
        {"module_type": "koreranker", "top_k": 3},
        {"module_type": "rankgpt", "llm": "openai", "top_k": 3},
        {"module_type": "colbert_reranker", "top_k": 3},
        {"module_type": "sentence_transformer_reranker", "top_k": 3},
        {"module_type": "flag_embedding_reranker", "top_k": 3},
        {"module_type": "flag_embedding_llm_reranker", "top_k": 3},
        {"module_type": "flashrank_reranker", "top_k": 3},
        {"module_type": "time_reranker", "top_k": 3},
        {"module_type": "upr", "top_k": 3},
        {"module_type": "tart", "top_k": 3},
        {"module_type": "openvino_reranker", "top_k": 3},
        {"module_type": "cohere_reranker", "top_k": 3},
        {"module_type": "jina_reranker", "top_k": 3},
        {"module_type": "voyageai_reranker", "top_k": 3},
        {"module_type": "mixedbreadai_reranker", "top_k": 3},
    ],
    "passage_filter": [
        {"module_type": "pass_passage_filter"},
        {"module_type": "similarity_threshold_cutoff", "threshold": 0.3},
        {"module_type": "similarity_percentile_cutoff", "percentile": 0.5},
        {"module_type": "recency_filter", "threshold": 0.3},
        {"module_type": "threshold_cutoff", "threshold": 0.3},
        {"module_type": "percentile_cutoff", "percentile": 0.5},
    ],
    "passage_compressor": [
        {"module_type": "pass_compressor"},
        {"module_type": "tree_summarize", "llm": "openai", "chat_model": "gpt-4o-mini"},
        {"module_type": "refine", "llm": "openai"},
        {"module_type": "longllmlingua", "model_name": "NousResearch/Llama-2-7b-hf", "target_token": 100},
    ],
    "prompt_maker": [
        {
            "module_type": "fstring",
            "prompt": "Query: {query}\nPassage: {retrieved_contents}\nAnswer: ",
        },
        {
            "module_type": "chat_fstring",
            "prompt": "Query: {query}\nPassage: {retrieved_contents}\nAnswer: ",
        },
        {
            "module_type": "long_context_reorder",
            "prompt": "Query: {query}\nPassage: {retrieved_contents}\nAnswer: ",
        },
        {
            "module_type": "window_replacement",
            "prompt": "Query: {query}\nPassage: {retrieved_contents}\nAnswer: ",
            "window_size": 3,
        },
    ],
    "generator": [
        {"module_type": "openai_llm", "llm": "gpt-4o-mini", "batch": 1},
        {"module_type": "llama_index_llm", "llm": "openai", "model": "gpt-4o-mini"},
        {"module_type": "vllm", "model": "meta-llama/Llama-2-7b-hf"},
        {
            "module_type": "vllm_api",
            "model": "meta-llama/Llama-2-7b-hf",
            "api_base": "http://localhost:8000",
        },
    ],
}


# ── 스킵 조건 ─────────────────────────────────────────────────

REQUIRES_GPU: set[tuple[str, str]] = {
    ("passage_reranker", "monot5"),
    ("passage_reranker", "koreranker"),
    ("passage_reranker", "colbert_reranker"),
    ("passage_reranker", "sentence_transformer_reranker"),
    ("passage_reranker", "flag_embedding_reranker"),
    ("passage_reranker", "flag_embedding_llm_reranker"),
    ("passage_reranker", "upr"),
    ("passage_reranker", "tart"),
    ("passage_reranker", "openvino_reranker"),
    ("passage_compressor", "longllmlingua"),
    ("generator", "vllm"),
    ("generator", "vllm_api"),
}

REQUIRES_API_KEY: dict[tuple[str, str], list[str]] = {
    ("passage_reranker", "cohere_reranker"): ["COHERE_API_KEY", "CO_API_KEY"],
    ("passage_reranker", "jina_reranker"): ["JINAAI_API_KEY"],
    ("passage_reranker", "voyageai_reranker"): ["VOYAGE_API_KEY"],
    ("passage_reranker", "mixedbreadai_reranker"): ["MXBAI_API_KEY"],
}

# recency_filter, time_reranker는 시간 메타데이터가 필요하여 최소 테스트 데이터로 불가
REQUIRES_TIME_METADATA: set[tuple[str, str]] = {
    ("passage_reranker", "time_reranker"),
    ("passage_filter", "recency_filter"),
}


# ── YAML 빌더 ─────────────────────────────────────────────────


def _build_module_dict(module: dict) -> dict:
    """모듈 설정을 AutoRAG YAML 형식 dict로 변환."""
    result = {"module_type": module["module_type"]}
    for k, v in module.items():
        if k != "module_type":
            result[k] = v
    return result


def _build_retrieval_nodes(modules: list[dict], strategy: dict) -> list[dict]:
    """retrieval 모듈 목록을 AutoRAG 세부 노드(lexical/semantic/hybrid)로 분리."""
    grouped: dict[str, list[dict]] = {}
    for m in modules:
        autorag_node = RETRIEVAL_MODULE_NODE_MAP.get(m["module_type"])
        if not autorag_node:
            continue
        grouped.setdefault(autorag_node, []).append(m)

    nodes = []
    for node_type in RETRIEVAL_NODE_ORDER:
        if node_type not in grouped:
            continue
        nodes.append(
            {
                "node_type": node_type,
                "strategy": strategy,
                "modules": [_build_module_dict(m) for m in grouped[node_type]],
            }
        )
    return nodes


def _get_strategy_for_node(node_type: str) -> dict:
    """노드 타입에 맞는 AutoRAG 전략(메트릭)을 반환."""
    if node_type == "passage_compressor":
        return {"metrics": ["retrieval_token_f1"]}
    if node_type in {"prompt_maker", "generator"}:
        return {"metrics": GENERATION_DUMMY_METRICS}
    return {"metrics": RETRIEVAL_DUMMY_METRICS}


def build_yaml_config(
    target_node: str,
    target_module: dict,
    project_dir: str,
) -> dict:
    """대상 모듈 1개를 테스트하기 위한 AutoRAG YAML config dict를 생성.

    베이스라인 파이프라인에서 target_node의 모듈만 교체한다.

    AutoRAG v0.3.21 구조:
      retrieve_node_line: query_expansion → lexical/semantic/hybrid_retrieval
      post_retrieve_node_line: [중간 노드] → prompt_maker → generator

    중요: 중간 노드(augmenter, reranker, filter, compressor)는 post_retrieve_node_line에
    배치한다. 단, 이들은 표준 컬럼명(retrieved_contents 등)을 기대하므로
    retrieve_node_line에 hybrid_retrieval을 포함시켜 표준 컬럼명을 출력해야 한다.
    (lexical/semantic만 있으면 _lexical/_semantic 접미사 컬럼이 출력되어 drop() 실패)
    """
    retrieval_strategy = {"metrics": RETRIEVAL_DUMMY_METRICS}

    # 중간 노드 또는 표준 컬럼이 필요한 prompt_maker 모듈은 hybrid baseline 사용
    needs_standard_columns = target_node in MIDDLE_NODES or (
        target_node == "prompt_maker" and target_module["module_type"] in PROMPT_MAKER_NEEDS_STANDARD_COLUMNS
    )
    use_hybrid_baseline = needs_standard_columns
    baseline_retrieval = BASELINE_RETRIEVAL_HYBRID if use_hybrid_baseline else BASELINE["retrieval"]

    # ── query_expansion ──
    if target_node == "query_expansion":
        qe_modules = [_build_module_dict(target_module)]
    else:
        qe_modules = [_build_module_dict(BASELINE["query_expansion"])]

    # ── retrieval ──
    if target_node == "retrieval":
        module_type = target_module["module_type"]
        if module_type in HYBRID_MODULES:
            retrieval_modules = [
                {"module_type": "bm25", "top_k": 3},
                {"module_type": "vectordb", "top_k": 3, "embedding_model": "openai"},
                target_module,
            ]
        else:
            retrieval_modules = [target_module]
        retrieval_nodes = _build_retrieval_nodes(retrieval_modules, retrieval_strategy)
    else:
        retrieval_nodes = _build_retrieval_nodes(baseline_retrieval, retrieval_strategy)

    # ── retrieve_node_line 조립 ──
    retrieve_line_nodes = [
        {
            "node_type": "query_expansion",
            "strategy": retrieval_strategy,
            "modules": qe_modules,
        },
        *retrieval_nodes,
    ]

    # ── post_retrieve_node_line ──
    post_retrieve_nodes = []

    # 중간 노드가 대상이면 post_retrieve_node_line 앞에 추가
    if target_node in MIDDLE_NODES:
        strategy = _get_strategy_for_node(target_node)
        post_retrieve_nodes.append(
            {
                "node_type": target_node,
                "strategy": strategy,
                "modules": [_build_module_dict(target_module)],
            }
        )

    # prompt_maker + generator
    for node_type in ["prompt_maker", "generator"]:
        strategy = _get_strategy_for_node(node_type)
        if node_type == target_node:
            post_retrieve_nodes.append(
                {
                    "node_type": node_type,
                    "strategy": strategy,
                    "modules": [_build_module_dict(target_module)],
                }
            )
        else:
            post_retrieve_nodes.append(
                {
                    "node_type": node_type,
                    "strategy": strategy,
                    "modules": [_build_module_dict(BASELINE[node_type])],
                }
            )

    return {
        "node_lines": [
            {"node_line_name": "retrieve_node_line", "nodes": retrieve_line_nodes},
            {"node_line_name": "post_retrieve_node_line", "nodes": post_retrieve_nodes},
        ]
    }


# ── 최소 테스트 데이터 생성 ────────────────────────────────────


def create_minimal_test_data(output_dir: str) -> tuple[str, str]:
    """최소 QA/Corpus parquet 파일을 생성한다 (2 QA, 5 corpus)."""
    qa_path = os.path.join(output_dir, "qa_data.parquet")
    corpus_path = os.path.join(output_dir, "corpus_data.parquet")

    corpus_df = pd.DataFrame(
        {
            "doc_id": [f"doc_{i}" for i in range(5)],
            "contents": [
                "인공지능은 컴퓨터 과학의 한 분야로, 기계가 인간처럼 학습하고 추론할 수 있도록 하는 기술이다.",
                "딥러닝은 인공 신경망을 기반으로 한 머신러닝의 한 종류로, 대량의 데이터에서 패턴을 학습한다.",
                "자연어 처리(NLP)는 컴퓨터가 인간의 언어를 이해하고 생성할 수 있도록 하는 기술이다.",
                "RAG(Retrieval-Augmented Generation)는 검색과 생성을 결합하여 더 정확한 응답을 제공하는 방식이다.",
                "벡터 데이터베이스는 임베딩 벡터를 효율적으로 저장하고 유사도 검색을 수행하는 데이터베이스이다.",
            ],
            "metadata": [
                {"last_modified_datetime": "2025-01-01T00:00:00"},
                {"last_modified_datetime": "2025-01-02T00:00:00"},
                {"last_modified_datetime": "2025-01-03T00:00:00"},
                {"last_modified_datetime": "2025-01-04T00:00:00"},
                {"last_modified_datetime": "2025-01-05T00:00:00"},
            ],
        }
    )
    corpus_df.to_parquet(corpus_path, index=False)

    qa_df = pd.DataFrame(
        {
            "qid": ["q1", "q2"],
            "query": [
                "인공지능이란 무엇인가?",
                "RAG 방식의 장점은 무엇인가?",
            ],
            "retrieval_gt": [
                [["doc_0", "doc_1"]],
                [["doc_3", "doc_4"]],
            ],
            "generation_gt": [
                ["인공지능은 기계가 인간처럼 학습하고 추론할 수 있도록 하는 기술이다."],
                ["RAG는 검색과 생성을 결합하여 더 정확한 응답을 제공한다."],
            ],
        }
    )
    qa_df.to_parquet(qa_path, index=False)

    return qa_path, corpus_path


# ── 테스트 실행 ────────────────────────────────────────────────


def should_skip(node_type: str, module_type: str) -> str | None:
    """스킵 사유를 반환한다. None이면 테스트 가능."""
    key = (node_type, module_type)

    if key in REQUIRES_GPU:
        return "GPU 필요"

    if key in REQUIRES_API_KEY:
        env_vars = REQUIRES_API_KEY[key]
        if not any(os.environ.get(v) for v in env_vars):
            return f"API 키 필요: {', '.join(env_vars)}"

    if key in REQUIRES_TIME_METADATA:
        return "시간 메타데이터 필요"

    return None


def run_single_test(
    node_type: str,
    module: dict,
    qa_path: str,
    corpus_path: str,
    base_dir: str,
    timeout: int,
) -> dict:
    """단일 모듈 테스트를 실행하고 결과를 반환."""
    module_type = module["module_type"]
    result = {
        "node_type": node_type,
        "module_type": module_type,
        "status": "unknown",
        "duration_sec": 0.0,
        "error": None,
    }

    # 스킵 체크
    skip_reason = should_skip(node_type, module_type)
    if skip_reason:
        result["status"] = "skipped"
        result["error"] = skip_reason
        return result

    # 프로젝트 디렉토리 준비
    project_dir = os.path.join(base_dir, f"{node_type}__{module_type}")
    os.makedirs(project_dir, exist_ok=True)

    # YAML 생성
    yaml_config = build_yaml_config(node_type, module, project_dir)
    yaml_path = os.path.join(project_dir, "config.yaml")
    with open(yaml_path, "w") as f:
        yaml.dump(yaml_config, f, default_flow_style=False, allow_unicode=True)

    # autorag evaluate 실행
    cmd = [
        "autorag",
        "evaluate",
        "--config",
        yaml_path,
        "--qa_data_path",
        qa_path,
        "--corpus_data_path",
        corpus_path,
        "--project_dir",
        project_dir,
    ]

    start = time.time()
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        elapsed = time.time() - start
        result["duration_sec"] = round(elapsed, 1)

        if proc.returncode == 0:
            result["status"] = "pass"
        else:
            result["status"] = "fail"
            # 에러 메시지에서 핵심 부분 추출 (마지막 5줄)
            stderr_lines = proc.stderr.strip().split("\n") if proc.stderr else []
            stdout_lines = proc.stdout.strip().split("\n") if proc.stdout else []
            error_lines = stderr_lines[-5:] or stdout_lines[-5:]
            result["error"] = "\n".join(error_lines)

    except subprocess.TimeoutExpired:
        result["status"] = "timeout"
        result["duration_sec"] = timeout
        result["error"] = f"{timeout}초 초과"

    except Exception as e:
        result["status"] = "error"
        result["duration_sec"] = round(time.time() - start, 1)
        result["error"] = str(e)

    finally:
        # 출력 디렉토리 정리 (디스크 절약)
        shutil.rmtree(project_dir, ignore_errors=True)

    return result


# ── 리포트 ─────────────────────────────────────────────────────


def print_report(results: list[dict]) -> None:
    """결과를 테이블 형식으로 출력."""
    # 통계
    total = len(results)
    passed = sum(1 for r in results if r["status"] == "pass")
    failed = sum(1 for r in results if r["status"] == "fail")
    skipped = sum(1 for r in results if r["status"] == "skipped")
    timed_out = sum(1 for r in results if r["status"] == "timeout")
    errors = sum(1 for r in results if r["status"] == "error")

    print("\n" + "=" * 80)
    print("M3 모듈 호환성 점검 결과")
    print("=" * 80)
    print(
        f"  총 {total}개 모듈 | PASS: {passed} | FAIL: {failed} | "
        f"SKIP: {skipped} | TIMEOUT: {timed_out} | ERROR: {errors}"
    )
    print("=" * 80)

    # 노드별 그룹 출력
    current_node = None
    for r in results:
        if r["node_type"] != current_node:
            current_node = r["node_type"]
            print(f"\n── {current_node} ──")

        status_icon = {
            "pass": "✓",
            "fail": "✗",
            "skipped": "⊘",
            "timeout": "⏱",
            "error": "!",
        }.get(r["status"], "?")

        duration = f"{r['duration_sec']:>6.1f}s" if r["duration_sec"] > 0 else "      "
        line = f"  {status_icon} {r['module_type']:<35s} {r['status']:<10s} {duration}"
        print(line)

        if r["status"] in ("fail", "error") and r["error"]:
            # 에러 메시지 첫 줄만 표시
            first_line = r["error"].split("\n")[-1][:70]
            print(f"    └─ {first_line}")

    # 실패 상세 (별도 섹션)
    failures = [r for r in results if r["status"] in ("fail", "error")]
    if failures:
        print("\n" + "=" * 80)
        print("실패 상세")
        print("=" * 80)
        for r in failures:
            print(f"\n[{r['node_type']} / {r['module_type']}]")
            if r["error"]:
                for line in r["error"].split("\n"):
                    print(f"  {line}")


# ── 메인 ──────────────────────────────────────────────────────


def main() -> None:
    parser = argparse.ArgumentParser(description="M3 모듈 호환성 점검")
    parser.add_argument("--qa-path", help="QA 데이터 parquet 경로")
    parser.add_argument("--corpus-path", help="Corpus 데이터 parquet 경로")
    parser.add_argument(
        "--create-data",
        action="store_true",
        help="최소 테스트 데이터를 자동 생성 (--qa-path, --corpus-path 불필요)",
    )
    parser.add_argument("--timeout", type=int, default=300, help="모듈당 타임아웃 초 (기본 300)")
    parser.add_argument("--nodes", help="특정 노드만 테스트 (쉼표 구분, 예: retrieval,generator)")
    args = parser.parse_args()

    # 데이터 경로 결정
    tmp_data_dir = None
    if args.create_data:
        tmp_data_dir = tempfile.mkdtemp(prefix="verify_modules_data_")
        qa_path, corpus_path = create_minimal_test_data(tmp_data_dir)
        print(f"테스트 데이터 생성: {tmp_data_dir}")
    elif args.qa_path and args.corpus_path:
        qa_path = args.qa_path
        corpus_path = args.corpus_path
    else:
        print("ERROR: --create-data 또는 --qa-path/--corpus-path를 지정하세요.", file=sys.stderr)
        sys.exit(1)

    # 테스트할 노드 필터
    target_nodes = [n.strip() for n in args.nodes.split(",")] if args.nodes else list(MODULES_TO_TEST.keys())

    # 작업 디렉토리
    base_dir = tempfile.mkdtemp(prefix="verify_modules_")
    print(f"작업 디렉토리: {base_dir}")
    print(f"타임아웃: {args.timeout}초/모듈")

    # 테스트 대상 카운트
    test_count = sum(len(MODULES_TO_TEST[n]) for n in target_nodes if n in MODULES_TO_TEST)
    print(f"테스트 대상: {test_count}개 모듈 ({', '.join(target_nodes)})")
    print()

    results: list[dict] = []
    tested = 0

    for node_type in target_nodes:
        if node_type not in MODULES_TO_TEST:
            print(f"WARNING: 알 수 없는 노드 타입: {node_type}", file=sys.stderr)
            continue

        for module in MODULES_TO_TEST[node_type]:
            tested += 1
            module_type = module["module_type"]
            skip = should_skip(node_type, module_type)
            status_prefix = f"[{tested}/{test_count}] {node_type}/{module_type}"

            if skip:
                print(f"{status_prefix} → 스킵 ({skip})")
                results.append(
                    {
                        "node_type": node_type,
                        "module_type": module_type,
                        "status": "skipped",
                        "duration_sec": 0.0,
                        "error": skip,
                    }
                )
                continue

            print(f"{status_prefix} → 실행 중...", end="", flush=True)
            result = run_single_test(node_type, module, qa_path, corpus_path, base_dir, args.timeout)
            results.append(result)
            print(f" {result['status']} ({result['duration_sec']}s)")

    # 정리
    shutil.rmtree(base_dir, ignore_errors=True)
    if tmp_data_dir:
        shutil.rmtree(tmp_data_dir, ignore_errors=True)

    # 리포트
    print_report(results)

    # 종료 코드: 실패가 있으면 1
    failed_count = sum(1 for r in results if r["status"] in ("fail", "error"))
    sys.exit(1 if failed_count > 0 else 0)


if __name__ == "__main__":
    main()
