import json
import unittest
from types import SimpleNamespace
from unittest import mock

from bsdb_candidates import screen
from bsdb_candidates.regions import body_region

GROUPS = {"CRC": "Colorectal cancer", "Other": "Anything else"}
RECORD = {
    "pmid": "1", "doi": "", "pmcid": "", "title": "A title", "journal": "Gut", "year": "2025",
    "pubmed_created": "2025-11-03", "publication_types": ["Journal Article"], "abstract": "An abstract",
    "mesh_terms": ["Feces*"], "keywords": ["microbiome"],
}


def reply(present=False, confidence=0.0, **lists):
    empty = {"sample_sources": [], "host_species": [], "body_sites": [], "conditions": []}
    return {"signature": {"present": present, "confidence": confidence}, **empty, **lists}


def row(answer, **record):
    return screen.row_from_reply({**RECORD, **record}, json.dumps(answer), "claude-haiku-5-5", GROUPS)


class Request(unittest.TestCase):
    def test_request(self):
        request = screen.request_for(RECORD, GROUPS)
        prompt = request["messages"][0]["content"]
        self.assertEqual(request["model"], "claude-haiku-5-5")
        self.assertEqual(request["thinking"], {"type": "disabled"})
        self.assertIn("- CRC: Colorectal cancer\n- Other: Anything else\n", prompt)
        self.assertTrue(prompt.endswith("KEYWORDS:\nmicrobiome\n--- RECORD END ---\n"))

    def test_without_mesh_only_the_record_changes(self):
        with_mesh = screen.request_for(RECORD, GROUPS)["messages"][0]["content"]
        with mock.patch.object(screen, "USE_MESH", False):
            prompt = screen.request_for(RECORD, GROUPS)["messages"][0]["content"]
        instructions, record = prompt.split("--- RECORD BEGIN ---\n")
        self.assertTrue(with_mesh.startswith(instructions))
        self.assertEqual(
            record, "Title: A title\nJournal: Gut\nYear: 2025\n\nABSTRACT:\nAn abstract\n--- RECORD END ---\n"
        )

    def test_prompt_version_follows_the_groups(self):
        self.assertRegex(screen.prompt_version(GROUPS), "^[0-9a-f]{8}$")
        self.assertNotEqual(screen.prompt_version(GROUPS), screen.prompt_version({"CRC": "Colorectal cancer"}))

    def test_a_record_to_a_row_reads_the_default_groups_once(self):
        groups = json.dumps([{"name": name, "description": text} for name, text in GROUPS.items()])  # JSON is YAML
        conditions = [{"term": term, "category": term, "taxa_differ": True} for term in ("CRC", "Not in the list")]
        content = [SimpleNamespace(type="text", text=json.dumps(reply(True, 0.8, conditions=conditions)))]
        client = mock.Mock()
        client.messages.create.return_value = SimpleNamespace(stop_reason="end_turn", content=content, model="m")
        with mock.patch.object(screen.requests, "get", return_value=mock.Mock(content=groups)) as get:
            got = screen.screen_record(RECORD, client=client)
        get.assert_called_once()
        self.assertEqual((got["disease_groups"], got["condition_tags"]), ("CRC", "CRC; Not in the list"))
        self.assertEqual((got["model"], got["prompt_version"]), ("m", screen.prompt_version(GROUPS)))

    def test_a_reply_that_was_cut_off_is_refused(self):
        client = mock.Mock()
        client.messages.create.return_value = SimpleNamespace(stop_reason="max_tokens", content=[], model="m")
        with self.assertRaisesRegex(ValueError, "max_tokens"):
            screen.screen_record(RECORD, GROUPS, client)


class Row(unittest.TestCase):
    def test_likely_signature(self):
        for present, confidence, kind, likely, in_abstract in [
            (True, 0.8, "Journal Article", "yes", "yes"),
            (True, 0.2, "Journal Article", "yes", "yes"),
            (False, 0.4, "Journal Article", "yes", "no"),
            (False, 0.39, "Journal Article", "no", "no"),
            (True, 1.0, "Systematic Review", "no", "no"),
        ]:
            with self.subTest(present=present, confidence=confidence, kind=kind):
                got = row(reply(present, confidence), publication_types=[kind])
                self.assertEqual((got["likely_signature"], got["signature_in_abstract"]), (likely, in_abstract))

    def test_no_confidence_is_a_failure(self):
        with self.assertRaises(ValueError):
            row(reply(confidence=None))

    def test_lists(self):
        got = row(reply(
            sample_sources=["human"],
            host_species=[{"term": "patients", "species": "Homo sapiens"}, {"term": "adults", "species": "Homo sapiens"},
                          {"term": "livestock", "species": None}],
            body_sites=[{"term": "stool", "region": "gut"}, {"term": "saliva; plaque", "region": "mouth"}],
            conditions=[{"term": "adenoma", "category": "CRC", "taxa_differ": True},
                        {"term": "age", "category": "Other", "taxa_differ": None},
                        {"term": "CRC", "category": "CRC", "taxa_differ": False}],
        ))
        self.assertEqual(got["host_species"], "Homo sapiens")
        self.assertEqual(got["host_tags"], "patients; adults; livestock")
        self.assertEqual(got["body_regions"], "gut; mouth")
        self.assertEqual(got["body_site_tags"], "stool; saliva, plaque")
        self.assertEqual(got["disease_groups"], "CRC; Other")
        self.assertEqual(got["condition_tags"], "adenoma; age; CRC")
        self.assertEqual(got["condition_tags_taxa_differ"], "adenoma")


class BodyRegion(unittest.TestCase):
    def test_table_then_model_then_keywords(self):
        self.assertEqual(body_region("Faeces", "skin"), "gut")  # in the reviewed table
        self.assertEqual(body_region("tumour margin", "breast"), "breast")
        self.assertEqual(body_region("gastric biopsies"), "gut")
        self.assertEqual(body_region("cervical lymph nodes"), "other")
        self.assertIsNone(body_region("sample"))


if __name__ == "__main__":
    unittest.main()
