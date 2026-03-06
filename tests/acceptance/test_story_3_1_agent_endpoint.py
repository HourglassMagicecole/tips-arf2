"""Story 3.1 인수 테스트 — AC-3: Agent 엔드포인트 설정 + 연결 테스트(ping) + API 키 마스킹.

Scenario 3-1: Agent 연결 성공 (2xx 응답).
Scenario 3-2: Agent 연결 실패 (4xx/5xx 응답).
Scenario 3-3: 연결 타임아웃.
Scenario 3-4: DNS 실패 / 네트워크 불가.
Scenario 3-5: API 키 마스킹 (4+ 자 / 4자 미만).
Scenario 3-6: 유효하지 않은 URL → Pydantic 422.

Mock: httpx (외부 네트워크 호출만).
Internal: M2Service.test_agent_connection (@staticmethod), AgentEndpointConfig, AgentConnectionResult — 실제 객체 사용.
"""

from unittest.mock import AsyncMock, patch

import pytest

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def valid_config():
    """유효한 AgentEndpointConfig 생성."""
    from modules.m2.schemas import AgentEndpointConfig

    return AgentEndpointConfig(
        url="https://agent.example.com/api",
        api_key="sk-1234abcdefghijkl",
        name="My Agent",
        timeout_seconds=10,
    )


@pytest.fixture
def short_key_config():
    """API 키가 4자 미만인 AgentEndpointConfig."""
    from modules.m2.schemas import AgentEndpointConfig

    return AgentEndpointConfig(
        url="https://agent.example.com/api",
        api_key="abc",
        name="Short Key Agent",
        timeout_seconds=10,
    )


# ==============================================================================
# Scenario 3-1: Agent 연결 성공 (2xx 응답)
# ==============================================================================


@pytest.mark.acceptance
class TestScenario31ConnectionSuccess:
    """Scenario 3-1: Agent가 2xx 응답을 반환하면 reachable=True."""

    @pytest.mark.asyncio
    async def test_connection_success_returns_reachable_true(self, valid_config):
        """[P0] Given Agent가 HTTP 200 응답을 반환할 때
        When test_agent_connection 호출하면
        Then reachable=True, status_code=200, latency_ms > 0이 반환된다.
        """
        import httpx

        from modules.m2.schemas import AgentConnectionResult
        from modules.m2.service import M2Service

        mock_response = AsyncMock()
        mock_response.status_code = 200

        mock_client = AsyncMock(spec=httpx.AsyncClient)
        mock_client.get = AsyncMock(return_value=mock_response)
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        with patch("modules.m2.service.httpx.AsyncClient", return_value=mock_client):
            result = await M2Service.test_agent_connection(valid_config)

        assert isinstance(result, AgentConnectionResult)
        assert result.reachable is True
        assert result.status_code == 200
        assert result.latency_ms is not None
        assert result.latency_ms >= 0
        assert result.error_message is None

    @pytest.mark.asyncio
    async def test_connection_success_includes_masked_key(self, valid_config):
        """[P0] Given api_key가 "sk-1234abcdefghijkl"일 때
        When test_agent_connection 호출하면
        Then masked_api_key는 "sk-1****"이다.
        """
        import httpx

        from modules.m2.service import M2Service

        mock_response = AsyncMock()
        mock_response.status_code = 200

        mock_client = AsyncMock(spec=httpx.AsyncClient)
        mock_client.get = AsyncMock(return_value=mock_response)
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        with patch("modules.m2.service.httpx.AsyncClient", return_value=mock_client):
            result = await M2Service.test_agent_connection(valid_config)

        assert result.masked_api_key == "sk-1****"


# ==============================================================================
# Scenario 3-2: Agent 연결 실패 (4xx/5xx 응답)
# ==============================================================================


@pytest.mark.acceptance
class TestScenario32ConnectionFailure:
    """Scenario 3-2: Agent가 4xx/5xx 응답을 반환하면 reachable=False."""

    @pytest.mark.asyncio
    async def test_500_response_returns_reachable_false(self, valid_config):
        """[P0] Given Agent가 HTTP 500 응답을 반환할 때
        When test_agent_connection 호출하면
        Then reachable=False, status_code=500, error_message에 500 포함.
        """
        import httpx

        from modules.m2.service import M2Service

        mock_response = AsyncMock()
        mock_response.status_code = 500

        mock_client = AsyncMock(spec=httpx.AsyncClient)
        mock_client.get = AsyncMock(return_value=mock_response)
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        with patch("modules.m2.service.httpx.AsyncClient", return_value=mock_client):
            result = await M2Service.test_agent_connection(valid_config)

        assert result.reachable is False
        assert result.status_code == 500
        assert "500" in result.error_message

    @pytest.mark.asyncio
    async def test_404_response_returns_reachable_false(self, valid_config):
        """[P1] Given Agent가 HTTP 404 응답을 반환할 때
        When test_agent_connection 호출하면
        Then reachable=False, status_code=404.
        """
        import httpx

        from modules.m2.service import M2Service

        mock_response = AsyncMock()
        mock_response.status_code = 404

        mock_client = AsyncMock(spec=httpx.AsyncClient)
        mock_client.get = AsyncMock(return_value=mock_response)
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        with patch("modules.m2.service.httpx.AsyncClient", return_value=mock_client):
            result = await M2Service.test_agent_connection(valid_config)

        assert result.reachable is False
        assert result.status_code == 404


# ==============================================================================
# Scenario 3-3: 연결 타임아웃
# ==============================================================================


@pytest.mark.acceptance
class TestScenario33ConnectionTimeout:
    """Scenario 3-3: Agent가 timeout 내에 응답하지 않으면 타임아웃 결과 반환."""

    @pytest.mark.asyncio
    async def test_timeout_returns_reachable_false(self, valid_config):
        """[P0] Given Agent가 지정된 timeout 내에 응답하지 않을 때
        When test_agent_connection 호출하면
        Then reachable=False, status_code=None, error_message에 "시간 초과" 포함.
        """
        import httpx

        from modules.m2.service import M2Service

        mock_client = AsyncMock(spec=httpx.AsyncClient)
        mock_client.get = AsyncMock(side_effect=httpx.TimeoutException("Connection timed out"))
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        with patch("modules.m2.service.httpx.AsyncClient", return_value=mock_client):
            result = await M2Service.test_agent_connection(valid_config)

        assert result.reachable is False
        assert result.status_code is None
        assert "시간 초과" in result.error_message
        assert result.masked_api_key == "sk-1****"


# ==============================================================================
# Scenario 3-4: DNS 실패 / 네트워크 불가
# ==============================================================================


@pytest.mark.acceptance
class TestScenario34DNSFailure:
    """Scenario 3-4: DNS 실패 또는 네트워크 불가 시 연결 실패 결과 반환."""

    @pytest.mark.asyncio
    async def test_connect_error_returns_reachable_false(self, valid_config):
        """[P0] Given Agent URL의 호스트로 네트워크 연결이 불가능할 때
        When test_agent_connection 호출하면
        Then reachable=False, status_code=None, error_message에 연결 에러 메시지 포함.
        """
        import httpx

        from modules.m2.service import M2Service

        mock_client = AsyncMock(spec=httpx.AsyncClient)
        mock_client.get = AsyncMock(side_effect=httpx.ConnectError("DNS lookup failed for agent.example.com"))
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)

        with patch("modules.m2.service.httpx.AsyncClient", return_value=mock_client):
            result = await M2Service.test_agent_connection(valid_config)

        assert result.reachable is False
        assert result.status_code is None
        assert result.error_message is not None
        assert len(result.error_message) > 0


# ==============================================================================
# Scenario 3-5: API 키 마스킹
# ==============================================================================


@pytest.mark.acceptance
class TestScenario35ApiKeyMasking:
    """Scenario 3-5: API 키 마스킹 규칙 검증."""

    def test_mask_api_key_long_key(self):
        """[P0] Given api_key가 "sk-1234abcdefghijkl" (4자 이상)일 때
        When mask_api_key() 호출하면
        Then "sk-1****" 반환.
        """
        from modules.m2.schemas import AgentEndpointConfig

        config = AgentEndpointConfig(
            url="https://agent.example.com/api",
            api_key="sk-1234abcdefghijkl",
        )
        assert config.mask_api_key() == "sk-1****"

    def test_mask_api_key_short_key(self):
        """[P0] Given api_key가 "abc" (4자 미만)일 때
        When mask_api_key() 호출하면
        Then "abc****" 반환.
        """
        from modules.m2.schemas import AgentEndpointConfig

        config = AgentEndpointConfig(
            url="https://agent.example.com/api",
            api_key="abc",
        )
        assert config.mask_api_key() == "abc****"

    def test_mask_api_key_exact_4_chars(self):
        """[P1] Given api_key가 "abcd" (정확히 4자)일 때
        When mask_api_key() 호출하면
        Then "abcd****" 반환.
        """
        from modules.m2.schemas import AgentEndpointConfig

        config = AgentEndpointConfig(
            url="https://agent.example.com/api",
            api_key="abcd",
        )
        assert config.mask_api_key() == "abcd****"

    def test_mask_api_key_5_chars(self):
        """[P1] Given api_key가 "abcde" (5자)일 때
        When mask_api_key() 호출하면
        Then "abcd****" 반환 (앞 4자 + ****).
        """
        from modules.m2.schemas import AgentEndpointConfig

        config = AgentEndpointConfig(
            url="https://agent.example.com/api",
            api_key="abcde",
        )
        assert config.mask_api_key() == "abcd****"


# ==============================================================================
# Scenario 3-6: 유효하지 않은 URL
# ==============================================================================


@pytest.mark.acceptance
class TestScenario36InvalidUrl:
    """Scenario 3-6: 유효하지 않은 URL → Pydantic ValidationError."""

    def test_invalid_url_rejected_by_schema(self):
        """[P0] Given url이 "not-a-url" 같은 유효하지 않은 형식일 때
        When AgentEndpointConfig 생성하면
        Then Pydantic ValidationError 발생.
        """
        from pydantic import ValidationError

        from modules.m2.schemas import AgentEndpointConfig

        with pytest.raises(ValidationError):
            AgentEndpointConfig(
                url="not-a-url",
                api_key="sk-test-key",
            )

    def test_empty_url_rejected_by_schema(self):
        """[P0] Given url이 빈 문자열일 때
        When AgentEndpointConfig 생성하면
        Then Pydantic ValidationError 발생.
        """
        from pydantic import ValidationError

        from modules.m2.schemas import AgentEndpointConfig

        with pytest.raises(ValidationError):
            AgentEndpointConfig(
                url="",
                api_key="sk-test-key",
            )

    def test_empty_api_key_accepted_by_schema(self):
        """[P1] Given api_key가 빈 문자열일 때
        When AgentEndpointConfig 생성하면
        Then 성공한다 (api_key는 Optional, 빈 문자열도 유효).

        Note: hotfix_m2-simplify에서 api_key를 Optional로 변경.
        test-agent가 인증 불필요하므로 api_key 없이 동작 가능.
        """
        from modules.m2.schemas import AgentEndpointConfig

        config = AgentEndpointConfig(
            url="https://agent.example.com/api",
            api_key="",
        )
        assert config.api_key == ""
