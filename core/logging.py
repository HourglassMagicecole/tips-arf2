"""structlog 기반 구조화 JSON 로깅 설정.

setup_logging()을 호출하면 전역 structlog 설정이 적용된다.
Settings.log_level에 따라 로그 필터링이 동작한다.

주요 구성:
- structlog stdlib 통합: structlog → 표준 logging → 핸들러 체인
- ProcessorFormatter: 파일/콘솔 핸들러 모두 JSON 형식 출력
- TimeStamper(fmt="iso"): ISO 형식 타임스탬프
- merge_contextvars: 요청 ID 등 컨텍스트 변수 자동 포함
- TimedRotatingFileHandler: 30일 보존 로그 로테이션 (AR-009)
- make_filtering_bound_logger: 설정된 레벨 이하 로그 필터링
"""

import logging
import logging.handlers
import sys
from datetime import datetime
from pathlib import Path

import structlog

from core.config import KST


def _rename_level_key(logger: object, method_name: str, event_dict: dict) -> dict:
    """structlog의 'level' 키를 'log_level'로 변경한다.

    add_log_level 프로세서는 'level' 키를 사용하지만,
    프로젝트 표준은 'log_level' 키를 사용한다.
    """
    if "level" in event_dict:
        event_dict["log_level"] = event_dict.pop("level")
    return event_dict


def _kst_timestamp(logger: object, method_name: str, event_dict: dict) -> dict:
    """timestamp를 KST(+09:00)로 찍는다. structlog TimeStamper는 UTC(Z) 아니면 오프셋 없는
    로컬 시각이라 결과 CSV(KST)와 대조가 안 됐다."""
    event_dict["timestamp"] = datetime.now(KST).isoformat(timespec="milliseconds")
    return event_dict


# 시나리오 블록의 마지막 이벤트. 콘솔에서 블록 사이를 빈 줄로 띄우기 위해 쓴다
_BLOCK_END_EVENTS = frozenset({"kolas_scenario_measured", "kolas_collect_saved"})


class _BlockEndEventDict(dict):
    """str()로 찍힐 때만 끝에 빈 줄이 붙는 이벤트 dict.

    Celery 워커의 콘솔 핸들러는 이벤트 dict를 str()로 찍는다. 시나리오 100건의 줄이 붙어
    나오면 어디서 한 건이 끝나는지 눈으로 가르기 어렵다. JSON 파일 핸들러는 dict를
    직렬화하므로 한 줄 = JSON 하나가 그대로 유지된다.
    """

    def __str__(self) -> str:
        return super().__str__() + "\n"


# 줄의 앞머리. 콘솔에서 어느 건의 무슨 일인지 먼저 읽히도록 scenario_id → event 순으로 앞에 둔다
_LEAD_KEYS = ("scenario_id", "event")


def _lead_with_scenario_and_event(logger: object, method_name: str, event_dict: dict) -> dict:
    lead = {key: event_dict[key] for key in _LEAD_KEYS if key in event_dict}
    if len(lead) < 2:
        return event_dict
    return {**lead, **{key: value for key, value in event_dict.items() if key not in lead}}


def _separate_scenario_blocks(logger: object, method_name: str, event_dict: dict) -> dict:
    if event_dict.get("event") in _BLOCK_END_EVENTS:
        return _BlockEndEventDict(event_dict)
    return event_dict


def _has_file_handler(logger: logging.Logger, log_file: Path) -> bool:
    """logger에 log_file을 보는 파일 핸들러가 이미 붙어 있는지 확인한다."""
    target = str(log_file.resolve())
    for handler in logger.handlers:
        base = getattr(handler, "baseFilename", None)
        if base and str(Path(base).resolve()) == target:
            return True
    return False


def setup_logging(
    log_level: str = "INFO",
    log_dir: str = "logs",
    *,
    clear_existing: bool = True,
    console: bool = True,
) -> None:
    """structlog 구조화 로깅을 설정한다.

    structlog 이벤트가 표준 logging 체인을 거쳐 파일 핸들러와 콘솔 핸들러
    모두에 JSON 형식으로 기록된다.

    구조: structlog → stdlib LoggerFactory → 표준 logging 핸들러들
         → ProcessorFormatter로 JSON 렌더링

    Args:
        log_level: 로그 필터링 레벨 (DEBUG/INFO/WARNING/ERROR/CRITICAL)
        log_dir: 로그 파일 저장 디렉토리 (기본값: "logs")
        clear_existing: 루트 로거의 기존 핸들러를 제거할지 여부.
            False면 기존 핸들러를 보존하고 이 함수의 핸들러만 덧붙인다.
        console: 콘솔(stdout) 핸들러를 부착할지 여부.

    change_20260818_worker_logging: Celery worker에서도 호출할 수 있도록
        두 인자를 추가했다. worker는 Celery가 이미 콘솔 핸들러를 붙여둔 상태라
        clear_existing=True로 부르면 "Task ... succeeded in Xs" 같은 Celery 로그가
        사라진다. worker는 clear_existing=False, console=False로 호출해
        파일 핸들러만 얹는다 (core/tasks/celery_app.py 참조).
    """
    # 로그 디렉토리 생성
    log_path = Path(log_dir)
    log_path.mkdir(parents=True, exist_ok=True)

    # 숫자 로그 레벨 변환
    numeric_level = getattr(logging, log_level.upper(), logging.INFO)

    # stdlib Formatter 쪽 프로세서: 최종 JSON 렌더링 담당
    formatter_processors: list = [
        structlog.stdlib.ProcessorFormatter.remove_processors_meta,
        _rename_level_key,
        _kst_timestamp,
        structlog.processors.JSONRenderer(),
    ]

    # ProcessorFormatter: 표준 logging 핸들러에 structlog JSON 포맷 적용
    processor_formatter = structlog.stdlib.ProcessorFormatter(
        processors=formatter_processors,
    )

    log_file = log_path / "app.log"

    # 루트 로거 설정
    root_logger = logging.getLogger()
    root_logger.setLevel(numeric_level)
    if clear_existing:
        # 기존 핸들러 제거 (중복 방지)
        root_logger.handlers.clear()

    # 같은 파일을 보는 핸들러가 이미 있으면 다시 붙이지 않는다.
    # clear_existing=False로 여러 번 호출될 때 핸들러가 누적되는 것을 막는다.
    if not _has_file_handler(root_logger, log_file):
        # 표준 logging 로그 로테이션 핸들러 설정 (AR-009: 30일 보존)
        file_handler = logging.handlers.TimedRotatingFileHandler(
            filename=log_file,
            when="midnight",
            interval=1,
            backupCount=30,
            encoding="utf-8",
        )
        file_handler.setLevel(numeric_level)
        file_handler.setFormatter(processor_formatter)
        root_logger.addHandler(file_handler)

    if console:
        # 콘솔 핸들러 (stdout으로 출력)
        console_handler = logging.StreamHandler(stream=sys.stdout)
        console_handler.setLevel(numeric_level)
        console_handler.setFormatter(processor_formatter)
        root_logger.addHandler(console_handler)

    # openai SDK가 쓰는 httpx의 "HTTP Request: POST ... 200 OK" INFO 줄은 kolas_llm_call_end과 겹친다
    logging.getLogger("httpx").setLevel(logging.WARNING)

    # structlog 쪽 프로세서: 이벤트 dict 가공 후 stdlib로 전달
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            _lead_with_scenario_and_event,
            _separate_scenario_blocks,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(numeric_level),
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=False,
    )


def get_logger(name: str | None = None) -> structlog.BoundLogger:
    """structlog 로거 인스턴스를 반환한다.

    Args:
        name: 로거 이름 (모듈명 등)

    Returns:
        structlog.BoundLogger 인스턴스
    """
    if name:
        return structlog.get_logger(name)
    return structlog.get_logger()
