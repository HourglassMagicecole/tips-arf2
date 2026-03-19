import { NextRequest, NextResponse } from "next/server";
import { proxyTestAgentRequest } from "../proxy";

export async function POST(req: NextRequest) {
  const body = await req.text();
  const proxied = await proxyTestAgentRequest("/configure", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body,
  });

  if (!proxied) {
    return NextResponse.json(
      { message: "Test agent 설정 프록시 호출에 실패했습니다." },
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
