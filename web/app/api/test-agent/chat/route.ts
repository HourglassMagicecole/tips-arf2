import { NextResponse } from "next/server";
import { proxyTestAgentRequest } from "../proxy";

export async function POST(request: Request) {
  let body: string;
  try {
    body = await request.text();
  } catch {
    return NextResponse.json(
      { message: "요청 본문을 읽을 수 없습니다." },
      { status: 400 }
    );
  }

  const proxied = await proxyTestAgentRequest("/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body,
  });

  if (!proxied) {
    return NextResponse.json(
      { message: "Test agent chat 프록시 호출에 실패했습니다." },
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
