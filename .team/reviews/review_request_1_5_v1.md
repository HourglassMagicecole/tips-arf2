# Story 1.5 코드 리뷰 요청 (v1)

## 개요
- **Story**: 1.5 — PostgreSQL 데이터베이스 설정 및 기본 테이블 마이그레이션
- **변경 의도**: SQLAlchemy 2.0 async 엔진/세션 팩토리, ORM 모델(Base, TimestampMixin, Experiment), Alembic async 마이그레이션, FastAPI DI 배선
- **품질 검사**: 714 passed, 95.60% cov, 인수 76/76 PASS, ruff All checks passed
- **TEA 판정**: Approve with Comments (88/100), P0/P1 없음

## 변경 파일

### 신규 생성 (7개 — 테스트 제외)
| 파일 | 설명 |
|------|------|
| `core/models/base.py` | DeclarativeBase + TimestampMixin (UUID PK, created_at, updated_at) |
| `core/models/experiment.py` | Experiment ORM 모델 (name, description, status) |
| `alembic/script.py.mako` | Alembic 마이그레이션 스크립트 템플릿 |
| `alembic/versions/001_create_experiments_table.py` | 초기 마이그레이션 |

### 수정 (5개 — 테스트 제외)
| 파일 | 변경 내용 |
|------|----------|
| `core/database.py` | async 엔진 + 세션 팩토리 구현 (init_db, get_engine, get_session_factory, get_async_session, close_db) |
| `core/models/__init__.py` | Base, TimestampMixin, Experiment export |
| `app/dependencies.py` | get_db_session() 추가 |
| `alembic.ini` | sqlalchemy.url 비움 (env.py에서 동적 주입) |
| `alembic/env.py` | async 마이그레이션 환경 구현 |

### 테스트 (5개 신규 + 1개 수정)
| 파일 | 테스트 수 |
|------|----------|
| `tests/acceptance/test_story_1_5_database_setup.py` | 76 |
| `tests/unit/core/test_database.py` | 16 |
| `tests/unit/core/test_models_base.py` | 11 |
| `tests/unit/core/test_models_experiment.py` | 19 |
| `tests/unit/core/test_alembic_migration.py` | 11 |
| `tests/unit/app/test_dependencies.py` | +4 (기존 + 신규) |

## 검증 포인트

### 아키텍처 체크리스트
- [ ] 어댑터 패턴 준수: 외부 라이브러리가 `core/adapters/`에서만 import되는가 (해당사항 없음 — SQLAlchemy는 core 인프라)
- [ ] 의존성 방향: app → modules → core 단방향인가 (init_db(url) 파라미터 수신, core→app 역참조 없음)
- [ ] 에러 처리: RuntimeError for uninitialized DB
- [ ] 테스트 커버리지: 95.60% (≥80% 충족)
- [ ] TDD 준수: 인수 테스트 76개 RED → GREEN

### Story 1.5 AC 체크리스트
- [ ] AC-1: AsyncEngine + async_sessionmaker 초기화 (lazy init, dialect 분기)
- [ ] AC-2: FastAPI DI 배선 (get_db_session)
- [ ] AC-3: DeclarativeBase + TimestampMixin (UUID PK, created_at, updated_at)
- [ ] AC-4: Experiment ORM 모델 (name, description, status)
- [ ] AC-5: Alembic async 설정 (env.py, alembic.ini)
- [ ] AC-6: 초기 마이그레이션 (experiments 테이블 생성)
- [ ] AC-7: 데이터 보존 정책 (무기한 보존, ADR-008)

### 핵심 설계 결정
1. **init_db(url) 패턴**: URL을 파라미터로 받아 core→app 역참조 방지 (ADR-001)
2. **Dialect 분기**: PostgreSQL은 pool_size=5/max_overflow=10, SQLite는 옵션 없음
3. **get_async_database_url()**: postgresql:// → postgresql+asyncpg:// 변환 함수
4. **데이터 보존**: Experiment에 TTL/삭제 로직 미포함, docstring에 ADR-008 참조

## 참조 문서
- 스토리 파일: `_bmad-output/implementation-artifacts/1-5-postgresql-database-setup.md`
- 아키텍처: `_bmad-output/planning-artifacts/architecture.md`
- TEA 리뷰: `.team/reports/tea/1-5_review.md`
