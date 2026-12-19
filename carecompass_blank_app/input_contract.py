"""Bundle the verified preprocessing rules and fitted centroids for the server."""

from hashlib import sha256
import json
from math import isfinite
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PACKAGE = ROOT / "diabities model"
CONTRACT = ROOT / "input_contract.json"


def _read_checked(filename, digest):
    raw = (PACKAGE / filename).read_bytes()
    if sha256(raw).hexdigest() != digest:
        raise ValueError(f"Unexpected checksum for {filename}")
    return json.loads(raw)


def extract_contract():
    index = json.loads((PACKAGE / "models.json").read_text())
    if index["model_type"] != "KMeans" or index["distance_metric"] != "euclidean":
        raise ValueError("Unsupported specialist model format")
    book = _read_checked(index["codebook"], index["source_codebook_sha256"])
    specs = {}
    for entry in index["models"]:
        model = _read_checked(entry["file"], entry["sha256"])
        code = entry["specialist"]
        if (code in specs or model["specialist"] != code or
                model["model_type"] != index["model_type"] or
                model["model_version"] != entry["model_version"] or
                model["codebook_version"] != book["codebook_version"] or
                model["source_codebook_sha256"] != index["source_codebook_sha256"] or
                model["input_fields"] != book["specialists"][code]["input_fields"] or
                not model["feature_order"] or
                len(model["feature_order"]) != len(model["scaling_multipliers"]) or
                not all(isfinite(x) for x in model["scaling_multipliers"])):
            raise ValueError(f"Inconsistent input specification for {code}")
        centers = model["centroids_scaled"]
        if (not centers or len(centers) != entry["k"] or model["k"] != entry["k"] or
                model["cluster_id_offset"] != 1 or
                any(len(row) != len(model["feature_order"]) or not all(map(isfinite, row))
                    for row in centers)):
            raise ValueError(f"Invalid fitted centroids for {code}")
        specs[code] = {key: model[key] for key in (
            "input_fields", "encoding_fields", "feature_order", "scaling_multipliers",
            "centroids_scaled", "cluster_id_offset", "model_version",
        )}
        specs[code]["name"] = entry["name"]
    if set(specs) != set(book["specialists"]):
        raise ValueError("Incomplete specialist input specifications")
    return {"version": book["codebook_version"], "fields": book["fields"], "specialists": specs}


def load_contract():
    # The Docker build exports a separate specification. Local checkouts use the source files.
    return json.loads(CONTRACT.read_text()) if CONTRACT.exists() else extract_contract()


if __name__ == "__main__":
    CONTRACT.write_text(json.dumps(extract_contract()))
