"""test-agent 환경 변수 설정."""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """test-agent 설정. 환경 변수에서 로드."""

    s3_endpoint_url: str = "http://localhost:9000"
    s3_access_key: str = "minioadmin"
    s3_secret_key: str = "minioadmin"
    s3_bucket: str = "tips-arf2"
    openai_api_key: str = ""
    chroma_persist_dir: str = "/tmp/chroma_data"
    top_k: int = 5
    m2_agent_llm_model: str = "gpt-4o-mini"
    m2_agent_fallback_llm_model: str = "gpt-5.4-nano"

    # 기동 시 자동 설정. ChromaDB가 인메모리라 재시작하면 인덱스와 프롬프트가 사라진다.
    # 평가 대상은 "이미 설정을 갖춘 채 배포된 에이전트"여야 하므로, 측정 프레임워크가
    # 설정해주는 것이 아니라 이쪽이 스스로 복구한다.
    agent_bootstrap_persona: str = ""
    agent_bootstrap_documents: str = ""
    agent_bootstrap_security_mode: str = ""

    model_config = {"env_prefix": "", "case_sensitive": False}


settings = Settings()
