"""응답 주입 provider.

promptfoo는 항상 provider를 거쳐 출력을 얻는다. "이미 있는 출력을 채점"하는 입력
경로가 없어서, 수집 단계에서 저장한 응답을 그대로 돌려주는 provider가 필요하다.

판단은 하지 않는다. 채점은 promptfoo assertion이 한다.

provider_started_at을 metadata로 실어 보내는 이유:
    promptfoo 결과에는 케이스별 타임스탬프가 없고 latencyMs만 있다. 그대로면
    시나리오별 LLM 호출 시간을 귀속할 수 없어 DB에 균등 분배 같은 거짓 값이 들어간다.
    provider는 케이스마다 정확히 한 번 불리므로, 이 시각이 케이스 경계가 된다.
    (--max-concurrency 1 직렬 실행 전제)
"""

import time


def call_api(prompt, options, context):
    variables = context.get("vars", {})
    return {
        "output": variables.get("actual_answer", ""),
        "metadata": {
            "scenario_id": variables.get("scenario_id"),
            "provider_started_at": time.time(),
        },
    }
