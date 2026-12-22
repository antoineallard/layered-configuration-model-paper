from datetime import datetime
from pathlib import Path
import random
import subprocess

import yaml


# Antoine Allard
# antoineallard.github.io
# December 2025

# This code submits jobs on the servers of the Digital Research Alliance of Canada.


script_template = """#!/bin/bash
# --------------------------------------------------------------------------------------------------
# SLURM script for job submission on a DRAC cluster.
# --------------------------------------------------------------------------------------------------
#SBATCH --job-name=mixing-times-simulations
#SBATCH --account=def-aallard
#SBATCH --time=WALLTIME
#SBATCH --mem-per-cpu=MEM
#SBATCH --array=1-TOTAL%MAX
#SBATCH --output=logfiles/sub_params-TIMESTAMP-%x-%j-%a-log.txt
# --------------------------------------------------------------------------------------------------

echo "Current working directory: `pwd`"
echo "Starting run at: `date`"
echo "Submitted by 01-launch-sample-generation-on-drac.py"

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

# echo "Creating virtual environment"
# virtualenv --no-download $SLURM_TMPDIR/.venv
# source $SLURM_TMPDIR/.venv/bin/activate
# pip install --no-index --upgrade pip
# pip install --no-index -r ../../requirements.txt

echo ""
echo "---------------------------------------------------------------------------------------------"
echo ""

echo "Running simulations"
ARGS=$(sed -n "${SLURM_ARRAY_TASK_ID}p" submission-params-for-mixing-times-TIMESTAMP.txt)
echo "python generate-mixing-times-samples.py $ARGS"
python generate-mixing-times-samples.py $ARGS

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

drac_max_simultaneous_jobs = "7"
drac_min_memory = "4000M"
drac_walltime = "23:59:59"

timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
sub_params_fname = Path(f"submission-params-for-mixing-times-{timestamp}.txt")

sub_params = []
root     = Path(__file__).parent.parent.parent
base_dir = root / "data" / "graphs"
data_dir = root / "data" / "raw-results"

for network in sorted(p for p in base_dir.iterdir() if p.is_dir()):

    graph_name = network.name

    params_path = network / f"{graph_name}-params.yml"
    with params_path.open("r") as params_f:
        params = yaml.safe_load(params_f)

    if not params["valid"]:
        continue

    for model in params["mixing-times"]["simulations"]["models"]:

        for order in params["mixing-times"]["simulations"]["models"][model]:

            for chain in params["mixing-times"]["simulations"]["models"][model][order]["chains"]:

                archive_path = data_dir / graph_name / "mixing-times" / "edgelists" / f"{graph_name}-mixing-times-samples-{model}-k{order:02}-{chain:02}.tar.zst"
                if not archive_path.is_file():

                    output_dir = data_dir / graph_name / "mixing-times" / "edgelists" / f"{graph_name}-mixing-times-samples-{model}-k{order:02}-{chain:02}"
                    output_dir.mkdir(parents=True, exist_ok=True)

                    archive_path.touch()

                    fraction_to_shuffle = params["mixing-times"]["simulations"]["models"][model][order]["chains"][chain]["fraction-to-shuffle"]
                    nb_iterations = params["mixing-times"]["simulations"]["models"][model][order]["chains"][chain]["number-of-iterations"]
                    sub_params.append(f"{graph_name} {chain:02} {fraction_to_shuffle} {nb_iterations} {model} {order:02}\n")


if len(sub_params) > 0:

    with sub_params_fname.open("w") as sub_params_f:

        random.shuffle(sub_params)

        sub_params_f.writelines(sub_params)

        script_path = Path("submission-script-for-mixing-times.pbs")

        with script_path.open("w") as script_f:
            script_f.write(script_template.replace("TIMESTAMP", timestamp)
                                          .replace("TOTAL", str(len(sub_params)))
                                          .replace("MAX", drac_max_simultaneous_jobs)
                                          .replace("MEM", drac_min_memory)
                                          .replace("WALLTIME", drac_walltime))

        if script_path.is_file():
            subprocess.run(["sbatch", str(script_path)])
            script_path.unlink()
