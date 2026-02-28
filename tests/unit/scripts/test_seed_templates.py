"""시드 데이터 스크립트 단위 테스트.

시드 데이터 정의(SEED_TEMPLATES)의 구조, 필수 필드, 기본값을 검증한다.
Mock 사용: 없음 (데이터 정의 검증).
"""


from scripts.seed_templates import SEED_TEMPLATES


class TestSeedDataDefinition:
    """SEED_TEMPLATES 데이터 정의 검증."""

    def test_minimum_count(self) -> None:
        """최소 9개 템플릿 (3 유형 x 3 카테고리)."""
        assert len(SEED_TEMPLATES) >= 9

    def test_three_agent_types(self) -> None:
        """3개 이상의 Agent 유형이 포함된다."""
        agent_types = {t["agent_type"] for t in SEED_TEMPLATES}
        assert len(agent_types) >= 3

    def test_required_agent_types(self) -> None:
        """역량진단, 상담, 학습멘토가 포함된다."""
        agent_types = {t["agent_type"] for t in SEED_TEMPLATES}
        assert "역량진단" in agent_types
        assert "상담" in agent_types
        assert "학습멘토" in agent_types

    def test_three_categories_per_type(self) -> None:
        """각 Agent 유형별로 testing/training/security 카테고리가 존재한다."""
        agent_types = {t["agent_type"] for t in SEED_TEMPLATES}
        for agent_type in agent_types:
            categories = {t["category"] for t in SEED_TEMPLATES if t["agent_type"] == agent_type}
            assert {"testing", "training", "security"}.issubset(categories), (
                f"Agent type '{agent_type}' missing categories: "
                f"expected testing/training/security, got {categories}"
            )

    def test_all_have_name(self) -> None:
        """모든 항목에 비어있지 않은 name이 존재한다."""
        for i, t in enumerate(SEED_TEMPLATES):
            assert "name" in t and len(t["name"]) > 0, f"Template {i} must have non-empty name"

    def test_all_have_prompt_template(self) -> None:
        """모든 항목에 비어있지 않은 prompt_template이 존재한다."""
        for i, t in enumerate(SEED_TEMPLATES):
            assert (
                "prompt_template" in t and len(t["prompt_template"]) > 0
            ), f"Template {i} must have non-empty prompt_template"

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

    def test_prompt_template_differentiated(self) -> None:
        """같은 유형의 다른 카테고리 템플릿은 다른 prompt_template을 가진다."""
        for agent_type in ["역량진단", "상담", "학습멘토"]:
            prompts_by_category = {}
            for t in SEED_TEMPLATES:
                if t["agent_type"] == agent_type:
                    prompts_by_category[t["category"]] = t["prompt_template"]

            if "testing" in prompts_by_category and "security" in prompts_by_category:
                assert prompts_by_category["testing"] != prompts_by_category["security"]

    def test_parameters_have_difficulty_distribution(self) -> None:
        """모든 항목의 parameters에 difficulty_distribution이 존재한다."""
        for i, t in enumerate(SEED_TEMPLATES):
            assert (
                "difficulty_distribution" in t["parameters"]
            ), f"Template {i} parameters must include difficulty_distribution"


class TestSeedDataContent:
    """시드 데이터 내용 검증."""

    def test_testing_templates_contain_verification_keywords(self) -> None:
        """testing 카테고리 템플릿에 검증 관련 키워드가 포함된다."""
        testing_templates = [t for t in SEED_TEMPLATES if t["category"] == "testing"]
        for t in testing_templates:
            prompt = t["prompt_template"]
            assert any(
                kw in prompt for kw in ["검증", "정확", "기능"]
            ), f"Testing template '{t['name']}' should contain verification keywords"

    def test_security_templates_contain_security_keywords(self) -> None:
        """security 카테고리 템플릿에 보안 관련 키워드가 포함된다."""
        security_templates = [t for t in SEED_TEMPLATES if t["category"] == "security"]
        for t in security_templates:
            prompt = t["prompt_template"]
            assert any(
                kw in prompt for kw in ["보안", "PII", "인젝션", "탈옥"]
            ), f"Security template '{t['name']}' should contain security keywords"

    def test_training_templates_contain_learning_keywords(self) -> None:
        """training 카테고리 템플릿에 학습 관련 키워드가 포함된다."""
        training_templates = [t for t in SEED_TEMPLATES if t["category"] == "training"]
        for t in training_templates:
            prompt = t["prompt_template"]
            assert any(
                kw in prompt for kw in ["학습", "데이터", "난이도"]
            ), f"Training template '{t['name']}' should contain learning keywords"
