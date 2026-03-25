"use client";

import { useRef, useEffect, useState, useCallback } from "react";
import { useM1Store } from "@/lib/store/m1Store";
import { useToast } from "@/lib/hooks/useToast";
import { DataTable } from "@/components/common/DataTable";
import { EmptyState } from "@/components/common/EmptyState";
import {
  Card,
  CardHeader,
  CardTitle,
  CardContent,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";

export function TestCasesTable() {
  const mountedRef = useRef(true);
  const toast = useToast();

  const testCases = useM1Store((s) => s.testCases);
  const updateTestCaseGoldLabel = useM1Store((s) => s.updateTestCaseGoldLabel);
  const [expandedCells, setExpandedCells] = useState<Set<string>>(new Set());

  const toggleCell = useCallback((cellKey: string) => {
    setExpandedCells((prev) => {
      const next = new Set(prev);
      if (next.has(cellKey)) next.delete(cellKey);
      else next.add(cellKey);
      return next;
    });
  }, []);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  // 골드 레이블 CSV/JSON 파일 업로드 처리
  const handleGoldLabelUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files;
    if (!files || files.length === 0) return;

    const file = files[0];
    // FileReader 생성 — 테스트 환경의 mock 호환성 처리
    let reader: FileReader;
    try {
      reader = new FileReader();
    } catch {
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      reader = (FileReader as any)();
    }

    reader.onload = (event) => {
      if (!mountedRef.current) return;
      const content = event.target?.result as string;
      if (!content) return;

      try {
        let entries: Array<{ id: string; gold_label: string }> = [];

        if (file.name.endsWith(".json")) {
          entries = JSON.parse(content);
        } else if (file.name.endsWith(".csv")) {
          const lines = content.trim().split("\n");
          if (lines.length < 2) {
            toast.error("CSV 파일에 데이터가 없습니다.");
            return;
          }
          // 헤더 파싱
          const headers = lines[0].split(",").map((h) => h.trim());
          const idIdx = headers.indexOf("id");
          const labelIdx = headers.indexOf("gold_label");

          if (idIdx === -1 || labelIdx === -1) {
            toast.error("CSV 파일에 id, gold_label 컬럼이 필요합니다.");
            return;
          }

          for (let i = 1; i < lines.length; i++) {
            const cols = lines[i].split(",").map((c) => c.trim());
            if (cols[idIdx] && cols[labelIdx] !== undefined) {
              entries.push({ id: cols[idIdx], gold_label: cols[labelIdx] });
            }
          }
        } else {
          toast.error("csv 또는 json 파일만 지원합니다.");
          return;
        }

        // 매핑
        let matched = 0;
        let unmatched = 0;
        const testCaseIds = new Set(testCases.map((tc) => tc.id));

        for (const entry of entries) {
          if (testCaseIds.has(entry.id)) {
            updateTestCaseGoldLabel(entry.id, entry.gold_label);
            matched++;
          } else {
            unmatched++;
          }
        }

        toast.success(`${matched}건 성공, ${unmatched}건 미매칭`);
      } catch {
        toast.error("파일 파싱에 실패했습니다.");
      }
    };

    reader.onerror = () => {
      if (!mountedRef.current) return;
      toast.error("파일 읽기에 실패했습니다.");
    };

    reader.readAsText(file);

    // input 초기화
    e.target.value = "";
  };

  const columns = [
    {
      key: "question",
      header: "질문",
      sortable: true,
      render: (value: unknown, row: Record<string, unknown>) => {
        const text = value as string;
        const cellKey = `q-${row.id}`;
        const isExpanded = expandedCells.has(cellKey);
        return (
          <span
            className={`block max-w-[300px] cursor-pointer ${isExpanded ? "whitespace-pre-wrap" : "truncate"}`}
            title={isExpanded ? undefined : text || ""}
            onClick={() => toggleCell(cellKey)}
          >
            {text || "-"}
          </span>
        );
      },
    },
    {
      key: "expected_answer",
      header: "예상 답변",
      render: (value: unknown, row: Record<string, unknown>) => {
        const text = value as string;
        const cellKey = `a-${row.id}`;
        const isExpanded = expandedCells.has(cellKey);
        return (
          <span
            className={`block max-w-[300px] cursor-pointer ${isExpanded ? "whitespace-pre-wrap" : "truncate"}`}
            title={isExpanded ? undefined : text || ""}
            onClick={() => toggleCell(cellKey)}
          >
            {text || "-"}
          </span>
        );
      },
    },
    {
      key: "difficulty",
      header: "난이도",
      sortable: true,
    },
    {
      key: "gold_label",
      header: "골드 레이블",
      render: (value: unknown, row: Record<string, unknown>) => {
        const rowId = row.id as string;
        const currentLabel = (value as string) || "";
        return (
          <select
            className="rounded border border-gray-300 px-2 py-1 text-sm"
            value={currentLabel}
            onChange={(e) => updateTestCaseGoldLabel(rowId, e.target.value)}
          >
            <option value="PASSED">PASSED</option>
            <option value="FAILED">FAILED</option>
          </select>
        );
      },
    },
  ];

  if (testCases.length === 0) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>테스트케이스</CardTitle>
        </CardHeader>
        <CardContent>
          <EmptyState title="테스트케이스를 생성해주세요" />
        </CardContent>
      </Card>
    );
  }

  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between">
        <CardTitle>테스트케이스 ({testCases.length}건)</CardTitle>
        <Button
          variant="outline"
          size="sm"
          onClick={() =>
            document.getElementById("gold-label-file-input")?.click()
          }
        >
          골드 레이블 업로드
        </Button>
      </CardHeader>
      <CardContent>
        <DataTable
          columns={columns}
          data={testCases as unknown as Record<string, unknown>[]}
        />
        <input
          id="gold-label-file-input"
          type="file"
          accept=".csv,.json"
          className="hidden"
          onChange={handleGoldLabelUpload}
        />
      </CardContent>
    </Card>
  );
}
