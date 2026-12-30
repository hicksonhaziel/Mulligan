#!/usr/bin/env bash
# The long run and the five disasters on the installed server, made with vx.
#   guest.sh long|scenes   prepares the machine:
set -e; . ~/env; k=$1; id() { grep -m1 -oE "$1_[0-9a-f]+"; }
p7=~/mulligan-src/evidence/phase-7/scripts
D=$(vx disk from-image docker.io/library/alpine:3.22 --name $k-boot | id dsk); vx disk wait $D >/dev/null
if [ $k = long ]; then main='[ -x /mulligan-agent ] || exec sleep 3600; exec /mulligan-agent serve'
else main='[ -x /opt/work/heavy.sh ] || exec sleep 3600; exec /bin/sh /opt/work/heavy.sh'; fi
M=$(vx machine create $D --name $k --cpus 1 --memory 1G -- sh -c "$main" | id mch); echo $M >~/$k.id
vx machine wait $M running >/dev/null
if [ $k = long ]; then
  vx machine fs write $M /job --mode 755 --input $p7/job.sh; vx machine fs write $M /pages --mode 755 --input ~/pages
else
  vx machine fs write $M /jobs.tgz --input ~/orm.tgz
  vx machine exec $M -- sh -c 'cd / && tar -xzf /jobs.tgz && rm /jobs.tgz && rm -rf /opt/orm'
  vx machine fs write $M /scene --mode 755 --input $p7/scene.sh; vx machine fs write $M /opt/work/heavy.sh --mode 755 --input $p7/heavy.sh
fi
vx machine fs write $M /mulligan-agent --mode 755 --input ~/mulligan/mulligan-agent
vx machine exec $M -- sync
vx machine stop $M >/dev/null; vx machine wait $M stopped >/dev/null
echo commands | sudo tee /run/virtax/rewind/$M >/dev/null
vx machine start $M >/dev/null; vx machine wait $M running >/dev/null
[ $k = long ] || vx machine exec $M -- timeout 60 sh -c 'until test -s /tmp/heavy-ready; do sleep 0.1; done'
echo "$k $M ready"

# Then the run, on the server.
cd ~/mulligan; p7=~/mulligan-src/evidence/phase-7/scripts; P=~/mulligan-src/.venv/bin/python
if [ $k = long ]; then sudo $P $p7/long.py /run/virtax/rewind/$M.run 1000 steady 20
else sed 's/range(1, 21)/range(1, 2)/' $p7/scenes.py >~/scenes1.py; sudo $P ~/scenes1.py /run/virtax/rewind/$M.run; fi
echo "exit $?"
echo "guest boot log:"; vx machine logs $M 2>/dev/null | tail -3
echo "host kernel, warnings since the start:"; sudo dmesg --level=err,warn | grep -iE 'kvm|bug|virtax|loop|panic' | tail
