"""
Submits a single SLURM job on the servers of the Digital Research
Alliance of Canada that computes every property derived from Laplacian
eigenvalues for every (model, order) group of a given graph.

Antoine Allard
antoineallard.github.io
December 2025

Usage: python 02-laplacian-eigenvalues-analysis.py <graph_name>

Runs analyze-laplacian-eigenvalues.py, which loops over every (model,
order) group sequentially within this one job - no parallelism needed
here, since these computations are cheap.
"""

from datetime import datetime
from pathlib import Path
import subprocess
import sys


DEFAULT_MEM = "4000M"
DEFAULT_WALLTIME = "2:59:59"


script_template = """#!/bin/bash
# --------------------------------------------------------------------------------------------------
# SLURM script for job submission on a DRAC cluster.
# --------------------------------------------------------------------------------------------------
#SBATCH --job-name=laplacian-eigenvalues-analysisJOB_SUFFIX
#SBATCH --account=def-aallard
#SBATCH --time=WALLTIME
#SBATCH --mem-per-cpu=MEM
#SBATCH --output=logfiles/sub-TIMESTAMP-laplacian-eigenvalues-analysisJOB_SUFFIX-%x-%j-log.txt
# --------------------------------------------------------------------------------------------------

echo "Current working directory: `pwd`"
echo "Starting run at: `date`"
echo "Submitted by 02-laplacian-eigenvalues-analysis.py"

echo ""
echo "---------------------------------------------------------------------------------------------"
echo ""

echo "Job Name: $SLURM_JOB_NAME"
echo "Job ID: $SLURM_JOB_ID"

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
pip install numpy --no-index

echo ""
echo "---------------------------------------------------------------------------------------------"
echo ""

echo "Running analysis"
python analyze-laplacian-eigenvalues.py GRAPH_NAME

echo ""
echo "---------------------------------------------------------------------------------------------"
echo ""

echo "Job finished with exit code $? at: `date`"

# --------------------------------------------------------------------------------------------------
exit
# --------------------------------------------------------------------------------------------------
"""


def main():
    if len(sys.argv) != 2:
        print("Usage: python 02-laplacian-eigenvalues-analysis.py <graph_name>")
        sys.exit(1)

    graph_name = sys.argv[1]
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    job_suffix = f"-{graph_name}"

    Path("logfiles").mkdir(exist_ok=True)

    content = (script_template
               .replace("TIMESTAMP", timestamp)
               .replace("JOB_SUFFIX", job_suffix)
               .replace("WALLTIME", DEFAULT_WALLTIME)
               .replace("MEM", DEFAULT_MEM)
               .replace("GRAPH_NAME", graph_name))

    script_path = Path(f"submission-script-laplacian-eigenvalues-analysis-{graph_name}.pbs")
    with script_path.open("w") as f:
        f.write(content)

    if script_path.is_file():
        subprocess.run(["sbatch", str(script_path)])
        script_path.unlink()


if __name__ == "__main__":
    main()
