"""Screens one PubMed record: the request to the model, and its reply as a row of the table."""

import datetime
import hashlib
import json
from pathlib import Path

import anthropic
import requests
import yaml

from .regions import BODY_REGIONS, body_region

MODEL = "claude-haiku-5-5"
GROUPS_URL = (
    "https://raw.githubusercontent.com/waldronlab/BugSigDBcuration/main/"
    ".github/scripts/triage/disease_groups.yml"
)
LIKELY_AT = 0.4  # likely_signature from this confidence up, unless the paper is a review
REVIEW_TYPES = {"review", "systematic review", "meta-analysis", "network meta-analysis", "scoping review"}
SAMPLE_SOURCES = {
    "human": "samples from people",
    "animal": "samples from any non-human animal, including laboratory animals",
    "plant": "samples from plants, their roots, leaves, seeds or rhizosphere",
    "environment": "soil, water, sediment, air, built surfaces, wastewater, sludge "
    "or bioreactors",
    "food": "food, feed, beverages or fermented products",
    "in_vitro": "cultures, fermentations or gut simulators run in the laboratory, "
    "including ones inoculated with host samples",
}

# The prompt of bioanalyzer-backend #147. The disease groups fill its list of categories.
PROMPT = """\
You screen PubMed records for BugSigDB, a database of published microbiome
studies that report microbial taxa differing in abundance between groups of
samples. Read the record at the end (title, abstract, and the MeSH terms and
keywords PubMed lists for it) and return ONLY a JSON object, with no markdown
fences and no other text:

{{
  "signature": {{"present": <true or false>, "confidence": <number 0.0-1.0>}},
  "sample_sources": ["<SOURCE key>"],
  "host_species": [{{"term": "<sampled host, as written>", "species": "<scientific name or null>"}}],
  "body_sites": [{{"term": "<sampled site or sample type, as written>", "region": "<REGION key or null>"}}],
  "conditions": [{{"term": "<factor the compared groups differ by>", "category": "<CATEGORY key or null>", "taxa_differ": <true, false or null>}}]
}}

Rules:
- signature.present: true ONLY when the record states that specific microbial
  taxa (bacteria, archaea, fungi, viruses) are more or less abundant in one
  group of samples than in another (with statistics, or stated plainly as
  enriched, depleted, increased or decreased). The taxa must come from
  profiling the microbial community of the samples (sequencing, qPCR of
  several taxa, or culture of the samples). Do not infer it from the study
  design alone: a study that reports only diversity, only describes one
  group, or does not profile a microbial community is false. So is a study
  of one organism or strain (its genes, proteins, growth, metabolism,
  virulence, or the host's response to it) and a study of resistance or
  other genes that names no taxa.
- signature.confidence: how likely the paper reports such taxa, on one scale
  whether present is true or false. 1.0 = named taxa with statistics; 0.8 =
  clearly stated with statistical language; 0.6 = strongly implied (e.g.
  "the microbiota differed significantly between groups"); 0.4 = possible:
  the microbiota of groups were compared but the record reports only
  diversity, overall composition or no results; 0.2 = unlikely: microbiota
  were profiled but no groups were compared, or no difference was found;
  0.0 = no microbial community was profiled. When present is false,
  confidence is 0.4, 0.2 or 0.0.
- sample_sources: where the profiled samples come from, one or more SOURCE
  keys. [] if no samples were profiled.
- host_species: each host whose microbiome was sampled, in the record's words,
  with its scientific species name when the record makes the species clear
  (adults, children, infants and patients are all "Homo sapiens"), else
  null. [] if no host is named; never assume humans.
- body_sites: each sampled body site or sample type, in the record's words.
  [] if none is stated; never guess a typical site.
- conditions: the factors that define the groups whose microbiota are
  compared, most important first. If any compared group has a disease, the
  disease that defines the study population comes first, then the other
  factors that split the groups (treatment, exposure, measurement, response,
  time point). Do not list covariates, matching or adjustment variables,
  comorbidities, or outcomes that were only measured. List the compared
  factors whether or not signature.present is true: a study that reports no
  taxa, or finds no difference, still lists the factors it compared. Use the
  record's own words in natural
  word order, never a MeSH heading's inverted form ("chronic pancreatitis",
  not "Pancreatitis, Chronic"). For a disease give the most specific name the
  record uses: keep its type, subtype, cause or course (e.g. "alcoholic
  cirrhosis", not "cirrhosis"); drop severity, stage and activity qualifiers.
  Never give "healthy", "control" or "patients" as a condition. [] if the
  record compares no groups.
- taxa_differ (per condition): true when the record says specific taxa
  differ in abundance between the groups this factor defines; false when it
  says they do not (e.g. "did not differ", "had no effect") or reports only a
  diversity or overall-composition difference for it; null when the record
  does not say.
- region and category: exactly one key from the lists below, or null when none
  fits. Every body site gets a region and every condition a category.
- Use MESH TERMS and KEYWORDS only to confirm or complete what the title and
  abstract say; they also list background topics the study is not about.

REGIONS (key: what it covers):
{regions}

CATEGORIES (key: what it covers):
{categories}

SOURCES (key: what it covers):
{sources}

--- RECORD BEGIN ---
{record}
--- RECORD END ---
"""

# Step 1 screens the labelled papers with and without MeSH terms and keywords in the record.
# This switch goes once one version is chosen.
USE_MESH = True


def load_groups(source=None):
    """{name: description} of the disease groups, from a path or URL. A dict is returned as it is."""
    if isinstance(source, dict):
        return source
    source = str(source or GROUPS_URL)
    if source.startswith(("http://", "https://")):
        response = requests.get(source, timeout=60)
        response.raise_for_status()
        text = response.content
    else:
        text = Path(source).read_bytes()
    return {group["name"]: group["description"] for group in yaml.safe_load(text)}


def request_for(record, groups=None):
    """The keyword arguments for client.messages.create."""
    groups = load_groups(groups)
    return {
        "model": MODEL,
        "max_tokens": 4096,
        "thinking": {"type": "disabled"},
        "messages": [{"role": "user", "content": _prompt(groups, _record_text(record))}],
        "output_config": {"format": {"type": "json_schema", "schema": _schema(groups)}},
    }


def row_from_reply(record, text, model, groups=None):
    """The model's reply to a row of the table. groups is the list the request was made with."""
    reply, groups = json.loads(text), load_groups(groups)
    confidence = reply["signature"].get("confidence")
    if confidence is None:
        raise ValueError("the reply has no signature confidence")
    confidence = round(min(1.0, max(0.0, confidence)), 3)
    review = any(kind.lower() in REVIEW_TYPES for kind in record["publication_types"])
    in_abstract = reply["signature"]["present"] and not review
    hosts, sites, conditions = reply["host_species"], reply["body_sites"], reply["conditions"]
    return {
        "pmid": record["pmid"],
        "doi": record["doi"],
        "pmcid": record["pmcid"],
        "title": record["title"],
        "journal": record["journal"],
        "year": record["year"],
        "pubmed_created": record["pubmed_created"],
        "publication_types": _join(record["publication_types"]),
        "is_review": _yes_no(review),
        "likely_signature": _yes_no(in_abstract or (confidence >= LIKELY_AT and not review)),
        "signature_confidence": f"{confidence:g}",
        "signature_in_abstract": _yes_no(in_abstract),
        "sample_sources": _join(reply["sample_sources"]),
        "host_species": _join(host["species"] for host in hosts),
        "host_tags": _join(host["term"] for host in hosts),
        "body_regions": _join(body_region(site["term"], site["region"]) for site in sites),
        "disease_groups": _join(c["category"] for c in conditions if c["category"] in groups),
        "body_site_tags": _join(site["term"] for site in sites),
        "condition_tags": _join(condition["term"] for condition in conditions),
        "condition_tags_taxa_differ": _join(c["term"] for c in conditions if c["taxa_differ"]),
        "model": model,
        "prompt_version": prompt_version(groups),
        "screened_on": datetime.date.today().isoformat(),
    }


def screen_record(record, groups=None, client=None):
    """One PubMed record in, one row out. Raises ValueError if the reply can't be used."""
    groups, client = load_groups(groups), client or anthropic.Anthropic()
    message = client.messages.create(**request_for(record, groups))
    if message.stop_reason != "end_turn":
        raise ValueError(f"the model stopped with {message.stop_reason}")
    text = "".join(block.text for block in message.content if block.type == "text")
    return row_from_reply(record, text, message.model, groups)


def prompt_version(groups):
    """The first 8 hex digits of the SHA-256 of the prompt with its lists and no record."""
    return hashlib.sha256(_prompt(groups).encode()).hexdigest()[:8]


def _prompt(groups, record=""):
    return PROMPT.format(
        regions=_lines(BODY_REGIONS), categories=_lines(groups), sources=_lines(SAMPLE_SOURCES), record=record
    )


def _lines(vocabulary):
    return "\n".join(f"- {key}: {description}" for key, description in vocabulary.items())


def _record_text(record):
    lines = [
        f"Title: {record['title']}",
        f"Journal: {record['journal']}",
        f"Year: {record['year']}",
        "",
        "ABSTRACT:",
        record["abstract"] or "(no abstract in PubMed)",
    ]
    if USE_MESH and record["mesh_terms"]:
        lines += ["", "MESH TERMS:", "; ".join(record["mesh_terms"])]
    if USE_MESH and record["keywords"]:
        lines += ["", "KEYWORDS:", "; ".join(record["keywords"])]
    return "\n".join(lines)


def _schema(groups):
    """The JSON the prompt describes, with only the listed keys allowed."""

    def one_of(keys):
        return {"type": "string", "enum": list(keys)}

    def or_null(schema):
        return {"anyOf": [schema, {"type": "null"}]}

    def list_of(schema):
        return {"type": "array", "items": schema}

    def fields(**properties):
        return {
            "type": "object",
            "properties": properties,
            "required": list(properties),
            "additionalProperties": False,
        }

    text, boolean = {"type": "string"}, {"type": "boolean"}
    return fields(
        signature=fields(present=boolean, confidence={"type": "number"}),
        sample_sources=list_of(one_of(SAMPLE_SOURCES)),
        host_species=list_of(fields(term=text, species=or_null(text))),
        body_sites=list_of(fields(term=text, region=or_null(one_of(BODY_REGIONS)))),
        conditions=list_of(
            fields(term=text, category=or_null(one_of(groups)), taxa_differ=or_null(boolean))
        ),
    )


def _join(values):
    """A list as one cell, in order and without repeats. No value keeps a semicolon."""
    values = (" ".join(value.replace(";", ",").split()) for value in values if value)
    return "; ".join(dict.fromkeys(value for value in values if value))


def _yes_no(value):
    return "yes" if value else "no"
