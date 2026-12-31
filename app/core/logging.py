import logging
from contextvars import ContextVar

request_id_ctx: ContextVar[str] = ContextVar("request_id", default="-")

class RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_ctx.get()
        return True
    
def configure_logging() -> None:
    root_logger = logging.getLogger()
    if not root_logger.handlers:
        hanlder = logging.StreamHandler()
        formatter = logging.Formatter(
            "%(asctime)s | %(levelname)s | [request_id=%(request_id)s] | %(name)s | %(merssage)s"
        )
        hanlder.setFormatter(formatter)
        root_logger.addHandler(hanlder)
        
    for handler in root_logger.handlers:
        if not any(isinstance(f, RequestIdFilter) for f in handler.filters):
            handler.addFilter(RequestIdFilter())
    
    if root_logger.level == logging.NOTSET:
        root_logger.setLevel(logging.INFO)