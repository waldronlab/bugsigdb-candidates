"""Places a body site, in the abstract's own words, in one of the body regions."""

import functools
import json
import re
from importlib import resources

BODY_REGIONS = {
    "gut": "digestive tract and its samples: feces, meconium, rectal swab, "
    "colon, small intestine, stomach, esophagus",
    "mouth": "oral cavity and its samples: saliva, dental plaque, teeth, "
    "gingiva, tongue, oral mucosa",
    "airway": "nose, pharynx, throat, tonsils, trachea, bronchi, lungs, "
    "sputum, bronchoalveolar lavage",
    "skin": "skin at any body location, skin swabs, wounds",
    "urogenital": "kidney, vagina, cervix, uterus, endometrium, placenta, amniotic "
    "fluid, bladder, urine, urethra, penis, semen",
    "breast": "breast tissue and human milk",
    "eye": "conjunctiva, ocular surface, tears",
    "blood": "blood, serum, plasma",
    "other": "any other site: liver, brain, lymph node, bone, joint, "
    "tumour tissue of an unlisted organ, environmental samples",
}

# The first match wins, so the order settles conflicts: the pharynx is airway before "oral" is
# seen, and a lymph node is "other" before "cervical" could read as the uterine cervix.
KEYWORDS = [
    ("other", r"\blymph node|\blymphoid|\bliver\b|\bhepatic\b|\bbrain\b"),
    ("eye", r"\b(eye|ocular|conjunctiv\w*|cornea\w*|tear|lacrimal|eyelid)\b"),
    ("breast", r"\b(breast|mammary|milk|colostrum|nipple|areola)\b"),
    (
        "airway",
        r"\b(pharyn\w*|throat|tonsil\w*|nasopharyn\w*|oropharyn\w*|"
        r"hypopharyn\w*|laryn\w*|epiglott\w*|adenoid)\b",
    ),
    (
        "mouth",
        r"\b(oral|mouth|saliva\w*|dental|dentin\w*|teeth|tooth|tongue|"
        r"gingiv\w*|gums?|buccal|periodont\w*|subgingival|supragingival|"
        r"palat\w*|enamel|caries|endodontic|root canal)\b",
    ),
    (
        "airway",
        r"\b(nasal|nose|nare|nares|nostril|lung|airway|bronch\w*|trachea\w*|"
        r"sputum|respiratory|pulmonary|alveolar|lavage|balf?|pleura\w*|sinus)\b",
    ),
    (
        "gut",
        r"\b(feces|stool|fecal|meconium|rectal|rectum|colon|colonic|"
        r"colorectal|colorectum|sigmoid|intestin\w*|gut|ileum|ileal|"
        r"jejun\w*|duoden\w*|cecum|caecum|cecal|gastric|stomach|esophag\w*|"
        r"bowel|anal|anus|digestive|gastrointestinal|enteric|appendix|"
        r"ileocecal|mucosa-associated)\b",
    ),
    (
        "skin",
        r"\b(skin|cutaneous|dermal|derm\w*|epiderm\w*|stratum corneum|"
        r"scalp|axilla\w*|wound|forehead|antecubital|popliteal|forearm|"
        r"palm|toe web|umbilic\w*|hair|nail)\b",
    ),
    (
        "urogenital",
        r"\b(vagina\w*|cervix|cervico\w*|cervical|"
        r"uter\w*|endometri\w*|placenta\w*|amniotic|bladder|urin\w*|"
        r"urethra\w*|penile|penis|semen|seminal|sperm|ovar\w*|"
        r"genital|vulva\w*|prostat\w*|testi\w*|kidney|renal|"
        r"fallopian|follicular fluid|coronal sulcus)\b",
    ),
    ("blood", r"\b(blood|serum|plasma|whole blood)\b"),
]
IRREGULAR = {
    "eyes": "eye", "ears": "ear", "lips": "lip", "teeth": "tooth",
    "feces": "feces", "nares": "nares", "caries": "caries",
}


def body_region(site, model_region=None):
    """The region the reviewed table gives the site, else the model's, else the keywords'."""
    site = _normalize(site)
    by_keyword = (region for region, pattern in KEYWORDS if re.search(pattern, site))
    return _table().get(site) or model_region or next(by_keyword, None)


@functools.cache
def _table():
    text = resources.files(__package__).joinpath("body_region_map.json").read_text(encoding="utf-8")
    return {_normalize(entry["label"]): entry["region"] for entry in json.loads(text).values()}


def _normalize(site):
    """Lower case, American spelling, singular words, no punctuation around it."""
    site = " ".join(site.lower().split()).strip(" .,;:!?\"'()[]{}*-_/|")
    site = site.replace("faec", "fec").replace("oesophag", "esophag")
    return re.sub("[a-z]+", lambda word: _singular(word.group()), site)


def _singular(word):
    if word in IRREGULAR:
        return IRREGULAR[word]
    if len(word) < 5 or not word.endswith("s") or word.endswith(("ss", "us", "is", "as", "os")):
        return word
    if word.endswith("ies"):
        return word[:-3] + "y"
    if word.endswith(("sses", "uses", "ches", "shes", "xes")):
        return word[:-2]
    return word[:-1]
