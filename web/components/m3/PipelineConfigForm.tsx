"use client";

import React, { useCallback, useMemo } from "react";
import type { PipelineModule, PipelineRegistry, ModuleSelection } from "@/lib/types/m3";
import { slowModuleSeconds } from "@/lib/utils/m3ConfigUtils";

// ---------- Constants ----------

const REQUIRED_NODES = new Set(["retrieval"]);
const HYBRID_MODULES = new Set(["hybrid_rrf", "hybrid_cc"]);
const MIDDLE_NODES = new Set(["passage_augmenter", "passage_reranker", "passage_filter", "passage_compressor"]);

// ---------- Props ----------

export interface PipelineConfigFormProps {
  registry: PipelineRegistry;
  nodeSelections: Record<string, { modules: ModuleSelection[] }>;
  onNodeSelectionsChange: (
    selections: Record<string, { modules: ModuleSelection[] }>
  ) => void;
  /** 제목 옆에 렌더링할 추가 요소 (예: JSON 업로드 버튼) */
  headerExtra?: React.ReactNode;
}

// ---------- Component ----------

export function PipelineConfigForm({
  registry,
  nodeSelections,
  onNodeSelectionsChange,
  headerExtra,
}: PipelineConfigFormProps) {
  const nodeEntries = useMemo(
    () => Object.entries(registry.nodes),
    [registry.nodes]
  );

  /** 노드 체크/언체크 */
  const handleNodeToggle = useCallback(
    (nodeType: string, checked: boolean) => {
      const next = { ...nodeSelections };
      if (checked) {
        // 체크 시: 사용 가능한 모듈 중 첫번째만 기본 선택
        const availableModules = (registry.nodes[nodeType] ?? []).filter(
          (m) => m.is_available
        );
        const defaultModules = availableModules.slice(0, 1);
        next[nodeType] = {
          modules: defaultModules.map((m) => ({
            module_type: m.module_type,
            parameters: Object.fromEntries(
              Object.entries(m.default_parameters).map(([k, v]) => [
                k,
                Array.isArray(v) ? v.join(", ") : String(v),
              ])
            ),
          })),
        };

        // passage_* 노드 선택 시 retrieval의 non-hybrid 모듈 제거 + hybrid 자동 추가
        if (MIDDLE_NODES.has(nodeType) && next["retrieval"]) {
          const hybridOnly = next["retrieval"].modules.filter((m) => HYBRID_MODULES.has(m.module_type));
          if (hybridOnly.length === 0) {
            const retrievalModules = (registry.nodes["retrieval"] ?? []).filter((m) => m.is_available);
            const hybridRrf = retrievalModules.find((m) => m.module_type === "hybrid_rrf");
            if (hybridRrf) {
              hybridOnly.push({
                module_type: hybridRrf.module_type,
                parameters: Object.fromEntries(
                  Object.entries(hybridRrf.default_parameters).map(([k, v]) => [
                    k,
                    Array.isArray(v) ? v.join(", ") : String(v),
                  ])
                ),
              });
            }
          }
          next["retrieval"] = { modules: hybridOnly };
        }
      } else {
        delete next[nodeType];
      }
      onNodeSelectionsChange(next);
    },
    [nodeSelections, onNodeSelectionsChange, registry.nodes]
  );

  /** 모듈 선택/해제 토글 */
  const handleModuleToggle = useCallback(
    (nodeType: string, moduleType: string, checked: boolean) => {
      const current = nodeSelections[nodeType]?.modules ?? [];
      let nextModules: ModuleSelection[];

      if (checked) {
        const modInfo = (registry.nodes[nodeType] ?? []).find(
          (m) => m.module_type === moduleType
        );
        nextModules = [
          ...current,
          {
            module_type: moduleType,
            parameters: Object.fromEntries(
              Object.entries(modInfo?.default_parameters ?? {}).map(([k, v]) => [
                k,
                Array.isArray(v) ? v.join(", ") : String(v),
              ])
            ),
          },
        ];
      } else {
        nextModules = current.filter((m) => m.module_type !== moduleType);
      }

      onNodeSelectionsChange({
        ...nodeSelections,
        [nodeType]: { modules: nextModules },
      });
    },
    [nodeSelections, onNodeSelectionsChange, registry.nodes]
  );

  /** 파라미터 값 변경 */
  const handleParamChange = useCallback(
    (nodeType: string, moduleType: string, paramName: string, value: string) => {
      const current = nodeSelections[nodeType]?.modules ?? [];
      const nextModules = current.map((m) =>
        m.module_type === moduleType
          ? { ...m, parameters: { ...m.parameters, [paramName]: value } }
          : m
      );
      onNodeSelectionsChange({
        ...nodeSelections,
        [nodeType]: { modules: nextModules },
      });
    },
    [nodeSelections, onNodeSelectionsChange]
  );

  return (
    <div className="space-y-2">
      <div className="flex items-center gap-3">
        <h3 className="text-lg font-semibold">파이프라인 노드 설정</h3>
        {headerExtra}
      </div>
      {nodeEntries.map(([nodeType, modules]) => {
        const isRequired = REQUIRED_NODES.has(nodeType);
        const isChecked = isRequired
          ? true
          : nodeType in nodeSelections;
        const selectedModules = nodeSelections[nodeType]?.modules ?? [];
        const selectedModuleTypes = new Set(
          selectedModules.map((m) => m.module_type)
        );
        const availableModules = modules.filter((m) => m.is_available);
        const unavailableModules = modules.filter((m) => !m.is_available);
        const hasHybridInRegistry = modules.some((m) =>
          HYBRID_MODULES.has(m.module_type)
        );
        const hasMiddleNode = Object.keys(nodeSelections).some((n) => MIDDLE_NODES.has(n));

        return (
          <NodeAccordion
            key={nodeType}
            nodeType={nodeType}
            isRequired={isRequired}
            isChecked={isChecked}
            onToggle={(checked) => handleNodeToggle(nodeType, checked)}
            availableModules={availableModules}
            unavailableModules={unavailableModules}
            selectedModuleTypes={selectedModuleTypes}
            selectedModules={selectedModules}
            onModuleToggle={(moduleType, checked) =>
              handleModuleToggle(nodeType, moduleType, checked)
            }
            onParamChange={(moduleType, paramName, value) =>
              handleParamChange(nodeType, moduleType, paramName, value)
            }
            hasHybrid={hasHybridInRegistry}
            hasMiddleNode={hasMiddleNode}
          />
        );
      })}
    </div>
  );
}

// ---------- Node Accordion Sub-component ----------

interface NodeAccordionProps {
  nodeType: string;
  isRequired: boolean;
  isChecked: boolean;
  onToggle: (checked: boolean) => void;
  availableModules: PipelineModule[];
  unavailableModules: PipelineModule[];
  selectedModuleTypes: Set<string>;
  selectedModules: ModuleSelection[];
  onModuleToggle: (moduleType: string, checked: boolean) => void;
  onParamChange: (moduleType: string, paramName: string, value: string) => void;
  hasHybrid: boolean;
  hasMiddleNode: boolean;
}

function NodeAccordion({
  nodeType,
  isRequired,
  isChecked,
  onToggle,
  availableModules,
  unavailableModules,
  selectedModuleTypes,
  selectedModules,
  onModuleToggle,
  onParamChange,
  hasHybrid,
  hasMiddleNode,
}: NodeAccordionProps) {
  const [open, setOpen] = React.useState(false);

  return (
    <div className="rounded-lg border">
      {/* Header */}
      <div
        className="flex items-center gap-3 px-4 py-3 cursor-pointer select-none hover:bg-gray-50 rounded-lg"
        onClick={() => setOpen((prev) => !prev)}
      >
        <input
          type="checkbox"
          role="checkbox"
          aria-label={`${nodeType} 포함`}
          checked={isChecked}
          disabled={isRequired}
          onChange={(e) => {
            e.stopPropagation();
            onToggle(e.target.checked);
          }}
          onClick={(e) => e.stopPropagation()}
          className="h-4 w-4 rounded border-gray-300"
        />
        <span className="font-medium">{nodeType}</span>
        <span className="ml-auto text-xs text-gray-500">
          {open ? "▲" : "▼"}
        </span>
      </div>

      {/* Body */}
      {open && (
        <div className="border-t px-4 py-3 space-y-3">
          {/* hybrid 안내 캡션 */}
          {nodeType === "retrieval" && hasHybrid && (
            <p className="text-xs text-blue-600">
              hybrid_rrf/hybrid_cc 선택 시 bm25+vectordb가 자동 포함됩니다.
            </p>
          )}

          {/* 사용 가능한 모듈 */}
          {availableModules.map((mod) => {
            const isSelected = selectedModuleTypes.has(mod.module_type);
            const selectedMod = selectedModules.find(
              (m) => m.module_type === mod.module_type
            );
            // passage_* 노드 선택 시 retrieval의 non-hybrid 모듈은 단독 사용 불가
            const isNonHybridRetrieval =
              nodeType === "retrieval" &&
              hasMiddleNode &&
              !HYBRID_MODULES.has(mod.module_type);

            return (
              <div key={mod.module_type} className="space-y-1">
                <label className={`flex items-center gap-2 text-sm${!isChecked || isNonHybridRetrieval ? " opacity-50" : ""}`}>
                  <input
                    type="checkbox"
                    checked={isSelected}
                    disabled={!isChecked || isNonHybridRetrieval}
                    onChange={(e) =>
                      onModuleToggle(mod.module_type, e.target.checked)
                    }
                    className="h-3.5 w-3.5 rounded border-gray-300"
                  />
                  <span className="font-medium">{mod.module_type}</span>
                  <span className="text-gray-500 text-xs">
                    — {mod.description}
                  </span>
                  {slowModuleSeconds(nodeType, mod.module_type) > 0 && (
                    <span
                      className="rounded bg-amber-100 px-1.5 py-0.5 text-xs text-amber-800"
                      title={`generator 밖에서 LLM을 더 부릅니다 — 조합당 약 +${slowModuleSeconds(nodeType, mod.module_type)}초(2026-09-03 실측)${slowModuleSeconds(nodeType, mod.module_type) >= 40 ? ". 기준 138초에 얹으면 3분(조합당 속도 목표)에 걸립니다 — 제안기는 이 모듈을 내지 않습니다" : ""}`}
                    >
                      {slowModuleSeconds(nodeType, mod.module_type) >= 40 ? "느림 · LLM 호출 · 3분 목표에 걸림" : "느림 · LLM 호출"}
                    </span>
                  )}
                </label>

                {/* 파라미터 입력 */}
                {isSelected &&
                  selectedMod &&
                  Object.keys(mod.default_parameters).length > 0 && (
                    <div className="ml-6 space-y-1">
                      {Object.entries(mod.default_parameters).map(
                        ([paramName, defaultVal]) => {
                          const currentVal =
                            selectedMod.parameters[paramName] ??
                            (Array.isArray(defaultVal)
                              ? defaultVal.join(", ")
                              : String(defaultVal));
                          return (
                            <div key={paramName} className="flex items-center gap-2">
                              <label
                                htmlFor={`param-${nodeType}-${mod.module_type}-${paramName}`}
                                className="text-xs text-gray-600 min-w-[80px]"
                              >
                                {paramName}
                              </label>
                              <input
                                id={`param-${nodeType}-${mod.module_type}-${paramName}`}
                                aria-label={paramName}
                                type="text"
                                value={String(currentVal)}
                                disabled={!isChecked}
                                onChange={(e) =>
                                  onParamChange(
                                    mod.module_type,
                                    paramName,
                                    e.target.value
                                  )
                                }
                                className="flex-1 rounded border px-2 py-1 text-xs disabled:opacity-50"
                                placeholder={`쉼표 구분 (예: ${
                                  Array.isArray(defaultVal)
                                    ? defaultVal.join(", ")
                                    : String(defaultVal)
                                })`}
                              />
                            </div>
                          );
                        }
                      )}
                    </div>
                  )}
              </div>
            );
          })}

          {/* 사용 불가 모듈 안내 */}
          {unavailableModules.map((mod) => (
            <div key={mod.module_type} className="text-xs text-gray-400 ml-1">
              <span className="line-through">{mod.module_type}</span>
              <span className="ml-2 text-orange-500">
                {mod.missing_env_vars.length > 0
                  ? `필요한 환경변수: ${mod.missing_env_vars.join(", ")}`
                  : "사용 불가"}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
