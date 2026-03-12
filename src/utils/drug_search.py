import csv
import gzip
import json
import re
from pathlib import Path

from remotezip import RemoteZip


_CACHE_SIGNATURE = None
_CACHE_RECORDS = []
_CACHE_BY_ID = {}

REMOTE_BIOKG_ZIP_URL = "http://snap.stanford.edu/ogb/data/linkproppred/biokg.zip"
REMOTE_MAPPING_MEMBERS = [
    "biokg/mapping/function_entidx2name.csv.gz",
    "biokg/mapping/sideeffect_entidx2name.csv.gz",
    "biokg/mapping/protein_entidx2name.csv.gz",
    "biokg/mapping/disease_entidx2name.csv.gz",
    "biokg/mapping/drug_entidx2name.csv.gz",
]


def _is_missing(value):
    if value is None:
        return True
    if isinstance(value, float) and value != value:
        return True
    return str(value).strip() == ""


def normalize_drug_name(value):
    cleaned = re.sub(r"[^a-z0-9]+", " ", (value or "").lower())
    return " ".join(cleaned.split())


def _resolve_mapping_path():
    candidates = [
        Path("dataset/biokg/mapping/drug_entidx2name.csv.gz"),
        Path("dataset/biokg/ogbl_biokg/mapping/drug_entidx2name.csv.gz"),
        Path("dataset/ogbl_biokg/mapping/drug_entidx2name.csv.gz"),
    ]

    for candidate in candidates:
        if candidate.exists():
            return candidate

    return None


def _ensure_remote_mapping_files():
    local_mapping_dir = Path("dataset/biokg/mapping")
    expected_drug_mapping = local_mapping_dir / "drug_entidx2name.csv.gz"

    if expected_drug_mapping.exists():
        return

    local_mapping_dir.mkdir(parents=True, exist_ok=True)

    with RemoteZip(REMOTE_BIOKG_ZIP_URL) as archive:
        for member_name in REMOTE_MAPPING_MEMBERS:
            target = local_mapping_dir / Path(member_name).name
            if target.exists():
                continue

            with archive.open(member_name) as source, target.open("wb") as destination:
                destination.write(source.read())


def _load_drugbank_metadata():
    drugbank_json = Path("backend/drugbank_data/drugbank_slim.json")
    if not drugbank_json.exists():
        return {}, {}

    with drugbank_json.open("r", encoding="utf-8") as handle:
        data = json.load(handle)

    by_pubchem = {}
    by_name = {}
    for entry in data:
        pubchem = entry.get("pubchem")
        if pubchem:
            by_pubchem[str(pubchem)] = entry

        name = entry.get("name")
        if name:
            by_name.setdefault(normalize_drug_name(name), []).append(entry)

    return by_pubchem, by_name


def _get_signature():
    mapping_path = _resolve_mapping_path()
    drugbank_json = Path("backend/drugbank_data/drugbank_slim.json")

    return (
        str(mapping_path) if mapping_path else None,
        mapping_path.stat().st_mtime if mapping_path else None,
        drugbank_json.stat().st_mtime if drugbank_json.exists() else None,
    )


def _record_from_mapping_row(drug_id, raw_name, drugbank_by_pubchem, drugbank_by_name):
    display_name = raw_name
    description = None
    drugbank_id = None
    search_terms = {raw_name, str(drug_id)}

    if raw_name.startswith("CID"):
        cid = raw_name.replace("CID", "").lstrip("0")
        entry = drugbank_by_pubchem.get(cid)
    else:
        normalized = normalize_drug_name(raw_name)
        matches = drugbank_by_name.get(normalized, [])
        entry = matches[0] if matches else None

    if entry:
        display_name = entry.get("name") or raw_name
        description = entry.get("description")
        drugbank_id = entry.get("drugbank_id")
        search_terms.add(display_name)
        if drugbank_id:
            search_terms.add(drugbank_id)

    return {
        "id": int(drug_id),
        "label": display_name,
        "raw_name": raw_name,
        "drugbank_id": drugbank_id,
        "description": description,
        "search_terms": sorted({term for term in search_terms if term}),
    }


def _build_index():
    global _CACHE_SIGNATURE, _CACHE_RECORDS, _CACHE_BY_ID

    signature = _get_signature()
    if signature == _CACHE_SIGNATURE:
        return _CACHE_RECORDS, _CACHE_BY_ID

    if signature[0] is None:
        try:
            _ensure_remote_mapping_files()
        except Exception:
            pass
        signature = _get_signature()

    mapping_path = _resolve_mapping_path()
    if mapping_path is None:
        _CACHE_SIGNATURE = signature
        _CACHE_RECORDS = []
        _CACHE_BY_ID = {}
        return _CACHE_RECORDS, _CACHE_BY_ID

    drugbank_by_pubchem, drugbank_by_name = _load_drugbank_metadata()
    records = []
    by_id = {}

    with gzip.open(mapping_path, "rt", encoding="utf-8") as handle:
        reader = csv.reader(handle)
        next(reader, None)
        for row in reader:
            if len(row) < 2:
                continue

            drug_id = int(row[0])
            raw_name = row[1]
            record = _record_from_mapping_row(drug_id, raw_name, drugbank_by_pubchem, drugbank_by_name)
            records.append(record)
            by_id[drug_id] = record

    _CACHE_SIGNATURE = signature
    _CACHE_RECORDS = records
    _CACHE_BY_ID = by_id
    return records, by_id


def has_search_index():
    records, _ = _build_index()
    return bool(records)


def get_drug_name_by_id(drug_id):
    _, by_id = _build_index()
    record = by_id.get(int(drug_id))
    if not record:
        return None
    return record["label"]


def search_drugs(query, limit=10):
    records, _ = _build_index()
    normalized_query = normalize_drug_name(query)

    if not normalized_query:
        return []

    scored = []
    for record in records:
        normalized_terms = [normalize_drug_name(term) for term in record["search_terms"]]
        exact_match = any(term == normalized_query for term in normalized_terms)
        prefix_match = any(term.startswith(normalized_query) for term in normalized_terms)
        contains_match = any(normalized_query in term for term in normalized_terms)

        if not (exact_match or prefix_match or contains_match):
            continue

        score = 0
        if exact_match:
            score += 100
        if prefix_match:
            score += 50
        if contains_match:
            score += 10

        label = record["label"]
        if normalize_drug_name(label) == normalized_query:
            score += 25

        scored.append((score, label, record))

    scored.sort(key=lambda item: (-item[0], item[1].lower(), item[2]["id"]))

    results = []
    for _, _, record in scored[:limit]:
        results.append({
            "id": record["id"],
            "label": record["label"],
            "raw_name": record["raw_name"],
            "drugbank_id": record["drugbank_id"],
        })

    return results


def resolve_drug_identifier(drug_id=None, drug_name=None):
    if not _is_missing(drug_id):
        return int(drug_id)

    if _is_missing(drug_name):
        raise ValueError("Missing drug identifier.")

    stripped = str(drug_name).strip()

    if stripped.isdigit():
        return int(stripped)

    matches = search_drugs(stripped, limit=5)
    if not matches:
        raise ValueError(f"Could not resolve drug name: {drug_name}")

    normalized_query = normalize_drug_name(stripped)
    exact_matches = [item for item in matches if normalize_drug_name(item["label"]) == normalized_query]
    chosen = exact_matches[0] if exact_matches else matches[0]
    return int(chosen["id"])