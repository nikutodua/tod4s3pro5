import logging

import bot


def test_httpx_success_request_logs_are_suppressed():
    logger = logging.getLogger("httpx")
    assert logger.getEffectiveLevel() >= logging.WARNING
