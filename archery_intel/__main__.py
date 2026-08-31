"""India's Archery Intelligence System - run it locally.

    .venv/Scripts/python.exe -m archery_intel

Reads the archive into memory once (about three seconds) and serves the
interface at http://127.0.0.1:8000. Nothing is written: this is a reading
system over the database the ingestion agents maintain.
"""

from __future__ import annotations

import argparse
import sys


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="archery_intel",
                                     description=__doc__.split("\n")[0])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--reload", action="store_true",
                        help="restart on code changes (development)")
    args = parser.parse_args(argv)

    import uvicorn

    print(f"\n  India's Archery Intelligence System")
    print(f"  http://{args.host}:{args.port}\n")
    uvicorn.run("archery_intel.api:app", host=args.host, port=args.port,
                reload=args.reload, log_level="info")
    return 0


if __name__ == "__main__":
    sys.exit(main())
