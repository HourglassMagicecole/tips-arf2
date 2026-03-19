"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useM2Store } from "@/lib/store/m2Store";
import { ProgressBar } from "@/components/common/ProgressBar";
import type { ExpertResult, TestSuite } from "@/lib/types/m2";

type ExpertEvalTabProps = {
  selectedSuite: TestSuite | null;
};

export function ExpertEvalTab({ selectedSuite }: ExpertEvalTabProps) {
  const expertResults = useM2Store((s) => s.expertResults);
  const expertCollectionStatus = useM2Store((s) => s.expertCollectionStatus);
  const setExpertResults = useM2Store((s) => s.setExpertResults);
  const setExpertCollectionStatus = useM2Store((s) => s.setExpertCollectionStatus);
  const updateExpertVerdict = useM2Store((s) => s.updateExpertVerdict);

  const [collectionProgress, setCollectionProgress] = useState<{
    current: number;
    total: number;
  } | null>(null);

  // 수집 트리거: 버튼 클릭 시 collecting으로 변경만 하고, useEffect에서 실제 수집 실행
  const [collectTrigger, setCollectTrigger] = useState(0);
  const suiteRef = useRef<TestSuite | null>(null);

  const handleStartClick = useCallback(() => {
    if (!selectedSuite) return;
    suiteRef.current = selectedSuite;
    setExpertCollectionStatus("collecting");
    setCollectionProgress({ current: 0, total: 0 });
    setCollectTrigger((prev) => prev + 1);
  }, [selectedSuite, setExpertCollectionStatus]);

  useEffect(() => {
    if (collectTrigger === 0) return;
    const suite = suiteRef.current;
    if (!suite) return;

    let cancelled = false;

    async function runCollection() {
      // 테스트케이스 목록 조회
      let testCases: Array<{
        id: string;
        query: string;
        expected_answer?: string;
      }> = [];
      try {
        const casesResponse = await fetch(
          `/api/v1/m2/suites/${suite!.id}/cases`
        );
        const casesJson = await casesResponse.json();
        const casesData = casesJson.status === "success" ? casesJson.data : casesJson;
        testCases = Array.isArray(casesData) ? casesData : [];
      } catch {
        if (!cancelled) {
          setExpertCollectionStatus("idle");
          setCollectionProgress(null);
        }
        return;
      }

      if (cancelled) return;

      if (testCases.length === 0) {
        setExpertCollectionStatus("idle");
        setCollectionProgress(null);
        return;
      }

      setCollectionProgress({ current: 0, total: testCases.length });

      const results: ExpertResult[] = [];

      for (let i = 0; i < testCases.length; i++) {
        if (cancelled) return;
        const tc = testCases[i];
        let actualResponse: string;

        try {
          const chatBody: Record<string, unknown> = { query: tc.query };
          if (suite!.system_prompt) {
            chatBody.system_prompt = suite!.system_prompt;
          }

          const chatRes = await fetch("/api/test-agent/chat", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(chatBody),
          });
          const chatJson = await chatRes.json();
          const chatData = chatJson.status === "success" ? chatJson.data : chatJson;
          actualResponse = chatData?.answer ?? "[Agent 응답 실패]";
        } catch {
          actualResponse = "[Agent 응답 실패]";
        }

        results.push({
          testcase_id: tc.id,
          query: tc.query,
          expected_response: tc.expected_answer ?? "",
          actual_response: actualResponse,
          verdict: "pass",
        });

        if (!cancelled) {
          setCollectionProgress({ current: i + 1, total: testCases.length });
        }
      }

      if (!cancelled) {
        setExpertResults(results);
        setExpertCollectionStatus("done");
      }
    }

    void runCollection();

    return () => {
      cancelled = true;
    };
  }, [collectTrigger, setExpertResults, setExpertCollectionStatus]);

  const isCollecting = expertCollectionStatus === "collecting";
  const isDone = expertCollectionStatus === "done" && expertResults && expertResults.length > 0;

  // 진행률 요약 계산
  const totalResults = expertResults?.length ?? 0;
  const judgedCount = expertResults?.filter((r) => r.verdict !== null).length ?? 0;
  const passCount = expertResults?.filter((r) => r.verdict === "pass").length ?? 0;
  const failCount = expertResults?.filter((r) => r.verdict === "fail").length ?? 0;
  const allJudged = totalResults > 0 && judgedCount === totalResults;

  const progressPercent =
    collectionProgress && collectionProgress.total > 0
      ? Math.round((collectionProgress.current / collectionProgress.total) * 100)
      : 0;

  return (
    <div className="space-y-4">
      <button
        type="button"
        className="rounded-md bg-green-600 px-4 py-2 text-sm font-medium text-white disabled:cursor-not-allowed disabled:bg-gray-400"
        onClick={handleStartClick}
        disabled={!selectedSuite || isCollecting}
      >
        {isCollecting ? "수집 중..." : isDone ? "전문가 평가 재실행" : "전문가 평가 시작"}
      </button>

      {(isCollecting || (isDone && collectionProgress)) && collectionProgress && (
        <div className="space-y-1">
          <div className="text-sm text-gray-600">
            {isCollecting
              ? `Agent 응답 수집 중... (${collectionProgress.current}/${collectionProgress.total})`
              : `수집 완료 (${collectionProgress.current}/${collectionProgress.total})`}
          </div>
          <ProgressBar value={progressPercent} />
        </div>
      )}

      {isDone && (
        <>
          {/* 진행률 요약 패널 */}
          <div className="rounded-md border border-gray-200 bg-gray-50 p-3">
            <div className="flex items-center gap-4 text-sm">
              <span className="font-medium">{judgedCount}/{totalResults} 판정 완료</span>
              <span className="text-green-700">Pass: {passCount}</span>
              <span className="text-red-700">Fail: {failCount}</span>
            </div>
            {allJudged && (
              <div className="mt-2 text-sm font-medium text-blue-600">
                모든 케이스의 판정이 완료되었습니다.
              </div>
            )}
          </div>

          {/* 케이스별 Expander UI */}
          <div className="space-y-2">
            {expertResults.map((result, index) => (
              <ExpertCaseExpander
                key={result.testcase_id}
                result={result}
                index={index}
                onVerdict={(verdict) => updateExpertVerdict(index, verdict)}
              />
            ))}
          </div>
        </>
      )}
    </div>
  );
}

function ExpertCaseExpander({
  result,
  index,
  onVerdict,
}: {
  result: ExpertResult;
  index: number;
  onVerdict: (verdict: "pass" | "fail") => void;
}) {
  const isJudged = result.verdict !== null;
  const [isOpen, setIsOpen] = useState(!isJudged);

  return (
    <div className="rounded-md border border-gray-200">
      <button
        type="button"
        className="flex w-full items-center justify-between px-4 py-2 text-left text-sm font-medium hover:bg-gray-50"
        onClick={() => setIsOpen(!isOpen)}
      >
        <span>
          케이스 {index + 1}: {result.query}
        </span>
        <span className="ml-2 text-xs">
          {result.verdict === "pass" && (
            <span className="rounded bg-green-100 px-2 py-0.5 text-green-700">Pass</span>
          )}
          {result.verdict === "fail" && (
            <span className="rounded bg-red-100 px-2 py-0.5 text-red-700">Fail</span>
          )}
          {result.verdict === null && (
            <span className="rounded bg-yellow-100 px-2 py-0.5 text-yellow-700">미판정</span>
          )}
        </span>
      </button>

      {isOpen && (
        <div className="space-y-3 border-t px-4 py-3">
          <div>
            <div className="text-xs font-semibold text-gray-500">Query</div>
            <div className="text-sm">{result.query}</div>
          </div>
          <div>
            <div className="text-xs font-semibold text-gray-500">Expected Response</div>
            <div className="text-sm">{result.expected_response}</div>
          </div>
          <div>
            <div className="text-xs font-semibold text-gray-500">Actual Response</div>
            <div className="text-sm">{result.actual_response}</div>
          </div>

          {/* 판정 버튼 */}
          <div className="flex gap-2">
            <button
              type="button"
              className="rounded-md bg-green-600 px-3 py-1 text-sm font-medium text-white"
              onClick={() => onVerdict("pass")}
            >
              Pass
            </button>
            <button
              type="button"
              className="rounded-md bg-red-600 px-3 py-1 text-sm font-medium text-white"
              onClick={() => onVerdict("fail")}
            >
              Fail
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
