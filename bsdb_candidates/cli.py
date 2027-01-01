"""The bsdb-candidates command."""

import argparse
import datetime
from pathlib import Path

from .table import screen_pmids, update


def main(argv=None):
    parser = argparse.ArgumentParser(prog="bsdb-candidates", description="Screen PubMed abstracts into one table.")
    commands = parser.add_subparsers(dest="command", required=True)

    command = commands.add_parser("update", help="screen the pool's new papers")
    command.add_argument("file", metavar="FILE")
    command.add_argument("--start", type=datetime.date.fromisoformat, metavar="YYYY-MM-DD", help="default: 60 days ago")
    command.add_argument("--end", type=datetime.date.fromisoformat, metavar="YYYY-MM-DD", help="default: today")
    command.add_argument("--max-new", type=int, default=2000, help="papers to screen at most (default: 2000)")
    command.add_argument("--groups", metavar="PATH_OR_URL", help="disease_groups.yml (default: the triage's)")

    command = commands.add_parser("screen-pmids", help="screen a list of papers")
    command.add_argument("pmids", metavar="PMIDS.txt")
    command.add_argument("file", metavar="FILE")
    command.add_argument("--groups", metavar="PATH_OR_URL", help="disease_groups.yml (default: the triage's)")

    args = parser.parse_args(argv)
    if args.command == "update":
        counts = update(args.file, args.start, args.end, args.max_new, args.groups)
    else:
        pmids = [line for line in Path(args.pmids).read_text(encoding="utf-8-sig").split() if line.isdigit()]
        counts = screen_pmids(pmids, args.file, args.groups)
    print(
        "listed {listed}, already in the file {already}, screened {screened}, "
        "failed {failed}, left for next time {left}".format(**counts)
    )
