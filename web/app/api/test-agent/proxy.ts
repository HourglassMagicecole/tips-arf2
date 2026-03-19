type TestAgentProxyResult = {
  response: Response;
  baseUrl: string;
};

const DEFAULT_TEST_AGENT_URL = "http://test-agent:8100";
const LOCALHOST_TEST_AGENT_URL = "http://localhost:8100";

function normalizeBaseUrl(url: string): string {
  return url.replace(/\/$/, "");
}

function buildCandidateUrls(): string[] {
  const candidates = [
    normalizeBaseUrl(process.env.TEST_AGENT_URL || DEFAULT_TEST_AGENT_URL),
    LOCALHOST_TEST_AGENT_URL,
    DEFAULT_TEST_AGENT_URL,
  ];

  return [...new Set(candidates)];
}

export function getTestAgentCandidateUrls(): string[] {
  return buildCandidateUrls();
}

export async function proxyTestAgentRequest(
  path: string,
  init: RequestInit
): Promise<TestAgentProxyResult | null> {
  let lastError: unknown = null;

  for (const baseUrl of buildCandidateUrls()) {
    try {
      const response = await fetch(`${baseUrl}${path}`, {
        ...init,
        cache: "no-store",
      });

      if (!response.ok) {
        lastError = response;
        continue;
      }

      return { response, baseUrl };
    } catch (error) {
      lastError = error;
    }
  }

  void lastError;
  return null;
}
