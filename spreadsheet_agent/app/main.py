import argparse
import logging
import sys
from pathlib import Path

from dotenv import load_dotenv

from spreadsheet_agent.app.config import setup_tracing
from spreadsheet_agent.app.graph.build_graph import init_artifacts, run_query


def setup_logging() -> None:
    import os

    level = os.environ.get("LOG_LEVEL", "INFO").upper()
    logging.basicConfig(
        level=getattr(logging, level, logging.INFO),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%H:%M:%S",
    )


def cmd_ask(args: argparse.Namespace) -> int:
    init_artifacts(Path(args.artifacts), rebuild_index=args.rebuild_index)
    result = run_query(args.query, sheet=args.sheet)
    print(result["answer"])
    if result.get("citations"):
        print("\n--- Citations ---")
        for c in result["citations"]:
            print(f"  {c.get('sheet_name')} | {c.get('range')} | {c.get('block_id')}")
    return 0


def cmd_chat(args: argparse.Namespace) -> int:
    init_artifacts(Path(args.artifacts), rebuild_index=args.rebuild_index)
    print("Spreadsheet agent (type 'exit' to quit)\n")
    while True:
        try:
            query = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not query or query.lower() in ("exit", "quit"):
            break
        result = run_query(query, sheet=args.sheet)
        print(f"\nAgent: {result['answer']}\n")
    return 0


def cmd_rebuild_index(args: argparse.Namespace) -> int:
    init_artifacts(Path(args.artifacts), rebuild_index=True)
    print("Index rebuilt.")
    return 0


def _add_common_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--artifacts",
        type=Path,
        default=Path("./out"),
        help="Compiled artifacts directory",
    )
    parser.add_argument(
        "--rebuild-index",
        action="store_true",
        help="Rebuild Chroma index before running",
    )


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    _add_common_args(common)

    p = argparse.ArgumentParser(
        description="Spreadsheet natural-language query agent",
        parents=[common],
    )
    sub = p.add_subparsers(dest="command", required=True)

    ask = sub.add_parser("ask", help="Ask a single question", parents=[common])
    ask.add_argument("query", type=str)
    ask.add_argument("--sheet", type=str, default=None)
    ask.set_defaults(func=cmd_ask)

    chat = sub.add_parser("chat", help="Interactive REPL", parents=[common])
    chat.add_argument("--sheet", type=str, default=None)
    chat.set_defaults(func=cmd_chat)

    rebuild = sub.add_parser(
        "rebuild-index", help="Rebuild Chroma vector index", parents=[common]
    )
    rebuild.set_defaults(func=cmd_rebuild_index)

    return p


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    setup_tracing()
    setup_logging()
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
