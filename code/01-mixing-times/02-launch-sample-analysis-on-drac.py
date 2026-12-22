from datetime import datetime
from pathlib import Path
import subprocess
import sys


# Antoine Allard
# antoineallard.github.io
# December 2025

# This code submits jobs on the servers of the Digital Research Alliance of Canada.


script_template = """#!/bin/bash
# --------------------------------------------------------------------------------------------------
# SLURM script for job submission on a DRAC cluster.
# --------------------------------------------------------------------------------------------------
#SBATCH --job-name=mixing-times-analysisJOB_SUFFIX
#SBATCH --account=def-aallard
#SBATCH --time=WALLTIME
#SBATCH --mem-per-cpu=MEM
#SBATCH --output=logfiles/sub_assortativity_analysis-TIMESTAMPJOB_SUFFIX-%x-%j-log.txt
# --------------------------------------------------------------------------------------------------

echo "Current working directory: `pwd`"
echo "Starting run at: `date`"
echo "Submitted by 02-launch-sample-analysis-on-drac.py"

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

echo ""
echo "---------------------------------------------------------------------------------------------"
echo ""

echo "Creating virtual environment"
virtualenv --no-download $SLURM_TMPDIR/.venv
source $SLURM_TMPDIR/.venv/bin/activate
pip install --no-index --upgrade pip
pip install pyyaml --no-index

echo ""
echo "---------------------------------------------------------------------------------------------"
echo ""

echo "Running simulations"
python extract-assortativity-of-samples.py GRAPH_NAME

echo ""
echo "---------------------------------------------------------------------------------------------"
echo ""

# echo "Quitting virtual environment"
# source deactivate

echo ""
echo "---------------------------------------------------------------------------------------------"
echo ""

echo "Job finished with exit code $? at: `date`"

# --------------------------------------------------------------------------------------------------
exit
# --------------------------------------------------------------------------------------------------
"""

drac_min_memory = "4000M"
drac_walltime = "23:59:59"

timestamp = datetime.now().strftime("%Y%m%d%H%M%S")

if len(sys.argv) != 2:
    print("Usage: python 02-launch-sample-analysis-on-drac.py <graph_name>")
    sys.exit(1)

graph_name = sys.argv[1]
job_suffix = f"-{graph_name}"

script_path = Path("submission-script-for-mixing-times.pbs")

with script_path.open("w") as script_f:
    script_f.write(script_template.replace("TIMESTAMP", timestamp)
                                    .replace("MEM", drac_min_memory)
                                    .replace("WALLTIME", drac_walltime)
                                    .replace("GRAPH_NAME", graph_name)
                                    .replace("JOB_SUFFIX", job_suffix))

if script_path.is_file():
    subprocess.run(["sbatch", str(script_path)])
    script_path.unlink()
