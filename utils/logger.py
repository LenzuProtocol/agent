"""
Logging utilities with colorized output"""

import logging
import sys
from typing import ClassVar

from config.settings import LOG_FILE, LOG_LEVEL


class Colors:
    """ANSI color codes for terminal output"""

    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"

    BLACK = "\033[30m"
    RED = "\033[31m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    BLUE = "\033[34m"
    MAGENTA = "\033[35m"
    CYAN = "\033[36m"
    WHITE = "\033[37m"

    BRIGHT_RED = "\033[91m"
    BRIGHT_GREEN = "\033[92m"
    BRIGHT_YELLOW = "\033[93m"
    BRIGHT_BLUE = "\033[94m"
    BRIGHT_MAGENTA = "\033[95m"
    BRIGHT_CYAN = "\033[96m"
    BRIGHT_WHITE = "\033[97m"

    BG_RED = "\033[41m"
    BG_GREEN = "\033[42m"
    BG_YELLOW = "\033[43m"
    BG_BLUE = "\033[44m"


class ColoredFormatter(logging.Formatter):
    """Custom formatter that adds colors to log levels"""

    LEVEL_COLORS: ClassVar[dict[int, str]] = {
        logging.DEBUG: Colors.DIM + Colors.CYAN,
        logging.INFO: Colors.GREEN,
        logging.WARNING: Colors.YELLOW,
        logging.ERROR: Colors.RED,
        logging.CRITICAL: Colors.BOLD + Colors.BG_RED + Colors.WHITE,
    }

    COMPONENT_COLORS: ClassVar[dict[str, str]] = {
        "src.agent.main_loop": Colors.BRIGHT_BLUE,
        "src.agent.multi_user_manager": Colors.BRIGHT_MAGENTA,
        "src.agent.sense": Colors.BRIGHT_CYAN,
        "src.agent.act": Colors.BRIGHT_GREEN,
        "src.ai.brain": Colors.BRIGHT_YELLOW,
        "src.blockchain": Colors.CYAN,
        "src.persistence": Colors.MAGENTA,
    }

    def __init__(self, fmt=None, datefmt=None, use_colors=True):
        super().__init__(fmt, datefmt)
        self.use_colors = use_colors and self._supports_color()

    def _supports_color(self):
        """Check if the terminal supports color output"""

        if not hasattr(sys.stdout, "isatty") or not sys.stdout.isatty():
            return False

        import os

        term = os.environ.get("TERM", "")
        colorterm = os.environ.get("COLORTERM", "")

        if "color" in term.lower() or "color" in colorterm.lower():
            return True
        if term in ["xterm", "xterm-256color", "screen", "screen-256color"]:
            return True

        return True

    def _get_component_color(self, name):
        """Get color for component based on logger name"""
        for component, color in self.COMPONENT_COLORS.items():
            if component in name:
                return color
        return Colors.WHITE

    def format(self, record):
        if not self.use_colors:
            return super().format(record)

        level_color = self.LEVEL_COLORS.get(record.levelno, Colors.WHITE)
        component_color = self._get_component_color(record.name)

        original_levelname = record.levelname
        original_name = record.name
        original_msg = record.msg

        record.levelname = f"{level_color}{record.levelname}{Colors.RESET}"
        record.name = f"{component_color}{record.name}{Colors.RESET}"

        formatted = super().format(record)

        if record.levelno >= logging.ERROR:
            formatted = f"{Colors.BOLD}{formatted}{Colors.RESET}"
        elif record.levelno == logging.WARNING:
            formatted = f"{Colors.BOLD}{formatted}{Colors.RESET}"
        elif record.levelno == logging.INFO:
            pass
        else:
            formatted = f"{Colors.DIM}{formatted}{Colors.RESET}"

        record.levelname = original_levelname
        record.name = original_name
        record.msg = original_msg

        return formatted


_logging_configured = False


def setup_logging(use_colors=True):
    """Configure logging for the agent with optional colorized output"""
    global _logging_configured

    if _logging_configured:
        return

    level = getattr(logging, LOG_LEVEL.upper(), logging.INFO)

    console_formatter = ColoredFormatter(
        fmt="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        use_colors=use_colors,
    )

    file_formatter = logging.Formatter(
        fmt="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    root_logger = logging.getLogger()

    root_logger.handlers.clear()

    root_logger.setLevel(level)

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level)
    console_handler.setFormatter(console_formatter)
    root_logger.addHandler(console_handler)

    file_handler = logging.FileHandler(LOG_FILE)
    file_handler.setLevel(level)
    file_handler.setFormatter(file_formatter)
    root_logger.addHandler(file_handler)

    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("web3").setLevel(logging.WARNING)
    logging.getLogger("eth_account").setLevel(logging.WARNING)

    _logging_configured = True
    logging.info("Logging configured with colors: %s", use_colors)


def get_colored_logger(name):
    """Get a logger instance with the given name"""

    setup_logging()
    return logging.getLogger(name)


def disable_colors():
    """Disable colors in logging output"""
    global _logging_configured
    _logging_configured = False
    setup_logging(use_colors=False)


def enable_colors():
    """Enable colors in logging output"""
    global _logging_configured
    _logging_configured = False
    setup_logging(use_colors=True)


def log_separator(logger, message="", char="=", length=60):
    """Log a separator line for visual organization"""
    separator = char * length
    if message:
        padding = (length - len(message) - 2) // 2
        separator = char * padding + f" {message} " + char * (length - padding - len(message) - 2)
    logger.info(separator)


def log_success(logger, message):
    """Log a success message with green color emphasis"""
    logger.info(f"{message}")


def log_error(logger, message):
    """Log an error message with red color emphasis"""
    logger.error(f"{message}")


def log_warning(logger, message):
    """Log a warning message with yellow color emphasis"""
    logger.warning(f"{message}")


def log_info(logger, message):
    """Log an info message with blue icon"""
    logger.info(f"{message}")


def log_progress(logger, message, step=None, total=None):
    """Log progress with optional step counter"""
    if step is not None and total is not None:
        progress = f"[{step}/{total}]"
        logger.info(f"{progress} {message}")
    else:
        logger.info(f"{message}")
