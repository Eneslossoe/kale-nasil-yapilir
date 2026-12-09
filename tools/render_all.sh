#!/bin/bash
# Render everything for a project with N parallel Blender processes (resumable).
#   tools/render_all.sh [project] [workers] [quality]
P=${1:-medieval_castle}; N=${2:-2}; Q=${3:-preview}
cd "$(dirname "$0")/.."
PY=${HCS_PY:-/home/user/bvenv/bin/python}
LOG=build/$P/logs; mkdir -p $LOG
for FMT in reels long; do
  for ((i=0; i<N; i++)); do
    $PY tools/render.py frames --project $P --fmt $FMT --quality $Q --worker $i --workers $N > $LOG/${FMT}_$i.log 2>&1 &
  done
  wait
  echo "$FMT done $(date +%T)" >> $LOG/progress.txt
done
echo "ALL DONE $(date +%T)" >> $LOG/progress.txt
