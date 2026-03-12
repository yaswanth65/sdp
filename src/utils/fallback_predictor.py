import csv
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def _load_edge_lookup():
    relation_map = {}
    csv_path = Path("notebooks/drug_drug_edges.csv")

    if not csv_path.exists():
        return relation_map

    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            relation = row.get("relation")
            drug_1 = row.get("drug_1")
            drug_2 = row.get("drug_2")
            if not relation or drug_1 is None or drug_2 is None:
                continue

            pair = tuple(sorted((int(drug_1), int(drug_2))))
            relation_map.setdefault(relation, set()).add(pair)

    return relation_map


def get_available_relations():
    return sorted(_load_edge_lookup().keys())


def predict_from_edge_lookup(drug1_id, drug2_id, relation):
    relation_map = _load_edge_lookup()
    pair = tuple(sorted((int(drug1_id), int(drug2_id))))
    is_known = pair in relation_map.get(relation, set())

    return {
        "score": 1.0 if is_known else 0.0,
        "source": "fallback-edge-lookup",
        "is_known_interaction": is_known,
        "warning": "KGNN model is still initializing. This result comes from the bundled interaction edge list instead of the trained model.",
    }