#!/bin/sh
# usage: bakeall.sh scene.pkl outdir samples
cd "$(dirname "$0")"; mkdir -p $2
for p in sky lamps sun0 sun1 sun2 sun3; do
  case $p in sun*) export BAKE_SCALE=.5;; *) export BAKE_SCALE=1;; esac
  for l in G L2 L3 S B1 B2 R; do [ -f $2/$l.$p.npy ] || python3 bake.py $1 $2 bake $l $p $3 >> $2/log.txt 2>&1; done
  for l in G L2 L3; do [ -f $2/$l.$p-open.npy ] || python3 bake.py $1 $2 bake $l $p-open $3 >> $2/log.txt 2>&1; done
  [ -f $2/vx.$p.pkl ] || python3 bake.py $1 $2 vbake $p 48 >> $2/log.txt 2>&1
done
echo done >> $2/log.txt
