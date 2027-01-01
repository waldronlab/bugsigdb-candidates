# bugsigdb-candidates

> Scope rule for every change: does this help someone find or filter papers worth curating?

Screens PubMed abstracts and writes one table of papers likely to report microbial signatures, for
[BugSigDB](https://bugsigdb.org) curators. The pool is `(microbiome OR microbiota) AND hasabstract`. Each paper
gets one call to `claude-haiku-5-5`, from its PubMed record and never its full text, and one row in the table.

## Commands

```
pip install -e .
export ANTHROPIC_API_KEY=...

bsdb-candidates update FILE [--start YYYY-MM-DD] [--end YYYY-MM-DD] [--max-new 2000] [--groups PATH_OR_URL]
bsdb-candidates screen-pmids PMIDS.txt FILE [--groups PATH_OR_URL]
```

`update` screens the pool's papers created in PubMed from `--start` (default: 60 days ago) to `--end` (default:
today). `screen-pmids` screens a list of PMIDs. `FILE` is a gzipped CSV and the only state: a paper with a row is
never screened again, and a paper that failed has no row, so the next run that lists it tries it again.

## Columns

Lists are joined with `; `.

| Column | Value |
|---|---|
| `pmid`, `doi`, `pmcid`, `title`, `journal`, `year` | from PubMed; `doi` and `pmcid` may be empty |
| `pubmed_created` | the date PubMed's `[crdt]` searches |
| `publication_types`, `is_review` | list from PubMed; `yes` for a review, systematic review, scoping review or meta-analysis |
| `likely_signature` | `no` for a review, else `yes` if `signature_in_abstract` is `yes` or `signature_confidence` is 0.4 or more |
| `signature_confidence` | 0 to 1 |
| `signature_in_abstract` | `yes` if the abstract itself says taxa differ between groups and the paper is not a review |
| `sample_sources` | list of `human`, `animal`, `plant`, `environment`, `food`, `in_vitro` |
| `host_species`, `host_tags` | scientific names; the abstract's own words |
| `body_regions`, `body_site_tags` | list of `gut`, `mouth`, `airway`, `skin`, `urogenital`, `breast`, `eye`, `blood`, `other`; the abstract's own words |
| `disease_groups`, `condition_tags` | names from the triage's [`disease_groups.yml`](https://github.com/waldronlab/BugSigDBcuration/blob/main/.github/scripts/triage/disease_groups.yml); the abstract's own words |
| `condition_tags_taxa_differ` | the condition tags the abstract says taxa differ by |
| `model`, `prompt_version`, `screened_on` | the model the API says answered, the first 8 hex digits of the prompt's SHA-256, and the date |

## Checks

`python -m unittest` runs the tests, offline. `tests/check_candidates.py` checks a finished table: its column list,
pool query and thresholds are the contract, so it is not edited to make a run pass.
