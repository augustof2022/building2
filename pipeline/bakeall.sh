#!/bin/sh
# usage: bakeall.sh scene.pkl outdir [samples for sky and lamps] [samples for sun bounce]
cd "$(dirname "$0")"; mkdir -p $2; A=${3:-64}; B=${4:-40}
one() { [ -f $2/$3.$4.npy ] || python3 bake.py $1 $2 bake $3 $4 $5 >> $2/log.txt 2>&1; }
for p in sky room hall court base sun0 sun1 sun2 sun3; do
  export BAKE_SCALE=1; n=$A; o="G L2 L3"
  case $p in sun*) export BAKE_SCALE=.5; n=$B; L="G L2 L3 S B1 B2 R";; sky) L="G L2 L3 S B1 B2 R";; base) L="B1 B2"; o="";; room) L="G L2 L3 S";; *) L="G L2 L3 S R";; esac
  for l in $L; do one $1 $2 $l $p $n; done
  for l in $o; do one $1 $2 $l $p-open $n; done
  [ -f $2/vx.$p.pkl ] || python3 bake.py $1 $2 vbake $p 64 >> $2/log.txt 2>&1
done
echo done >> $2/log.txt
