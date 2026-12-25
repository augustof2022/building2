#!/bin/sh
# usage: bakeall.sh scene.pkl outdir samples
cd "$(dirname "$0")"; mkdir -p $2
for p in day lamps dusk; do
  for l in G L2 L3 S B1 B2 R; do [ -f $2/$l.$p.npy ] || python3 bake.py $1 $2 bake $l $p $3 >> $2/log.txt 2>&1; done
  for l in G L2 L3; do [ -f $2/$l.$p-open.npy ] || python3 bake.py $1 $2 bake $l $p-open $3 >> $2/log.txt 2>&1; done
  python3 bake.py $1 $2 vbake $p 48 >> $2/log.txt 2>&1
done
echo done >> $2/log.txt
