#!/bin/bash
# Situations that may exist on TOS but not on a tidy Ubuntu. Each starts from a clean system.
# It creates users and folders and must run as root: use it on a CI runner only.
#   sudo CI=true tests/ubuntu_tos.sh <package.deb> <older package.deb>
# Exit code: the number of failed checks.
set -uo pipefail
DEB=$1 OLDER=$2 ID=spacetrend DIR=/usr/local/spacetrend REAL=/Volume1/@apps/spacetrend SOCK=/var/api/spacetrend.sock
[ "${CI:-}" = true ] || { echo "refusing to run outside CI"; exit 1; }

FAILED=0
check() { local name=$1; shift; if "$@" >/dev/null 2>&1; then echo "PASS  $name"; else echo "FAIL  $name"; FAILED=$((FAILED + 1)); fi; }
code() { curl -s -o /dev/null -w '%{http_code}' --max-time 5 --unix-socket $SOCK "http://localhost/v2/proxy/$ID/$1"; }
answers() { for _ in $(seq 24); do [ "$(code health)" = 200 ] && return 0; sleep 0.5; done; return 1; }
healthy() { curl -s --max-time 5 --unix-socket $SOCK "http://localhost/v2/proxy/$ID/health" | grep -q '"status": "ok"'; }
active() { [ "$(systemctl is-active $ID)" = active ]; }
page() { [ "$(code index.html)" = 200 ] && [ "$(code app.js)" = 200 ]; }
page_files() { [ -s $DIR/index.html ] && [ -s $DIR/app.js ] && [ -s $DIR/styles.css ]; }
running() { check "$1: service is active" active; check "$1: service answers" answers; check "$1: database works" healthy; check "$1: page opens" page; }
why() { systemctl show $ID -p LoadState -p Result -p ExecMainStatus | tr '\n' ' '; echo; journalctl -u $ID --no-pager -n 4 -o cat 2>/dev/null | sed 's/^/      /'; }
api() { curl -s --max-time 10 --unix-socket $SOCK -X "$1" -H 'Content-Type: application/json' -H 'Cookie: TMSESSNAME=ci; X-Csrf-Token=ci' -H 'X-Csrf-Token: ci' ${3:+-d "$3"} "http://localhost/v2/proxy/$ID/$2"; }

user() { useradd --system --user-group --no-create-home --shell /usr/sbin/nologin "$@" $ID; }
register() { ln -sfn $DIR/init.d/$ID.service /run/systemd/system/$ID.service; systemctl daemon-reload; }
clean() {
    systemctl stop $ID; dpkg --purge $ID; userdel $ID
    rm -rf $DIR $REAL /var/api /tmp/api /run/systemd/system/$ID.service /etc/systemd/system/$ID.service
    find /etc/systemd /run/systemd -name "$ID.service" -delete
    systemctl daemon-reload; systemctl reset-failed
} >/dev/null 2>&1
begin() { # the layout described in the TOS guide
    clean; echo; echo "== $1"
    mkdir -p /Volume1/photos $REAL /tmp/api; chmod 1777 /tmp/api
    ln -s $REAL $DIR; ln -s /tmp/api /var/api
}

begin "normal installation"
user; register; dpkg -i "$DEB" >/dev/null 2>&1; running normal; why
for path in data logs; do check "permissions: $path is private to the app user" [ "$(stat -c '%U %a' $DIR/$path)" = "$ID 700" ]; done
check "permissions: database is private" [ "$(stat -c '%U %a' $DIR/data/$ID.db)" = "$ID 600" ]
check "permissions: the app user cannot change program, page or unit" [ -z "$(find $REAL -path $REAL/data -prune -o -path $REAL/logs -prune -o \( -user $ID -o -perm /022 \) -print)" ]
check "permissions: the process does not run as root" [ "$(ps -o user:32= -p "$(systemctl show $ID -p MainPID --value)" | tr -d ' ')" = $ID ]

echo "== stop and start again and again"
for _ in $(seq 8); do systemctl stop $ID; systemctl start $ID; done
running "eight restarts in a row"; why
systemctl stop $ID; check "stop works" [ "$(systemctl is-active $ID)" = inactive ]; check "socket is gone after stop" [ ! -e $SOCK ]

echo "== restart of the NAS: /tmp is empty, nothing has created /tmp/api yet"
rm -rf /tmp/api; systemctl reset-failed; systemctl daemon-reload
check "starts at boot" systemctl is-enabled $ID
systemctl start multi-user.target; systemctl start $ID; running "after boot"; why

echo "== something empties the socket folder while the app runs"
[ -d /tmp/api ] || { mkdir -m 1777 /tmp/api; systemctl start $ID; }
rm -f $SOCK; sleep 8; running "socket removed"

begin "TOS keeps config.ini for itself"
user; register; dpkg -i "$DEB" >/dev/null 2>&1; chown root:root $DIR/config.ini; chmod 600 $DIR/config.ini
systemctl reset-failed; systemctl restart $ID; running "private config.ini"; why

begin "the unit is not registered before postinst runs"
user; dpkg -i "$DEB" >/dev/null 2>&1; running unregistered; why
echo "   TOS registers it afterwards"; mkdir -p /etc/systemd/system; ln -s $DIR/init.d/$ID.service /etc/systemd/system/$ID.service
systemctl daemon-reload; check "enable works" systemctl enable $ID; systemctl restart $ID; running "registered late"
check "stop works" systemctl stop $ID

begin "the app user is created after the package was unpacked"
register; dpkg -i "$DEB" >/dev/null 2>&1; user; systemctl reset-failed; systemctl start $ID; running "late user"; why

begin "the page archive cannot be unpacked"
user; register; mkdir -p /tmp/nobz; printf '#!/bin/sh\nexit 1\n' > /tmp/nobz/tar; cp /tmp/nobz/tar /tmp/nobz/bzip2; chmod 755 /tmp/nobz/*
mv /usr/bin/bzip2 /usr/bin/bzip2.off; dpkg -i "$DEB" >/dev/null 2>&1; mv /usr/bin/bzip2.off /usr/bin/bzip2
check "page files are there" page_files

begin "update from the older version, new user number"
user; register; dpkg -i "$OLDER" >/dev/null 2>&1; answers; api POST settings '{"warn_days": 77}' >/dev/null
systemctl stop $ID; userdel $ID; user --uid 987; systemctl reset-failed
dpkg -i "$DEB" >/dev/null 2>&1; running update; why
check "settings survive" sh -c "$(declare -f api); ID=$ID SOCK=$SOCK; api GET settings | grep -q '\"warn_days\": 77'"

begin "App Center removes the package without purge"
user; register; dpkg -i "$DEB" >/dev/null 2>&1; answers
systemctl stop $ID; check "dpkg --remove works" dpkg --remove $ID
check "no process is left" [ -z "$(pgrep -u $ID)" ]
check "no socket is left" [ ! -e $SOCK ]
check "nothing is left in the app folder" [ -z "$(ls -A $REAL 2>/dev/null)$(ls -A $DIR 2>/dev/null)" ]
check "no start-up link is left" [ -z "$(find /etc/systemd -name "$ID*")" ]
check "user files are untouched" [ -d /Volume1/photos ]
check "dpkg --purge works as well" dpkg --purge $ID
clean
echo; echo "$FAILED checks failed"; exit $((FAILED > 100 ? 100 : FAILED))
