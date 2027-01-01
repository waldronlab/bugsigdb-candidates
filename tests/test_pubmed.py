import datetime
import unittest
from unittest import mock

from bsdb_candidates import pubmed

XML = """<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>1</PMID><Article>
<Journal><Title>Gut</Title><JournalIssue><PubDate><MedlineDate>2025 Nov-Dec</MedlineDate></PubDate></JournalIssue></Journal>
<ArticleTitle>Low <i>Blautia</i>-rich CO<sub>2</sub> in CRC</ArticleTitle>
<Abstract><AbstractText Label="METHODS">We compared groups.</AbstractText>
<AbstractText>It  differed.</AbstractText></Abstract>
<PublicationTypeList><PublicationType>Journal Article</PublicationType></PublicationTypeList></Article>
<MeshHeadingList><MeshHeading><DescriptorName MajorTopicYN="N">Feces</DescriptorName>
<QualifierName MajorTopicYN="Y">microbiology</QualifierName></MeshHeading></MeshHeadingList>
<KeywordList><Keyword>microbiome</Keyword></KeywordList></MedlineCitation>
<PubmedData><History><PubMedPubDate PubStatus="received"><Year>2025</Year><Month>1</Month><Day>1</Day></PubMedPubDate>
<PubMedPubDate PubStatus="entrez"><Year>2025</Year><Month>11</Month><Day>3</Day></PubMedPubDate></History>
<ReferenceList><Reference><ArticleIdList><ArticleId IdType="doi">10.1/cited</ArticleId>
<ArticleId IdType="pmc">PMC9</ArticleId></ArticleIdList></Reference></ReferenceList>
<ArticleIdList><ArticleId IdType="doi">10.1/own</ArticleId></ArticleIdList></PubmedData></PubmedArticle>
<PubmedBookArticle/></PubmedArticleSet>"""


class ParseRecords(unittest.TestCase):
    def test_record(self):
        self.assertEqual(pubmed.parse_records(XML), [{
            "pmid": "1",
            "doi": "10.1/own",
            "pmcid": "",  # the reference list has one, the paper doesn't
            "title": "Low Blautia-rich CO2 in CRC",
            "journal": "Gut",
            "year": "2025",
            "pubmed_created": "2025-11-03",
            "publication_types": ["Journal Article"],
            "abstract": "METHODS: We compared groups.\nIt differed.",
            "mesh_terms": ["Feces*"],
            "keywords": ["microbiome"],
        }])


class PoolPmids(unittest.TestCase):
    def test_splits_a_search_that_is_too_large(self):
        replies = [{"count": "12000", "idlist": ["1"]}, {"count": "2", "idlist": ["30", "4"]}, {"count": "1", "idlist": ["5"]}]
        with mock.patch.object(pubmed, "_post") as post:
            post.return_value.json.side_effect = [{"esearchresult": reply} for reply in replies]
            pmids = pubmed.pool_pmids(datetime.date(2026, 11, 1), datetime.date(2026, 11, 30))
        self.assertEqual(pmids, ["4", "5", "30"])
        dates = [call.kwargs["term"].split(" AND ")[-1] for call in post.call_args_list]
        self.assertEqual(dates, [
            '("2026/11/01"[crdt] : "2026/11/30"[crdt])',
            '("2026/11/16"[crdt] : "2026/11/30"[crdt])',
            '("2026/11/01"[crdt] : "2026/11/15"[crdt])',
        ])


if __name__ == "__main__":
    unittest.main()
