#!/bin/bash
set -euo pipefail

# Usage: run_chapter2_core_matrix.sh <dry|run> <cores> <batch_count> \
#   <delivery_case:finance_scenario:substitution> ...
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SNAKEMAKE="${SNAKEMAKE:-snakemake}"
export XDG_CACHE_HOME="$ROOT/.cache"

if [ "$#" -lt 4 ]; then
  echo "Expected mode, cores, batch count, and at least one scenario." >&2
  exit 2
fi

cd "$ROOT"
mkdir -p "$XDG_CACHE_HOME"
mode=$1
cores=$2
bc=$3
shift 3

if [ "$mode" != dry ] && [ "$mode" != run ]; then
  echo "Mode must be 'dry' or 'run', not '$mode'." >&2
  exit 2
fi

T=()
for c in "$@"; do
  IFS=: read -r d s p <<< "$c"
  case "$d" in
    h2_25bar) pt=hydrogen ;;
    nh3_carrier) pt=ammonia ;;
    *) echo "Unsupported delivery case in '$c'." >&2; exit 2 ;;
  esac
  case "$s" in S1|S2|S3|S4) ;; *) echo "Unsupported finance scenario in '$c'." >&2; exit 2 ;; esac
  case "$p" in 30pct|60pct|100pct) ;; *) echo "Unsupported substitution in '$c'." >&2; exit 2 ;; esac
  T+=("results/chapter2/nature_2023_eur/$d/$s/$p/hex_cost_components_NG_2023_${pt}_nature_2023_eur_${d}_${s}_R0_${p}.geojson")
done

flag=-n
[ "$mode" = run ] && flag=""

# The ammonia config spans S1-S4 and all three substitution levels. Explicit
# targets determine each rule's plant type and delivery case in this mixed run.
"$SNAKEMAKE" -s Snakefile_chapter2 --configfile config_NG_top4_ammonia.yaml \
  --config "plant_optimization={\"batch_count\": $bc, \"reuse_homogeneous_demand\": true}" \
  $flag --rerun-triggers mtime --rerun-incomplete --keep-going -j"$cores" "${T[@]}"
