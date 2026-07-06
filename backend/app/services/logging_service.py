import json
import logging
import time
from typing import Any, Dict, Optional

class JsonFormatter(logging.Formatter):
    """
    Custom formatter that outputs logs as single-line JSON.
    """
    def format(self, record: logging.LogRecord) -> str:
        log_payload: Dict[str, Any] = {
            "timestamp": self.formatTime(record, self.datefmt),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        
        # Include exception traceback if present
        if record.exc_info:
            if isinstance(record.exc_info, tuple):
                log_payload["exception"] = self.formatException(record.exc_info)
            else:
                import sys
                exc_type, exc_value, exc_tb = sys.exc_info()
                if exc_type:
                    log_payload["exception"] = self.formatException((exc_type, exc_value, exc_tb))
                else:
                    log_payload["exception"] = str(record.exc_info)
            
        # Include extra attributes if passed
        if hasattr(record, "extra_fields"):
            log_payload.update(record.extra_fields)
            
        return json.dumps(log_payload)


class StructuredLogger:
    """
    Helper logger wrap supporting structured JSON outputs.
    """
    def __init__(self, name: str) -> None:
        self.logger = logging.getLogger(name)
        # Avoid duplicating handlers if parent is set
        self.logger.propagate = False
        
        # Add custom stream handler if no handlers are set
        if not self.logger.handlers:
            handler = logging.StreamHandler()
            handler.setFormatter(JsonFormatter(datefmt="%Y-%m-%dT%H:%M:%S%z"))
            self.logger.addHandler(handler)
            self.logger.setLevel(logging.INFO)

    def info(self, msg: str, extra: Optional[Dict[str, Any]] = None) -> None:
        record = self.logger.makeRecord(
            self.logger.name, logging.INFO, "", 0, msg, (), None
        )
        if extra:
            record.extra_fields = extra
        self.logger.handle(record)

    def error(self, msg: str, extra: Optional[Dict[str, Any]] = None, exc_info: Any = None) -> None:
        record = self.logger.makeRecord(
            self.logger.name, logging.ERROR, "", 0, msg, (), exc_info
        )
        if extra:
            record.extra_fields = extra
        self.logger.handle(record)

    def warning(self, msg: str, extra: Optional[Dict[str, Any]] = None) -> None:
        record = self.logger.makeRecord(
            self.logger.name, logging.WARNING, "", 0, msg, (), None
        )
        if extra:
            record.extra_fields = extra
        self.logger.handle(record)
