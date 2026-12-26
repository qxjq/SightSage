from __future__ import annotations

import argparse
import hashlib
import json
import math
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INDEX = ROOT / "backend" / "data" / "agent" / "scenic_index.json"
DEFAULT_EMBEDDINGS = ROOT / "backend" / "data" / "agent" / "bge-small-zh-v1.5.embeddings.npz"


COLUMN_MAP = {
    "景区名": "attraction_name",
    "经度": "longitude",
    "纬度": "latitude",
    "地址": "address",
    "城市": "city",
    "区县": "district",
    "景区类型": "attraction_type",
    "设施类型/标签": "themes",
}


def clean_value(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    if pd.isna(value):
        return ""
    if isinstance(value, str):
        return value.strip()
    return value


def clean_float(value: Any) -> float | None:
    value = clean_value(value)
    if value in ("", None):
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(parsed):
        return None
    return parsed


def clean_themes(value: Any) -> list[str]:
    raw = str(clean_value(value) or "").strip()
    if not raw:
        return []
    pieces = []
    for token in raw.replace("，", ",").replace("、", ",").replace("/", ",").split(","):
        clean = token.strip()
        if clean and clean not in pieces:
            pieces.append(clean)
    return pieces


def row_to_record(row: dict[str, Any]) -> dict[str, Any]:
    record: dict[str, Any] = {}
    for source_key, target_key in COLUMN_MAP.items():
        record[target_key] = clean_value(row.get(source_key))
    record["latitude"] = clean_float(row.get("纬度"))
    record["longitude"] = clean_float(row.get("经度"))
    record["themes"] = clean_themes(row.get("设施类型/标签"))
    record["attraction_name"] = str(record.get("attraction_name") or "").strip()
    record["attraction_type"] = str(record.get("attraction_type") or "景区").strip() or "景区"
    return record


def stable_id(text: str, metadata: dict[str, Any]) -> str:
    raw = json.dumps({"text": text, "metadata": metadata}, ensure_ascii=False, sort_keys=True)
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


def content_hash(record: dict[str, Any]) -> str:
    raw = json.dumps(record, ensure_ascii=False, sort_keys=True)
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


def build_text(record: dict[str, Any]) -> str:
    parts = [
        f"景点名称：{record['attraction_name']}",
        f"景点类型：{record.get('attraction_type') or '景区'}",
    ]
    if record.get("city") or record.get("district"):
        parts.append(f"所在区域：{record.get('city') or ''}{record.get('district') or ''}")
    if record.get("address"):
        parts.append(f"地址：{record['address']}")
    if record.get("themes"):
        parts.append(f"标签：{'、'.join(record['themes'])}")
    if record.get("latitude") is not None and record.get("longitude") is not None:
        parts.append(f"坐标：{record['latitude']:.6f},{record['longitude']:.6f}")
    return "\n".join(parts)


def metadata_from_record(record: dict[str, Any], *, source_file: str, chunk_index: int) -> dict[str, Any]:
    metadata = {
        "source": source_file,
        "attraction_name": record["attraction_name"],
        "attraction_type": record.get("attraction_type") or "景区",
        "address": record.get("address") or "",
        "city": record.get("city") or "",
        "district": record.get("district") or "",
        "themes": record.get("themes") or [],
        "chunk_index": chunk_index,
        "content_hash": content_hash(record),
    }
    if record.get("latitude") is not None:
        metadata["latitude"] = record["latitude"]
    if record.get("longitude") is not None:
        metadata["longitude"] = record["longitude"]
    return metadata


def merge_index(excel_path: Path, index_path: Path) -> dict[str, int]:
    payload = json.loads(index_path.read_text(encoding="utf-8")) if index_path.exists() else {"chunks": []}
    chunks = list(payload.get("chunks") or [])
    source_file = str(excel_path.name)

    df = pd.read_excel(excel_path)
    records = [row_to_record(row) for row in df.to_dict(orient="records")]
    records = [record for record in records if record.get("attraction_name")]

    by_name: dict[str, list[dict[str, Any]]] = {}
    for chunk in chunks:
        metadata = chunk.get("metadata") if isinstance(chunk.get("metadata"), dict) else {}
        name = str(metadata.get("attraction_name") or "").strip()
        if name:
            by_name.setdefault(name, []).append(chunk)

    updated_names = 0
    added_names = 0
    coordinate_count = 0
    for record in records:
        name = record["attraction_name"]
        if record.get("latitude") is not None and record.get("longitude") is not None:
            coordinate_count += 1
        existing = by_name.get(name) or []
        if existing:
            updated_names += 1
            for chunk in existing:
                metadata = chunk.setdefault("metadata", {})
                for key in ("address", "city", "district", "attraction_type", "themes"):
                    value = record.get(key)
                    if value not in ("", [], None):
                        metadata[key] = value
                if record.get("latitude") is not None:
                    metadata["latitude"] = record["latitude"]
                if record.get("longitude") is not None:
                    metadata["longitude"] = record["longitude"]
                metadata["source_excel"] = source_file
            continue

        metadata = metadata_from_record(record, source_file=source_file, chunk_index=0)
        text = build_text(record)
        chunk_id = stable_id(text, metadata)
        metadata["chunk_id"] = chunk_id
        chunks.append({"id": chunk_id, "text": text, "metadata": metadata})
        added_names += 1

    payload["chunks"] = chunks
    payload["source_file"] = f"{payload.get('source_file', '')}; {source_file}".strip("; ")
    payload["updated_at"] = datetime.now().isoformat(timespec="seconds")
    index_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "excel_rows": len(records),
        "updated_names": updated_names,
        "added_names": added_names,
        "coordinate_rows": coordinate_count,
        "total_chunks": len(chunks),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("excel", type=Path)
    parser.add_argument("--index", type=Path, default=DEFAULT_INDEX)
    parser.add_argument("--invalidate-embeddings", action="store_true")
    args = parser.parse_args()

    stats = merge_index(args.excel, args.index)
    if args.invalidate_embeddings and DEFAULT_EMBEDDINGS.exists():
        DEFAULT_EMBEDDINGS.unlink()
        stats["embeddings_invalidated"] = 1
    else:
        stats["embeddings_invalidated"] = 0
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
