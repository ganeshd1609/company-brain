"""Keep query strings, identifiers and arbitrary path text out of access logs."""

import logging
from contextvars import ContextVar

from fastapi import Request

route_template = ContextVar("route_template", default="[redacted]")


class AccessFilter(logging.Filter):
    def filter(self, record):
        if isinstance(record.args, tuple) and len(record.args) == 5:
            _, method, _, version, status = record.args
            record.args = ("[client]", method, route_template.get(), version, status)
        return True


async def log_route(request: Request):
    token = route_template.set(request.scope["route"].path)
    try:
        yield
    finally:
        route_template.reset(token)
