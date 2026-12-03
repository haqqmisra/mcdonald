#!/bin/bash
#SBATCH --job-name=find_bench
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=800M
#SBATCH --time=00:20:00
#SBATCH --output=logs/%x_%A_%a.out
# Find on the labelled clips, and its score (tools/find_bench.py). As an array, each task runs Find on its share of the
# clips; run alone (no array), it scores what is there. Arguments go through:
#     python3 tools/find_bench.py RUN --submit --sbatch "--nice=1000 --constraint=avx2"   # both, the score after the array
#     mkdir -p logs && sbatch --array=0-87 tools/find_bench.sbatch RUN --run             # or by hand: Find on the dev part
#     sbatch --dependency=afterany:<array job> -o logs/%x_%j.out tools/find_bench.sbatch RUN   # then the score
# One CPU a task: Find's pools then have one worker, and a CPU does the most work. A task's clips, their processes
# together, stayed under 450 MB (a Galileo flyer). The dev part, 436 clips and the five flyers, was about 5.8 CPU-hours
# on arthur under load (2026-11-18); the longest clip, flyer 1, about 5 minutes on one CPU. No --account or
# --partition here: they differ per site. Run it on one kind of machine (--constraint): the JSON is the same to the
# bit only with the same libraries, and CPU times only compare on one machine.

set -euo pipefail
cd "$SLURM_SUBMIT_DIR"

# numpy and scipy thread on their own; the package's pools are processes. One thread each.
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
# This checkout's code, in this process and in the `python3 -m mcdonald look` it starts for each clip.
export PYTHONPATH="$SLURM_SUBMIT_DIR/src${PYTHONPATH:+:$PYTHONPATH}"
# The frames go to the node's own disk and are removed after each clip.
if [ -z "${FIND_BENCH_WORK:-}" ]; then
    for d in "${SLURM_TMPDIR:-}" "/scratch/$USER" /scratch/mcdonald "${TMPDIR:-}" /tmp; do
        [ -n "$d" ] && [ -d "$d" ] && [ -w "$d" ] && { export FIND_BENCH_WORK=$d; break; }
    done
fi

if type module &>/dev/null; then
    module load python ffmpeg || true          # site-specific; merlin has no modules
fi

srun python3 -u tools/find_bench.py "$@"
