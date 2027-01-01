"""Keeps the table of screened papers. The file is the only state."""

import csv
import datetime
import gzip
import logging
import os
from concurrent.futures import ThreadPoolExecutor

import anthropic
import requests

from . import pubmed
from .screen import load_groups, screen_record

COLUMNS = [
    "pmid", "doi", "pmcid", "title", "journal", "year", "pubmed_created",
    "publication_types", "is_review",
    "likely_signature", "signature_confidence", "signature_in_abstract",
    "sample_sources", "host_species", "host_tags", "body_regions", "disease_groups",
    "body_site_tags", "condition_tags", "condition_tags_taxa_differ",
    "model", "prompt_version", "screened_on",
]
BATCH = 200  # papers fetched, screened and saved at a time
WORKERS = 8  # model calls at a time

logger = logging.getLogger(__name__)


def update(path, start=None, end=None, max_new=2000, groups=None, client=None):
    """Screens the pool's papers created from start to end (dates) that have no row yet."""
    end = end or datetime.date.today()
    start = start or datetime.date.today() - datetime.timedelta(days=60)
    return _screen(pubmed.pool_pmids(start, end), path, max_new, groups, client)


def screen_pmids(pmids, path, groups=None, client=None):
    """Screens the papers of a list of PMIDs that have no row yet."""
    return _screen(pmids, path, None, groups, client)


def _screen(pmids, path, max_new, groups, client):
    rows = _read(path)
    have = {row["pmid"] for row in rows}
    listed = list(dict.fromkeys(pmids))
    new = [pmid for pmid in listed if pmid not in have]
    todo = new[:max_new]
    counts = {
        "listed": len(listed), "already": len(listed) - len(new),
        "screened": 0, "failed": 0, "left": len(new) - len(todo),
    }
    groups = load_groups(groups)
    client = client or anthropic.Anthropic(max_retries=5)

    def screen(record):
        try:
            return screen_record(record, groups, client)
        except (anthropic.APIError, ValueError) as error:
            logger.warning("PMID %s failed: %s", record["pmid"], error)

    with ThreadPoolExecutor(WORKERS) as pool:
        for i in range(0, len(todo), BATCH):
            batch = todo[i : i + BATCH]
            done = [row for row in pool.map(screen, _fetch(batch)) if row]
            rows += done
            _write(path, rows)
            counts["screened"] += len(done)
            counts["failed"] += len(batch) - len(done)
    return counts


def _fetch(pmids):
    try:
        return pubmed.fetch_records(pmids)
    except (requests.RequestException, pubmed.ElementTree.ParseError) as error:
        logger.warning("PubMed fetch of %d papers failed: %s", len(pmids), error)
        return []


def _read(path):
    if not os.path.exists(path):
        return []
    with gzip.open(path, "rt", encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def _write(path, rows):
    """Replaces the file in one step, so a reader never sees half of it."""
    with gzip.open(f"{path}.tmp", "wt", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    os.replace(f"{path}.tmp", path)
