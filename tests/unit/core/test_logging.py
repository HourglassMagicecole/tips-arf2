"""core/logging.py 단위 테스트.

setup_logging, get_logger 함수를 검증한다.
structlog JSON 출력, 로그 레벨 필터링, 로그 로테이션 등을 테스트한다.
TDD RED 단계: 이 테스트는 구현 전에 작성되어 실패해야 한다.
"""

import json
import logging
import logging.handlers

import structlog


class TestSetupLogging:
    """setup_logging 함수 테스트."""

    def test_importable(self) -> None:
        """setup_logging이 임포트 가능하다."""
        from core.logging import setup_logging

        assert callable(setup_logging)

    def test_creates_log_directory(self, tmp_path) -> None:
        """로그 디렉토리가 자동 생성된다."""
        from core.logging import setup_logging

        log_dir = tmp_path / "nonexistent" / "nested" / "logs"
        assert not log_dir.exists()
        setup_logging(log_level="INFO", log_dir=str(log_dir))
        assert log_dir.exists()

    def test_configures_timed_rotating_handler(self, tmp_path) -> None:
        """TimedRotatingFileHandler가 설정되고 backupCount=30이다."""
        from core.logging import setup_logging

        setup_logging(log_level="INFO", log_dir=str(tmp_path / "logs"))

        root_logger = logging.getLogger()
        rotating_handlers = [
            h for h in root_logger.handlers if isinstance(h, logging.handlers.TimedRotatingFileHandler)
        ]
        assert len(rotating_handlers) >= 1
        assert rotating_handlers[0].backupCount == 30

    def test_configures_console_handler(self, tmp_path) -> None:
        """StreamHandler(콘솔 핸들러)가 설정된다."""
        from core.logging import setup_logging

        setup_logging(log_level="INFO", log_dir=str(tmp_path / "logs"))

        root_logger = logging.getLogger()
        stream_handlers = [
            h
            for h in root_logger.handlers
            if isinstance(h, logging.StreamHandler) and not isinstance(h, logging.handlers.TimedRotatingFileHandler)
        ]
        assert len(stream_handlers) >= 1

    def test_root_logger_level_matches_config(self, tmp_path) -> None:
        """루트 로거 레벨이 설정된 log_level과 일치한다."""
        from core.logging import setup_logging

        setup_logging(log_level="WARNING", log_dir=str(tmp_path / "logs"))

        root_logger = logging.getLogger()
        assert root_logger.level == logging.WARNING

    def test_no_duplicate_handlers_on_multiple_calls(self, tmp_path) -> None:
        """setup_logging을 여러 번 호출해도 핸들러가 중복되지 않는다."""
        from core.logging import setup_logging

        setup_logging(log_level="INFO", log_dir=str(tmp_path / "logs"))
        setup_logging(log_level="INFO", log_dir=str(tmp_path / "logs"))

        root_logger = logging.getLogger()
        # 핸들러가 2개 (file + console)여야 한다 (중복 없이)
        assert len(root_logger.handlers) == 2


class TestGetLogger:
    """get_logger 함수 테스트."""

    def test_importable(self) -> None:
        """get_logger가 임포트 가능하다."""
        from core.logging import get_logger

        assert callable(get_logger)

    def test_returns_logger_with_info_method(self, tmp_path) -> None:
        """get_logger()가 info 메서드를 가진 로거를 반환한다."""
        from core.logging import get_logger, setup_logging

        setup_logging(log_level="INFO", log_dir=str(tmp_path / "logs"))
        logger = get_logger()
        assert hasattr(logger, "info")
        assert hasattr(logger, "warning")
        assert hasattr(logger, "error")

    def test_returns_named_logger(self, tmp_path) -> None:
        """get_logger(name)으로 이름이 지정된 로거를 반환한다."""
        from core.logging import get_logger, setup_logging

        setup_logging(log_level="INFO", log_dir=str(tmp_path / "logs"))
        logger = get_logger("my_module")
        assert logger is not None
        assert hasattr(logger, "info")

    def test_without_name(self, tmp_path) -> None:
        """get_logger()를 이름 없이 호출해도 동작한다."""
        from core.logging import get_logger, setup_logging

        setup_logging(log_level="INFO", log_dir=str(tmp_path / "logs"))
        logger = get_logger()
        assert logger is not None


class TestStructuredLogOutput:
    """구조화 로그 출력 테스트."""

    def test_output_is_json(self, capsys, tmp_path) -> None:
        """로그 출력이 유효한 JSON이다."""
        from core.logging import get_logger, setup_logging

        setup_logging(log_level="DEBUG", log_dir=str(tmp_path / "logs"))
        logger = get_logger("test_json")
        logger.info("test message")

        captured = capsys.readouterr()
        output_lines = [line for line in captured.out.strip().split("\n") if line.strip()]
        assert len(output_lines) > 0
        parsed = json.loads(output_lines[-1])
        assert isinstance(parsed, dict)

    def test_log_contains_timestamp(self, capsys, tmp_path) -> None:
        """로그에 ISO 형식 타임스탬프가 포함된다."""
        from core.logging import get_logger, setup_logging

        setup_logging(log_level="DEBUG", log_dir=str(tmp_path / "logs"))
        logger = get_logger("test_ts")
        logger.info("timestamp test")

        captured = capsys.readouterr()
        output_lines = [line for line in captured.out.strip().split("\n") if line.strip()]
        parsed = json.loads(output_lines[-1])
        assert "timestamp" in parsed
        # 결과 CSV(KST)와 대조할 수 있도록 로그도 KST 오프셋을 붙인다
        assert parsed["timestamp"].endswith("+09:00")

    def test_log_contains_log_level(self, capsys, tmp_path) -> None:
        """로그에 log_level 필드가 포함된다."""
        from core.logging import get_logger, setup_logging

        setup_logging(log_level="DEBUG", log_dir=str(tmp_path / "logs"))
        logger = get_logger("test_level")
        logger.info("level test")

        captured = capsys.readouterr()
        output_lines = [line for line in captured.out.strip().split("\n") if line.strip()]
        parsed = json.loads(output_lines[-1])
        assert "log_level" in parsed
        assert parsed["log_level"] == "info"

    def test_log_contains_event_message(self, capsys, tmp_path) -> None:
        """로그에 이벤트 메시지가 포함된다."""
        from core.logging import get_logger, setup_logging

        setup_logging(log_level="DEBUG", log_dir=str(tmp_path / "logs"))
        logger = get_logger("test_event")
        logger.info("hello world")

        captured = capsys.readouterr()
        output_lines = [line for line in captured.out.strip().split("\n") if line.strip()]
        parsed = json.loads(output_lines[-1])
        assert parsed.get("event") == "hello world"

    def test_context_variables_included(self, capsys, tmp_path) -> None:
        """structlog 컨텍스트 변수가 로그에 포함된다."""
        from core.logging import get_logger, setup_logging

        setup_logging(log_level="DEBUG", log_dir=str(tmp_path / "logs"))

        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id="req-123")

        logger = get_logger("test_ctx")
        logger.info("context test")

        captured = capsys.readouterr()
        output_lines = [line for line in captured.out.strip().split("\n") if line.strip()]
        parsed = json.loads(output_lines[-1])
        assert parsed.get("request_id") == "req-123"

        structlog.contextvars.clear_contextvars()


class TestLogLevelFiltering:
    """로그 레벨 필터링 테스트."""

    def test_debug_filtered_when_info_level(self, capsys, tmp_path) -> None:
        """log_level=INFO일 때 DEBUG 메시지가 출력되지 않는다."""
        from core.logging import get_logger, setup_logging

        setup_logging(log_level="INFO", log_dir=str(tmp_path / "logs"))
        logger = get_logger("test_filter")
        logger.debug("should be filtered")

        captured = capsys.readouterr()
        assert "should be filtered" not in captured.out

    def test_debug_allowed_when_debug_level(self, capsys, tmp_path) -> None:
        """log_level=DEBUG일 때 DEBUG 메시지가 출력된다."""
        from core.logging import get_logger, setup_logging

        setup_logging(log_level="DEBUG", log_dir=str(tmp_path / "logs"))
        logger = get_logger("test_allow")
        logger.debug("should appear")

        captured = capsys.readouterr()
        assert "should appear" in captured.out

    def test_warning_allowed_when_info_level(self, capsys, tmp_path) -> None:
        """log_level=INFO일 때 WARNING 메시지가 출력된다."""
        from core.logging import get_logger, setup_logging

        setup_logging(log_level="INFO", log_dir=str(tmp_path / "logs"))
        logger = get_logger("test_warn")
        logger.warning("warning message")

        captured = capsys.readouterr()
        assert "warning message" in captured.out


class TestFileLogging:
    """structlog 로그가 실제 파일에 기록되는지 검증하는 테스트."""

    def test_structlog_message_written_to_app_log(self, tmp_path) -> None:
        """structlog 로거로 기록한 메시지가 app.log 파일에 실제로 기록된다."""
        from core.logging import get_logger, setup_logging

        log_dir = tmp_path / "logs"
        setup_logging(log_level="INFO", log_dir=str(log_dir))

        logger = get_logger("test_file_write")
        logger.info("file write test message")

        # 핸들러 버퍼를 즉시 플러시
        for handler in logging.getLogger().handlers:
            handler.flush()

        log_file = log_dir / "app.log"
        assert log_file.exists(), "app.log 파일이 생성되어야 한다"

        content = log_file.read_text(encoding="utf-8")
        assert "file write test message" in content

    def test_file_log_is_valid_json(self, tmp_path) -> None:
        """파일에 기록된 로그가 유효한 JSON 형식이다."""
        from core.logging import get_logger, setup_logging

        log_dir = tmp_path / "logs"
        setup_logging(log_level="INFO", log_dir=str(log_dir))

        logger = get_logger("test_file_json")
        logger.info("json format test")

        for handler in logging.getLogger().handlers:
            handler.flush()

        log_file = log_dir / "app.log"
        content = log_file.read_text(encoding="utf-8").strip()
        lines = [line for line in content.split("\n") if line.strip()]
        assert len(lines) > 0, "로그 파일에 최소 1줄이 기록되어야 한다"

        # 마지막 줄이 유효한 JSON인지 확인
        parsed = json.loads(lines[-1])
        assert isinstance(parsed, dict)
        assert parsed.get("event") == "json format test"

    def test_file_log_contains_required_fields(self, tmp_path) -> None:
        """파일에 기록된 로그에 timestamp, log_level, event 필드가 포함된다."""
        from core.logging import get_logger, setup_logging

        log_dir = tmp_path / "logs"
        setup_logging(log_level="INFO", log_dir=str(log_dir))

        logger = get_logger("test_file_fields")
        logger.warning("fields check message")

        for handler in logging.getLogger().handlers:
            handler.flush()

        log_file = log_dir / "app.log"
        content = log_file.read_text(encoding="utf-8").strip()
        lines = [line for line in content.split("\n") if line.strip()]
        parsed = json.loads(lines[-1])

        assert "timestamp" in parsed, "파일 로그에 timestamp가 포함되어야 한다"
        assert "log_level" in parsed, "파일 로그에 log_level이 포함되어야 한다"
        assert "event" in parsed, "파일 로그에 event가 포함되어야 한다"
        assert parsed["log_level"] == "warning"
        assert parsed["event"] == "fields check message"

    def test_file_log_includes_context_variables(self, tmp_path) -> None:
        """파일에 기록된 로그에 structlog 컨텍스트 변수가 포함된다."""
        from core.logging import get_logger, setup_logging

        log_dir = tmp_path / "logs"
        setup_logging(log_level="INFO", log_dir=str(log_dir))

        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id="file-req-456")

        logger = get_logger("test_file_ctx")
        logger.info("context in file test")

        for handler in logging.getLogger().handlers:
            handler.flush()

        log_file = log_dir / "app.log"
        content = log_file.read_text(encoding="utf-8").strip()
        lines = [line for line in content.split("\n") if line.strip()]
        parsed = json.loads(lines[-1])

        assert parsed.get("request_id") == "file-req-456"

        structlog.contextvars.clear_contextvars()

    def test_debug_message_not_written_to_file_when_info_level(self, tmp_path) -> None:
        """log_level=INFO일 때 DEBUG 메시지는 파일에 기록되지 않는다."""
        from core.logging import get_logger, setup_logging

        log_dir = tmp_path / "logs"
        setup_logging(log_level="INFO", log_dir=str(log_dir))

        logger = get_logger("test_file_filter")
        logger.debug("should not appear in file")

        for handler in logging.getLogger().handlers:
            handler.flush()

        log_file = log_dir / "app.log"
        if log_file.exists():
            content = log_file.read_text(encoding="utf-8")
            assert "should not appear in file" not in content


class TestSetupLoggingWorkerOptions:
    """Celery worker용 옵션 (change_20260818_worker_logging).

    worker는 Celery가 이미 콘솔 핸들러를 붙여둔 상태라, 기본값으로 호출하면
    handlers.clear()가 그걸 지운다. clear_existing / console 인자로 이를 피한다.
    """

    def teardown_method(self) -> None:
        logging.getLogger().handlers.clear()

    def test_clear_existing_false_preserves_handlers(self, tmp_path) -> None:
        """clear_existing=False면 기존 핸들러가 살아남는다."""
        from core.logging import setup_logging

        sentinel = logging.NullHandler()
        root = logging.getLogger()
        root.handlers.clear()
        root.addHandler(sentinel)

        setup_logging(log_dir=str(tmp_path / "logs"), clear_existing=False)

        assert sentinel in root.handlers

    def test_clear_existing_true_removes_handlers(self, tmp_path) -> None:
        """기본값(clear_existing=True)은 기존 동작대로 핸들러를 비운다."""
        from core.logging import setup_logging

        sentinel = logging.NullHandler()
        root = logging.getLogger()
        root.handlers.clear()
        root.addHandler(sentinel)

        setup_logging(log_dir=str(tmp_path / "logs"))

        assert sentinel not in root.handlers

    def test_console_false_adds_no_stream_handler(self, tmp_path) -> None:
        """console=False면 stdout 핸들러를 붙이지 않는다."""
        from core.logging import setup_logging

        logging.getLogger().handlers.clear()
        setup_logging(log_dir=str(tmp_path / "logs"), console=False)

        stream_only = [
            h
            for h in logging.getLogger().handlers
            if isinstance(h, logging.StreamHandler) and not isinstance(h, logging.FileHandler)
        ]
        assert stream_only == []

    def test_file_handler_still_attached_when_console_false(self, tmp_path) -> None:
        """console=False여도 파일 핸들러는 붙는다 — worker 파일 로깅의 목적."""
        from core.logging import setup_logging

        logging.getLogger().handlers.clear()
        setup_logging(log_dir=str(tmp_path / "logs"), console=False)

        file_handlers = [h for h in logging.getLogger().handlers if isinstance(h, logging.FileHandler)]
        assert len(file_handlers) == 1

    def test_repeated_calls_do_not_stack_file_handlers(self, tmp_path) -> None:
        """clear_existing=False로 여러 번 불러도 파일 핸들러가 누적되지 않는다.

        worker_init과 worker_process_init 양쪽에서 호출되므로 중복 방지가 필요하다.
        """
        from core.logging import setup_logging

        logging.getLogger().handlers.clear()
        for _ in range(3):
            setup_logging(log_dir=str(tmp_path / "logs"), clear_existing=False, console=False)

        file_handlers = [h for h in logging.getLogger().handlers if isinstance(h, logging.FileHandler)]
        assert len(file_handlers) == 1


class TestWorkerLoggingHooks:
    """celery_app이 두 signal에 로깅 초기화를 연결했는지 검증한다."""

    def test_both_signals_connected(self) -> None:
        """worker_init과 worker_process_init 양쪽에 연결되어 있다."""
        import weakref

        from celery.signals import worker_init, worker_process_init

        from core.tasks.celery_app import (
            init_child_process_logging,
            init_main_process_logging,
        )

        def connected(signal) -> set[str]:
            """signal.receivers는 (lookup_key, weakref | 함수) 튜플 목록이다."""
            names = set()
            for _key, ref in signal.receivers:
                fn = ref() if isinstance(ref, weakref.ReferenceType) else ref
                name = getattr(fn, "__name__", None)
                if name:
                    names.add(name)
            return names

        assert init_main_process_logging.__name__ in connected(worker_init)
        assert init_child_process_logging.__name__ in connected(worker_process_init)

    def test_hook_uses_worker_safe_options(self) -> None:
        """_init_worker_logging이 clear_existing=False, console=False로 호출한다."""
        import inspect

        from core.tasks.celery_app import _init_worker_logging

        src = inspect.getsource(_init_worker_logging)
        assert "clear_existing=False" in src
        assert "console=False" in src

    def test_hook_survives_failure(self, monkeypatch) -> None:
        """setup_logging이 실패해도 예외를 밖으로 내보내지 않는다."""
        import core.logging as logging_mod
        from core.tasks.celery_app import _init_worker_logging

        def boom(*args, **kwargs):
            raise RuntimeError("disk full")

        monkeypatch.setattr(logging_mod, "setup_logging", boom)
        _init_worker_logging()  # 예외가 나면 테스트 실패
