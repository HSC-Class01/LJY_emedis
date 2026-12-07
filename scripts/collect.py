from __future__ import annotations

import csv
import datetime as dt
import json
import os
import pathlib
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW_API = ROOT / "data" / "raw" / "api"
RAW_NEDIS = ROOT / "data" / "raw" / "nedis"
OUT = ROOT / "data" / "processed" / "dashboard.json"
API_ROOT = "https://apis.data.go.kr/B552657/ErmctInfoInqireService"
API_OPERATIONS = {
    "기관 목록": "getEgytListInfoInqire",
    "응급실 실시간 가용병상": "getEmrrmRltmUsefulSckbdInfoInqire",
}


def local_tag(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def parse_items(xml_bytes: bytes) -> tuple[list[dict], dict]:
    root = ET.fromstring(xml_bytes)
    header = root.find(".//header")
    result = {}
    if header is not None:
        result = {local_tag(e.tag): (e.text or "").strip() for e in header.iter() if len(e) == 0}
    items = []
    for item in root.findall(".//item"):
        record = {}
        for child in item:
            if len(child) == 0:
                record[local_tag(child.tag)] = (child.text or "").strip()
        if record:
            items.append(record)
    return items, result


def api_get(operation: str, service_key: str) -> tuple[list[dict], bytes, dict]:
    query = urllib.parse.urlencode({
        "serviceKey": service_key,
        "pageNo": 1,
        "numOfRows": 1000,
    })
    url = f"{API_ROOT}/{operation}?{query}"
    req = urllib.request.Request(url, headers={"User-Agent": "LJY-emedis-dashboard/1.0"})
    with urllib.request.urlopen(req, timeout=45) as response:
        body = response.read()
    items, header = parse_items(body)
    if header.get("resultCode") not in (None, "", "00"):
        raise RuntimeError(f"{operation}: {header.get('resultCode')} {header.get('resultMsg', '')}")
    return items, body, header


def first(record: dict, *keys: str) -> str:
    for key in keys:
        value = record.get(key)
        if value:
            return str(value).strip()
    return ""


def infer_region(address: str) -> str:
    parts = address.strip().split()
    if not parts:
        return "지역 미상"
    first_part = parts[0]
    aliases = {
        "서울": "서울특별시", "부산": "부산광역시", "대구": "대구광역시",
        "인천": "인천광역시", "광주": "광주광역시", "대전": "대전광역시",
        "울산": "울산광역시", "세종": "세종특별자치시", "경기": "경기도",
        "강원": "강원특별자치도", "충북": "충청북도", "충남": "충청남도",
        "전북": "전북특별자치도", "전남": "전라남도", "경북": "경상북도",
        "경남": "경상남도", "제주": "제주특별자치도",
    }
    return aliases.get(first_part.replace("특별자치시", ""), first_part)


def load_nedis() -> list[dict]:
    output = []
    for path in sorted(RAW_NEDIS.glob("*.csv")):
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            for raw in reader:
                row = {str(k or "").strip().lower(): str(v or "").strip() for k, v in raw.items()}
                year = row.get("year") or row.get("연도") or row.get("기준연도")
                category = row.get("category") or row.get("분야") or "응급실 이용"
                indicator = row.get("indicator") or row.get("지표") or row.get("통계항목")
                region = row.get("region") or row.get("지역") or row.get("시도") or "전국"
                value = row.get("value") or row.get("값") or row.get("수치")
                unit = row.get("unit") or row.get("단위") or ""
                source = row.get("source") or row.get("출처") or "응급의료통계포털"
                if not (year and indicator and value):
                    continue
                try:
                    clean_value = float(value.replace(",", "").replace("%", "").strip())
                    clean_year = int(float(year))
                except ValueError:
                    continue
                output.append({
                    "year": clean_year, "category": category, "indicator": indicator,
                    "region": region, "value": clean_value, "unit": unit,
                    "source": source, "file": path.name,
                })
    return output


def normalize_facilities(records: list[dict]) -> list[dict]:
    result = []
    for r in records:
        address = first(r, "dutyAddr", "address", "dutyaddress")
        result.append({
            "id": first(r, "hpid", "HPID"),
            "name": first(r, "dutyName", "name", "dutyname") or "기관명 미상",
            "type": first(r, "dutyEmclsName", "dutyEmcls", "type") or "유형 미상",
            "region": infer_region(address),
            "address": address,
            "phone": first(r, "dutyTel1", "dutyTel3", "phone"),
            "latitude": first(r, "wgs84Lat", "latitude"),
            "longitude": first(r, "wgs84Lon", "longitude"),
            "raw": r,
        })
    return result


def main() -> int:
    today = dt.datetime.now(dt.timezone.utc).astimezone().isoformat(timespec="seconds")
    RAW_API.mkdir(parents=True, exist_ok=True)
    RAW_NEDIS.mkdir(parents=True, exist_ok=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    source_notes = [
        {"name": "응급의료통계포털 · NEDIS", "note": "공개 통계표 CSV를 data/raw/nedis/에 저장해 연도별·지역별로 정리합니다."},
        {"name": "국립중앙의료원 응급의료 OpenAPI", "note": "서비스 키가 설정되면 기관 목록과 응급실 가용병상 조회를 요청합니다."},
    ]
    api_results: dict[str, list[dict]] = {}
    api_status = {}
    service_key = os.environ.get("DATA_GO_KR_SERVICE_KEY", "").strip()
    if service_key:
        for label, operation in API_OPERATIONS.items():
            try:
                items, body, header = api_get(operation, service_key)
                api_results[label] = items
                api_status[label] = {"ok": True, "records": len(items), "resultCode": header.get("resultCode", "")}
                (RAW_API / f"{dt.datetime.now(dt.timezone.utc):%Y-%m-%d}_{operation}.xml").write_bytes(body)
            except Exception as exc:  # preserve a failed source status while allowing other feeds to process
                api_status[label] = {"ok": False, "error": str(exc)}
                print(f"[WARN] {label} 조회 실패: {exc}", file=sys.stderr)
    else:
        api_status["OpenAPI"] = {"ok": False, "error": "DATA_GO_KR_SERVICE_KEY Secret 미등록"}
        print("[INFO] API 키 미설정: NEDIS CSV 자료만 처리합니다.")

    facilities = normalize_facilities(api_results.get("기관 목록", []))
    beds = api_results.get("응급실 실시간 가용병상", [])
    nedis = load_nedis()
    payload = {
        "generated_at": today,
        "stats": {"nedis_rows": len(nedis), "facility_count": len(facilities), "bed_snapshot_rows": len(beds)},
        "nedis": nedis,
        "facilities": facilities,
        "beds": beds,
        "api_status": api_status,
        "sources": source_notes,
        "notes": [
            "NEDIS 집계는 포털에서 내려받은 공개 통계표를 사용합니다. 해당 포털의 비공개 조회나 개인별 응급진료기록은 수집하지 않습니다.",
            "실시간 가용병상·기관 정보는 수집 시점의 스냅샷이며 실제 수용 여부를 보장하지 않습니다.",
        ],
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Processed {len(nedis)} NEDIS rows, {len(facilities)} facilities, {len(beds)} bed records.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
