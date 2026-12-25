import json
import logging
from contextvars import ContextVar
from uuid import uuid4

request_id = ContextVar("request_id", default=None)
logger = logging.getLogger("procureai")


def configure_logging(level: str):
    if not logger.handlers:
        logger.addHandler(logging.StreamHandler())
    logger.propagate = False
    logger.setLevel(level)


def event(name: str, level=logging.INFO, **fields):
    logger.log(
        level,
        json.dumps(
            {
                "event": name,
                "level": logging.getLevelName(level),
                "request_id": request_id.get(),
                **fields,
            }
        ),
    )


def new_request_id():
    return uuid4().hex
