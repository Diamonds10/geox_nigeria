"""Download African clinker and cement export flows from UN Comtrade.

The public API is queried in small batches for HS 252310 (cement clinker) and
HS 252329 (other Portland cement) for 2022--2024. Exporter-reported flows and
importer-reported mirror flows are retained separately. The downstream
reconciliation (plot_chapter2_africa_trade.py) prefers the importer's record for
each route and product and uses the exporter's record only where the mirror
record is absent, so each flow is counted once.

Responses are cached under ``.cache/comtrade_cement_trade``. An interrupted
run therefore resumes from the last successful request.

Writes ``parameters/chapter2/africa_context/comtrade_cement_trade_raw.csv``.
Net weight is converted from kilograms to metric tonnes.
"""

from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "parameters" / "chapter2" / "africa_context"
OUT = DATA / "comtrade_cement_trade_raw.csv"
CACHE = ROOT / ".cache" / "comtrade_cement_trade"
API = "https://comtradeapi.un.org/public/v1/preview/C/A/HS"
REF = "https://comtradeapi.un.org/files/v1/app/reference"
COMMODITIES = {"252310": "clinker", "252329": "grey cement"}
YEARS = (2022, 2023, 2024)
BATCH_SIZE = 3

# ISO3 codes of the 54 African sovereign states.
AFRICA_ISO3 = {
    "DZA", "AGO", "BEN", "BWA", "BFA", "BDI", "CPV", "CMR", "CAF", "TCD", "COM", "COG",
    "COD", "CIV", "DJI", "EGY", "GNQ", "ERI", "SWZ", "ETH", "GAB", "GMB", "GHA", "GIN",
    "GNB", "KEN", "LSO", "LBR", "LBY", "MDG", "MWI", "MLI", "MRT", "MUS", "MAR", "MOZ",
    "NAM", "NER", "NGA", "RWA", "STP", "SEN", "SYC", "SLE", "SOM", "ZAF", "SSD", "SDN",
    "TZA", "TGO", "TUN", "UGA", "ZMB", "ZWE",
}


def query_url(base: str, **params: object) -> str:
    return f"{base}?{urllib.parse.urlencode(params, safe=',')}"


def get_json(url: str, cache_name: str) -> dict:
    CACHE.mkdir(parents=True, exist_ok=True)
    cached = CACHE / f"{cache_name}.json"
    if cached.exists():
        return json.loads(cached.read_text())

    error: Exception | None = None
    for attempt in range(8):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "GeoX academic research"})
            with urllib.request.urlopen(request, timeout=120) as response:
                payload = json.load(response)
            if payload.get("error"):
                raise RuntimeError(payload["error"])
            cached.write_text(json.dumps(payload))
            return payload
        except Exception as exc:  # rate limit or transient network failure
            error = exc
            time.sleep(min(60, 5 * (attempt + 1)))
    raise RuntimeError(f"Failed after retries: {url}") from error


def chunks(values: list[int], size: int):
    for start in range(0, len(values), size):
        yield values[start:start + size]


def reference_tables() -> tuple[pd.DataFrame, pd.DataFrame]:
    reporters = pd.DataFrame(get_json(f"{REF}/Reporters.json", "reference_reporters")["results"])
    partners = pd.DataFrame(get_json(f"{REF}/partnerAreas.json", "reference_partners")["results"])
    return reporters, partners


def append_rows(rows: list[dict], payload: dict, basis: str, iso_of: dict, name_of: dict) -> None:
    if payload.get("count", 0) != len(payload.get("data") or []):
        raise ValueError(f"Truncated Comtrade response: count={payload.get('count')}, "
                         f"rows={len(payload.get('data') or [])}")
    for record in payload.get("data") or []:
        if record["partnerCode"] == 0 or record["reporterCode"] == 0:
            continue
        exporter = record["reporterCode"] if basis == "exporter_reported" else record["partnerCode"]
        importer = record["partnerCode"] if basis == "exporter_reported" else record["reporterCode"]
        rows.append({
            "year": int(record["period"]),
            "basis": basis,
            "commodity": COMMODITIES[record["cmdCode"]],
            "hs_code": record["cmdCode"],
            "exporter_iso3": iso_of.get(exporter),
            "exporter": name_of.get(exporter),
            "importer_iso3": iso_of.get(importer),
            "importer": name_of.get(importer),
            "net_weight_t": (record.get("netWgt") or 0) / 1000,
            "trade_value_usd": record.get("primaryValue"),
            "weight_estimated_by_comtrade": record.get("isNetWgtEstimated"),
        })


def main() -> None:
    reporters, partners = reference_tables()
    iso_of = dict(zip(partners.PartnerCode, partners.PartnerCodeIsoAlpha3))
    name_of = dict(zip(partners.PartnerCode, partners.PartnerDesc))
    african = reporters[reporters.reporterCodeIsoAlpha3.isin(AFRICA_ISO3) & ~reporters.isGroup]
    codes = sorted(set(african.reporterCode.astype(int)))
    missing = AFRICA_ISO3 - set(african.reporterCodeIsoAlpha3)
    if missing:
        raise ValueError(f"No Comtrade reporter code for {sorted(missing)}")

    rows: list[dict] = []
    cmd = ",".join(COMMODITIES)
    batches = list(chunks(codes, BATCH_SIZE))
    for year in YEARS:
        for batch_number, batch in enumerate(batches, start=1):
            joined = ",".join(map(str, batch))
            exp_url = query_url(API, reporterCode=joined, period=year, cmdCode=cmd, flowCode="X")
            mir_url = query_url(API, partnerCode=joined, period=year, cmdCode=cmd, flowCode="M")
            exp = get_json(exp_url, f"{year}_exporters_{joined}")
            mir = get_json(mir_url, f"{year}_partners_{joined}")
            append_rows(rows, exp, "exporter_reported", iso_of, name_of)
            append_rows(rows, mir, "importer_reported", iso_of, name_of)
            print(f"{year}: batch {batch_number}/{len(batches)}, {len(rows)} rows", flush=True)
            time.sleep(1.2)

    out = pd.DataFrame(rows).drop_duplicates()
    if out.empty:
        raise ValueError("UN Comtrade returned no bilateral trade records")
    DATA.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT, index=False)
    print(f"Saved {len(out)} rows to {OUT}")


if __name__ == "__main__":
    main()
