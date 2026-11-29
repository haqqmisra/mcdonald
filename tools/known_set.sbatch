#!/bin/bash
#SBATCH --job-name=known_set
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
#SBATCH --time=02:00:00
#SBATCH --output=logs/%x_%A_%a.out
# One clip of a set of known objects run blind (tools/known_set.py press; docs/method.md section 123), a clip an array
# task: the task's index is the clip's row in the table, counted from 0. `known_set.py press TABLE --all --out DIR
# --slurm` submits it with the rows of the set's open part, at most six at once:
#     sbatch --array=0,2,5%6 --nice=1000 tools/known_set.sbatch TABLE OUT [--marked] [--held]
# Each run is the package's one press over the clip's segment (Find, then `run --each` on the rows it takes), on the CPU,
# which is the reference. AARO's runs (2026-11-28, arthur): PR-007 and the Atmospheric Wakes' first sensor in minutes
# on four CPUs; a 20-s segment of 1080p video about 20 minutes. No --account or --partition here.

set -euo pipefail
cd "$SLURM_SUBMIT_DIR"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 MCDONALD_GPU="${MCDONALD_GPU:-none}"
# this checkout's code, also in the commands the press starts (`python -m mcdonald.cli`)
export PYTHONPATH="$SLURM_SUBMIT_DIR/src${PYTHONPATH:+:$PYTHONPATH}"
if type module &>/dev/null; then
    module load python ffmpeg || true          # site-specific; camelot has no modules
fi
TABLE=$1 OUT=$2
shift 2
srun python3 -u tools/known_set.py press "$TABLE" --index "$SLURM_ARRAY_TASK_ID" --out "$OUT" "$@"
