#!/bin/bash
#SBATCH --job-name=find_replay
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=900M
#SBATCH --time=00:25:00
#SBATCH --output=logs/%x_%A_%a.out
# Find's list kept and made again (tools/find_replay.py). As an array, each task runs Find on its share of the clips and
# keeps what its list is made of; run alone with more CPUs, it makes the lists again from what was kept, and scores them.
# Arguments go through:
#     mkdir -p logs && sbatch --array=0-87 tools/find_replay.sbatch CAP --capture      # Find on the dev part, kept
#     sbatch -c 8 --mem=6G -o logs/%x_%j.out tools/find_replay.sbatch CAP RUN --check   # the lists made again, and scored
# One CPU a task, as tools/find_bench.sbatch: the capture is Find as find_bench runs it, a few per cent more for the
# peaks of the chains `things` drops. A replay of the dev part, 441 clips, took about a minute of CPU on arthur and
# under 1 GB a process. No --account or --partition here: they differ per site. Run captures and replays on one kind of
# machine (--constraint): a capture is read back to the bit only with the same libraries.

set -euo pipefail
cd "$SLURM_SUBMIT_DIR"

export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export PYTHONPATH="$SLURM_SUBMIT_DIR/src${PYTHONPATH:+:$PYTHONPATH}"
if [ -z "${FIND_BENCH_WORK:-}" ]; then
    for d in "${SLURM_TMPDIR:-}" "/scratch/$USER" /scratch/mcdonald "${TMPDIR:-}" /tmp; do
        [ -n "$d" ] && [ -d "$d" ] && [ -w "$d" ] && { export FIND_BENCH_WORK=$d; break; }
    done
fi

if type module &>/dev/null; then
    module load python ffmpeg || true          # site-specific; merlin has no modules
fi

srun python3 -u tools/find_replay.py "$@"
