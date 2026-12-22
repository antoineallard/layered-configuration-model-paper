#!/usr/bin/env bash
#
# flatten-betweenness-centrality.sh
#
# Minimal, one-off fix: rewrites finalized betweenness-centrality
# *.tar.zst outputs from the OLD layout (every .npy nested inside a
# per-chain subfolder, e.g. 00/, 01/, ...) into the NEW flat layout
# (every .npy directly at the tar root, same filename otherwise) -
# matching what the current pipeline code produces.
#
# "Already flat" is decided by actually extracting and inspecting files
# on disk with `find`, NOT by parsing `tar -tf` output - a previous
# version of this kind of script did the latter and could silently
# report everything as "already flat" if that listing pipe ever came up
# empty for any reason, skipping every archive instead of erroring.
#
# Nothing is renamed beyond dropping the chain subfolder: the .npy
# filenames already differentiate chain/id, so the basename is kept as-is.
#
# Meant to run directly on a DRAC login node, no SLURM job needed.
#
# Usage:
#   ./flatten-betweenness-centrality.sh <path> [--dry-run]
#
#   <path>      Either a specific .../samples/betweenness-centrality
#               folder, or any higher-level folder (e.g. data/raw-results)
#               under which every betweenness-centrality folder found
#               will be processed.
#   --dry-run   Report what would change, without touching anything.

set -euo pipefail

[ $# -ge 1 ] || { echo "Usage: $0 <path> [--dry-run]"; exit 1; }
ROOT="$1"
DRY_RUN=0
[ "${2:-}" = "--dry-run" ] && DRY_RUN=1
[ -d "$ROOT" ] || { echo "Not a directory: $ROOT"; exit 1; }

TMP_ROOT="${TMPDIR:-/tmp}/.flatten-bc-tmp"
mkdir -p "$TMP_ROOT"

flattened=0
already_flat=0
aborted=0

while IFS= read -r -d '' bc_dir; do
    echo "=== $bc_dir ==="
    for archive in "$bc_dir"/*.tar.zst; do
        [ -e "$archive" ] || continue

        work_dir="$(mktemp -d "$TMP_ROOT/flatten-XXXXXX")"
        extract_dir="$work_dir/extract"
        mkdir -p "$extract_dir"
        tar --zst -xf "$archive" -C "$extract_dir"

        # Nested (OLD layout) = at least one .npy more than 1 level below
        # extract_dir, i.e. inside a chain subfolder like 00/, 01/, ...
        if [ -z "$(find "$extract_dir" -mindepth 2 -name '*.npy' -print -quit)" ]; then
            already_flat=$((already_flat + 1))
            rm -rf "$work_dir"
            continue
        fi

        echo "  [flatten] $archive"
        if [ "$DRY_RUN" -eq 1 ]; then
            flattened=$((flattened + 1))
            rm -rf "$work_dir"
            continue
        fi

        flat_dir="$work_dir/flat"
        mkdir -p "$flat_dir"

        nested_files=()
        while IFS= read -r -d '' f; do
            nested_files+=("$f")
        done < <(find "$extract_dir" -name '*.npy' -print0)
        original_count=${#nested_files[@]}

        collision=0
        for f in "${nested_files[@]}"; do
            base="$(basename "$f")"
            if [ -e "$flat_dir/$base" ]; then
                echo "    !! unexpected filename collision on $base - leaving original untouched"
                collision=1
                break
            fi
            mv "$f" "$flat_dir/$base"
        done

        if [ "$collision" -eq 1 ]; then
            rm -rf "$work_dir"
            aborted=$((aborted + 1))
            continue
        fi

        flat_count=$(find "$flat_dir" -maxdepth 1 -name '*.npy' | wc -l)
        if [ "$flat_count" -ne "$original_count" ]; then
            echo "    !! file count mismatch after flattening ($original_count -> $flat_count) - leaving original untouched"
            rm -rf "$work_dir"
            aborted=$((aborted + 1))
            continue
        fi

        tmp_archive="${archive}.flattening.$$"
        (cd "$flat_dir" && tar --zst -cf "$tmp_archive" *.npy)
        mv -f "$tmp_archive" "$archive"

        flattened=$((flattened + 1))
        rm -rf "$work_dir"
    done
done < <(find "$ROOT" -type d -name 'betweenness-centrality' -print0)

echo ""
echo "Done. Flattened: $flattened, already flat: $already_flat, aborted (left untouched): $aborted."
[ "$DRY_RUN" -eq 1 ] && echo "(dry run - nothing was actually changed)"
exit 0
