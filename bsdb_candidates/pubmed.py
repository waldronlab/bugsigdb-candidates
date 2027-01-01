"""Lists the pool of papers and fetches their PubMed records."""

import datetime
import re
import time

import requests
from defusedxml import ElementTree
from requests.adapters import HTTPAdapter, Retry

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
POOL_QUERY = "(microbiome OR microbiota) AND hasabstract"
MAX_RESULTS = 9999  # PubMed lists no more than this for one search


def _post(endpoint, **params):
    """One E-utilities request, retried on 429 and 5xx. The pause keeps to 3 a second."""
    time.sleep(0.4)
    retry = Retry(total=5, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504], allowed_methods=["POST"])
    with requests.Session() as session:
        session.mount("https://", HTTPAdapter(max_retries=retry))
        response = session.post(
            f"{EUTILS}/{endpoint}.fcgi", data={"db": "pubmed", "tool": "bsdb-candidates", **params}, timeout=90
        )
    response.raise_for_status()
    return response


def pool_pmids(start, end):
    """PMIDs of the pool created from start to end (dates), oldest first."""
    found, spans = set(), [(start, end)]
    while spans:
        first, last = spans.pop()
        term = f'({POOL_QUERY}) AND ("{first:%Y/%m/%d}"[crdt] : "{last:%Y/%m/%d}"[crdt])'
        result = _post("esearch", term=term, retmax=MAX_RESULTS, retmode="json").json()["esearchresult"]
        if int(result["count"]) > MAX_RESULTS and first < last:
            middle = first + (last - first) // 2
            spans += [(first, middle), (middle + datetime.timedelta(days=1), last)]
        else:
            found.update(result["idlist"])
    return sorted(found, key=int)


def fetch_records(pmids):
    """The PubMed records of up to 200 PMIDs. One that PubMed doesn't return is left out."""
    return parse_records(_post("efetch", id=",".join(pmids), retmode="xml").content)


def parse_records(xml):
    return [_record(article) for article in ElementTree.fromstring(xml).findall("PubmedArticle")]


def _text(node):
    """All text under a node, inline markup included, with whitespace collapsed."""
    return "" if node is None else " ".join("".join(node.itertext()).split())


def _texts(node, path):
    return [text for text in map(_text, node.findall(path)) if text]


def _record(node):
    article = node.find("MedlineCitation/Article")
    created = node.find("PubmedData/History/PubMedPubDate[@PubStatus='entrez']")
    return {
        "pmid": _text(node.find("MedlineCitation/PMID")),
        "doi": _text(node.find("PubmedData/ArticleIdList/ArticleId[@IdType='doi']")),
        "pmcid": _text(node.find("PubmedData/ArticleIdList/ArticleId[@IdType='pmc']")),
        "title": _text(article.find("ArticleTitle")),
        "journal": _text(article.find("Journal/Title")),
        "year": _year(article),
        "pubmed_created": datetime.date(*(int(created.findtext(p)) for p in ("Year", "Month", "Day"))).isoformat(),
        "publication_types": _texts(article, "PublicationTypeList/PublicationType"),
        "abstract": _abstract(article),
        "mesh_terms": _mesh_terms(node),
        "keywords": _texts(node, "MedlineCitation/KeywordList/Keyword"),
    }


def _year(article):
    for path in ("Journal/JournalIssue/PubDate/Year", "ArticleDate/Year", "Journal/JournalIssue/PubDate/MedlineDate"):
        if match := re.search(r"\b(1[6-9]|2\d)\d\d\b", article.findtext(path, "")):
            return match.group()
    return ""


def _abstract(article):
    """The abstract, one line per part, with the labels of a structured one."""
    parts = []
    for node in article.findall("Abstract/AbstractText"):
        label = node.get("Label", "").strip().upper()
        if text := _text(node):
            parts.append(f"{label}: {text}" if label not in ("", "UNLABELLED") else text)
    return "\n".join(parts)


def _mesh_terms(node):
    """MeSH headings, with a * on the major topics."""
    terms = []
    for heading in node.findall("MedlineCitation/MeshHeadingList/MeshHeading"):
        major = any(part.get("MajorTopicYN") == "Y" for part in heading)
        terms.append(_text(heading.find("DescriptorName")) + "*" * major)
    return terms
