"""시드 데이터 스크립트 단위 테스트.

시드 데이터 정의(SEED_TEMPLATES)의 구조, 필수 필드, 기본값을 검증한다.
Mock 사용: 없음 (데이터 정의 검증).
"""

from scripts.seed_templates import SEED_TEMPLATES, remove_legacy_templates


class TestSeedDataDefinition:
    """SEED_TEMPLATES 데이터 정의 검증."""

    def test_exactly_three_templates(self) -> None:
        """3개 템플릿 (역량진단, 상담, 학습멘토)."""
        assert len(SEED_TEMPLATES) == 3

    def test_three_agent_types(self) -> None:
        """3개 Agent 유형이 포함된다."""
        agent_types = {t["agent_type"] for t in SEED_TEMPLATES}
        assert len(agent_types) == 3

    def test_required_agent_types(self) -> None:
        """역량진단, 상담, 학습멘토가 포함된다."""
        agent_types = {t["agent_type"] for t in SEED_TEMPLATES}
        assert "역량진단" in agent_types
        assert "상담" in agent_types
        assert "학습멘토" in agent_types

    def test_no_name_field(self) -> None:
        """SEED_TEMPLATES에 name 필드가 없다."""
        for i, t in enumerate(SEED_TEMPLATES):
            assert "name" not in t, f"Template {i} should not have name field"

    def test_no_prompt_template_field(self) -> None:
        """SEED_TEMPLATES에 prompt_template 필드가 없다."""
        for i, t in enumerate(SEED_TEMPLATES):
            assert "prompt_template" not in t, f"Template {i} should not have prompt_template field"

    def test_all_is_default_true(self) -> None:
        """모든 항목의 is_default가 True이다."""
        for i, t in enumerate(SEED_TEMPLATES):
            assert t["is_default"] is True, f"Template {i} must have is_default=True"

    def test_all_have_parameters(self) -> None:
        """모든 항목에 dict 타입의 parameters가 존재한다."""
        for i, t in enumerate(SEED_TEMPLATES):
            assert "parameters" in t and isinstance(t["parameters"], dict), f"Template {i} must have dict parameters"

    def test_parameters_have_qa_count(self) -> None:
        """모든 항목의 parameters에 default_qa_count가 존재한다."""
        for i, t in enumerate(SEED_TEMPLATES):
            assert "default_qa_count" in t["parameters"], f"Template {i} parameters must include default_qa_count"

    def test_parameters_have_language(self) -> None:
        """모든 항목의 parameters에 language가 존재한다."""
        for i, t in enumerate(SEED_TEMPLATES):
            assert "language" in t["parameters"], f"Template {i} parameters must include language"

    def test_parameters_have_difficulty_distribution(self) -> None:
        """모든 항목의 parameters에 difficulty_distribution이 존재한다."""
        for i, t in enumerate(SEED_TEMPLATES):
            assert (
                "difficulty_distribution" in t["parameters"]
            ), f"Template {i} parameters must include difficulty_distribution"

    def test_no_category_field(self) -> None:
        """SEED_TEMPLATES에 category 필드가 없다."""
        for i, t in enumerate(SEED_TEMPLATES):
            assert "category" not in t, f"Template {i} should not have category field"


class TestSeedDataContent:
    """시드 데이터 내용 검증."""

    def test_templates_have_required_keys(self) -> None:
        """모든 템플릿에 필수 키(agent_type, parameters, is_default)가 존재한다."""
        for t in SEED_TEMPLATES:
            assert "agent_type" in t, f"Template '{t.get('agent_type', '?')}' must have agent_type"
            assert "parameters" in t, f"Template '{t['agent_type']}' must have parameters"
            assert "is_default" in t, f"Template '{t['agent_type']}' must have is_default"


class TestRemoveLegacyTemplates:
    """remove_legacy_templates 함수 검증."""

    def test_function_exists(self) -> None:
        """remove_legacy_templates 함수가 존재하고 callable이다."""
        assert callable(remove_legacy_templates)
