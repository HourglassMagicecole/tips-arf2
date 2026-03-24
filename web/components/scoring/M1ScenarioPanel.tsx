"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { listTemplates, uploadSeedData } from "@/lib/api/m1";
import { useScoringStore } from "@/lib/store/scoringStore";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useToast } from "@/lib/hooks/useToast";
import type { SeedDataRow } from "@/lib/types/scoring";

const DOMAIN_OPTIONS = ["", "금융", "의료", "교육", "기술", "심리", "기타"];

interface M1ScenarioPanelProps {
  disabled?: boolean;
}

export function M1ScenarioPanel({ disabled }: M1ScenarioPanelProps) {
  const toast = useToast();
  const m1Config = useScoringStore((s) => s.m1Config);
  const setM1Config = useScoringStore((s) => s.setM1Config);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [uploadedFiles, setUploadedFiles] = useState<Array<{ name: string; s3_path: string }>>([]);

  const { data: templates = [] } = useQuery({
    queryKey: ["templates"],
    queryFn: () => listTemplates(),
  });

  const handleSeedRowChange = useCallback(
    (index: number, field: keyof SeedDataRow, value: string) => {
      const newRows = [...m1Config.seedRows];
      newRows[index] = { ...newRows[index], [field]: value };
      setM1Config({ ...m1Config, seedRows: newRows });
    },
    [m1Config, setM1Config],
  );

  const handleAddRow = useCallback(() => {
    setM1Config({
      ...m1Config,
      seedRows: [...m1Config.seedRows, { seedDataPath: "", templateId: "", domainCategory: "" }],
    });
  }, [m1Config, setM1Config]);

  const handleRemoveRow = useCallback(
    (index: number) => {
      if (m1Config.seedRows.length <= 1) return;
      const newRows = m1Config.seedRows.filter((_, i) => i !== index);
      setM1Config({ ...m1Config, seedRows: newRows });
    },
    [m1Config, setM1Config],
  );

  const handleFileUpload = useCallback(
    async (e: React.ChangeEvent<HTMLInputElement>) => {
      const file = e.target.files?.[0];
      if (!file) return;
      try {
        const result = await uploadSeedData(file);
        setUploadedFiles((prev) => [...prev, { name: file.name, s3_path: result.s3_path }]);
        toast.success(`시드 데이터 업로드 완료: ${file.name}`);
      } catch {
        toast.error("시드 데이터 업로드 실패");
      }
      if (fileInputRef.current) fileInputRef.current.value = "";
    },
    [toast],
  );

  return (
    <div className="space-y-4 border rounded-lg p-4">
      <h3 className="text-sm font-semibold">M1 시나리오 설정</h3>

      {/* Seed data table */}
      <div className="space-y-2">
        <div className="text-xs text-gray-500">시드 데이터 테이블</div>
        {m1Config.seedRows.map((row, index) => (
          <div key={index} className="flex items-center gap-2">
            <select
              aria-label="시드 데이터"
              role="combobox"
              value={row.seedDataPath}
              onChange={(e) => handleSeedRowChange(index, "seedDataPath", e.target.value)}
              disabled={disabled}
              className="border rounded-md px-2 py-1 text-sm flex-1"
            >
              <option value="">-- 시드 데이터 선택 --</option>
              {uploadedFiles.map((f) => (
                <option key={f.s3_path} value={f.s3_path}>
                  {f.name}
                </option>
              ))}
            </select>

            <select
              aria-label="Agent 유형"
              role="combobox"
              value={row.templateId}
              onChange={(e) => handleSeedRowChange(index, "templateId", e.target.value)}
              disabled={disabled}
              className="border rounded-md px-2 py-1 text-sm flex-1"
            >
              <option value="">-- 템플릿 --</option>
              {templates.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.agent_type}
                </option>
              ))}
            </select>

            <select
              aria-label="도메인"
              role="combobox"
              value={row.domainCategory}
              onChange={(e) => handleSeedRowChange(index, "domainCategory", e.target.value)}
              disabled={disabled}
              className="border rounded-md px-2 py-1 text-sm flex-1"
            >
              {DOMAIN_OPTIONS.map((d) => (
                <option key={d} value={d}>
                  {d || "-- 도메인 --"}
                </option>
              ))}
            </select>

            {m1Config.seedRows.length > 1 && (
              <Button
                variant="outline"
                size="sm"
                onClick={() => handleRemoveRow(index)}
                disabled={disabled}
              >
                삭제
              </Button>
            )}
          </div>
        ))}

        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" onClick={handleAddRow} disabled={disabled}>
            행 추가
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => fileInputRef.current?.click()}
            disabled={disabled}
          >
            시드 데이터 업로드
          </Button>
          <input
            ref={fileInputRef}
            type="file"
            accept=".csv,.json,.parquet"
            className="hidden"
            onChange={handleFileUpload}
          />
        </div>
      </div>

      {/* Common settings */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div>
          <label htmlFor="repeats-input" className="block text-xs text-gray-500 mb-1">
            시드당 반복 횟수
          </label>
          <Input
            id="repeats-input"
            aria-label="반복 횟수"
            type="number"
            min={1}
            max={100}
            value={m1Config.repeatsPerSeed}
            onChange={(e) =>
              setM1Config({ ...m1Config, repeatsPerSeed: Math.max(1, Number(e.target.value)) })
            }
            disabled={disabled}
          />
        </div>
        <div>
          <label htmlFor="questions-input" className="block text-xs text-gray-500 mb-1">
            1회 생성 건수
          </label>
          <Input
            id="questions-input"
            aria-label="생성 건수"
            type="number"
            min={1}
            max={1000}
            value={m1Config.questionsPerRun}
            onChange={(e) =>
              setM1Config({ ...m1Config, questionsPerRun: Math.max(1, Number(e.target.value)) })
            }
            disabled={disabled}
          />
        </div>
        <div>
          <label htmlFor="endpoint-input" className="block text-xs text-gray-500 mb-1">
            Agent Endpoint
          </label>
          <Input
            id="endpoint-input"
            value={m1Config.agentEndpoint}
            onChange={(e) => setM1Config({ ...m1Config, agentEndpoint: e.target.value })}
            disabled={disabled}
          />
        </div>
      </div>
    </div>
  );
}
