"""Extract only the saved preprocessing rules for the application image."""

from hashlib import sha256
import json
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
    book = _read_checked(index["codebook"], index["source_codebook_sha256"])
    specs = {}
    for entry in index["models"]:
        model = _read_checked(entry["file"], entry["sha256"])
        code = entry["specialist"]
        if (model["specialist"] != code or
                model["source_codebook_sha256"] != index["source_codebook_sha256"] or
                len(model["feature_order"]) != len(model["scaling_multipliers"])):
            raise ValueError(f"Inconsistent input specification for {code}")
        specs[code] = {key: model[key] for key in (
            "input_fields", "encoding_fields", "feature_order", "scaling_multipliers",
        )}
    if set(specs) != set(book["specialists"]):
        raise ValueError("Incomplete specialist input specifications")
    return {"version": book["codebook_version"], "fields": book["fields"], "specialists": specs}


def load_contract():
    # The Docker build exports a separate specification. Local checkouts use the source files.
    return json.loads(CONTRACT.read_text()) if CONTRACT.exists() else extract_contract()


if __name__ == "__main__":
    CONTRACT.write_text(json.dumps(extract_contract()))
