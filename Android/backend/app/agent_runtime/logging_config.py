from __future__ import annotations

import logging
import os


def get_agent_logger(name: str) -> logging.Logger:
    """Return a shared logger for agent runtime modules."""
    logger = logging.getLogger(f"sightsage.agent.{name}")
    if logger.handlers:
        return logger

    level_name = (os.getenv("AGENT_LOG_LEVEL") or "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)

    handler = logging.StreamHandler()
    handler.setLevel(level)
    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            datefmt="%H:%M:%S",
        )
    )

    logger.addHandler(handler)
    logger.setLevel(level)
    logger.propagate = False
    return logger
