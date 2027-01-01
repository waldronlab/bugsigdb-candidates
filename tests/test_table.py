import contextlib
import io
import json
import tempfile
import unittest
from unittest import mock

from bsdb_candidates import cli, pubmed, screen, table
from tests import check_candidates
from tests.test_screen import GROUPS, RECORD, reply


def fake_screen(record, groups, client):
    if record["pmid"] in client.fails:
        raise ValueError("no confidence")
    return screen.row_from_reply(record, json.dumps(reply(True, 0.8)), "claude-haiku-5-5", groups)


class Table(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = f"{folder.name}/papers.csv.gz"
        self.client = mock.Mock(fails=set())
        self.fetch = mock.Mock(side_effect=lambda pmids: [{**RECORD, "pmid": p} for p in pmids if p != "404"])
        for target, name, value in (
            (table, "screen_record", fake_screen), (table, "BATCH", 2), (pubmed, "fetch_records", self.fetch),
        ):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def screen(self, *pmids):
        return table.screen_pmids(pmids, self.path, GROUPS, self.client)

    def pmids(self):
        return [row["pmid"] for row in table._read(self.path)]

    def test_a_failed_paper_has_no_row_and_is_tried_again(self):
        self.client.fails = {"2"}
        with self.assertLogs("bsdb_candidates", "WARNING"):
            counts = self.screen("1", "2", "3", "3", "404")
        self.assertEqual(counts, {"listed": 4, "already": 0, "screened": 2, "failed": 2, "left": 0})
        self.assertEqual(self.pmids(), ["1", "3"])
        self.client.fails = set()
        self.assertEqual(self.screen("1", "2", "3"), {"listed": 3, "already": 2, "screened": 1, "failed": 0, "left": 0})
        self.assertEqual(self.fetch.call_args.args, (["2"],))

    def test_a_failed_fetch_loses_only_its_batch(self):
        self.fetch.side_effect = [table.requests.ConnectionError("down"), [{**RECORD, "pmid": "3"}]]
        with self.assertLogs("bsdb_candidates", "WARNING"):
            self.assertEqual(self.screen("1", "2", "3")["failed"], 2)
        self.assertEqual(self.pmids(), ["3"])

    def test_the_command_stops_at_max_new(self):
        with (
            mock.patch.object(pubmed, "pool_pmids", return_value=["1", "2", "3", "4", "5"]) as pool,
            mock.patch.object(table, "load_groups", return_value=GROUPS),
            mock.patch.object(table.anthropic, "Anthropic", return_value=self.client),
            contextlib.redirect_stdout(io.StringIO()) as out,
        ):
            cli.main(["update", self.path, "--start", "2026-11-01", "--end", "2026-11-30", "--max-new", "3"])
        self.assertEqual([str(date) for date in pool.call_args.args], ["2026-11-01", "2026-11-30"])
        self.assertEqual(out.getvalue(), "listed 5, already in the file 0, screened 3, failed 0, left for next time 2\n")
        self.assertEqual(self.pmids(), ["1", "2", "3"])

    def test_the_file_meets_the_contract(self):
        self.screen("1", "2")
        header, rows = check_candidates.read_table(self.path)
        with mock.patch.object(check_candidates, "failures", []) as failures:
            check_candidates.check_schema(header, rows, set(GROUPS))
        self.assertEqual(failures, [])
        self.assertEqual(pubmed.POOL_QUERY, check_candidates.POOL_QUERY)


if __name__ == "__main__":
    unittest.main()
