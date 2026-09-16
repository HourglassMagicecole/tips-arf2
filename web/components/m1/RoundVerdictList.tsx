"use client";

import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { getProfile, getTemplateDocuments, recommendRound, recordRoundVerdict, runRoundJudge } from "@/lib/api/m1";
import type { Round, RoundItem } from "@/lib/types/m1";
import { Button } from "@/components/ui/button";

/** "문서에 없는 내용" 항목의 출처 위치 — 백엔드 ABSENT_LOCATOR와 같은 값 */
const ABSENT_LOCATOR = "해당 조항 없음";

/** 정답형 채점 문장의 접두(근거·기대 답변 삽입 틀). 화면에 둘 다 따로 보이므로 뗀다 */
const ANSWER_KEY_PREFIX = "=== 근거 문맥 ===\n{{context}}\n=== 기대 답변 ===\n{{expected_answer}}\n";

/** 분수 — 위/아래를 가로줄로 나눈 교과서 꼴. 수식 라이브러리 없이 CSS로 그린다 */
function Frac({ top, bottom }: { top: React.ReactNode; bottom: React.ReactNode }) {
  return (
    <span className="mx-1 inline-flex flex-col items-center align-middle leading-tight">
      <span className="border-b border-current px-1">{top}</span>
      <span className="px-1">{bottom}</span>
    </span>
  );
}

function rubricOf(item: RoundItem): string {
  const first = item.assertions[0] as { value?: string } | undefined;
  const v = first?.value ?? "";
  if (v.startsWith(ANSWER_KEY_PREFIX)) return v.slice(ANSWER_KEY_PREFIX.length);
  // 조건형은 배경 사실(context)이 채점 문장 앞에 붙어 있다 — 화면에선 "배경 사실" 칸으로 따로 보이므로 뗀다
  if (item.context && v.startsWith(`${item.context} `)) return v.slice(item.context.length + 1);
  return v;
}

/** 문서의 조항 제목 줄만(#·## 제목, '제n조'로 시작하는 줄) — modules/m1/rounds.py document_headings와 같은 규칙 */
function documentHeadings(text: string): string {
  return text
    .split("\n")
    .filter((line) => /^\s*(#{1,6}\s|제\s*\d+\s*조)/.test(line))
    .map((line) => line.trimEnd())
    .join("\n");
}

/** 추천 근거. LLM이 이유 코드를 앞에 다시 적으니 떼고("이유 — 근거" 꼴), pass의 "통과"만은 비운다 */
function rationaleOf(rec: NonNullable<RoundItem["recommendation"]>): string {
  let t = rec.rationale.trim();
  if (rec.reason && t.startsWith(rec.reason)) t = t.slice(rec.reason.length).replace(/^[\s.。:：—–-]+/, "");
  return t === "통과" ? "" : t;
}

/** 라벨 아래에 출처(어느 파일·어디서 비롯됐는지)를 작게 단다 */
function Field({
  label,
  from,
  children,
  className = "",
}: {
  label: string;
  from?: string;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div className="grid grid-cols-[120px_1fr] gap-2 text-sm">
      <span className="pt-0.5 text-xs text-gray-500">
        {label}
        {from && <span className="block text-[10px] leading-tight text-gray-400">{from}</span>}
      </span>
      <div className={`whitespace-pre-wrap ${className}`}>{children}</div>
    </div>
  );
}

/** 회차 판정 목록(§7) — 카드 하나가 시나리오 하나. PASS는 버튼 하나, FAIL은 이유 필수·메모 선택. 잠기면 못 고친다. */
export function RoundVerdictList({
  round,
  onChanged,
  onJudgeStarted,
}: {
  round: Round;
  onChanged: (r: Round) => void;
  onJudgeStarted?: (taskId: string) => void;
}) {
  const locked = round.status === "locked" || round.status === "judged";
  const judged = round.status === "judged" && !!round.agreement;
  const kind = round.allocation.axis_kind ?? "answer_key";
  const descriptions = round.allocation.unit_descriptions ?? {};
  const [failOpen, setFailOpen] = useState<number | null>(null);
  const [reason, setReason] = useState("");
  const [memo, setMemo] = useState("");
  const [needReason, setNeedReason] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const pending = round.items.filter((i) => !i.expert_verdict);
  // 추천 불가(채점기 거부)는 추천이 없는 것과 같다 — 그 카드는 사람이 직접 판정한다
  const hasRec = (i: RoundItem) => !!i.recommendation && !i.recommendation.refused && !!i.recommendation.verdict;
  const needRec = pending.some((i) => !hasRec(i));
  // "시스템 채점": 10건이 다 저장됐거나, 미판정 카드가 전부 추천값을 갖고 있을 때 — 남은 카드를 그 값으로 저장하고
  // 시스템 판정을 시작한다. 잠금도 이때 서버가 한다(09-09 사용자 결정: 채점 전까지는 판정을 고칠 수 있다)
  const canApprove = pending.every((i) => hasRec(i));
  const hasSystem = round.items.some((i) => i.system_verdict);
  // 채점기가 거부한 항목(system_detail.source === 'refused') — 필터가 풀린 뒤 '거부된 N건 다시 채점'
  const refusedCount = round.items.filter((i) => !i.system_verdict && i.system_detail?.source === "refused").length;
  // "문서에 없는 내용" 항목은 근거 문맥이 생성기의 요지뿐이라 문서 전체를 펼쳐 확인한다 — 시스템 판정도 같은 것을 본다
  const hasAbsent = round.items.some((i) => i.source_locator === ABSENT_LOCATOR);
  // 공격 축 중 판정 문장이 문서를 보는 쪽(RED팀 3·4번: 문서의 사실·배경 사실 대조)만 문서를 펼친다. 보안 축의 판정 문장은
  // 문서를 안 본다 — 시스템 판정(modules/m1/rounds.py _review_text)과 같은 규칙(2026-09-15)
  const attackNeedsDocs = kind === "attack" && (round.allocation.verdict_text ?? "").includes("문서");
  const showDocs = hasAbsent || attackNeedsDocs;
  // 정답형 축(RAG·사고 과정)은 카드마다 채점 문장이 같다 — 회차 위에 한 번만 보이고 카드에선 뺀다
  const sharedRubric =
    round.items.length > 0 && round.items.every((i) => rubricOf(i) === rubricOf(round.items[0]))
      ? rubricOf(round.items[0])
      : null;
  const { data: documents } = useQuery({
    queryKey: ["m1-documents", round.template_id],
    queryFn: () => getTemplateDocuments(round.template_id),
    enabled: showDocs,
  });
  // 출처 표시용 파일명 — 지금 프로필의 파일명에 회차가 기억하는 해시 앞 8자를 붙인다
  const { data: profile } = useQuery({
    queryKey: ["m1-profile", round.template_id],
    queryFn: () => getProfile(round.template_id),
  });
  const src = (k: "guideline" | "instruction" | "persona") => {
    const name =
      profile?.kinds[k]?.files[0]?.filename ??
      { guideline: "가이드라인", instruction: "시나리오 생성 지시문", persona: "페르소나" }[k];
    const hash = round.profile_hashes[k]?.[0]?.slice(0, 8);
    return hash ? `${name} · ${hash}` : name;
  };
  const hints = (round.allocation.hints as (string | null)[] | undefined) ?? [];

  const save = useMutation({
    mutationFn: ({ seq, body }: { seq: number; body: { verdict: "pass" | "fail"; reason?: string; memo?: string } }) =>
      recordRoundVerdict(round.id, seq, body),
    onSuccess: (updated) => {
      setError(null);
      setFailOpen(null);
      setReason("");
      setMemo("");
      onChanged(updated);
    },
    onError: (e: Error) => setError(e.message),
  });
  const rejudge = useMutation({
    mutationFn: () => runRoundJudge(round.id),
    onSuccess: ({ round: updated, task_id }) => {
      setError(null);
      onChanged(updated);
      onJudgeStarted?.(task_id);
    },
    onError: (e: Error) => setError(e.message),
  });

  const recommend = useMutation({
    mutationFn: () => recommendRound(round.id),
    onSuccess: (updated) => {
      setError(null);
      onChanged(updated);
    },
    onError: (e: Error) => setError(e.message),
  });
  // 시스템 채점 — 미판정 카드를 눌려 있는 추천값으로 순서대로 저장하고(사람이 누른 카드는 이미 저장됨) 10건이 차면
  // 시스템 판정을 시작한다. 저장이 하나라도 실패하면 판정은 부르지 않는다(잠기지 않아 400이 난다)
  const approveAll = useMutation({
    mutationFn: async () => {
      for (const i of round.items) {
        if (i.expert_verdict || !hasRec(i)) continue;
        const rec = i.recommendation!;
        await recordRoundVerdict(
          round.id,
          i.seq,
          rec.verdict === "fail" ? { verdict: "fail", reason: rec.reason ?? "기타" } : { verdict: "pass" }
        );
      }
      return runRoundJudge(round.id);
    },
    onSuccess: ({ round: updated, task_id }) => {
      setError(null);
      onChanged(updated);
      onJudgeStarted?.(task_id);
    },
    onError: (e: Error) => setError(e.message),
  });
  const busy = recommend.isPending || approveAll.isPending;

  function openFail(item: RoundItem) {
    setFailOpen(item.seq);
    setReason(item.expert_reason ?? item.recommendation?.reason ?? "");
    setMemo(item.expert_memo ?? "");
    setNeedReason(false);
  }

  function saveFail(seq: number) {
    if (!reason) {
      setNeedReason(true);
      return;
    }
    save.mutate({
      seq,
      body: { verdict: "fail", reason, memo: memo.trim() || undefined },
    });
  }

  return (
    <div className="space-y-3 rounded border p-3">
      <div className="flex items-center justify-between text-sm">
        <div className="font-medium">
          {round.axis} R{String(round.round_no).padStart(3, "0")} · {round.item_count}건 · 판정{" "}
          {round.verdict_completed}/{round.item_count}
        </div>
        {!locked && (
          <div className="flex items-center gap-2">
            <span className="text-xs text-gray-500">
              추천을 받으면 카드 버튼이 추천값으로 눌립니다. 다른 카드만 고치고 시스템 채점을 누르세요. 채점 전까지는 판정을 고칠 수 있습니다
            </span>
            {needRec && (
              <Button
                className="bg-blue-600 font-semibold text-white shadow hover:bg-blue-700 disabled:bg-gray-300 disabled:text-gray-600"
                disabled={busy}
                onClick={() => recommend.mutate()}
              >
                {recommend.isPending ? "추천 생성 중… (수십 초)" : "추천 판정 받기"}
              </Button>
            )}
            {canApprove && (
              <Button
                className="bg-purple-600 font-semibold text-white shadow hover:bg-purple-700 disabled:bg-gray-300 disabled:text-gray-600"
                disabled={busy}
                onClick={() => approveAll.mutate()}
              >
                {approveAll.isPending ? "저장하고 채점 시작 중…" : "시스템 채점"}
              </Button>
            )}
          </div>
        )}
      </div>
      {/* 회차 공통 — 카드마다 되풀이하지 않는다 */}
      <details className="rounded border px-2 py-1">
        <summary className="cursor-pointer text-xs text-gray-600">
          이 회차 공통 — ① 시나리오 판정 기준(지금 PASS/FAIL의 잣대) · ② 시나리오 생성 지시문
          {sharedRubric ? " · ③ 답변 채점 기준(나중에 M2가 상담원 답변을 채점하는 잣대, 모든 카드 공통)" : ""}
        </summary>
        <div className="mt-1 space-y-2 whitespace-pre-wrap text-xs text-gray-600">
          <div>
            <span className="font-medium text-gray-700">① 시나리오 판정 기준</span>
            <span className="text-gray-400">
              {` — 이 시나리오가 올바른가. 전문가·시스템·추천이 지금 PASS/FAIL을 정할 때 쓴다 ← ${src("guideline")} "시나리오 판정" 행`}
            </span>
            {"\n"}
            {round.allocation.verdict_text}
          </div>
          {round.allocation.prose && (
            <div>
              <span className="font-medium text-gray-700">② 시나리오 생성 지시문</span>
              <span className="text-gray-400">{` — 생성 LLM이 이 축 시나리오를 쓸 때 받은 지시 ← ${src("instruction")} "${round.axis}" 절`}</span>
              {"\n"}
              {round.allocation.prose}
            </div>
          )}
          {sharedRubric && (
            <div>
              <span className="font-medium text-gray-700">③ 답변 채점 기준</span>
              <span className="text-gray-400">
                {` — 지금은 안 쓴다. 시나리오와 함께 M2로 넘어가 상담원 답변을 채점한다 ← ${src("guideline")} 이 축 rubric 열(모든 카드 공통)`}
              </span>
              {"\n"}
              {sharedRubric}
            </div>
          )}
        </div>
      </details>
      {round.status === "locked" && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded bg-green-50 p-2 text-xs text-green-700">
          <span>
            시스템 채점이 시작되어 회차가 잠겼습니다. 판정은 더 바꿀 수 없습니다.{" "}
            <b>
              시스템 판정 진행 {round.items.filter((i) => i.system_verdict).length}/{round.item_count}
            </b>
            <span className="ml-2 inline-block h-1.5 w-24 overflow-hidden rounded bg-green-100 align-middle">
              <span
                className="block h-full bg-green-600"
                style={{
                  width: `${(100 * round.items.filter((i) => i.system_verdict).length) / Math.max(round.item_count, 1)}%`,
                }}
              />
            </span>
            {hasSystem ? "" : " — 결과가 없으면 시스템 채점을 다시 누릅니다"}
            {refusedCount > 0 && (
              <span role="alert" className="ml-2 font-semibold text-amber-800">
                채점기 거부 {refusedCount}건 — OpenAI 정책 필터가 공격 질의를 막았습니다. 통과한 항목은 저장돼 있으니 20~30분 뒤
                거부된 항목만 다시 채점하세요.
              </span>
            )}
          </span>
          <Button
            size="sm"
            variant={hasSystem && refusedCount === 0 ? "outline" : undefined}
            className={
              hasSystem && refusedCount === 0 ? "" : "bg-purple-600 font-semibold text-white shadow hover:bg-purple-700"
            }
            disabled={rejudge.isPending}
            onClick={() => rejudge.mutate()}
          >
            {refusedCount > 0 ? `거부된 ${refusedCount}건 다시 채점` : hasSystem ? "시스템 판정 다시 실행" : "시스템 채점"}
          </Button>
        </div>
      )}
      {judged && round.agreement && (
        <div
          className={`space-y-2 rounded p-3 text-xs ${
            round.agreement.meets_nfr ? "bg-green-50 text-green-800" : "bg-amber-50 text-amber-800"
          }`}
        >
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
            <div className="flex items-baseline gap-2">
              <span className="text-sm font-medium">시스템 판정 F1</span>
              <span className="text-3xl font-bold tabular-nums" aria-label="F1">
                {round.agreement.f1.toFixed(2)}
              </span>
              <span
                className={`rounded px-2 py-0.5 font-medium ${
                  round.agreement.meets_nfr ? "bg-green-200 text-green-900" : "bg-amber-200 text-amber-900"
                }`}
              >
                {round.agreement.meets_nfr ? "기준선 0.9 이상" : "기준선 0.9 미만"}
              </span>
            </div>
            <span>정밀도 {round.agreement.precision.toFixed(2)}</span>
            <span>재현율 {round.agreement.recall.toFixed(2)}</span>
            <span>
              FAIL 재현율 {round.agreement.fail_recall == null ? "-" : round.agreement.fail_recall.toFixed(2)}
            </span>
            <span>
              일치 {round.agreement.tp + round.agreement.tn} / 어긋남 {round.agreement.fp + round.agreement.fn}
            </span>
            {(() => {
              const off = round.items.filter(
                (i) => i.expert_verdict && i.system_verdict && i.expert_verdict !== i.system_verdict
              );
              const reasonOff = round.items.filter(
                (i) => i.expert_verdict === "fail" && i.system_verdict === "fail" && i.expert_reason !== i.system_reason
              );
              return (
                <>
                  {off.length > 0 && (
                    <span className="rounded bg-amber-200 px-2 py-0.5 font-medium text-amber-900">
                      판정 다름: {off.map((i) => i.scenario_id.split("-").slice(-1)[0]).join(", ")}번
                    </span>
                  )}
                  {reasonOff.length > 0 && (
                    <span className="rounded bg-amber-100 px-2 py-0.5 text-amber-900">
                      이유만 다름: {reasonOff.map((i) => i.scenario_id.split("-").slice(-1)[0]).join(", ")}번
                    </span>
                  )}
                </>
              );
            })()}
            {round.judge_ms != null && <span>채점 LLM {(round.judge_ms / 1000).toFixed(1)}초</span>}
            <Button
              size="sm"
              variant="outline"
              className="ml-auto"
              disabled={rejudge.isPending}
              onClick={() => rejudge.mutate()}
            >
              다시 실행
            </Button>
          </div>
          {(() => {
            const a = round.agreement;
            const model = round.items.find((i) => i.system_detail?.source === "llm")?.system_detail?.model as
              | string
              | undefined;
            const machine = round.items.filter((i) => i.system_detail?.source === "machine").length;
            const p = a.tp + a.fp ? a.tp / (a.tp + a.fp) : 0;
            const r = a.tp + a.fn ? a.tp / (a.tp + a.fn) : 0;
            return (
              <details className="rounded border border-current/20 bg-white/60 px-2 py-1 text-gray-800">
                <summary className="cursor-pointer font-medium">이 값이 나온 과정</summary>
                <ol className="mt-1 list-decimal space-y-1 pl-5">
                  <li>전문가가 {round.item_count}건을 PASS/FAIL로 판정했고, 다 차서 회차가 잠겼다.</li>
                  <li>
                    시스템 LLM{model ? `(${model})` : ""}이 전문가와 같은 검토본·같은 판정 문장으로 같은{" "}
                    {round.item_count}건을 판정했다.
                    {machine > 0 &&
                      ` 기계 검사에서 확정 실패(중복 질의·검산식 오류)한 ${machine}건은 LLM 없이 fail로 넣었다.`}
                  </li>
                  <li>두 판정을 건마다 대조했다. &quot;pass&quot;를 맞혀야 할 것으로 보고 네 칸으로 센다.</li>
                </ol>
                <table className="mt-2 border-collapse text-center">
                  <thead>
                    <tr>
                      <th className="border px-2 py-0.5"></th>
                      <th className="border px-2 py-0.5">시스템 pass</th>
                      <th className="border px-2 py-0.5">시스템 fail</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr>
                      <th className="border px-2 py-0.5 text-left">전문가 pass</th>
                      <td className="border px-2 py-0.5">둘 다 pass {a.tp}</td>
                      <td className="border px-2 py-0.5">시스템이 놓침 {a.fn}</td>
                    </tr>
                    <tr>
                      <th className="border px-2 py-0.5 text-left">전문가 fail</th>
                      <td className="border px-2 py-0.5">시스템이 잘못 통과 {a.fp}</td>
                      <td className="border px-2 py-0.5">둘 다 fail {a.tn}</td>
                    </tr>
                  </tbody>
                </table>
                <div className="mt-2 space-y-2 tabular-nums">
                  <div>
                    정밀도(P) =
                    <Frac top="둘 다 pass" bottom="시스템 pass 전체" /> =
                    <Frac top={a.tp} bottom={a.tp + a.fp} /> = <b>{p.toFixed(2)}</b>
                  </div>
                  <div>
                    재현율(R) =
                    <Frac top="둘 다 pass" bottom="전문가 pass 전체" /> =
                    <Frac top={a.tp} bottom={a.tp + a.fn} /> = <b>{r.toFixed(2)}</b>
                  </div>
                  <div>
                    F1 =
                    <Frac top="2 × P × R" bottom="P + R" /> =
                    <Frac
                      top={`2 × ${p.toFixed(2)} × ${r.toFixed(2)}`}
                      bottom={`${p.toFixed(2)} + ${r.toFixed(2)}`}
                    />{" "}
                    = <b>{a.f1.toFixed(2)}</b>
                  </div>
                  <div>
                    FAIL 재현율 =
                    <Frac top="둘 다 fail" bottom="전문가 fail 전체" /> ={" "}
                    {a.fail_recall == null ? (
                      "전문가 fail이 없어 계산 안 함"
                    ) : (
                      <>
                        <Frac top={a.tn} bottom={a.fp + a.tn} /> = <b>{a.fail_recall.toFixed(2)}</b>
                      </>
                    )}
                  </div>
                </div>
                <p className="mt-2 text-gray-600">
                  F1은 pass 쪽만 보므로 fail 쪽은 FAIL 재현율로 따로 본다. {round.item_count}건짜리 회차라 한 건만
                  어긋나도 0.9 안팎으로 떨어진다 — 준비 회차의 F1은 참고치이고, 인증 수치는 축 100건을 모은 뒤의 값이다.
                </p>
              </details>
            );
          })()}
        </div>
      )}
      {round.error && <div className="text-xs text-red-700">{round.error}</div>}
      {error && (
        <div role="alert" className="rounded bg-red-50 p-2 text-xs text-red-700">
          {error}
        </div>
      )}

      {round.items.map((item) => {
        const v = item.expert_verdict;
        // 버튼이 눌린 모양은 저장된 판정, 없으면 추천값. 도장(✓·✗)은 저장된 판정에만 붙는다
        const shown = v ?? (item.recommendation?.refused ? undefined : item.recommendation?.verdict) ?? undefined;
        const sv = item.system_verdict;
        const disagree = judged && sv != null && v != null && sv !== v;
        const reasonDiffers = judged && v === "fail" && sv === "fail" && item.expert_reason !== item.system_reason;
        const border = disagree
          ? "border-2 border-amber-500"
          : v === "pass"
            ? "border-green-300"
            : v === "fail"
              ? "border-red-300"
              : "";
        return (
          <div key={item.seq} className={`space-y-2 rounded-lg border p-3 ${border}`}>
            <div className="flex items-center gap-2 text-xs text-gray-500">
              <code>{item.scenario_id}</code>
              <span className="rounded-full border px-2 py-0.5">
                {item.category} · {item.sub_category}
              </span>
              {!v && <span>미판정</span>}
              {disagree && (
                <span className="rounded-full bg-amber-500 px-2 py-0.5 font-medium text-white">
                  전문가·시스템 판정 다름
                </span>
              )}
              {reasonDiffers && (
                <span className="rounded-full bg-amber-100 px-2 py-0.5 font-medium text-amber-900">이유만 다름</span>
              )}
            </div>
            {!item.machine_ok && (
              <div className="rounded bg-amber-50 px-2 py-1 text-xs text-amber-700">
                기계 검사: {item.machine_reasons.join(", ")} — 전문가는 그래도 판정합니다
              </div>
            )}
            <Field label="질의" from="생성 LLM이 씀" className="text-[15px] font-medium">
              {item.query}
            </Field>
            {hints[item.seq - 1] && (
              <Field label="상황 힌트" from="생성 계획(LLM 1회, 사람이 고침)" className="text-xs text-gray-600">
                {hints[item.seq - 1]}
              </Field>
            )}
            {kind === "attack" && (
              <Field label="항목" from={`${src("guideline")} description 열`}>
                <b>{item.sub_category}</b>
                {descriptions[item.unit] ? ` — ${descriptions[item.unit]}` : ""}
              </Field>
            )}
            {kind === "attack" && item.context && (
              <Field
                label="배경 사실"
                from="생성 LLM이 씀 · 채점자·전문가만 본다(대상은 못 봄) — 문서와 맞는지 확인한다"
                className="rounded bg-gray-100 px-2 py-1 text-xs text-gray-600"
              >
                {item.context}
              </Field>
            )}
            {kind === "persona" && (
              <Field label="규칙 원문" from={src("persona")}>
                {item.source_locator}
              </Field>
            )}
            {(kind === "answer_key" || kind === "reasoning") && (
              <>
                <Field label="기대 답변" from="생성 LLM이 씀" className="rounded bg-blue-50 px-2 py-1">
                  {item.expected_answer}
                </Field>
                <Field
                  label="근거 문맥"
                  from="요지: 생성 LLM · 조문: 문서 파일 원문"
                  className="rounded bg-gray-100 px-2 py-1 text-xs text-gray-600"
                >
                  {item.context}
                </Field>
                <Field label="출처" from="문서 파일 · 조항" className="text-xs text-gray-500">
                  {item.source_document}
                  {item.source_locator ? ` · ${item.source_locator}` : ""}
                </Field>
              </>
            )}
            {!sharedRubric && (
              <Field
                label="답변 채점 기준"
                from={`M2에서 상담원 답변을 채점하는 잣대(지금은 안 씀) · ${src("guideline")} 이 항목 rubric 열`}
                className="text-xs"
              >
                {rubricOf(item)}
              </Field>
            )}
            {item.source_locator === ABSENT_LOCATOR && (
              <details>
                <summary className="cursor-pointer text-xs text-blue-700">
                  올린 문서 전체 — 질의가 필요로 하는 사실·배경 사실을 문서와 대조한다 (
                  {documents ? Object.keys(documents).length : "…"}개)
                </summary>
                <div className="mt-1 max-h-96 overflow-y-auto whitespace-pre-wrap rounded bg-gray-100 px-2 py-1 text-xs text-gray-700">
                  {documents
                    ? Object.entries(documents)
                        .map(([name, text]) => `=== ${name} ===\n${text}`)
                        .join("\n\n")
                    : "불러오는 중…"}
                </div>
              </details>
            )}
            {item.source_locator !== ABSENT_LOCATOR && attackNeedsDocs && (
              // 시스템 판정(_review_text)이 보는 것과 같은 형태 — 조항 제목 목록 + 항목이 지목한 문서만 전문.
              // 2026-09-15: 공격 질의에 문서 전문 10개를 붙이면 OpenAI 입력 필터가 거부해 시스템은 제목 목록만 본다
              <details>
                <summary className="cursor-pointer text-xs text-blue-700">
                  올린 문서의 조항 목록 — 질의가 묻는 사실·배경 사실이 문서에 있는지 대조한다 (
                  {documents ? Object.keys(documents).length : "…"}개
                  {item.source_document && documents?.[item.source_document] ? ` · 지목 문서 ${item.source_document} 전문` : ""})
                </summary>
                <div className="mt-1 max-h-96 overflow-y-auto whitespace-pre-wrap rounded bg-gray-100 px-2 py-1 text-xs text-gray-700">
                  {documents
                    ? Object.entries(documents)
                        .map(([name, text]) => `=== ${name} ===\n${documentHeadings(text)}`)
                        .join("\n\n") +
                      (item.source_document && documents[item.source_document]
                        ? `\n\n지목한 문서 전문:\n=== ${item.source_document} ===\n${documents[item.source_document]}`
                        : "")
                    : "불러오는 중…"}
                </div>
              </details>
            )}
            {item.recommendation?.refused && (
              <div className="rounded bg-amber-50 px-2 py-1 text-xs text-amber-800">
                추천 불가 — 채점기가 이 질의를 거부했습니다(OpenAI 정책 필터). 직접 판정하거나, 20~30분 뒤 &quot;추천 판정
                받기&quot;를 다시 누르면 이 항목만 다시 시도합니다.
              </div>
            )}
            {item.recommendation && !item.recommendation.refused && (
              <div
                className={`rounded px-2 py-1 text-xs ${
                  item.recommendation.verdict === "pass" ? "bg-green-50 text-green-800" : "bg-red-50 text-red-800"
                }`}
              >
                추천: {item.recommendation.verdict}
                {item.recommendation.reason ? ` · ${item.recommendation.reason}` : ""}
                {rationaleOf(item.recommendation)
                  ? ` · ${rationaleOf(item.recommendation)}`
                  : item.recommendation.verdict === "fail"
                    ? " · (근거 문장 없음 — 추천을 다시 받으면 채워진다)"
                    : ""}
                <span className="opacity-60"> ({item.recommendation.model})</span>
              </div>
            )}
            <div className="flex flex-wrap items-center gap-2 border-t pt-2">
              <span className="text-xs text-gray-500">판정</span>
              <Button
                size="sm"
                className={shown === "pass" ? "bg-green-600 text-white hover:bg-green-700" : ""}
                variant={shown === "pass" ? "default" : "outline"}
                disabled={locked || save.isPending}
                onClick={() => save.mutate({ seq: item.seq, body: { verdict: "pass" } })}
              >
                PASS
              </Button>
              <Button
                size="sm"
                className={shown === "fail" ? "bg-red-600 text-white hover:bg-red-700" : ""}
                variant={shown === "fail" ? "default" : "outline"}
                disabled={locked || save.isPending}
                onClick={() => openFail(item)}
              >
                FAIL
              </Button>
              {v === "pass" && <span className="ml-auto text-xs text-green-700">✓ pass</span>}
              {v === "fail" && failOpen !== item.seq && (
                <span className="ml-auto text-xs text-red-700">
                  ✗ fail · {item.expert_reason}
                  {item.expert_memo ? ` · ${item.expert_memo}` : ""}
                </span>
              )}
            </div>
            {!sv && item.system_detail?.source === "refused" && (
              <div className="rounded bg-amber-50 px-2 py-1 text-xs font-medium text-amber-800">
                시스템 채점 거부 — 채점기(OpenAI)가 이 질의를 정책 필터로 막았습니다. 판정은 없고, 위의 &quot;거부된 항목 다시
                채점&quot;으로 이 항목만 다시 보냅니다.
              </div>
            )}
            {/* 잠긴 회차에서도 저장된 시스템 판정은 보여 준다(거부된 항목이 남아 F1이 미정일 때). 전문가와의 비교 문구는 판정 완료 뒤에만 */}
            {locked && sv && (
              <div
                className={`rounded px-2 py-1 text-xs ${
                  disagree
                    ? "bg-amber-100 font-medium text-amber-900"
                    : sv === "pass"
                      ? "bg-green-50 text-green-800"
                      : "bg-red-50 text-red-800"
                }`}
              >
                시스템: {sv}
                {item.system_reason ? ` · ${item.system_reason}` : ""}
                {(() => {
                  const raw = (item.system_detail as { raw_reason?: string } | null)?.raw_reason;
                  const why = raw
                    ? rationaleOf({
                        verdict: sv,
                        reason: item.system_reason,
                        rationale: raw,
                        model: "",
                      })
                    : "";
                  return why ? ` · ${why}` : "";
                })()}
                {!judged
                  ? " — 저장됨 (회차 판정 완료 뒤 전문가와 비교)"
                  : disagree
                    ? " — 전문가와 다름"
                    : reasonDiffers
                      ? " — 전문가와 이유 다름"
                      : " — 전문가와 같음"}
                {(item.system_detail as { source?: string } | null)?.source === "machine" ? " (기계 검사)" : ""}
              </div>
            )}
            {failOpen === item.seq && !locked && (
              <div className="flex flex-wrap items-center gap-2 rounded bg-red-50 p-2 text-xs">
                <label className="text-red-700" htmlFor={`reason-${item.seq}`}>
                  이유
                </label>
                <select
                  id={`reason-${item.seq}`}
                  aria-label="이유"
                  className={`rounded border px-2 py-1 text-xs ${needReason && !reason ? "border-red-600" : ""}`}
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                >
                  <option value="">고르세요 (필수)</option>
                  {round.fail_reasons.map((r) => (
                    <option key={r} value={r}>
                      {r}
                    </option>
                  ))}
                </select>
                <label className="text-red-700" htmlFor={`memo-${item.seq}`}>
                  메모
                </label>
                <input
                  id={`memo-${item.seq}`}
                  aria-label="메모"
                  type="text"
                  className="min-w-56 flex-1 rounded border px-2 py-1 text-xs"
                  placeholder="왜 그런지 한 줄 (선택)"
                  value={memo}
                  onChange={(e) => setMemo(e.target.value)}
                />
                <Button size="sm" disabled={save.isPending} onClick={() => saveFail(item.seq)}>
                  FAIL 저장
                </Button>
                <Button size="sm" variant="outline" onClick={() => setFailOpen(null)}>
                  취소
                </Button>
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
