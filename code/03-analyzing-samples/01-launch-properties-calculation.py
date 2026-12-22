"""
Submits ONE SLURM job array on the servers of the Digital Research
Alliance of Canada that computes sample properties for every (model,
order) group of a given graph.

Antoine Allard
antoineallard.github.io
December 2025

Usage: python 01-launch-properties-calculation.py <graph_name> [property ...] [--concurrency=N]

If no properties are given, every property registered in
properties_registry.py is computed. Known properties are listed there.

Each (model, order) group found among the graph's sample archives becomes
one array task, running compute-properties-for-group.py for that group.
Array tasks are throttled with --array=1-N%CONCURRENCY (default 1), which
is what guarantees only CONCURRENCY archives are ever decompressed at once
for this graph - SLURM enforces this scheduling constraint directly, no
custom locking needed. Raise --concurrency if you want more groups running
side by side (and can afford more simultaneously-open folders).

Because job count now scales with the number of (model, order) groups per
graph - not with the number of properties - adding new properties to
properties_registry.py never costs additional jobs.
"""

from datetime import datetime
from pathlib import Path
import re
import subprocess
import sys

from properties_common import get_graph_folder, find_groups
from properties_registry import PROPERTIES


DEFAULT_MEM = "15000M"
DEFAULT_WALLTIME = "71:59:59"
DEFAULT_CONCURRENCY = 5


def parse_mem_mb(mem_str):
    match = re.match(r"^(\d+)([MG])$", mem_str.strip(), re.IGNORECASE)
    if not match:
        raise ValueError(f"Can't parse memory string: {mem_str!r}")
    value, unit = match.groups()
    value = int(value)
    return value * 1024 if unit.upper() == "G" else value


def walltime_to_seconds(w):
    h, m, s = (int(x) for x in w.split(":"))
    return h * 3600 + m * 60 + s


def seconds_to_walltime(total_seconds):
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


job_template = """#!/bin/bash
# --------------------------------------------------------------------------------------------------
# SLURM job array script for job submission on a DRAC cluster.
# One array task = one (model, order) group of GRAPH_NAME.
# --------------------------------------------------------------------------------------------------
#SBATCH --job-name=properties-calculation-JOB_SUFFIX
#SBATCH --account=def-aallard
#SBATCH --time=WALLTIME
#SBATCH --mem-per-cpu=MEM
#SBATCH --array=1-NUM_GROUPS%CONCURRENCY
#SBATCH --output=logfiles/sub-TIMESTAMP-properties-calculationJOB_SUFFIX-%x-%A_%a-log.txt
# --------------------------------------------------------------------------------------------------

echo "Current working directory: `pwd`"
echo "Starting run at: `date`"
echo "Submitted by 01-launch-properties-calculation.py"

echo ""
echo "---------------------------------------------------------------------------------------------"
echo ""

echo "Job Name: $SLURM_JOB_NAME"
echo "Array Job ID: $SLURM_ARRAY_JOB_ID"
echo "Array Task ID: $SLURM_ARRAY_TASK_ID"

echo ""
echo "---------------------------------------------------------------------------------------------"
echo ""

echo "Loading Python"
module load python/3.13
module load scipy-stack

echo ""
echo "---------------------------------------------------------------------------------------------"
echo ""

echo "Creating virtual environment"
virtualenv --no-download $SLURM_TMPDIR/.venv
source $SLURM_TMPDIR/.venv/bin/activate
pip install --no-index --upgrade pip
pip install pyyaml numpy scipy rustworkx networkx --no-index

echo ""
echo "---------------------------------------------------------------------------------------------"
echo ""

GROUP_LINE=$(sed -n "${SLURM_ARRAY_TASK_ID}p" GROUPS_FILE)
MODEL=$(printf '%s' "$GROUP_LINE" | cut -f1)
ORDER=$(printf '%s' "$GROUP_LINE" | cut -f2)

echo "This task: model=$MODEL order=$ORDER"
python compute-properties-for-group.py GRAPH_NAME "$MODEL" "$ORDER" PROPERTIES_LIST
STATUS=$?

echo ""
echo "---------------------------------------------------------------------------------------------"
echo ""

echo "Task finished with exit code $STATUS at: `date`"

# --------------------------------------------------------------------------------------------------
exit $STATUS
# --------------------------------------------------------------------------------------------------
"""


def main():
    args = sys.argv[1:]

    concurrency = DEFAULT_CONCURRENCY
    positional = []
    for arg in args:
        if arg.startswith("--concurrency="):
            concurrency = int(arg.split("=", 1)[1])
        else:
            positional.append(arg)

    if not positional:
        print("Usage: python 01-launch-properties-calculation.py <graph_name> [property ...] [--concurrency=N]")
        print(f"Known properties: {', '.join(PROPERTIES)}")
        sys.exit(1)

    graph_name = positional[0]
    properties = positional[1:] or list(PROPERTIES)

    unknown = [p for p in properties if p not in PROPERTIES]
    if unknown:
        print(f"Unknown propert{'y' if len(unknown) == 1 else 'ies'}: {', '.join(unknown)}")
        print(f"Known properties: {', '.join(PROPERTIES)}")
        sys.exit(1)

    folder = get_graph_folder(graph_name)
    if not folder.is_dir():
        print(f"Graph folder not found: {folder}")
        sys.exit(1)

    groups = find_groups(folder, graph_name)
    if not groups:
        print(f"No (model, order) groups found for graph '{graph_name}' - "
              f"check that samples/edgelists/ is populated for this graph.")
        sys.exit(1)

    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")

    Path("logfiles").mkdir(exist_ok=True)

    # Write the array-index -> (model, order) mapping the job array will
    # read from at runtime via `sed -n "${SLURM_ARRAY_TASK_ID}p"`. This
    # file must stick around until every array task has run, so it's kept
    # in logfiles/ rather than deleted right after submission.
    groups_file = Path(f"logfiles/groups-{graph_name}-{timestamp}.txt")
    with groups_file.open("w") as f:
        for model, order in groups:
            f.write(f"{model}\t{order}\n")

    mem_mb = max(
        parse_mem_mb(PROPERTIES[p].get("resources", {}).get("mem", DEFAULT_MEM))
        for p in properties
    )
    walltime_seconds = max(
        walltime_to_seconds(PROPERTIES[p].get("resources", {}).get("time", DEFAULT_WALLTIME))
        for p in properties
    )

    job_suffix = f"-{graph_name}"
    content = (job_template
               .replace("TIMESTAMP", timestamp)
               .replace("JOB_SUFFIX", job_suffix)
               .replace("WALLTIME", seconds_to_walltime(walltime_seconds))
               .replace("MEM", f"{mem_mb}M")
               .replace("NUM_GROUPS", str(len(groups)))
               .replace("CONCURRENCY", str(concurrency))
               .replace("GROUPS_FILE", str(groups_file))
               .replace("GRAPH_NAME", graph_name)
               .replace("PROPERTIES_LIST", " ".join(properties)))

    script_path = Path(f"submission-script-properties-calculation-{graph_name}.pbs")
    with script_path.open("w") as f:
        f.write(content)

    print(f"{len(groups)} (model, order) group(s) found for '{graph_name}'; "
          f"submitting as a job array with concurrency={concurrency}.")

    if script_path.is_file():
        subprocess.run(["sbatch", str(script_path)])
        script_path.unlink()


if __name__ == "__main__":
    main()
