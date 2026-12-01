#!/bin/bash
# The system-wide mail registrations, driven through the real install.sh.
#
# install.sh performs these writes itself with fixed argv. It must never hand root
# a pathname from this checkout: the checkout is user-writable, so a same-user
# process could replace such a file while the sudo/pkexec authorization is pending
# and have root run its code. The assertions here are therefore (a) the writes
# themselves, run against a throwaway tree with sudo stubbed to run in place, and
# (b) that no privileged invocation executes an interpreter or a checkout path.
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
INSTALL="$REPO/install.sh"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

pass=0; fail=0
ok()  { pass=$((pass + 1)); printf '  ok    %s\n' "$1"; }
bad() { fail=$((fail + 1)); printf '  FAIL  %s\n' "$1"; }
check() {  # check <name> <expected> <actual>
  if [[ $2 == "$3" ]]; then ok "$1"; else bad "$1 (want [$2] got [$3])"; fi
}

TB_DESKTOP="org.mozilla.Thunderbird.desktop"
MAIL_MIMES=(
  x-scheme-handler/mailto
  message/rfc822
  text/calendar
  text/vcard
  text/x-vcard
  x-scheme-handler/webcal
  x-scheme-handler/webcals
  x-scheme-handler/mid
)

# ── the static contract: nothing in this checkout is executed as root ─────────
printf 'privilege boundary\n'
if [[ -e $REPO/bin/set-system-default ]]; then
  bad "bin/set-system-default still exists — a root-run script inside a user-writable checkout"
else
  ok "there is no root-run helper script in the checkout"
fi

# Every privileged call must name a system utility. An interpreter, a relative
# path or a path under $PLUGIN_DIR is the pattern this repository must not ship.
if grep -qE '^[[:space:]]*as_root[[:space:]]+(bash|sh|source|exec|python3?|perl|env|\./|"\$(PLUGIN_DIR|PWD)|/)' "$INSTALL"; then
  bad "install.sh hands root an interpreter or a pathname"
  grep -nE '^[[:space:]]*as_root[[:space:]]+(bash|sh|source|exec|python3?|perl|env|\./|"\$(PLUGIN_DIR|PWD)|/)' "$INSTALL" | sed 's/^/         /'
else
  ok "no privileged call executes an interpreter or a checkout path"
fi

# The writes themselves are fixed argv: allowlist what may follow as_root.
while IFS= read -r line; do
  cmd="$(sed -E 's/^[[:space:]]*as_root[[:space:]]+//' <<<"$line" | awk '{print $1}')"
  case $cmd in
    install|tee|cp|ln|mkdir|rm|chmod|chown|update-desktop-database) ok "as_root $cmd is a fixed system utility" ;;
    *) bad "as_root runs an unexpected command: $cmd" ;;
  esac
done < <(grep -E '^[[:space:]]*as_root[[:space:]]' "$INSTALL")

# ── the throwaway world ───────────────────────────────────────────────────────
printf 'system-wide registrations\n'
export HOME="$TMP/home"
mkdir -p "$HOME"
ETC_MIMEAPPS="$TMP/etc-xdg/mimeapps.list"
SYS_MIMEAPPS="$TMP/usr-share-applications/mimeapps.list"
XEMAIL_LINK="$TMP/usr-bin/x-email-client"
TB_BIN_FILE="$TMP/thunderbird-bin"
mkdir -p "$(dirname "$ETC_MIMEAPPS")" "$(dirname "$SYS_MIMEAPPS")" "$(dirname "$XEMAIL_LINK")"
printf '#!/bin/bash\nexit 0\n' >"$TB_BIN_FILE"; chmod +x "$TB_BIN_FILE"

export OMARCHY_TB_ETC_XDG_MIMEAPPS="$ETC_MIMEAPPS"
export OMARCHY_TB_SYS_MIMEAPPS="$SYS_MIMEAPPS"
export OMARCHY_TB_XEMAIL_LINK="$XEMAIL_LINK"
export OMARCHY_TB_BIN="$TB_BIN_FILE"

# sudo/pkexec run in place: every overridden target is under $TMP, so "root"
# writes land in the throwaway tree and the real /etc, /usr are never touched.
FAKEBIN="$TMP/fakebin"; mkdir -p "$FAKEBIN"
printf '#!/bin/bash\nexec "$@"\n' >"$FAKEBIN/sudo"
printf '#!/bin/bash\nexec "$@"\n' >"$FAKEBIN/pkexec"
printf '#!/bin/bash\nexit 0\n' >"$FAKEBIN/update-desktop-database"
chmod +x "$FAKEBIN"/*
export PATH="$FAKEBIN:$PATH"

run() { bash "$INSTALL" --system-default; }

# A list of the user's own, with no [Default Applications] header: the section is
# created and their entries are kept.
printf 'text/plain=org.gnome.TextEditor.desktop\n[Removed Associations]\nimage/png=foo.desktop\n' >"$ETC_MIMEAPPS"
# The Omarchy system list, with a header and a handler we must replace.
printf '[Default Applications]\ntext/plain=org.gnome.TextEditor.desktop\nx-scheme-handler/mailto=org.kde.kmail2.desktop\n' >"$SYS_MIMEAPPS"
sys_before="$(sha256sum "$SYS_MIMEAPPS" | cut -d' ' -f1)"

if ! out="$(run 2>&1)"; then
  bad "install.sh --system-default exited non-zero"
  printf '%s\n' "$out" | sed 's/^/        /'
fi

# /etc/xdg: header added once, our eight lines under it, the user's lines kept.
check 'the /etc/xdg list gains one [Default Applications] header' '1' "$(grep -c '^\[Default Applications\]$' "$ETC_MIMEAPPS")"
check 'the /etc/xdg list carries all eight mail mimes' '8' "$(grep -c "=$TB_DESKTOP\$" "$ETC_MIMEAPPS")"
check 'the user entry in /etc/xdg survives' '1' "$(grep -c '^text/plain=org.gnome.TextEditor.desktop$' "$ETC_MIMEAPPS")"
check 'the other section in /etc/xdg survives' '1' "$(grep -c '^\[Removed Associations\]$' "$ETC_MIMEAPPS")"
for mime in "${MAIL_MIMES[@]}"; do
  grep -qx "$mime=$TB_DESKTOP" "$ETC_MIMEAPPS" || bad "the /etc/xdg list is missing $mime"
done
ok "every mail mime is registered system-wide (including x-scheme-handler/mid)"

# /usr/share/applications: patched, original kept exactly once.
check 'the Omarchy list is patched' '8' "$(grep -c "=$TB_DESKTOP\$" "$SYS_MIMEAPPS")"
check 'the handler we replaced is gone' '0' "$(grep -c '^x-scheme-handler/mailto=org.kde.kmail2.desktop$' "$SYS_MIMEAPPS")"
check 'the unrelated entry survives' '1' "$(grep -c '^text/plain=org.gnome.TextEditor.desktop$' "$SYS_MIMEAPPS")"
if [[ -f ${SYS_MIMEAPPS}.bak.thunderbird ]]; then
  check 'the .bak is byte-identical to what the system shipped' "$sys_before" \
    "$(sha256sum "${SYS_MIMEAPPS}.bak.thunderbird" | cut -d' ' -f1)"
else
  bad "no .bak was kept for the Omarchy list"
fi

# The x-email-client link.
if [[ -L $XEMAIL_LINK ]]; then
  check 'x-email-client points at the Thunderbird binary' "$TB_BIN_FILE" "$(readlink "$XEMAIL_LINK")"
else
  bad "x-email-client was not linked"
fi

# A second run changes nothing and does not stack a second .bak.
etc_after="$(sha256sum "$ETC_MIMEAPPS" | cut -d' ' -f1)"
sys_after="$(sha256sum "$SYS_MIMEAPPS" | cut -d' ' -f1)"
run >/dev/null 2>&1
check 'a second run leaves the /etc/xdg list byte-identical' "$etc_after" "$(sha256sum "$ETC_MIMEAPPS" | cut -d' ' -f1)"
check 'a second run leaves the Omarchy list byte-identical' "$sys_after" "$(sha256sum "$SYS_MIMEAPPS" | cut -d' ' -f1)"
check 'the .bak is not overwritten by a second run' "$sys_before" \
  "$(sha256sum "${SYS_MIMEAPPS}.bak.thunderbird" | cut -d' ' -f1)"

# A missing /etc/xdg list is created rather than failing.
rm -f "$ETC_MIMEAPPS"
run >/dev/null 2>&1
check 'a missing /etc/xdg list is created' '8' "$(grep -c "=$TB_DESKTOP\$" "$ETC_MIMEAPPS")"

printf '\ninstaller system-default contract: %d passed, %d failed\n' "$pass" "$fail"
(( fail == 0 ))
