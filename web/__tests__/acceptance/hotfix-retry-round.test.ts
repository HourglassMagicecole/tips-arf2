/**
 * Hotfix: M1/M2 성능 평가 라운드 재시도 — Regression 테스트
 *
 * 1. 재시도 없이 정상 라운드 진행 시 기존 동작 유지
 * 2. 재시도 후 다음 라운드 진행 시 라운드 번호 정상 증가
 * 3. 재시도 후 measurements에서 해당 라운드 데이터가 교체(overwrite)되었는지 확인
 */

import { describe, it, expect, beforeEach } from "vitest";
import { act } from "@testing-library/react";

// --- M2 Store ---
import { useM2PerfStore } from "@/lib/store/m2PerfStore";

// --- M1 Store ---
import { useM1PerfStore } from "@/lib/store/m1PerfStore";

describe("M2 PerfStore — retryRound regression", () => {
  beforeEach(() => {
    act(() => {
      useM2PerfStore.getState().reset();
    });
  });

  it("정상 라운드 진행 시 기존 동작 유지 (재시도 없음)", () => {
    act(() => {
      useM2PerfStore.getState().startMeasurement();
    });

    const s1 = useM2PerfStore.getState();
    expect(s1.currentRound).toBe(1);

    // 라운드 1 기록
    act(() => {
      useM2PerfStore.getState().recordRound(100, 0.9, 0.1);
    });

    const s2 = useM2PerfStore.getState();
    expect(s2.measurements.speed).toHaveLength(1);
    expect(s2.measurements.speed[0].round).toBe(1);
    expect(s2.roundHistory).toHaveLength(1);

    // 다음 라운드
    act(() => {
      useM2PerfStore.getState().nextRound();
    });

    const s3 = useM2PerfStore.getState();
    expect(s3.currentRound).toBe(2);
    expect(s3.autoEvalStatus).toBe("idle");
    expect(s3.roundExpertResults).toBeNull();
  });

  it("재시도 시 현재 라운드 데이터가 초기화된다", () => {
    act(() => {
      useM2PerfStore.getState().startMeasurement();
    });

    // 라운드 1 기록
    act(() => {
      useM2PerfStore.getState().setExpertResults([
        { testcase_id: "t1", query: "q", expected_response: "e", actual_response: "a", verdict: "pass" },
      ]);
      useM2PerfStore.getState().recordRound(100, 0.9, 0.1);
    });

    expect(useM2PerfStore.getState().measurements.speed).toHaveLength(1);
    expect(useM2PerfStore.getState().roundHistory).toHaveLength(1);

    // 재시도
    act(() => {
      useM2PerfStore.getState().retryRound();
    });

    const s = useM2PerfStore.getState();
    expect(s.currentRound).toBe(1); // 라운드 번호 유지
    expect(s.autoEvalStatus).toBe("idle");
    expect(s.expertCollectionStatus).toBe("idle");
    expect(s.roundExpertResults).toBeNull();
    expect(s.roundAutoSnapshot).toBeNull();
    // measurements에서 라운드 1 데이터 제거
    expect(s.measurements.speed).toHaveLength(0);
    expect(s.measurements.accuracy).toHaveLength(0);
    expect(s.measurements.loss).toHaveLength(0);
    expect(s.roundHistory).toHaveLength(0);
  });

  it("재시도 후 다음 라운드 진행 시 라운드 번호 정상 증가", () => {
    act(() => {
      useM2PerfStore.getState().startMeasurement();
    });

    // 라운드 1 기록 → 재시도 → 다시 기록 → 다음 라운드
    act(() => {
      useM2PerfStore.getState().recordRound(100, 0.8, 0.2);
    });
    act(() => {
      useM2PerfStore.getState().retryRound();
    });
    act(() => {
      useM2PerfStore.getState().recordRound(120, 0.95, 0.05);
    });
    act(() => {
      useM2PerfStore.getState().nextRound();
    });

    const s = useM2PerfStore.getState();
    expect(s.currentRound).toBe(2);
    // 재시도 후 새 데이터로 overwrite
    expect(s.measurements.speed).toHaveLength(1);
    expect(s.measurements.speed[0].value).toBe(120);
    expect(s.measurements.accuracy[0].value).toBe(0.95);
  });

  it("재시도 후 measurements에서 해당 라운드 데이터가 교체(overwrite)된다", () => {
    act(() => {
      useM2PerfStore.getState().startMeasurement();
    });

    // 라운드 1 기록
    act(() => {
      useM2PerfStore.getState().recordRound(100, 0.8, 0.2);
    });

    // 다음 라운드로 이동 후 라운드 2 기록
    act(() => {
      useM2PerfStore.getState().nextRound();
      useM2PerfStore.getState().recordRound(200, 0.7, 0.3);
    });

    expect(useM2PerfStore.getState().measurements.speed).toHaveLength(2);

    // 라운드 2에서 재시도
    act(() => {
      useM2PerfStore.getState().retryRound();
    });

    // 라운드 1 데이터는 유지, 라운드 2 데이터만 제거
    const s1 = useM2PerfStore.getState();
    expect(s1.measurements.speed).toHaveLength(1);
    expect(s1.measurements.speed[0].round).toBe(1);
    expect(s1.roundHistory).toHaveLength(1);
    expect(s1.roundHistory[0].round).toBe(1);

    // 새로운 라운드 2 데이터 기록
    act(() => {
      useM2PerfStore.getState().recordRound(250, 0.85, 0.15);
    });

    const s2 = useM2PerfStore.getState();
    expect(s2.measurements.speed).toHaveLength(2);
    expect(s2.measurements.speed[1].round).toBe(2);
    expect(s2.measurements.speed[1].value).toBe(250);
  });
});

describe("M1 PerfStore — retryRound regression", () => {
  beforeEach(() => {
    act(() => {
      useM1PerfStore.getState().reset();
    });
  });

  it("정상 라운드 진행 시 기존 동작 유지 (재시도 없음)", () => {
    act(() => {
      useM1PerfStore.getState().startMeasurement();
    });

    const s1 = useM1PerfStore.getState();
    expect(s1.currentRound).toBe(1);

    // 라운드 1 벤치마크 기록
    act(() => {
      useM1PerfStore.getState().setRoundResult(
        [{ id: "tc1", question: "q", expected_answer: "a", difficulty: "easy", gold_label: "PASSED" }] as any,
        100,
      );
      useM1PerfStore.getState().recordBenchmark(0.9);
    });

    const s2 = useM1PerfStore.getState();
    expect(s2.measurements.speed).toHaveLength(1);
    expect(s2.roundHistory).toHaveLength(1);

    // 다음 라운드
    act(() => {
      useM1PerfStore.getState().nextRound();
    });

    expect(useM1PerfStore.getState().currentRound).toBe(2);
  });

  it("재시도 시 현재 라운드 데이터가 초기화된다", () => {
    act(() => {
      useM1PerfStore.getState().startMeasurement();
    });

    act(() => {
      useM1PerfStore.getState().setRoundResult(
        [{ id: "tc1", question: "q", expected_answer: "a", difficulty: "easy", gold_label: "PASSED" }] as any,
        100,
      );
      useM1PerfStore.getState().recordBenchmark(0.9);
    });

    expect(useM1PerfStore.getState().measurements.speed).toHaveLength(1);

    // 재시도
    act(() => {
      useM1PerfStore.getState().retryRound();
    });

    const s = useM1PerfStore.getState();
    expect(s.currentRound).toBe(1); // 라운드 번호 유지
    expect(s.roundTestCases).toBeNull();
    expect(s.roundSpeed).toBeNull();
    expect(s.roundBenchmarkResult).toBeNull();
    expect(s.benchmarkDone).toBe(false);
    expect(s.isRunning).toBe(false);
    expect(s.errorMessage).toBeNull();
    expect(s.measurements.speed).toHaveLength(0);
    expect(s.measurements.accuracy).toHaveLength(0);
    expect(s.roundHistory).toHaveLength(0);
  });

  it("재시도 후 다음 라운드 진행 시 라운드 번호 정상 증가", () => {
    act(() => {
      useM1PerfStore.getState().startMeasurement();
    });

    // 라운드 1 기록 → 재시도 → 다시 기록 → 다음 라운드
    act(() => {
      useM1PerfStore.getState().setRoundResult([] as any, 100);
      useM1PerfStore.getState().recordBenchmark(0.8);
    });
    act(() => {
      useM1PerfStore.getState().retryRound();
    });
    act(() => {
      useM1PerfStore.getState().setRoundResult([] as any, 150);
      useM1PerfStore.getState().recordBenchmark(0.95);
    });
    act(() => {
      useM1PerfStore.getState().nextRound();
    });

    const s = useM1PerfStore.getState();
    expect(s.currentRound).toBe(2);
    expect(s.measurements.speed).toHaveLength(1);
    expect(s.measurements.speed[0].value).toBe(150); // overwrite된 값
    expect(s.measurements.accuracy[0].value).toBe(0.95);
  });

  it("재시도 후 measurements에서 해당 라운드 데이터가 교체(overwrite)된다", () => {
    act(() => {
      useM1PerfStore.getState().startMeasurement();
    });

    // 라운드 1 기록
    act(() => {
      useM1PerfStore.getState().setRoundResult([] as any, 100);
      useM1PerfStore.getState().recordBenchmark(0.8);
    });

    // 다음 라운드로 이동 후 라운드 2 기록
    act(() => {
      useM1PerfStore.getState().nextRound();
      useM1PerfStore.getState().setRoundResult([] as any, 200);
      useM1PerfStore.getState().recordBenchmark(0.7);
    });

    expect(useM1PerfStore.getState().measurements.speed).toHaveLength(2);

    // 라운드 2에서 재시도
    act(() => {
      useM1PerfStore.getState().retryRound();
    });

    // 라운드 1 데이터는 유지, 라운드 2 데이터만 제거
    const s1 = useM1PerfStore.getState();
    expect(s1.measurements.speed).toHaveLength(1);
    expect(s1.measurements.speed[0].round).toBe(1);
    expect(s1.roundHistory).toHaveLength(1);
    expect(s1.roundHistory[0].round).toBe(1);

    // 새로운 라운드 2 데이터 기록
    act(() => {
      useM1PerfStore.getState().setRoundResult([] as any, 250);
      useM1PerfStore.getState().recordBenchmark(0.85);
    });

    const s2 = useM1PerfStore.getState();
    expect(s2.measurements.speed).toHaveLength(2);
    expect(s2.measurements.speed[1].round).toBe(2);
    expect(s2.measurements.speed[1].value).toBe(250);
  });

  it("errorMessage가 에러 발생 시 설정되고 재시도 시 초기화된다", () => {
    act(() => {
      useM1PerfStore.getState().startMeasurement();
    });

    // 에러 시뮬레이션
    act(() => {
      useM1PerfStore.setState({
        errors: 1,
        isRunning: false,
        errorMessage: "QA 생성에 실패했습니다.",
      });
    });

    expect(useM1PerfStore.getState().errorMessage).toBe("QA 생성에 실패했습니다.");

    // 재시도
    act(() => {
      useM1PerfStore.getState().retryRound();
    });

    expect(useM1PerfStore.getState().errorMessage).toBeNull();
  });
});
