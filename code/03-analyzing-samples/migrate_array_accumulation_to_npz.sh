#!/usr/bin/env bash
#
# migrate-array-accumulation-to-npz.sh
#
# One-off migration for the accumulation-format change: converts every
# OLD-format array accumulation marker (a directory of one .npy file per
# edgelist, one such directory per archive) still sitting under
# samples/.accumulating/ into the NEW format (one .npz file per archive),
# so an in-progress group isn't silently recomputed from scratch by the
# new pipeline code the next time it runs.
#
# Meant to be run directly on a DRAC login node, with no SLURM job needed:
# this is pure I/O and trivial repackaging of results that are already
# computed, not a computation itself.
#
# SAFE TO INTERRUPT AND RE-RUN: nothing is deleted until its replacement
# has been fully written and atomically renamed into place. Already
# migrated archives (i.e. anywhere an <id>.npz already exists) are
# recognized and left alone.
#
# NOT SAFE to run at the same time as a SLURM job that's actively
# processing the SAME graph - run this only when nothing is currently
# submitted/running for the graph(s) you're migrating.
#
# Usage:
#   ./migrate-array-accumulation-to-npz.sh <raw_results_dir> [graph_name] [--dry-run]
#
#   <raw_results_dir>  Path to the data/raw-results folder (one subfolder
#                       per graph - same folder get_graph_folder() in
#                       properties_common.py resolves to).
#   [graph_name]        Only migrate this one graph. Omit (or pass --all)
#                       to migrate every graph found under <raw_results_dir>.
#   --dry-run            Report what would change, without touching anything.
#
# Examples:
#   ./migrate-array-accumulation-to-npz.sh ~/projects/def-aallard/data/raw-results --dry-run
#   ./migrate-array-accumulation-to-npz.sh ~/projects/def-aallard/data/raw-results mygraph
#   ./migrate-array-accumulation-to-npz.sh ~/projects/def-aallard/data/raw-results --all

set -euo pipefail

DRY_RUN=0
GRAPH_FILTER=""

usage() {
    echo "Usage: $0 <raw_results_dir> [graph_name | --all] [--dry-run]"
    exit 1
}

[ $# -ge 1 ] || usage
RAW_RESULTS_DIR="$1"; shift
[ -d "$RAW_RESULTS_DIR" ] || { echo "Not a directory: $RAW_RESULTS_DIR"; exit 1; }

while [ $# -gt 0 ]; do
    case "$1" in
        --dry-run) DRY_RUN=1 ;;
        --all) GRAPH_FILTER="" ;;
        -*) echo "Unknown option: $1"; usage ;;
        *) GRAPH_FILTER="$1" ;;
    esac
    shift
done

# module load is a no-op / harmless failure off DRAC (e.g. while testing
# this script elsewhere) - only the numpy check below is actually required.
module load python/3.13 2>/dev/null || true
module load scipy-stack 2>/dev/null || true
command -v python3 >/dev/null 2>&1 || { echo "python3 not found - load the right modules first."; exit 1; }
python3 -c "import numpy" 2>/dev/null || { echo "numpy not importable - load scipy-stack (or activate a venv with numpy) first."; exit 1; }

if [ -n "$GRAPH_FILTER" ]; then
    graph_dirs=("$RAW_RESULTS_DIR/$GRAPH_FILTER")
    [ -d "${graph_dirs[0]}" ] || { echo "Graph folder not found: ${graph_dirs[0]}"; exit 1; }
else
    graph_dirs=()
    for d in "$RAW_RESULTS_DIR"/*/; do
        graph_dirs+=("${d%/}")
    done
fi

TOTAL_CONVERTED=0
TOTAL_SUPERSEDED=0
TOTAL_SKIPPED=0
STRAY_TMP_COUNT=0

for graph_dir in "${graph_dirs[@]}"; do
    accum_root="$graph_dir/samples/.accumulating"
    [ -d "$accum_root" ] || continue  # nothing in progress for this graph

    graph_name="$(basename "$graph_dir")"
    echo "=== $graph_name ==="

    # Clean up any debris from a previously interrupted migration attempt
    # (a "<id>.npz.migrating.<pid>" that never got renamed into place) -
    # always safe to discard, since nothing ever reads or relies on these.
    while IFS= read -r -d '' stray; do
        echo "  [cleanup] removing leftover partial migration file: $stray"
        [ "$DRY_RUN" -eq 1 ] || rm -f -- "$stray"
    done < <(find "$accum_root" -name '*.migrating.*' -type f -print0)

    # Every OLD-format array marker is a directory sitting directly inside
    # a <property>/<graph>-<property>-<model>-<order>/ group folder, named
    # after its archive id with no extension (new-format markers are
    # plain files: <id>.npz for arrays, <id>.txt for scalars) - so
    # "directory found exactly 3 levels below .accumulating/" unambiguously
    # identifies old-format array markers and nothing else.
    while IFS= read -r -d '' marker_dir; do
        group_dir="$(dirname "$marker_dir")"
        id="$(basename "$marker_dir")"
        npz_target="$group_dir/$id.npz"

        if [ -e "$npz_target" ]; then
            echo "  [superseded] $marker_dir (already has $id.npz from a rerun) -> removing old copy"
            TOTAL_SUPERSEDED=$((TOTAL_SUPERSEDED + 1))
            [ "$DRY_RUN" -eq 1 ] || rm -rf -- "$marker_dir"
            continue
        fi

        npy_count=$(find "$marker_dir" -maxdepth 1 -name '*.npy' | wc -l)
        if [ "$npy_count" -eq 0 ]; then
            echo "  [skip] $marker_dir has no .npy files inside - leaving it for manual inspection"
            TOTAL_SKIPPED=$((TOTAL_SKIPPED + 1))
            continue
        fi

        echo "  [convert] $marker_dir ($npy_count .npy files) -> $id.npz"
        TOTAL_CONVERTED=$((TOTAL_CONVERTED + 1))
        if [ "$DRY_RUN" -eq 0 ]; then
            python3 - "$marker_dir" "$npz_target" <<'PYEOF'
import os
import sys
from pathlib import Path

import numpy as np

marker_dir = Path(sys.argv[1])
npz_target = Path(sys.argv[2])
tmp_target = npz_target.parent / f"{npz_target.name}.migrating.{os.getpid()}"

arrays = {npy_file.stem: np.load(npy_file) for npy_file in sorted(marker_dir.glob("*.npy"))}

with open(tmp_target, "wb") as f:
    np.savez(f, **arrays)
tmp_target.rename(npz_target)  # same directory -> same filesystem -> atomic
PYEOF
            rm -rf -- "$marker_dir"
        fi
    done < <(find "$accum_root" -mindepth 3 -maxdepth 3 -type d -print0)

    # Orphaned staging directories from an OLD-code run that was killed
    # mid-archive (never renamed into place, so never became a marker at
    # all) don't live under .accumulating/ - they're under samples/.tmp/.
    # Only report these; never auto-delete, since a currently-running job
    # could legitimately be mid-write there.
    tmp_root="$graph_dir/samples/.tmp"
    if [ -d "$tmp_root" ]; then
        count=$(find "$tmp_root" -mindepth 1 -maxdepth 1 -name '*-staging-*' | wc -l)
        if [ "$count" -gt 0 ]; then
            echo "  [note] $count leftover staging item(s) under $tmp_root -"
            echo "         only relevant if left by a run that was killed mid-archive."
            echo "         Not touched by this script - review and remove manually once"
            echo "         you're sure no job is currently using them."
            STRAY_TMP_COUNT=$((STRAY_TMP_COUNT + count))
        fi
    fi
done

echo ""
echo "Done. Converted: $TOTAL_CONVERTED, superseded (old copy removed): $TOTAL_SUPERSEDED, skipped: $TOTAL_SKIPPED."
[ "$STRAY_TMP_COUNT" -gt 0 ] && echo "$STRAY_TMP_COUNT stray samples/.tmp item(s) flagged above for manual review."
[ "$DRY_RUN" -eq 1 ] && echo "(dry run - nothing was actually changed)"
exit 0
