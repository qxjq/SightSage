#!/usr/bin/env python3
"""按城市抓取高德景区 POI，生成/合并 SightSage 景区知识库 chunk。

依赖：Python 标准库（无需额外安装）。
用法：
    python tools/crawl_amap_attractions.py --cities 桂林,阳朔,杭州 --pages 2
    python tools/crawl_amap_attractions.py --cities 桂林 --merge
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
INDEX_PATH = PROJECT_ROOT / "backend" / "data" / "agent" / "scenic_index.json"
DEFAULT_CITIES = [
    "北京", "上海", "广州", "深圳", "成都", "杭州", "西安", "重庆",
    "南京", "武汉", "苏州", "桂林", "阳朔", "张家界", "黄山",
    "厦门", "青岛", "大理", "丽江", "三亚",
]
TYPES = "110000|110100|140100"


def read_property(name: str, default: str = "") -> str:
    path = PROJECT_ROOT / "local.properties"
    if not path.exists():
        return default
    for raw in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        if key.strip() == name:
            return value.strip().replace("\\:", ":").replace("\\=", "=")
    return default


def fetch_city(city: str, key: str, pages: int, delay: float = 0.25) -> list[dict]:
    results: list[dict] = []
    for page in range(1, max(1, pages) + 1):
        params = {
            "key": key,
            "types": TYPES,
            "city": city,
            "citylimit": "true",
            "offset": "25",
            "page": str(page),
            "extensions": "all",
        }
        url = "https://restapi.amap.com/v3/place/text?" + urllib.parse.urlencode(params)
        request = urllib.request.Request(url, headers={"User-Agent": "SightSage-Crawler/1.0"})
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                data = json.loads(response.read().decode("utf-8", errors="replace"))
        except Exception as exc:
            print(f"[WARN] {city} page {page}: {exc}")
            break
        if str(data.get("status")) != "1" or str(data.get("infocode")) != "10000":
            print(f"[WARN] {city} page {page}: {data.get('info')} ({data.get('infocode')})")
            break
        pois = data.get("pois") or []
        if not pois:
            break
        results.extend(item for item in pois if isinstance(item, dict))
        time.sleep(delay)
    return results


def parse_location(value: str) -> tuple[float | None, float | None]:
    try:
        lng, lat = str(value or "").split(",", 1)
        return float(lat), float(lng)
    except (TypeError, ValueError):
        return None, None


def to_chunk(poi: dict, city: str, index: int) -> dict | None:
    name = str(poi.get("name") or "").strip()
    if not name:
        return None
    lat, lng = parse_location(str(poi.get("location") or ""))
    if lat is None or lng is None:
        return None
    attraction_type = str(poi.get("type") or "景点").strip()
    address = str(poi.get("address") or "").strip()
    city_name = str(poi.get("cityname") or city).strip()
    district = str(poi.get("adname") or "").strip()
    text = f"景点名称：{name}\n景点类型：{attraction_type}\n城市：{city_name}\n地址：{address or district}"
    chunk_id = hashlib.md5(f"{name}|{city_name}|{lat:.6f}|{lng:.6f}".encode("utf-8")).hexdigest()
    return {
        "id": chunk_id,
        "text": text,
        "metadata": {
            "chunk_id": chunk_id,
            "source": "amap_place_search",
            "attraction_name": name,
            "attraction_type": attraction_type,
            "chunk_index": index,
            "content_hash": hashlib.md5(text.encode("utf-8")).hexdigest(),
            "address": address,
            "city": city_name,
            "district": district,
            "source_excel": "",
            "latitude": lat,
            "longitude": lng,
        },
    }


def load_index() -> dict:
    if not INDEX_PATH.exists():
        return {
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "source_file": "amap_place_search",
            "collection_name": "sight_sage_scenic_spots",
            "chunk_size": 400,
            "chunk_overlap": 80,
            "chunks": [],
            "updated_at": datetime.now().isoformat(timespec="seconds"),
        }
    return json.loads(INDEX_PATH.read_text(encoding="utf-8"))


def merge_chunks(new_chunks: list[dict]) -> tuple[int, int]:
    index = load_index()
    existing = index.setdefault("chunks", [])
    existing_keys = {
        (
            str((chunk.get("metadata") or {}).get("attraction_name") or "").strip(),
            str((chunk.get("metadata") or {}).get("city") or "").strip(),
        )
        for chunk in existing
    }
    added = 0
    skipped = 0
    for chunk in new_chunks:
        metadata = chunk.get("metadata") or {}
        key = (
            str(metadata.get("attraction_name") or "").strip(),
            str(metadata.get("city") or "").strip(),
        )
        if key in existing_keys:
            skipped += 1
            continue
        existing.append(chunk)
        existing_keys.add(key)
        added += 1
    if added:
        backup = INDEX_PATH.with_name("scenic_index.before_amap_merge.json")
        backup.write_text(INDEX_PATH.read_text(encoding="utf-8"), encoding="utf-8")
        index["updated_at"] = datetime.now().isoformat(timespec="seconds")
        INDEX_PATH.write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
    return added, skipped


def main() -> int:
    parser = argparse.ArgumentParser(description="抓取高德景区 POI 并生成 SightSage 景点知识库")
    parser.add_argument("--cities", default=",".join(DEFAULT_CITIES), help="逗号分隔城市列表")
    parser.add_argument("--pages", type=int, default=2, help="每个城市抓取页数（每页最多 25 条）")
    parser.add_argument("--output", default=str(PROJECT_ROOT / "backend" / "data" / "agent" / "national_attractions_candidates.json"))
    parser.add_argument("--merge", action="store_true", help="合并到 scenic_index.json（自动备份）")
    parser.add_argument("--delay", type=float, default=0.25, help="请求间隔秒数")
    args = parser.parse_args()

    key = read_property("AMAP_WEB_KEY")
    if not key:
        print("ERROR: local.properties 中未找到 AMAP_WEB_KEY")
        return 2

    cities = [city.strip() for city in args.cities.split(",") if city.strip()]
    chunks: list[dict] = []
    for city in cities:
        pois = fetch_city(city, key, args.pages, args.delay)
        for item in pois:
            chunk = to_chunk(item, city, len(chunks))
            if chunk:
                chunks.append(chunk)
        print(f"[OK] {city}: {len(pois)} POI, 累计 chunks={len(chunks)}")

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({"cities": cities, "chunks": chunks}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] 候选数据已写入 {output}")

    if args.merge:
        added, skipped = merge_chunks(chunks)
        print(f"[OK] 合并完成：新增 {added}，跳过重复 {skipped}")
    else:
        print("提示：未加 --merge，仅生成候选文件；确认数据后再合并知识库。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())