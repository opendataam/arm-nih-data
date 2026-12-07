import argparse
import logging


def main() -> None:
    parser = argparse.ArgumentParser(prog="arm-nih-data")
    parser.add_argument("command", choices=("catalog", "fetch", "replay", "redecode", "build", "translate", "docs", "qc", "snapshot", "decompress"))
    parser.add_argument("--source", action="append", metavar="SOURCE_ID",
                        help="Limit fetch, replay or redecode to this source; may be repeated")
    parser.add_argument("--accept-removed", action="store_true",
                        help="Let catalog drop the sources that the NIH page no longer links")
    parser.add_argument("--offline", action="store_true", help="Refresh the translation manifest without network requests")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(levelname)s %(message)s")

    if args.command == "catalog":
        from .catalog import crawl
        crawl(accept_removed=args.accept_removed)
    elif args.command == "fetch":
        from .fetch import download_all
        download_all(args.source)
    elif args.command == "replay":
        from .fetch import replay_all
        replay_all(args.source)
    elif args.command == "redecode":
        from .fetch import redecode_all
        redecode_all(args.source)
    elif args.command == "build":
        from .build import build
        build()
    elif args.command == "translate":
        from .translations import translate
        translate(offline=args.offline)
    elif args.command == "docs":
        from .docs import generate
        generate()
    elif args.command == "qc":
        from .build import print_qc
        print_qc()
    elif args.command == "snapshot":
        from .snapshot import create_snapshot
        create_snapshot()
    elif args.command == "decompress":
        from .snapshot import decompress_database
        decompress_database()
