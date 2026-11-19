"""Single-delivery stderr warnings shared by the extraction modules.

A warning used to be both logged and printed. With no logging configured,
Python's last-resort handler also writes WARNING records to stderr, so every
warning reached stderr twice (and twice again for hosts that log to stderr).
"""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import logging


def emit_warning(logger: logging.Logger, msg: str) -> None:
    """Deliver ``msg`` exactly once: via logging if configured, else stderr.

    A host that configured logging (any handler reachable from ``logger``)
    receives the record through its handlers and nothing is printed. With no
    handlers, as in the CLI and spawned worker processes, the plain message
    is printed to stderr instead.

    Args:
        logger: Module logger the warning belongs to.
        msg: Warning text, emitted verbatim.
    """
    if logger.hasHandlers():
        logger.warning("%s", msg)
    else:
        print(msg, file=sys.stderr)


__all__ = ["emit_warning"]
