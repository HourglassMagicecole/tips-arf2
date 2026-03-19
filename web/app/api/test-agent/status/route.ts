import { NextResponse } from "next/server";
import { proxyTestAgentRequest } from "../proxy";

export async function GET() {
  const proxied = await proxyTestAgentRequest("/status", {
    method: "GET",
  });

  if (!proxied) {
    return NextResponse.json(
      { message: "Test agent 상태 조회 프록시 호출에 실패했습니다." },
      { status: 502 }
    );
  }

  const data = await proxied.response.text();
  return new NextResponse(data, {
    status: proxied.response.status,
    headers: {
      "Content-Type":
        proxied.response.headers.get("content-type") || "application/json",
    },
  });
}
