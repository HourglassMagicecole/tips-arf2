"use client";

import { useCallback, useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { getPipelineRegistry } from "@/lib/api/m3";
import { useScoringStore } from "@/lib/store/scoringStore";
import { Input } from "@/components/ui/input";
import type { NodeSelection, ModuleSelection } from "@/lib/types/m3";
import { ACTIVE_METRIC_KEYS, DEFAULT_OBJECTIVE_METRIC_KEYS } from "@/lib/constants/metricPresets";

interface M3ScenarioPanelProps {
  disabled?: boolean;
}

/** M2 성능 평가와 동일한 프리셋을 쓴다 (lib/constants/metricPresets.ts). */
const DEFAULT_METRICS = ACTIVE_METRIC_KEYS;

export function M3ScenarioPanel({ disabled }: M3ScenarioPanelProps) {
  const m3Config = useScoringStore((s) => s.m3Config);
  const setM3Config = useScoringStore((s) => s.setM3Config);

  const { data: registry } = useQuery({
    queryKey: ["pipelineRegistry"],
    queryFn: getPipelineRegistry,
  });

  // Initialize m3Config if null
  const config = m3Config ?? {
    nodes: [] as NodeSelection[],
    metrics: [...DEFAULT_METRICS],
    objectiveMetrics: [...DEFAULT_OBJECTIVE_METRIC_KEYS],
    targetTrials: 100,
  };

  // Estimated trials = product of module counts per node
  const estimatedTrials = useMemo(() => {
    if (config.nodes.length === 0) return 0;
    return config.nodes.reduce(
      (product, node) => product * Math.max(node.modules.length, 1),
      1,
    );
  }, [config.nodes]);

  const handleNodeToggle = useCallback(
    (nodeType: string, checked: boolean) => {
      if (!registry) return;
      const newNodes = [...config.nodes];
      if (checked) {
        const available = (registry.nodes[nodeType] ?? []).filter((m) => m.is_available);
        const modules: ModuleSelection[] = available.map((m) => ({
          module_type: m.module_type,
          parameters: Object.fromEntries(
            Object.entries(m.default_parameters).map(([k, v]) => [
              k,
              Array.isArray(v) ? v.join(", ") : String(v),
            ]),
          ),
        }));
        newNodes.push({ node_type: nodeType, modules });
      } else {
        const idx = newNodes.findIndex((n) => n.node_type === nodeType);
        if (idx >= 0) newNodes.splice(idx, 1);
      }
      setM3Config({ ...config, nodes: newNodes });
    },
    [config, registry, setM3Config],
  );

  const handleModuleToggle = useCallback(
    (nodeType: string, moduleType: string, checked: boolean) => {
      if (!registry) return;
      const newNodes = config.nodes.map((n) => {
        if (n.node_type !== nodeType) return n;
        let newModules = [...n.modules];
        if (checked) {
          const mod = (registry.nodes[nodeType] ?? []).find((m) => m.module_type === moduleType);
          if (mod) {
            newModules.push({
              module_type: mod.module_type,
              parameters: Object.fromEntries(
                Object.entries(mod.default_parameters).map(([k, v]) => [
                  k,
                  Array.isArray(v) ? v.join(", ") : String(v),
                ]),
              ),
            });
          }
        } else {
          newModules = newModules.filter((m) => m.module_type !== moduleType);
        }
        return { ...n, modules: newModules };
      });
      setM3Config({ ...config, nodes: newNodes });
    },
    [config, registry, setM3Config],
  );

  const handleObjectiveMetricToggle = useCallback(
    (metric: string, checked: boolean) => {
      const newObjMetrics = checked
        ? [...config.objectiveMetrics, metric]
        : config.objectiveMetrics.filter((m) => m !== metric);
      setM3Config({ ...config, objectiveMetrics: newObjMetrics });
    },
    [config, setM3Config],
  );

  const nodeEntries = useMemo(
    () => (registry ? Object.entries(registry.nodes) : []),
    [registry],
  );

  return (
    <div className="space-y-4 border rounded-lg p-4">
      <h3 className="text-sm font-semibold">M3 시나리오 설정</h3>

      {/* Pipeline node/module selection */}
      <div className="space-y-2">
        <div className="text-xs text-gray-500">파이프라인 노드/모듈 선택</div>
        {nodeEntries.map(([nodeType, modules]) => {
          const isNodeSelected = config.nodes.some((n) => n.node_type === nodeType);
          const selectedNode = config.nodes.find((n) => n.node_type === nodeType);
          return (
            <div key={nodeType} className="border rounded p-2">
              <label className="flex items-center gap-2 text-sm font-medium">
                <input
                  type="checkbox"
                  checked={isNodeSelected}
                  onChange={(e) => handleNodeToggle(nodeType, e.target.checked)}
                  disabled={disabled}
                />
                {nodeType}
              </label>
              {isNodeSelected && (
                <div className="ml-6 mt-1 space-y-1">
                  {modules
                    .filter((m) => m.is_available)
                    .map((mod) => (
                      <label key={mod.module_type} className="flex items-center gap-2 text-xs">
                        <input
                          type="checkbox"
                          checked={
                            selectedNode?.modules.some(
                              (sm) => sm.module_type === mod.module_type,
                            ) ?? false
                          }
                          onChange={(e) =>
                            handleModuleToggle(nodeType, mod.module_type, e.target.checked)
                          }
                          disabled={disabled}
                        />
                        {mod.module_type} - {mod.description}
                      </label>
                    ))}
                </div>
              )}
            </div>
          );
        })}
      </div>

      {/* Evaluation metrics */}
      <div className="space-y-1">
        <div className="text-xs text-gray-500">평가 메트릭</div>
        <div className="flex flex-wrap gap-2">
          {DEFAULT_METRICS.map((metric) => (
            <span key={metric} className="text-xs bg-blue-100 text-blue-700 px-2 py-1 rounded">
              {metric}
            </span>
          ))}
        </div>
      </div>

      {/* Objective metrics */}
      <div className="space-y-1">
        <div className="text-xs text-gray-500">기준 메트릭 (objective metrics)</div>
        <div className="flex flex-wrap gap-3">
          {DEFAULT_METRICS.map((metric) => (
            <label key={metric} className="flex items-center gap-1 text-xs">
              <input
                type="checkbox"
                checked={config.objectiveMetrics.includes(metric)}
                onChange={(e) => handleObjectiveMetricToggle(metric, e.target.checked)}
                disabled={disabled}
              />
              {metric}
            </label>
          ))}
        </div>
      </div>

      {/* Target trials */}
      <div className="flex items-center gap-4">
        <div>
          <label htmlFor="target-trials-input" className="block text-xs text-gray-500 mb-1">
            목표 Trial 수
          </label>
          <Input
            id="target-trials-input"
            type="number"
            min={1}
            value={config.targetTrials}
            onChange={(e) =>
              setM3Config({ ...config, targetTrials: Math.max(1, Number(e.target.value)) })
            }
            disabled={disabled}
            className="w-24"
          />
        </div>
        <div className="text-sm">
          <span>예상 Trial 수: {estimatedTrials}건</span>
          {estimatedTrials > 0 && estimatedTrials < config.targetTrials && (
            <span className="text-orange-600 ml-2">
              ({config.targetTrials}건 목표 대비 {estimatedTrials}건 예상 -- 모듈을 더 추가하세요)
            </span>
          )}
        </div>
      </div>
    </div>
  );
}
