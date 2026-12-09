#!/bin/bash
# Render everything for a project with N parallel Blender processes.
#   tools/render_all.sh [project] [workers] [quality] [formats]
# Resumable and crash-tolerant: each process renders a chunk of frames and
# exits (CPU EEVEE/llvmpipe leaks memory over long runs); the loop restarts it
# until its share is done. Existing PNGs are never re-rendered.
P=${1:-medieval_castle}; N=${2:-2}; Q=${3:-preview}; FMTS=${4:-"reels long"}
CHUNK=${HCS_CHUNK:-40}
cd "$(dirname "$0")/.."
PY=${HCS_PY:-/home/user/bvenv/bin/python}
LOG=build/$P/logs; mkdir -p $LOG
worker() {
  local fmt=$1 i=$2 tries=0
  while (( tries < 400 )); do
    $PY tools/render.py frames --project $P --fmt $fmt --quality $Q --worker $i --workers $N --max $CHUNK >> $LOG/${fmt}_$i.log 2>&1
    rc=$?
    [[ $rc == 0 ]] && return 0
    [[ $rc != 3 ]] && echo "$fmt worker $i exit $rc (restarting) $(date +%T)" >> $LOG/progress.txt
    tries=$((tries + 1))
  done
}
for FMT in $FMTS; do
  for ((i=0; i<N; i++)); do worker $FMT $i & done
  wait
  echo "$FMT done $(date +%T)" >> $LOG/progress.txt
done
echo "ALL DONE $(date +%T)" >> $LOG/progress.txt
