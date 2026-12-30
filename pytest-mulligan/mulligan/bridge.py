"""Optional MCP tools. No network transport or client-selected machine."""

import asyncio
import os
import signal
import sys
from collections.abc import Sequence
from contextlib import ExitStack

from mulligan.__main__ import _interrupt, arguments
from mulligan.review import Review


def main(argv: Sequence[str] | None = None) -> int:
    args = arguments(bridge=True).parse_args(argv)
    try:
        from mulligan.mcp_tools import serve
    except ImportError:
        print("Install pytest-mulligan[mcp] to use this server.", file=sys.stderr)
        return 2
    old = signal.signal(signal.SIGTERM, _interrupt)
    try:
        with ExitStack() as stack:
            record = None
            if args.record:
                if args.record.resolve().is_relative_to(args.directory.resolve()):
                    raise ValueError("keep the record outside the suite")
                file = os.open(args.record, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                record = stack.enter_context(os.fdopen(file, "w"))
            review = Review(args, record)
            stack.callback(review.close)
            asyncio.run(serve(review))
            return 2 if review.failed else 0
    except KeyboardInterrupt:
        return 130
    except (OSError, RuntimeError, ValueError):
        print(
            "Mulligan could not open or close the session. Check worker inventory.",
            file=sys.stderr,
        )
        return 2
    finally:
        signal.signal(signal.SIGTERM, old)


if __name__ == "__main__":
    sys.exit(main())
