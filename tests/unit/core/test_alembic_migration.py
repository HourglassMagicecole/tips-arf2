"""Alembic 마이그레이션 파일 검증 테스트.

마이그레이션 파일이 존재하고, 올바른 upgrade/downgrade 함수를 포함하는지 검증한다.
"""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent


class TestAlembicMigrationFile:
    """마이그레이션 파일 검증."""

    def _get_migration_files(self) -> list[Path]:
        """alembic/versions/ 디렉토리에서 마이그레이션 파일 목록을 가져온다."""
        versions_dir = PROJECT_ROOT / "alembic" / "versions"
        return [f for f in versions_dir.glob("*.py") if not f.name.startswith("__")]

    def test_migration_file_exists(self) -> None:
        """alembic/versions/에 최소 1개 마이그레이션 파일이 존재한다."""
        migration_files = self._get_migration_files()
        assert len(migration_files) >= 1

    def test_migration_contains_create_experiments(self) -> None:
        """마이그레이션 파일에 create_table('experiments') 호출이 포함되어 있다."""
        found = False
        for mf in self._get_migration_files():
            content = mf.read_text()
            if "experiments" in content and "create_table" in content:
                found = True
                break
        assert found

    def test_migration_has_upgrade_function(self) -> None:
        """마이그레이션 파일에 upgrade() 함수가 있다."""
        found = False
        for mf in self._get_migration_files():
            content = mf.read_text()
            if "def upgrade" in content:
                found = True
                break
        assert found

    def test_migration_has_downgrade_function(self) -> None:
        """마이그레이션 파일에 downgrade() 함수가 있다."""
        found = False
        for mf in self._get_migration_files():
            content = mf.read_text()
            if "def downgrade" in content:
                found = True
                break
        assert found

    def test_migration_downgrade_drops_experiments(self) -> None:
        """마이그레이션 downgrade에 drop_table('experiments')이 포함되어 있다."""
        found = False
        for mf in self._get_migration_files():
            content = mf.read_text()
            if "drop_table" in content and "experiments" in content:
                found = True
                break
        assert found

    def test_migration_has_revision_id(self) -> None:
        """마이그레이션 파일에 revision 식별자가 있다."""
        found = False
        for mf in self._get_migration_files():
            content = mf.read_text()
            if "revision" in content:
                found = True
                break
        assert found


class TestAlembicConfiguration:
    """Alembic 설정 파일 검증."""

    def test_alembic_ini_exists(self) -> None:
        """alembic.ini가 프로젝트 루트에 존재한다."""
        assert (PROJECT_ROOT / "alembic.ini").exists()

    def test_alembic_ini_has_script_location(self) -> None:
        """alembic.ini에 script_location = alembic이 설정되어 있다."""
        content = (PROJECT_ROOT / "alembic.ini").read_text()
        assert "script_location = alembic" in content

    def test_alembic_env_py_exists(self) -> None:
        """alembic/env.py가 존재한다."""
        assert (PROJECT_ROOT / "alembic" / "env.py").exists()

    def test_alembic_script_py_mako_exists(self) -> None:
        """alembic/script.py.mako가 존재한다."""
        assert (PROJECT_ROOT / "alembic" / "script.py.mako").exists()

    def test_alembic_versions_directory_exists(self) -> None:
        """alembic/versions/ 디렉토리가 존재한다."""
        versions_dir = PROJECT_ROOT / "alembic" / "versions"
        assert versions_dir.exists() and versions_dir.is_dir()
