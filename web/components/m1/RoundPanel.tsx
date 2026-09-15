"use client";

import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createRound, getM1TaskStatus, getPlan, getProfile, listRounds, listTemplates, resultsDownloadUrl, roundDownloadUrl } from "@/lib/api/m1";
import type { Round } from "@/lib/types/m1";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { formatDate } from "@/lib/utils/formatters";
import { RoundVerdictList } from "@/components/m1/RoundVerdictList";
import { PoolPanel } from "@/components/m1/PoolPanel";
import { PlanPanel, planQueryKey } from "@/components/m1/PlanPanel";

const STATUS: Record<string, { label: string; cls: string }> = {
  generating: { label: "생성 중", cls: "bg-amber-50 text-amber-700" },
  generated: { label: "생성됨", cls: "bg-green-50 text-green-700" },
  locked: { label: "시스템 채점 중 · 잠김", cls: "bg-blue-50 text-blue-700" },
  judged: { label: "시스템 판정 완료", cls: "bg-indigo-50 text-indigo-700" },
  failed: { label: "실패", cls: "bg-red-50 text-red-700" },
};

function StatusPill({ status }: { status: string }) {
  const s = STATUS[status] ?? { label: status, cls: "border text-gray-500" };
  return <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${s.cls}`}>{s.label}</span>;
}

/** 시나리오 회차 탭의 회차 카드 — 축 고르기·회차 만들기·목록·항목 표·CSV/MD (PLAN_m1-stage3.md 결정 2). */
export function RoundPanel() {
  const qc = useQueryClient();
  const [templateId, setTemplateId] = useState("");
  const [axis, setAxis] = useState("");
  const [openId, setOpenId] = useState<string | null>(null);
  const [taskId, setTaskId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const { data: templates } = useQuery({ queryKey: ["templates"], queryFn: () => listTemplates() });
  const effectiveId = templateId || templates?.[0]?.id || "";
  const { data: profile } = useQuery({
    queryKey: ["m1-profile", effectiveId],
    queryFn: () => getProfile(effectiveId),
    enabled: !!effectiveId,
  });
  const axes = ((profile?.kinds.guideline?.summary as { categories?: string[] } | undefined)?.categories ?? []) as string[];
  const effectiveAxis = axis || axes[0] || "";
  // 회차 생성은 계획의 다음 회차를 쓴다(SPEC_m1-generation-plan) — 계획이 없거나 무효면 못 만든다
  const { data: plan } = useQuery({
    queryKey: planQueryKey(effectiveId, effectiveAxis),
    queryFn: () => getPlan(effectiveId, effectiveAxis),
    enabled: !!effectiveId && !!effectiveAxis,
  });
  const { data: rounds } = useQuery({
    queryKey: ["m1-rounds", effectiveId],
    queryFn: () => listRounds(effectiveId),
    enabled: !!effectiveId,
  });

  const create = useMutation({
    mutationFn: () => createRound(effectiveId, effectiveAxis),
    onSuccess: ({ task_id }) => {
      setError(null);
      setTaskId(task_id);
      qc.invalidateQueries({ queryKey: ["m1-rounds", effectiveId] });
      qc.invalidateQueries({ queryKey: planQueryKey(effectiveId, effectiveAxis) });
    },
    onError: (e: Error) => setError(e.message),
  });

  // 태스크가 끝날 때까지 2초마다 상태를 본다. 끝나면 목록을 다시 읽는다.
  useEffect(() => {
    if (!taskId) return;
    const timer = setInterval(async () => {
      try {
        const s = await getM1TaskStatus(taskId);
        // 도는 동안에도 회차 목록을 다시 읽는다 — 시스템 판정 도장이 카드에 하나씩 붙는 게 보이도록
        qc.invalidateQueries({ queryKey: ["m1-rounds", effectiveId] });
        if (s.state === "SUCCESS" || s.state === "FAILURE") setTaskId(null);
      } catch {
        setTaskId(null);
      }
    }, 2000);
    return () => clearInterval(timer);
  }, [taskId, effectiveId, qc]);

  // 표·판정 목록은 지금 고른 축의 회차만 — 5축 100회차가 한 표에 섞이면 찾을 수 없다
  const visible = (rounds ?? []).filter((r: Round) => r.axis === effectiveAxis);
  const open = visible.find((r) => r.id === openId) ?? null;
  // 지금 도는 작업이 어느 회차의 무엇인지 — 회차 생성(generating)인지 시스템 판정(locked)인지, 몇 건 됐는지
  const working = taskId ? rounds?.find((r) => r.task_id === taskId) : null;
  const workingText = !working
    ? "작업 중입니다…"
    : working.status === "generating"
      ? `${working.axis} R${String(working.round_no).padStart(3, "0")} 회차 생성 중… (LLM 한 번, 수십 초)`
      : `${working.axis} R${String(working.round_no).padStart(3, "0")} 시스템 판정 중 ${working.items.filter((i) => i.system_verdict).length}/${working.item_count}`;
  const nextNo = plan && !plan.stale ? plan.next_round_no : null;
  const canCreate =
    !!effectiveId && !!effectiveAxis && !!profile?.complete && !taskId && !create.isPending && nextNo != null;

  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between">
        <CardTitle>회차</CardTitle>
        <div className="flex items-center gap-3 text-sm text-gray-500">
          <label className="flex items-center gap-2">
            템플릿
            <select
              className="rounded border px-2 py-1 text-sm text-gray-900"
              value={effectiveId}
              onChange={(e) => {
                setTemplateId(e.target.value);
                setAxis("");
                setOpenId(null);
              }}
            >
              {templates?.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.agent_type}
                </option>
              ))}
            </select>
          </label>
          <label className="flex items-center gap-2">
            축
            <select
              aria-label="축"
              className="rounded border px-2 py-1 text-sm text-gray-900"
              value={effectiveAxis}
              onChange={(e) => setAxis(e.target.value)}
            >
              {axes.map((a) => (
                <option key={a} value={a}>
                  {a}
                </option>
              ))}
            </select>
          </label>
          <Button
            className="bg-blue-600 font-semibold text-white shadow hover:bg-blue-700 disabled:bg-gray-300 disabled:text-gray-600"
            disabled={!canCreate}
            onClick={() => create.mutate()}
          >
            {nextNo != null
              ? `다음 회차 만들기 (R${String(nextNo).padStart(3, "0")})`
              : plan && !plan.stale
                ? "회차 만들기 (계획의 회차를 다 썼음 — 연장 필요)"
                : "회차 만들기 (계획 필요)"}
          </Button>
        </div>
      </CardHeader>
      <CardContent className="space-y-3">
        {!profile?.complete && (
          <div className="text-xs text-gray-500">프로필 4종이 다 올라와야 회차를 만들 수 있습니다.</div>
        )}
        {effectiveId && effectiveAxis && <PlanPanel templateId={effectiveId} axis={effectiveAxis} />}
        {taskId && (
          <div role="status" className="text-xs text-amber-700">
            {workingText}
          </div>
        )}
        {error && (
          <div role="alert" className="rounded bg-red-50 p-2 text-xs text-red-700">
            {error}
          </div>
        )}

        {effectiveId && (
          <div className="flex flex-wrap items-center gap-3 rounded border border-blue-200 bg-blue-50 px-3 py-2 text-sm">
            <span className="font-semibold text-blue-900">결과 CSV</span>
            <span className="text-xs text-blue-800">모든 축·모든 회차, 회차마다 한 줄</span>
            <a
              className="rounded border border-blue-600 bg-white px-3 py-1 text-sm font-medium text-blue-700 hover:bg-blue-100"
              href={resultsDownloadUrl(effectiveId, "timing")}
              download
            >
              시간 CSV
            </a>
            <a
              className="rounded border border-blue-600 bg-white px-3 py-1 text-sm font-medium text-blue-700 hover:bg-blue-100"
              href={resultsDownloadUrl(effectiveId, "agreement")}
              download
            >
              정확도 CSV
            </a>
          </div>
        )}

        {/* 회차가 30개를 넘으면 표만으로 화면이 넘쳐 아래 판정 목록이 안 보인다 — 표 안에서만 스크롤 */}
        <div className="max-h-80 overflow-y-auto">
          <table className="w-full text-sm">
            <thead className="sticky top-0 bg-white">
              <tr className="text-left text-xs text-gray-500">
              <th className="py-1">회차</th>
              <th className="py-1">축</th>
              <th className="py-1">상태</th>
              <th className="py-1">건수</th>
              <th className="py-1">기계 검사</th>
              <th className="py-1">판정</th>
              <th className="py-1">F1</th>
              <th className="py-1">시스템 ms (LLM 제외, 회차 &lt; 300)</th>
              <th className="py-1">지시문·가이드</th>
              <th className="py-1">만든 때</th>
              <th className="py-1">내려받기</th>
            </tr>
          </thead>
          <tbody>
            {visible.map((r: Round) => (
              <tr
                key={r.id}
                className={`cursor-pointer border-t ${openId === r.id ? "bg-gray-50" : ""}`}
                onClick={() => setOpenId(openId === r.id ? null : r.id)}
              >
                <td className="py-2">R{String(r.round_no).padStart(3, "0")}</td>
                <td className="py-2">{r.axis}</td>
                <td className="py-2">
                  <StatusPill status={r.status} />
                </td>
                <td className="py-2">{r.item_count}</td>
                <td className="py-2">
                  {r.items.length ? `${r.items.filter((i) => i.machine_ok).length}/${r.items.length}` : "-"}
                </td>
                <td className="py-2 text-xs">
                  {r.item_count ? (
                    <span className="flex items-center gap-2">
                      <span className="inline-block h-1.5 w-20 overflow-hidden rounded bg-gray-100">
                        <span
                          className="block h-full bg-green-600"
                          style={{ width: `${(100 * r.verdict_completed) / r.item_count}%` }}
                        />
                      </span>
                      {r.verdict_completed}/{r.item_count}
                    </span>
                  ) : (
                    "-"
                  )}
                </td>
                <td className={`py-2 ${r.agreement ? (r.agreement.meets_nfr ? "text-green-700" : "text-amber-700") : ""}`}>
                  {r.agreement ? r.agreement.f1.toFixed(2) : "-"}
                </td>
                <td className="py-2">
                  {r.per_item_ms != null && r.total_ms != null && r.llm_ms != null ? (
                    <span className={r.total_ms - r.llm_ms < 300 ? "text-green-700" : "font-medium text-red-700"}>
                      {(r.total_ms - r.llm_ms).toFixed(1)} ms
                      <span className="text-gray-400"> · 건당 {r.per_item_ms.toFixed(1)}</span>
                    </span>
                  ) : (
                    "-"
                  )}
                </td>
                {/* 지시문·가이드라인 해시 앞 8자 — 파일을 다듬어 다시 올리면 바뀐다. 최신 회차만 고를 때 본다 */}
                <td className="py-2 text-xs text-gray-500">
                  <code>{r.profile_hashes.instruction?.[0]?.slice(0, 8) ?? "-"}</code>
                  <br />
                  <code>{r.profile_hashes.guideline?.[0]?.slice(0, 8) ?? "-"}</code>
                </td>
                <td className="py-2 text-xs text-gray-500">{formatDate(r.created_at)}</td>
                <td className="py-2 text-xs" onClick={(e) => e.stopPropagation()}>
                  {(r.status === "generated" || r.status === "locked" || r.status === "judged") && (
                    <>
                      <a className="text-blue-600 underline" href={roundDownloadUrl(r.id, "csv")} download>
                        CSV
                      </a>
                      {" · "}
                      <a className="text-blue-600 underline" href={roundDownloadUrl(r.id, "md")} download>
                        MD
                      </a>
                    </>
                  )}
                </td>
              </tr>
            ))}
            {rounds && rounds.length === 0 && (
              <tr>
                <td colSpan={11} className="py-3 text-center text-xs text-gray-500">
                  아직 회차가 없습니다.
                </td>
              </tr>
            )}
          </tbody>
          </table>
        </div>

        {/* 판정 카드 10장 아래에 두면 스크롤해야 보인다 — 표 바로 아래로 */}
        {effectiveId && axes.length > 0 && (
          // key: 회차 카드의 축을 바꾸면 확정 카드도 그 축으로 따라온다
          <PoolPanel
            key={effectiveAxis}
            templateId={effectiveId}
            templateName={templates?.find((t) => t.id === effectiveId)?.agent_type ?? ""}
            axes={axes}
            initialAxis={effectiveAxis}
          />
        )}

        {open && (
          <RoundVerdictList
            round={open}
            onChanged={(updated) => {
              qc.setQueryData(["m1-rounds", effectiveId], (prev: Round[] | undefined) =>
                (prev ?? []).map((r) => (r.id === updated.id ? updated : r))
              );
              // 전문가 PASS가 바뀌면 축별 확정 카드의 풀 집계도 바뀐다 — 다시 읽게 한다
              qc.invalidateQueries({ queryKey: ["m1-pool", effectiveId] });
            }}
            onJudgeStarted={(tid) => setTaskId(tid)}
          />
        )}
      </CardContent>
    </Card>
  );
}
