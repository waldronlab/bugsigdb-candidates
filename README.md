# bugsigdb-candidates

> Scope rule for every change: does this help someone find or filter papers worth curating?

Screens PubMed abstracts and writes one table of papers likely to report microbial signatures, for
[BugSigDB](https://bugsigdb.org) curators. To find candidates, keep the rows where `likely_signature` is `yes`, then
filter by body region, host or disease group. The pool is `(microbiome OR microbiota) AND hasabstract`. Each paper
gets one call to `claude-haiku-5-5`, which reads its title, journal, year and abstract, and one row in the table.

## Commands

```
git clone https://github.com/waldronlab/bugsigdb-candidates && cd bugsigdb-candidates
pip install -e .    # Python 3.10 or later
export ANTHROPIC_API_KEY=...

bsdb-candidates update FILE [--start YYYY-MM-DD] [--end YYYY-MM-DD] [--max-new 2000] [--groups PATH_OR_URL]
bsdb-candidates screen-pmids PMIDS.txt FILE [--groups PATH_OR_URL]
```

- `update` screens the papers added to PubMed from `--start` (default: 60 days ago) to `--end` (default: today).
- `screen-pmids` screens a list of PMIDs, one per line.
- `FILE` is a gzipped CSV and the only state. Papers with a row are skipped; to retry failed papers, run the command again.

## Columns

Lists are joined with `; `.

| Column | Value |
|---|---|
| `pmid`, `doi`, `pmcid`, `title`, `journal`, `year` | from PubMed; `doi` and `pmcid` may be empty |
| `pubmed_created` | the date the paper was added to PubMed (`[crdt]`) |
| `publication_types`, `is_review` | list from PubMed; `yes` for a review, systematic review, scoping review or meta-analysis |
| `likely_signature` | `no` for a review, else `yes` if `signature_in_abstract` is `yes` or `signature_confidence` is 0.4 or more |
| `signature_confidence` | how likely the paper reports a signature, from 0 to 1 |
| `signature_in_abstract` | `yes` if the abstract itself says taxa differ between groups and the paper is not a review |
| `sample_sources` | list of `human`, `animal`, `plant`, `environment`, `food`, `in_vitro` |
| `host_species` | list of scientific names |
| `body_regions` | list of `gut`, `mouth`, `airway`, `skin`, `urogenital`, `breast`, `eye`, `blood`, `other` |
| `disease_groups` | list of names from the triage's [`disease_groups.yml`](https://github.com/waldronlab/BugSigDBcuration/blob/main/.github/scripts/triage/disease_groups.yml) |
| `host_tags`, `body_site_tags`, `condition_tags` | the hosts, body sites and conditions in the abstract's own words |
| `condition_tags_taxa_differ` | the condition tags that taxa differ by, according to the abstract |
| `model`, `prompt_version`, `screened_on` | the model that answered, the first 8 hex digits of the prompt's SHA-256, and the date |

## Checks

`python -m unittest` runs the tests, offline. `tests/check_candidates.py` checks a finished table: its column list,
pool query and thresholds are the contract, so it is not edited to make a run pass.

Latest report, 2027-01-01: every check passed on the 557 labelled papers, both with and without MeSH terms and
keywords in the record. The version without them was kept
([full reports](https://github.com/waldronlab/bioanalyzer-backend/issues/171#issuecomment-8283201188)).
