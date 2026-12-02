# Africa cement context data

Inputs and built tables for Figure 1 (`analysis/plot_chapter2_africa_context.py`)
and its trade companion (`analysis/plot_chapter2_africa_trade.py`).

## Sources

- `africa_cement_2024.csv`: source register for all 54 African sovereign
  states, with the 2024 USGS hydraulic-cement value or an explicit
  `not reported` status. U.S. Geological Survey, *2024 Minerals Yearbook,
  Volume III*, DOI `10.5066/P1KEQASH`.
- `Plant-level data - Global Cement and Concrete Tracker - July 2026 - Standard Copy V1.xlsx`:
  Global Energy Monitor, Global Cement and Concrete Tracker, July 2026 (V1)
  release, CC BY 4.0 (attribution required). Plant-level capacity, owner and
  parent. Plant-level production is reported for only 5 operating African
  plants, so company comparisons use capacity.
- `comtrade_cement_trade_raw.csv`: UN Comtrade, HS 252310 (clinker) and
  252329 (other Portland cement), 2023, exporter-reported and importer-reported
  (mirror) records. Downloaded by `analysis/fetch_africa_cement_trade.py`;
  raw API responses are cached outside the source register under
  `.cache/comtrade_cement_trade/`. The downloader is configured to extend the
  extraction to 2022--2024, but the committed figure uses the complete 2023
  file because the public API quota interrupted the 2024 mirror extraction.
- `dangote_capacity_2024.csv`: Dangote Cement FY2024 Annual Report, rounded
  nameplate capacities. Superseded in Figure 1 by GEM, which also lists the
  Okpella (6 Mt) and Abidjan (3 Mt) plants.

## Built tables (`analysis/build_africa_cement_context.py`)

- `africa_cement_country_latest.csv`: production for all 54 states. Where
  USGS 2024 has no value, the latest earlier USGS value is used with its year:
  South Africa 12.0 Mt (2022 yearbook, sales, estimate), Malawi 0.24 Mt (2019),
  Botswana 0 (2019, plant idle). Thirteen states have no USGS production value
  in the 2016-2024 yearbooks; absence is not interpreted as zero. GEM operating
  capacity per country is added (Réunion and Mayotte excluded; Western Sahara
  counted with Morocco, as USGS does).
- `africa_cement_groups_gem2026.csv`: operating capacity by controlling group.
  Each plant counts fully to the named parent holding at least 50% (or the
  only named parent), otherwise to its operating owner. Completed changes of
  control applied: Lafarge Africa and Chilanga to Huaxin, Bamburi to Amsons,
  Ciments du Maroc to Heidelberg Materials. Primary-source URLs and bounded
  ownership notes are retained in the output table.

## Measurement boundaries

- National values are cement **production**. South Africa, Malawi and Botswana
  use the latest earlier USGS observation and show the year; the remaining 13
  missing countries are not treated as zero.
- Company values are cement **capacity controlled**, not production or
  ownership-attributable capacity. A controlled plant counts fully to its
  controlling group, as documented in the builder.
- Trade arrows are bilateral customs **net weight** in 2023. Importer-reported
  mirror records are preferred for each route and product, with the exporter
  record used only where the mirror record is absent. The displayed arrows are
  the largest flows plus Nigeria's principal routes, not the full network.
  The selected record for every route is written to
  `results/chapter2/africa_cement_trade_reconciled_2023.csv`.

