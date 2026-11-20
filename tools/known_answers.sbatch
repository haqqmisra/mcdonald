#!/bin/bash
#SBATCH --job-name=known_answers
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=6G
#SBATCH --time=08:00:00
#SBATCH --output=logs/%x_%A_%a.out
# The standing test of known answers (tools/known_answers.py, method sections 97-98). As an array, each task runs the
# package on its share of the part's objects (flicker and run on each clip, drift with every envelope, drift from one
# camera), four CPUs a step; run alone (no array), it scores what is there. Arguments go through:
#     mkdir -p logs && sbatch --array=0-21 --nice=1000 --constraint=avx2 tools/known_answers.sbatch KIT RUN --run
#     sbatch --dependency=afterany:<array job> -o logs/%x_%j.out tools/known_answers.sbatch KIT RUN --score
# KIT is the private folder of inputs (never in the repository), RUN a folder outside it. The code under test is this
# checkout's src/ unless --src is given. A step of `flicker` held 3 GB at most on the Galileo clips (2026-11-17), so
# 6 GB a task. The set part of the Galileo sample of 2026-11-19 (173 objects, 321 clips) is about 27 CPU-hours without
# G (`--steps flicker,run,drift,one`): on 22 tasks of 4 CPUs, a little over an hour. G (`batch`, `rank`, in the default
# steps since 2026-11-20) is some 190-230 CPU-hours more on Cannon's cores (about 120 on arthur's): one object's batch
# took up to 3 hours on 2 CPUs (eight cameras' clips), hence the 8-hour limit. No --account or --partition here.

set -euo pipefail
cd "$SLURM_SUBMIT_DIR"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
# the frames of each step go to the node's own disk and are removed after it
for d in "${SLURM_TMPDIR:-}" "/scratch/$USER" /scratch/mcdonald "${TMPDIR:-}" /tmp; do
    [ -n "$d" ] && [ -d "$d" ] && [ -w "$d" ] && { WORK=$d; break; }
done
if type module &>/dev/null; then
    module load python ffmpeg || true          # site-specific; merlin has no modules
fi
srun python3 -u tools/known_answers.py "$@" --work "$WORK"
