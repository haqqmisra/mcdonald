#!/bin/bash
#SBATCH --job-name=mcdonald_suites
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
#SBATCH --time=01:30:00
#SBATCH --output=logs/%x_%j.out
# The test suites, on a machine with a queue: they start process pools (and test_gui an X server of its
# own, Xvfb), so they are not something to run on a login node or beside someone else's work.
#     mkdir -p logs && sbatch tools/suites.sbatch                 # the suites; those that need no video data run whole
#     sbatch tools/suites.sbatch golden                           # and test_golden, which needs the footage:
#         it reads the reference-data folder ($MCDONALD_DATA, else data/mcdonald beside the repository; see
#         tests/reference_data.py). With `golden` and no such folder the job stops at once and says so (since
#         2026-11-23): from a copy of the tree, name it -- MCDONALD_DATA=/path sbatch tools/suites.sbatch golden.
# At its end the job sets each suite's PASS and SKIP counts against the counts of record (tools/suite_counts.py and
# tools/suite_counts.tsv) and fails where a suite made fewer checks or skipped more: ALL SUITES PASS alone does not
# say that the checks ran.
# On four CPUs (2026-09-26): measurement ~4 min, reduction ~1, published and tether seconds, cli ~1.5, gui ~3.5, golden ~5 with the frames on disk.
#
# On a graphics card (2026-11-12): the same suites with the card's arithmetic where a stage has it (docs/method.md, the
# graphics card's section), which is how the goldens are held on both. The job has to be given the card:
#     sbatch --gres=gpu:1 tools/suites.sbatch golden
# Without --gres=gpu:1 every suite runs on the CPU, card or no card (`gpu.given`), and test_gpu checks the card's code
# with NumPy standing in for it. Each run says which it was: the line after this one in the job's log.
# A suite that fails does not stop the ones after it; the job fails if any did.

set -uo pipefail
cd "$SLURM_SUBMIT_DIR"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
# This checkout's code, also in the subprocesses some checks start (`python -m mcdonald.cli`, as the window's "measure it
# again" does): otherwise they import the installed package, which in a worktree is another branch's (2026-10-20, flir1).
export PYTHONPATH="$SLURM_SUBMIT_DIR/src${PYTHONPATH:+:$PYTHONPATH}"

if type module &>/dev/null; then
    module load python ffmpeg || true          # site-specific; merlin has no modules
fi

# every figure any suite draws, in its process or a subprocess, is held to the house style (Jacob, 2026-11-07): what
# figures.save cannot clear -- text over a line, over other text, off the figure -- is written here, and fails the job
export MCDONALD_FIGURE_CLASHES="$SLURM_SUBMIT_DIR/logs/figure_clashes_${SLURM_JOB_ID}.txt"
rm -f "$MCDONALD_FIGURE_CLASHES"

python3 -c "from mcdonald import gpu; print('==', gpu.said())"

# The reference data (tests/reference_data.py: $MCDONALD_DATA, else data/mcdonald beside the repository). A job
# submitted from a copy of the tree finds none beside the copy, every check that reads it says SKIP, and the job
# still passes: three jobs did on 2026-11-23. So with `golden` no data is an error, said before anything runs; without
# it the job says so, and its counts are then compared without failing it (they are lower by design).
data=$(python3 -c "import sys; sys.path.insert(0, 'tests'); import reference_data; print(reference_data.root())")
have_data=1; [ -d "$data" ] && [ -n "$(ls -A "$data" 2>/dev/null)" ] || have_data=0
if [ $have_data = 1 ]; then
    echo "== reference data: $data"
elif [ "${1:-}" = "golden" ]; then
    echo "== NO REFERENCE DATA at $data"
    echo "   \`golden\` asks for the checks that read the footage, and they would all be skipped."
    echo "   Name the folder: MCDONALD_DATA=/path/to/data sbatch tools/suites.sbatch golden"
    echo "FAILED: no reference data"
    exit 2
else
    echo "== reference data: none at $data -- the checks that read it will say SKIP (MCDONALD_DATA names the folder)"
fi
suites="test_measurement test_reduction test_drift test_controls test_published test_tether test_audio test_cli test_share test_sweep test_batch test_stabilize test_aspect test_waves test_slew test_zoom test_edits test_breaks test_horizon test_focus test_haze test_streak test_camera test_beat test_gpu test_unknowns test_plant test_noise test_gui test_rank test_stars test_phone test_sky test_satellites test_capture test_redact test_perbeat test_perbeat_rows"
[ "${1:-}" = "golden" ] && suites="$suites test_golden"
failed=""
for s in $suites; do
    echo "== $s  ($(date +%H:%M:%S))"
    srun python3 -u tests/$s.py > "logs/${s}_${SLURM_JOB_ID}.log" 2>&1 || failed="$failed $s"
    echo "   $(grep -c '  PASS' "logs/${s}_${SLURM_JOB_ID}.log") PASS, $(grep -c '  FAIL' "logs/${s}_${SLURM_JOB_ID}.log") FAIL, $(grep -c '  SKIP' "logs/${s}_${SLURM_JOB_ID}.log") SKIP"
    grep '  FAIL' "logs/${s}_${SLURM_JOB_ID}.log" | cut -c1-200
done
if [ -s "$MCDONALD_FIGURE_CLASHES" ]; then
    echo "== figures with text over a line, over other text, or off the figure ($(wc -l < "$MCDONALD_FIGURE_CLASHES")):"
    sort "$MCDONALD_FIGURE_CLASHES" | uniq -c | sort -rn | head -20
    failed="$failed figure-clashes"
fi
# each suite's counts against the counts of record (tools/suite_counts.py): a suite that skipped its checks passes
# too, and this is what says so. Said without failing the job where the counts differ by design: no reference data
# here, or a graphics card given to the job (test_gpu then makes more checks, and some suites fewer on the CPU's side).
note=""; { [ $have_data = 0 ] || [ -n "${CUDA_VISIBLE_DEVICES:-}" ]; } && note="--note"
python3 tools/suite_counts.py logs "$SLURM_JOB_ID" $note || failed="$failed counts-below-the-record"
[ -z "$failed" ] || { echo "FAILED:$failed"; exit 1; }
echo "ALL SUITES PASS"
