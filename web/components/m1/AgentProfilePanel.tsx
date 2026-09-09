"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getProfile, listTemplates, uploadProfileFiles } from "@/lib/api/m1";
import type { ProfileKind, ProfileKindItem, ProfileResponse } from "@/lib/types/m1";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { formatDate } from "@/lib/utils/formatters";

/** 표시 순서 = 설계 §4 표 순서. documents만 여러 파일. */
const KINDS: { kind: ProfileKind; label: string; hint: string; multiple: boolean; accept: string }[] = [
  { kind: "documents", label: "문서", hint: "여러 개, md", multiple: true, accept: ".md,.txt" },
  { kind: "persona", label: "페르소나", hint: "1개, md", multiple: false, accept: ".md,.txt" },
  { kind: "guideline", label: "채점 가이드라인", hint: "1개, CSV", multiple: false, accept: ".csv" },
  { kind: "instruction", label: "시나리오 생성 지시문", hint: "1개, md", multiple: false, accept: ".md,.txt" },
];

/** 지시문 표 한 축: "규칙마다 4" / "항목마다 6" / 고정 건수 합(100) */
function axisText(units: Record<string, number>): string {
  const perUnit = Object.entries(units).filter(([u]) => u.endsWith("마다")).map(([u, n]) => `${u} ${n}`);
  const fixed = Object.entries(units).filter(([u]) => !u.endsWith("마다")).reduce((a, [, n]) => a + n, 0);
  return [...perUnit, ...(fixed ? [String(fixed)] : [])].join(" ");
}

/** 서버 summary(dict)를 사람 말로. 키는 modules/m1/profile.py `_summary`와 같다. */
function describe(kind: ProfileKind, s: Record<string, unknown>): string {
  switch (kind) {
    case "documents": {
      const warns = (s.warnings as string[]) ?? [];
      return `${s.files}개 · 조문 ${s.sections}개${warns.length ? ` · 경고 ${warns.length}` : ""}`;
    }
    case "persona":
      return `규칙 ${s.rules}개 (${Object.entries(s.sections as Record<string, number>)
        .map(([k, v]) => `${k} ${v}`)
        .join(" · ")})`;
    case "guideline":
      return `${s.rows}줄 · ${(s.categories as string[]).length}축 · 시나리오 판정 ${s.verdict_rows}`;
    case "instruction": {
      const axes = s.axes as Record<string, Record<string, number>>;
      return (
        `축 ${Object.keys(axes).length} · ` +
        Object.entries(axes)
          .map(([axis, units]) => `${axis} ${axisText(units)}`)
          .join(" / ")
      );
    }
  }
}

type Rejection = { message: string; details?: Record<string, unknown> };

export function AgentProfilePanel() {
  const qc = useQueryClient();
  const [templateId, setTemplateId] = useState("");
  // 골라 둔 파일·거부 메시지는 템플릿에 묶는다 — 템플릿이 바뀌면(지우고 새로 만든 뒤 포함) 옛 것은 안 보인다
  const [picked, setPicked] = useState<Partial<Record<ProfileKind, { templateId: string; files: File[] }>>>({});
  const [rejected, setRejected] = useState<Partial<Record<ProfileKind, Rejection & { templateId: string }>>>({});

  const { data: templates } = useQuery({ queryKey: ["templates"], queryFn: () => listTemplates() });
  const effectiveId = templateId || templates?.[0]?.id || "";
  const { data: profile } = useQuery({
    queryKey: ["m1-profile", effectiveId],
    queryFn: () => getProfile(effectiveId),
    enabled: !!effectiveId,
  });

  const upload = useMutation({
    mutationFn: ({ kind, files }: { kind: ProfileKind; files: File[] }) =>
      uploadProfileFiles(effectiveId, kind, files),
    onSuccess: (data: ProfileResponse, { kind }) => {
      qc.setQueryData(["m1-profile", effectiveId], data);
      setRejected((r) => ({ ...r, [kind]: undefined }));
      setPicked((p) => ({ ...p, [kind]: undefined }));
    },
    onError: (err: Error & { details?: Record<string, unknown> }, { kind }) => {
      setRejected((r) => ({ ...r, [kind]: { templateId: effectiveId, message: err.message, details: err.details } }));
    },
  });

  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between">
        <CardTitle>Agent 프로필</CardTitle>
        <label className="flex items-center gap-2 text-sm text-gray-500">
          템플릿
          <select
            className="rounded border px-2 py-1 text-sm text-gray-900"
            value={effectiveId}
            onChange={(e) => setTemplateId(e.target.value)}
          >
            {templates?.map((t) => (
              <option key={t.id} value={t.id}>
                {t.agent_type}
              </option>
            ))}
          </select>
        </label>
      </CardHeader>
      <CardContent>
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-xs text-gray-500">
              <th className="py-1">종류</th>
              <th className="py-1">파일</th>
              <th className="py-1">상태</th>
            </tr>
          </thead>
          <tbody>
            {KINDS.map(({ kind, label, hint, multiple, accept }) => {
              const item: ProfileKindItem | null | undefined = profile?.kinds[kind];
              const pick = picked[kind];
              const files = pick?.templateId === effectiveId ? pick.files : [];
              const rej = rejected[kind]?.templateId === effectiveId ? rejected[kind] : undefined;
              return (
                <tr key={kind} className="border-t align-top">
                  <td className="w-40 py-3 font-medium">
                    {label}
                    <span className="block text-xs font-normal text-gray-500">{hint}</span>
                  </td>
                  <td className="w-80 py-3">
                    <div className="flex flex-wrap items-center gap-2">
                      {/* file input은 브라우저가 값을 쥐고 있어 state를 비워도 파일명이 남는다 —
                          템플릿이 바뀌거나 올리기가 끝나면 key를 바꿔 새로 만든다 */}
                      <input
                        key={`${kind}:${effectiveId}:${item?.uploaded_at ?? ""}`}
                        aria-label={`${label} 파일`}
                        type="file"
                        accept={accept}
                        multiple={multiple}
                        className="text-xs"
                        onChange={(e) =>
                          setPicked((p) => ({
                            ...p,
                            [kind]: { templateId: effectiveId, files: Array.from(e.target.files ?? []) },
                          }))
                        }
                      />
                      <Button
                        size="sm"
                        disabled={!effectiveId || files.length === 0 || upload.isPending}
                        onClick={() => upload.mutate({ kind, files })}
                      >
                        올리기
                      </Button>
                    </div>
                  </td>
                  <td className="py-3">
                    {item ? (
                      <div className="space-y-1">
                        <span className="rounded-full bg-green-50 px-2 py-0.5 text-xs font-medium text-green-700">
                          올림
                        </span>
                        <div>{describe(kind, item.summary)}</div>
                        <div className="text-xs text-gray-500">
                          {item.files.length > 3
                            ? `${item.files.slice(0, 3).map((f) => f.filename).join(", ")} … (${item.files.length})`
                            : item.files.map((f) => f.filename).join(", ")}
                        </div>
                        <div className="text-xs text-gray-500">
                          sha256 <code>{item.files[0].sha256.slice(0, 8)}…</code> · {formatDate(item.uploaded_at)}
                        </div>
                      </div>
                    ) : (
                      <span className="rounded-full border px-2 py-0.5 text-xs text-gray-500">없음</span>
                    )}
                    {rej && (
                      <div role="alert" className="mt-2 space-y-1 rounded bg-red-50 p-2 text-xs text-red-700">
                        <div>올리지 않았습니다. {rej.message} 이전 파일은 그대로입니다.</div>
                        {typeof rej.details?.persona_text === "string" && (
                          <div>페르소나: {String(rej.details.persona_text)}</div>
                        )}
                        {typeof rej.details?.closest_description === "string" && (
                          <div>가이드라인: {String(rej.details.closest_description)}</div>
                        )}
                      </div>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        <div className="mt-3 flex items-center gap-2 border-t pt-3 text-sm">
          <span className={`inline-block h-2 w-2 rounded-full ${profile?.complete ? "bg-green-600" : "bg-amber-500"}`} />
          {profile?.complete
            ? "4종이 갖춰졌습니다. 해시가 기록되었고, 회차 도중 파일이 바뀌면 회차를 잇지 못합니다."
            : "아직 안 올린 종류가 있습니다. 4종이 갖춰져야 회차를 시작할 수 있습니다."}
        </div>
      </CardContent>
    </Card>
  );
}
