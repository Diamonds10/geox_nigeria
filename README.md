# Green hydrogen for Nigerian cement kilns

Code, input parameters and result tables for:

> Inuwa, H., Leonard, A. and Hirmer, S. *Delivering green hydrogen to Africa's heavy industry: a spatial supply-chain analysis of four Nigerian cement plants.* Submitted to *Joule*.

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24753946.svg)](https://doi.org/10.5281/zenodo.24753946)

The version used in the submitted manuscript is archived at Zenodo: <https://doi.org/10.5281/zenodo.24753946> (`v1.0-joule-submission`). <https://doi.org/10.5281/zenodo.24753945> always resolves to the latest version.

The study links the kiln heat demand of four cement plants (Obajana, Ibese, Obu and Kalambaina) to hourly-optimised renewable hydrogen and ammonia production at 552 locations in Nigeria. It then adds truck or pipeline delivery and ammonia cracking, tests four cost-of-capital scenarios, and calculates the carbon price at which hydrogen breaks even with each incumbent kiln fuel.

The model extends [Geo-X](https://github.com/ClimateCompatibleGrowth/Geo-X) (Halloran et al., 2024). The general Geo-X guide (setup, input preparation and Snakemake rules) is in [`docs/geox_model_guide.md`](docs/geox_model_guide.md).

## What is in this repository

| Folder | Contents |
|---|---|
| `src/` | Geo-X model: weather preparation, transport optimisation, water cost, PyPSA plant optimisation and cost aggregation |
| `Snakefile_chapter2`, `config_NG_top4_*.yaml` | Workflow and configurations for the study runs (four finance scenarios, three substitution levels, two routes) |
| `parameters/NG/` | Country, demand, technology, transport and pipeline parameters for Nigeria, plus cement demand, fuel prices and pathway boundaries (`parameters/NG/cement/`) |
| `parameters/chapter2/` | Study-specific parameter sets and their source registers: technology costs in 2023 euros, harmonised trucking, Nigerian and European Hydrogen Backbone pipeline costs, land-eligibility sensitivity and the African cement context data |
| `analysis/` | Scripts that prepare inputs, validate the runs and build every result table, figure and supplementary table |
| `results/chapter2/` | The result tables (CSV) that the figures and text are built from |
| `tests/` | Automated checks of demand, pathway boundaries, cost accounting, spatial provenance and finance scaling |
| `data/NG/hex_final_NG.geojson` | The 552 H3 hexagons with land, road and water attributes used as model input |

The large spatial outputs of the optimisation (one GeoJSON per hexagon set, scenario and substitution level) are not stored here; the workflow below regenerates them.

## Reproducing the results

### 1. Environment

```bash
conda env create -f environment.yaml
conda activate geox
```

The plant optimisation uses Gurobi 12.0.3 (free academic licences are available from Gurobi). Other solvers supported by PyPSA can be set in `config.yaml`, but results may differ in the last digits.

### 2. Input data not included

- **Weather.** Hourly 2023 solar and wind availability comes from ERA5 through atlite. You need a Copernicus Climate Data Store API key (see `docs/geox_model_guide.md`, "Get a Climate Data Store API key"). The workflow downloads the cutout to `cutouts/NG_2023.nc` on the first run.
- **State boundaries (maps only).** Some figures draw Nigerian state boundaries from GADM 4.1 level 1. Download them from <https://gadm.org> and save them as `data/gadm_nga_states.geojson`. GADM's licence does not allow redistribution, so the file is not included.

### 3. Run the optimisation

Each case is identified by `delivery_case:finance_scenario:substitution`. The delivery cases are `h2_25bar` (direct hydrogen) and `nh3_carrier` (ammonia); the finance scenarios are `S1` (16.3%), `S2` (9.4%, baseline), `S3` (13.3%) and `S4` (6.4%); the substitution levels are `30pct`, `60pct` and `100pct`.

```bash
# dry run first, then run (arguments: mode, cores, plant-optimisation batches, cases)
bash analysis/run_chapter2_core_matrix.sh dry 4 4 h2_25bar:S2:30pct nh3_carrier:S2:30pct
bash analysis/run_chapter2_core_matrix.sh run 4 4 h2_25bar:S2:30pct nh3_carrier:S2:30pct
```

Repeat for all 24 combinations to reproduce the full study. Set `SNAKEMAKE=/path/to/snakemake` if Snakemake is not on your `PATH`. Production is solved in full at 9.4% (S2); the other finance scenarios are derived from that solution (see the paper's Experimental Procedures, "Cost of capital").

### 4. Build the tables, figures and checks

```bash
PYTHON_BIN=python bash analysis/finalise_chapter2_core.sh
```

This validates every run, rebuilds all tables in `results/chapter2/`, draws the figures to `plots/chapter2/audited_final/`, writes Supplementary Tables S1–S9 to `results/chapter2/tables/`, and runs the test suite. It ends with `PASS` when everything is current.

## Figures and the scripts that draw them

| Figure | Script |
|---|---|
| 1 African cement production and corporate capacity | `analysis/plot_chapter2_africa_context.py` (trade data: `plot_chapter2_africa_trade.py`) |
| 2 From cement output to hydrogen demand | `analysis/plot_chapter2_framework.py` |
| 3 Where green hydrogen can be produced | `analysis/plot_chapter2_production_potential.py` |
| 4 Where each plant's hydrogen comes from | `analysis/plot_chapter2_supply_and_carrier.py` |
| 5 Cost of capital and supply | `analysis/plot_chapter2_finance_drivers.py` |
| 6 Abatement and its cost | `analysis/plot_chapter2_abatement_competitiveness.py` |
| 7 What would close the gap | `analysis/plot_chapter2_abatement_competitiveness.py` |
| S1 Production envelope on Geo-X land | `analysis/plot_chapter2_production_potential.py` |
| S2 Delivered cost from every zone | `analysis/plot_chapter2_delivery_geography.py` |
| S3 Scale effects | `analysis/plot_chapter2_scale_explained.py` |
| S4 Cracker heat sensitivity | `analysis/plot_chapter2_cracker_heat_sensitivity.py` |
| S5 Cost drivers by plant | `analysis/plot_chapter2_finance_drivers.py` |
| Tables S1–S9 | `analysis/build_chapter2_supplementary_tables.py` |

## Data sources and licences

The code is released under the MIT licence (see `LICENSE`), as is Geo-X. Third-party data keep their own terms:

- Global Energy Monitor, Global Cement and Concrete Tracker, July 2026: CC BY 4.0 (`parameters/chapter2/africa_context/`).
- U.S. Geological Survey, 2024 Minerals Yearbook: public domain.
- UN Comtrade (HS 252310 and 252329, 2023): extracted with `analysis/fetch_africa_cement_trade.py`; cite UN Comtrade when reusing.
- ERA5 (Copernicus Climate Change Service): downloaded by the user under the Copernicus licence.
- Plant capacities, clinker ratios and kiln heat: Dangote Cement Plc and BUA Cement Plc 2023 annual reports.

Source registers for each parameter set are in the CSV files beside them (for example `parameters/chapter2/technology_parameter_register.csv`).

## Citation

Please cite the paper above, the archived code (Inuwa, H., Leonard, A. and Hirmer, S. (2026). *Green hydrogen for Nigerian cement kilns: code and data*, v1.0-joule-submission. Zenodo. <https://doi.org/10.5281/zenodo.24753946>) and the Geo-X model:

Halloran, C., Leonard, A., Salmon, N., Müller, L. and Hirmer, S. (2024). GeoH2 model: Geospatial cost optimization of green hydrogen production including storage and transportation. *MethodsX* 12, 102660. <https://doi.org/10.1016/j.mex.2024.102660>
