"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { confirmDataset, createMeasurement, deleteDataset, importDataset } from "@/lib/api/kolas";
import { KOLAS_CATEGORIES } from "@/lib/types/kolas";
import type { KolasDataset } from "@/lib/types/kolas";
import { useToast } from "@/lib/hooks/useToast";

interface Props {
  /** 아직 측정을 열지 않은 데이터셋. 올린 직후의 것과 예전 것이 같은 목록에 뜬다 */
  drafts: KolasDataset[];
  /** 측정을 하나 만들었을 때. 여러 개를 한 번에 만들면 부르지 않는다 */
  onMeasurementCreated: (measurementId: string) => void;
}

/** 업로드 행 1개 — 축 하나와 그 축의 CSV */
interface UploadRow {
  key: number;
  category: string;
  file: File | null;
  /** 업로드를 시도한 뒤의 결과. 행마다 따로 남는다 */
  result: "done" | { error: string } | null;
}

const emptyRow = (key: number): UploadRow => ({ key, category: "", file: null, result: null });

/**
 * 데이터셋 등록 화면.
 *
 * 축을 고르고 그 축의 CSV를 올리는 행을 필요한 만큼 추가한다. 500건을 한 덩어리로
 * 올리면 축 하나만 먼저 돌려볼 수 없고, 판정이 500건 전부 끝나기 전에는 채점이
 * 시작되지 않기 때문이다.
 *
 * 행 단위로 순차 업로드하고 결과도 행마다 남긴다. 3번째가 실패해도 1·2번은 등록된
 * 채로 남아, 실패한 행만 고쳐 다시 올리면 된다.
 */
export function KolasDatasetPanel({ drafts, onMeasurementCreated }: Props) {
  const toast = useToast();
  const queryClient = useQueryClient();
  const [name, setName] = useState("kolas-500");
  const [version, setVersion] = useState("v1");
  const [rows, setRows] = useState<UploadRow[]>([emptyRow(0)]);
  const [nextKey, setNextKey] = useState(1);

  const patchRow = (key: number, patch: Partial<UploadRow>) =>
    setRows((current) => current.map((row) => (row.key === key ? { ...row, ...patch } : row)));

  const addRow = () => {
    setRows((current) => [...current, emptyRow(nextKey)]);
    setNextKey((key) => key + 1);
  };

  const removeRow = (key: number) =>
    setRows((current) => (current.length === 1 ? current : current.filter((row) => row.key !== key)));

  const ready = rows.filter((row) => row.category && row.file);

  // 같은 축을 두 행에 고르면 서버도 name+version 유니크로 막지만, 5개를 다 올린 뒤에
  // 알면 늦다. 두 번째 행이 이미 등록된 첫 행과 충돌하기 때문이다.
  const chosen = ready.map((row) => row.category);
  const duplicated = [...new Set(chosen.filter((c, i) => chosen.indexOf(c) !== i))];

  const uploadMutation = useMutation({
    mutationFn: async () => {
      let succeeded = 0;
      for (const row of ready) {
        try {
          await importDataset(`${name}-${row.category}`, version, row.file as File, row.category);
          patchRow(row.key, { result: "done" });
          succeeded += 1;
        } catch (err) {
          patchRow(row.key, { result: { error: (err as Error).message } });
        }
      }
      return { succeeded, attempted: ready.length };
    },
    onSuccess: ({ succeeded, attempted }) => {
      queryClient.invalidateQueries({ queryKey: ["kolas", "datasets"] });
      if (succeeded === attempted) {
        toast.success(`${succeeded}개 축을 등록했습니다 (검수 전)`);
      } else {
        toast.error(`${attempted}개 중 ${succeeded}개만 등록됐습니다. 실패한 행을 확인하세요`);
      }
    },
  });

  /**
   * 확정과 측정 생성을 한 번에 한다.
   *
   * 검수는 저장소에서 이미 끝난다 -- 시나리오는 scripts/kolas_scenarios에서 만들어
   * seed-data/kolas/review로 검토하고, 화면에 올라오는 CSV는 그 결과물이다. 그래서
   * 확정을 따로 누르게 하지 않는다. 확정 자체는 그대로 DB에 남고 측정보다 먼저
   * 일어나므로, 설계 2.2의 "3. 데이터셋 확정 -> 4. 수집" 순서는 지켜진다.
   */
  const [pendingDelete, setPendingDelete] = useState<string | null>(null);
  const deleteMutation = useMutation({
    mutationFn: (id: string) => deleteDataset(id),
    onSuccess: () => toast.success("데이터셋을 지웠습니다"),
    onError: (err: Error) => toast.error(`데이터셋 삭제 실패: ${err.message}`),
    onSettled: () => {
      setPendingDelete(null);
      queryClient.invalidateQueries({ queryKey: ["kolas", "datasets"] });
    },
  });

  const startMutation = useMutation({
    mutationFn: async (datasets: KolasDataset[]) => {
      const created: string[] = [];
      for (const dataset of datasets) {
        await confirmDataset(dataset.id);
        const measurement = await createMeasurement(dataset.id);
        created.push(measurement.id);
      }
      return created;
    },
    onSuccess: (created) => {
      toast.success(`측정 ${created.length}개를 시작했습니다`);
      // 하나면 바로 그 측정으로 들어간다. 여러 개면 어디로 갈지 화면이 정할 수 없어
      // 목록에 띄우기만 한다
      if (created.length === 1) onMeasurementCreated(created[0]);
    },
    onError: (err: Error) => toast.error(`측정 시작 실패: ${err.message}`),
    // 실패해도 목록을 다시 읽는다. 3개 중 2개까지 만들어졌으면 그 둘은 남는다
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["kolas", "datasets"] });
      queryClient.invalidateQueries({ queryKey: ["kolas", "measurements"] });
    },
  });

  return (
    <section className="space-y-3 rounded-lg border border-gray-200 p-4">
      <h3 className="text-sm font-semibold text-gray-900">데이터셋 등록</h3>
      <p className="text-xs text-gray-500">
        평가 축마다 CSV를 하나씩 올립니다. 필수 열은 scenario_id · category · query이고,
        assertions는 JSON 배열 문자열입니다. 고른 축과 파일 내용이 다르면 서버가 거절합니다.
        측정을 시작하면 그 데이터셋은 확정되어 더 이상 바뀌지 않습니다 — 시나리오를 고치려면
        버전을 올려 다시 등록하세요.
      </p>

      <div className="flex flex-wrap items-end gap-3">
        <label className="text-sm">
          <span className="block text-gray-700">이름</span>
          <input
            className="mt-1 rounded border border-gray-300 px-2 py-1 text-sm"
            value={name}
            onChange={(e) => setName(e.target.value)}
            aria-label="데이터셋 이름"
          />
        </label>
        <label className="text-sm">
          <span className="block text-gray-700">버전</span>
          <input
            className="mt-1 w-24 rounded border border-gray-300 px-2 py-1 text-sm"
            value={version}
            onChange={(e) => setVersion(e.target.value)}
            aria-label="버전"
          />
        </label>
        <p className="pb-1 text-xs text-gray-500">
          데이터셋 이름은 <code>{name || "이름"}-보안</code>처럼 축이 붙습니다
        </p>
      </div>

      <div className="space-y-2 border-t border-gray-100 pt-3">
        {rows.map((row, index) => (
          <div key={row.key} className="flex flex-wrap items-end gap-3">
            <label className="text-sm">
              <span className="block text-xs text-gray-500">평가 축</span>
              <select
                className="mt-1 min-w-[9rem] rounded border border-gray-300 px-2 py-1 text-sm"
                value={row.category}
                onChange={(e) => patchRow(row.key, { category: e.target.value, result: null })}
                aria-label={`평가 축 ${index + 1}`}
              >
                <option value="">선택하세요</option>
                {KOLAS_CATEGORIES.map((category) => (
                  <option key={category} value={category}>
                    {category}
                  </option>
                ))}
              </select>
            </label>

            <label className="text-sm">
              <span className="block text-xs text-gray-500">CSV 파일</span>
              <input
                type="file"
                accept=".csv,text/csv"
                className="mt-1 text-sm"
                onChange={(e) =>
                  patchRow(row.key, { file: e.target.files?.[0] ?? null, result: null })
                }
                aria-label={`시나리오 CSV ${index + 1}`}
              />
            </label>

            <button
              type="button"
              className="rounded border border-gray-300 px-2 py-1 text-xs text-gray-600 disabled:opacity-40"
              disabled={rows.length === 1}
              onClick={() => removeRow(row.key)}
              aria-label={`항목 ${index + 1} 삭제`}
            >
              삭제
            </button>

            {row.result === "done" && <span className="pb-1 text-xs text-green-700">등록됨</span>}
            {row.result !== null && row.result !== "done" && (
              <span className="pb-1 text-xs text-red-700">{row.result.error}</span>
            )}
          </div>
        ))}

        <button
          type="button"
          className="rounded border border-gray-300 px-2 py-1 text-xs text-gray-700 hover:bg-gray-50"
          onClick={addRow}
        >
          + 항목 추가
        </button>
      </div>

      {duplicated.length > 0 && (
        <p className="text-xs text-red-700">
          같은 축을 두 번 고를 수 없습니다: {duplicated.join(", ")}
        </p>
      )}

      <div className="flex items-center gap-3">
        <button
          type="button"
          className="rounded bg-blue-600 px-4 py-2 text-sm font-medium text-white disabled:bg-gray-300"
          disabled={
            ready.length === 0 ||
            duplicated.length > 0 ||
            !name ||
            !version ||
            uploadMutation.isPending
          }
          onClick={() => uploadMutation.mutate()}
        >
          업로드
        </button>
        {ready.length > 0 && (
          <span className="text-xs text-gray-500">{ready.length}개 축을 올립니다</span>
        )}
      </div>

      {drafts.length > 0 && (
        <div className="space-y-1 border-t border-gray-100 pt-3">
          <p className="text-xs text-gray-500">
            등록됐습니다. 건수가 맞는지 확인하고 측정을 시작하세요.
          </p>
          {drafts.map((dataset) => (
            <div key={dataset.id} className="flex items-center gap-3 text-sm">
              <span className="text-gray-700">
                {dataset.name} {dataset.version} ({dataset.scenario_count}건)
              </span>
              <button
                type="button"
                className="rounded border border-gray-300 px-2 py-0.5 text-xs disabled:opacity-40"
                disabled={startMutation.isPending}
                onClick={() => startMutation.mutate([dataset])}
              >
                측정 시작
              </button>
              {pendingDelete === dataset.id ? (
                <span className="flex items-center gap-1 text-xs">
                  <button
                    type="button"
                    className="rounded border border-red-600 px-2 py-0.5 text-red-600"
                    disabled={deleteMutation.isPending}
                    onClick={() => deleteMutation.mutate(dataset.id)}
                  >
                    정말 삭제
                  </button>
                  <button
                    type="button"
                    className="rounded border border-gray-300 px-2 py-0.5 text-gray-500"
                    onClick={() => setPendingDelete(null)}
                  >
                    취소
                  </button>
                </span>
              ) : (
                <button
                  type="button"
                  className="text-xs text-gray-400 hover:text-red-600"
                  aria-label={`${dataset.name} 삭제`}
                  onClick={() => setPendingDelete(dataset.id)}
                >
                  삭제
                </button>
              )}
            </div>
          ))}
          {drafts.length > 1 && (
            <button
              type="button"
              className="mt-1 rounded border border-gray-300 px-2 py-1 text-xs text-gray-700 hover:bg-gray-50 disabled:opacity-40"
              disabled={startMutation.isPending}
              onClick={() => startMutation.mutate(drafts)}
            >
              전부 측정 시작 ({drafts.length}개)
            </button>
          )}
        </div>
      )}
    </section>
  );
}
