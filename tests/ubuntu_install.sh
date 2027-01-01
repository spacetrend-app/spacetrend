#!/bin/bash
# Installs the real package on a throwaway Ubuntu 22.04 machine and checks its whole life cycle.
# It creates users and folders and must run as root: use it on a CI runner only.
#   sudo tests/ubuntu_install.sh <package.deb> <newer package.deb> plain|linked
# "linked" imitates TOS: the app folder is a link to a data volume and /var/api a link to /tmp/api.
set -euo pipefail
DEB=$1 NEWER=$2 LAYOUT=$3 ID=spacetrend DIR=/usr/local/spacetrend REAL=/usr/local/spacetrend SOCK=/var/api/spacetrend.sock
[ "${CI:-}" = true ] || { echo "refusing to run outside CI"; exit 1; }

FAILED=0
ok()  { echo "PASS  $1"; }
bad() { echo "FAIL  $1"; FAILED=1; }
check() { local name=$1; shift; if "$@" >/dev/null 2>&1; then ok "$name"; else bad "$name"; fi; }
api() { # method path [body]
    curl -s --max-time 20 --unix-socket "$SOCK" -X "$1" -H 'Content-Type: application/json' \
        -H 'Cookie: TMSESSNAME=ci; X-Csrf-Token=ci' -H 'X-Csrf-Token: ci' ${3:+-d "$3"} "http://localhost/v2/proxy/$ID/$2"
}
code() { curl -s -o /dev/null -w '%{http_code}' --max-time 20 --unix-socket "$SOCK" "http://localhost/v2/proxy/$ID/$1"; }
up() { for _ in $(seq 20); do [ "$(code health)" = 200 ] && return 0; sleep 0.5; done; return 1; }
version() { api GET health | python3 -c 'import json,sys; print(json.load(sys.stdin)["version"])'; }
scan() {
    local before after
    before=$(api GET status | python3 -c 'import json,sys; print((json.load(sys.stdin)["last_scan"] or {}).get("id"))')
    api POST scan '{}' >/dev/null
    for _ in $(seq 60); do
        after=$(api GET status | python3 -c 'import json,sys; d=json.load(sys.stdin); print(None if d["running"] else (d["last_scan"] or {}).get("id"))')
        [ "$after" != None ] && [ "$after" != "$before" ] && return 0
        sleep 0.5
    done; return 1
}

echo "== $(lsb_release -ds) $(uname -m) $(/usr/bin/python3 -V) systemd $(systemctl --version | head -1 | cut -d' ' -f2) layout=$LAYOUT"
# What TOS does before it installs a package
useradd --system --user-group --no-create-home --shell /usr/sbin/nologin $ID
mkdir -p /Volume1/photos/2026 /Volume1/private /Volume1/@apps
head -c 30000000 /dev/zero > /Volume1/photos/2026/a.bin
head -c 1000 /dev/zero > /Volume1/private/secret.txt
chmod 755 /Volume1 /Volume1/photos /Volume1/photos/2026; chmod 700 /Volume1/private
if [ "$LAYOUT" = linked ]; then
    REAL="/Volume1/@apps/$ID"; mkdir -p "$REAL" /tmp/api; chmod 1777 /tmp/api
    ln -s "$REAL" $DIR; ln -s /tmp/api /var/api
else
    mkdir -p /var/api; chmod 1777 /var/api
fi

# The guide forbids a package to put units into /etc/systemd/system: TOS registers the one in the app folder.
# How and when TOS does that is not documented; this link only stands in for it.
ln -s "$DIR/init.d/$ID.service" /run/systemd/system/$ID.service

echo "== install"
check "dpkg installs the package" dpkg -i "$DEB"
check "unit file passes systemd-analyze" systemd-analyze verify $DIR/init.d/$ID.service
check "service is enabled" systemctl is-enabled $ID
if up; then ok "service answers on its socket"; else
    bad "service answers on its socket"; systemctl status $ID --no-pager || true; journalctl -u $ID --no-pager | tail -30; exit 1
fi
[ "$(ps -o user:32= -p "$(systemctl show $ID -p MainPID --value)")" = $ID ] && ok "runs as its own user" || bad "runs as its own user"
[ "$(code index.html)" = 200 ] && ok "page is served" || bad "page is served"
[ "$(code status)" = 401 ] && ok "refuses requests without a session" || bad "refuses requests without a session"
[ -z "$(ss -Hltnp | grep $ID || true)" ] && ok "opens no network port" || bad "opens no network port"

echo "== scan"
api GET settings | python3 -m json.tool | head -40
api POST settings '{"shares": ["/Volume1/photos"], "large_mb": 1}'; echo
check "first scan finishes" scan
# Comparisons need a day between two scans, so the first ones are moved back in time
systemctl stop $ID
python3 - "$REAL/data/$ID.db" <<'PY'
import sqlite3, sys
db = sqlite3.connect(sys.argv[1])
with db:
    db.execute("UPDATE scans SET started=started-90000, finished=finished-90000")
    db.execute("UPDATE volume_samples SET ts=ts-90000")
PY
chown $ID:$ID "$REAL"/data/*; systemctl start $ID; check "answers after the clock change" up
head -c 50000000 /dev/zero > /Volume1/photos/2026/b.bin; chmod 644 /Volume1/photos/2026/*
check "second scan finishes" scan
api GET status | python3 -m json.tool | head -60
api GET volumes | grep -q Volume1 && ok "reports the volume" || bad "reports the volume"
api GET 'growth?days=1' | tee /tmp/growth.json | head -c 1500; echo
grep -q b.bin /tmp/growth.json && ok "finds the new large file" || bad "finds the new large file"
[ -s /Volume1/photos/2026/a.bin ] && ok "user files untouched" || bad "user files untouched"

echo "== restart and upgrade"
systemctl restart $ID; check "answers after a restart" up
OLD=$(version)
check "dpkg upgrades the package" dpkg -i "$NEWER"
check "answers after the upgrade" up
[ "$(version)" != "$OLD" ] && ok "new version is running ($OLD -> $(version))" || bad "new version is running"
api GET settings | grep -q '"shares": \["/Volume1/photos"\]' && ok "settings survive the upgrade" || bad "settings survive the upgrade"
systemctl show $ID -p NRestarts -p MemoryCurrent -p MemoryMax
journalctl -u $ID --no-pager | tail -30

echo "== remove and purge"
check "dpkg removes the package" dpkg --remove $ID
systemctl is-active $ID >/dev/null 2>&1 && bad "service is stopped" || ok "service is stopped"
[ -e $SOCK ] && bad "socket is gone" || ok "socket is gone"
[ -e "$REAL" ] && bad "history and program are deleted on remove" || ok "history and program are deleted on remove"
[ -e $DIR ] && echo "app folder path still exists" || echo "dpkg removed the app folder path"
[ $REAL = $DIR ] || [ -L $DIR ] || { mkdir -p "$REAL"; ln -s "$REAL" $DIR; }      # TOS prepares the folder again
check "dpkg installs it again" dpkg -i "$NEWER"
check "answers after the new installation" up
api GET settings | grep -q '"shares": \[\]' && ok "starts empty again" || bad "starts empty again"
dpkg --remove $ID; check "dpkg purges the package" dpkg --purge $ID
[ -e "$REAL/data" ] && bad "history is deleted on purge" || ok "history is deleted on purge"
echo "left in the app folder:"; ls -laR "$REAL/" 2>/dev/null || echo "(nothing)"
rm -f /run/systemd/system/$ID.service; systemctl daemon-reload
[ -z "$(find /etc/systemd /run/systemd/system -name "*$ID*")" ] && ok "no systemd links are left" || bad "no systemd links are left"
exit $FAILED
