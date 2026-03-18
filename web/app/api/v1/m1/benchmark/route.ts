import { NextRequest, NextResponse } from "next/server";

const BACKEND_URL =
  process.env.BACKEND_INTERNAL_URL || "http://localhost:8000";

/** 벤치마크는 RAGAS + LLM 호출로 30초 이상 소요될 수 있어 rewrite 프록시 타임아웃에 걸림.
 *  별도 Route Handler로 120초 타임아웃을 보장한다. */
export async function POST(req: NextRequest) {
  const body = await req.text();

  const res = await fetch(`${BACKEND_URL}/api/v1/m1/benchmark`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body,
    signal: AbortSignal.timeout(120_000),
  });

  const data = await res.text();
  return new NextResponse(data, {
    status: res.status,
    headers: { "Content-Type": "application/json" },
  });
}
