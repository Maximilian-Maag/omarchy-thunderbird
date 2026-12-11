#!/bin/bash
# The system-wide mail registrations, driven through the real install.sh.
#
# install.sh performs these writes itself with fixed argv. It must never hand root
# a pathname from this checkout: the checkout is user-writable, so a same-user
# process could replace such a file while the sudo/pkexec authorization is pending
# and have root run its code. The assertions here are therefore (a) the writes
# themselves, run against a throwaway tree with sudo stubbed to run in place, (b)
# that no privileged invocation executes an interpreter or a checkout path, and (c)
# that a failed write leaves the live file alone instead of truncating it.
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
INSTALL="$REPO/install.sh"
TMP="$(mktemp -d)" || { echo "cannot create a temporary directory" >&2; exit 1; }
[[ -d $TMP ]] || { echo "temporary directory is not usable: $TMP" >&2; exit 1; }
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

# Every privileged call, wherever it sits on its line. A scan anchored at the
# start of the line would miss `printf '' | as_root bash -c …`, which is exactly
# the shape this repository must not ship.
as_root_calls() {
  awk '
    /^[[:space:]]*#/ { next }
    {
      rest = $0
      while ((i = index(rest, "as_root")) > 0) {
        rest = substr(rest, i + 7)
        if (rest ~ /^[[:space:]]*\(/) continue          # the function definition
        sub(/^[[:space:]]+/, "", rest)
        split(rest, w, /[[:space:]]+/)
        print NR "\t" w[1]
      }
    }
  ' "$INSTALL"
}

unexpected=0
while IFS=$'\t' read -r line cmd; do
  case $cmd in
    install|tee|cp|ln|mv|mkdir|rm|chmod|chown|update-desktop-database) ;;
    *) bad "install.sh:$line runs a privileged command that is not a fixed system utility: [$cmd]"; unexpected=1 ;;
  esac
done < <(as_root_calls)
(( unexpected )) || ok "every as_root call runs a fixed system utility, wherever it appears on the line"

# ── the throwaway world ───────────────────────────────────────────────────────
printf 'system-wide registrations\n'
export HOME="$TMP/home"
mkdir -p "$HOME" || exit 1
ETC_MIMEAPPS="$TMP/etc-xdg/mimeapps.list"
SYS_MIMEAPPS="$TMP/usr-share-applications/mimeapps.list"
XEMAIL_LINK="$TMP/usr-bin/x-email-client"
TB_BIN_FILE="$TMP/thunderbird-bin"
mkdir -p "$(dirname "$ETC_MIMEAPPS")" "$(dirname "$SYS_MIMEAPPS")" "$(dirname "$XEMAIL_LINK")" || exit 1
printf '#!/bin/bash\nexit 0\n' >"$TB_BIN_FILE" || exit 1
chmod +x "$TB_BIN_FILE" || exit 1
[[ -x $TB_BIN_FILE ]] || { echo "cannot make the stub binary executable" >&2; exit 1; }

# The path overrides above are honoured only in this explicit test mode: without it
# install.sh keeps the fixed system destinations, so a caller cannot redirect a root
# write just by exporting one (see the negative case at the end of this file).
export OMARCHY_TB_TEST_ROOT=1
export OMARCHY_TB_ETC_XDG_MIMEAPPS="$ETC_MIMEAPPS"
export OMARCHY_TB_SYS_MIMEAPPS="$SYS_MIMEAPPS"
export OMARCHY_TB_XEMAIL_LINK="$XEMAIL_LINK"
export OMARCHY_TB_BIN="$TB_BIN_FILE"

# sudo/pkexec run in place: every overridden target is under $TMP, so "root"
# writes land in the throwaway tree and the real /etc, /usr are never touched.
# If the stubs cannot be built the run would reach the real sudo, so stop here.
FAKEBIN="$TMP/fakebin"; mkdir -p "$FAKEBIN" || exit 1
stub() {  # stub <name> <body>
  printf '#!/bin/bash\n%s\n' "$2" >"$FAKEBIN/$1" || exit 1
  chmod +x "$FAKEBIN/$1" || exit 1
  [[ -x $FAKEBIN/$1 ]] || { echo "cannot make the $1 stub executable" >&2; exit 1; }
}
stub sudo 'exec "$@"'
stub pkexec 'exec "$@"'
stub update-desktop-database 'exit 0'
export PATH="$FAKEBIN:$PATH"

# A failed run is a failed test, not a silent no-op: without this the hash
# comparisons below would still pass on files the installer never touched.
run() {  # run <label> — must exit zero
  local label="$1" out
  if ! out="$(bash "$INSTALL" --system-default 2>&1)"; then
    bad "$label exited non-zero"
    printf '%s\n' "$out" | sed 's/^/        /'
  fi
}
run_fail() {  # run_fail <label> — must exit non-zero
  local label="$1" out
  if out="$(bash "$INSTALL" --system-default 2>&1)"; then
    bad "$label exited zero, and reported success"
  else
    ok "$label exits non-zero"
  fi
}

# A list of the user's own, with no [Default Applications] header: the section is
# created and their entries are kept.
printf 'text/plain=org.gnome.TextEditor.desktop\n[Removed Associations]\nimage/png=foo.desktop\n' >"$ETC_MIMEAPPS"
# The Omarchy system list, with a header and a handler we must replace.
printf '[Default Applications]\ntext/plain=org.gnome.TextEditor.desktop\nx-scheme-handler/mailto=org.kde.kmail2.desktop\n' >"$SYS_MIMEAPPS"
sys_before="$(sha256sum "$SYS_MIMEAPPS" | cut -d' ' -f1)"

run "install.sh --system-default"

# /etc/xdg: header added once, our eight lines under it, the user's lines kept.
check 'the /etc/xdg list gains one [Default Applications] header' '1' "$(grep -c '^\[Default Applications\]$' "$ETC_MIMEAPPS")"
check 'the /etc/xdg list carries all eight mail mimes' '8' "$(grep -c "=$TB_DESKTOP\$" "$ETC_MIMEAPPS")"
check 'the user entry in /etc/xdg survives' '1' "$(grep -c '^text/plain=org.gnome.TextEditor.desktop$' "$ETC_MIMEAPPS")"
check 'the other section in /etc/xdg survives' '1' "$(grep -c '^\[Removed Associations\]$' "$ETC_MIMEAPPS")"
for mime in "${MAIL_MIMES[@]}"; do
  grep -qx "$mime=$TB_DESKTOP" "$ETC_MIMEAPPS" || bad "the /etc/xdg list is missing $mime"
done
ok "every mail mime is registered system-wide (including x-scheme-handler/mid)"
check 'no staging file is left behind' '0' "$(ls -A "$(dirname "$ETC_MIMEAPPS")" | grep -c 'omarchy-new' || true)"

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
run "the second run"
check 'a second run leaves the /etc/xdg list byte-identical' "$etc_after" "$(sha256sum "$ETC_MIMEAPPS" | cut -d' ' -f1)"
check 'a second run leaves the Omarchy list byte-identical' "$sys_after" "$(sha256sum "$SYS_MIMEAPPS" | cut -d' ' -f1)"
check 'the .bak is not overwritten by a second run' "$sys_before" \
  "$(sha256sum "${SYS_MIMEAPPS}.bak.thunderbird" | cut -d' ' -f1)"

# A missing /etc/xdg list is created rather than failing.
rm -f "$ETC_MIMEAPPS"
run "the run that creates the /etc/xdg list"
check 'a missing /etc/xdg list is created' '8' "$(grep -c "=$TB_DESKTOP\$" "$ETC_MIMEAPPS")"

# ── a failed write must not touch the live file ───────────────────────────────
# `tee` into the destination truncates it before it writes a byte, so a failing or
# interrupted write leaves the file empty or half-written and the retry reads the
# damaged file. The write is staged and renamed instead; this asserts that a writer
# which truncates and then fails leaves the live file exactly as it was.
printf 'text/plain=org.gnome.TextEditor.desktop\n[Default Applications]\nimage/png=foo.desktop\n' >"$ETC_MIMEAPPS"
etc_before_fail="$(sha256sum "$ETC_MIMEAPPS" | cut -d' ' -f1)"
stub sudo 'if [[ ${1:-} == tee ]]; then : >"${3:-/dev/null}"; exit 1; fi; exec "$@"'
run_fail "the run whose writer fails"
check 'a failed write leaves the live list byte-identical' "$etc_before_fail" \
  "$(sha256sum "$ETC_MIMEAPPS" | cut -d' ' -f1)"
check 'a failed write leaves no staging file behind' '0' \
  "$(ls -A "$(dirname "$ETC_MIMEAPPS")" | grep -c 'omarchy-new' || true)"
stub sudo 'exec "$@"'

# ── no Thunderbird, no change ────────────────────────────────────────────────
# Writing the lists for a binary that is not installed points the desktop at
# nothing, so it has to fail before the first write.
printf '[Default Applications]\ntext/plain=org.gnome.TextEditor.desktop\n' >"$ETC_MIMEAPPS"
etc_before_absent="$(sha256sum "$ETC_MIMEAPPS" | cut -d' ' -f1)"
OMARCHY_TB_BIN="$TMP/no-such-thunderbird" run_fail "the run with no Thunderbird installed"
check 'a missing binary leaves the list byte-identical' "$etc_before_absent" \
  "$(sha256sum "$ETC_MIMEAPPS" | cut -d' ' -f1)"

# ── a failing link is not swallowed ──────────────────────────────────────────
stub sudo 'if [[ ${1:-} == ln ]]; then exit 1; fi; exec "$@"'
run_fail "the run whose link fails"
stub sudo 'exec "$@"'

# ── the truncating-writer case ───────────────────────────────────────────────
# The same guarantee from the other side: a writer that empties whatever path it is
# handed cannot lose the entries already in the file, because it is never handed the
# live file.
printf 'text/plain=org.gnome.TextEditor.desktop\n[Default Applications]\nimage/png=foo.desktop\n' >"$ETC_MIMEAPPS"
stub sudo 'if [[ ${1:-} == tee ]]; then : >"${3:-/dev/null}"; fi; exec "$@"'
run "the run with a truncating writer"
check 'the entries that were in the file survive a truncating writer' '1' \
  "$(grep -c '^text/plain=org.gnome.TextEditor.desktop$' "$ETC_MIMEAPPS")"
check 'and the other section survives too' '1' "$(grep -c '^image/png=foo.desktop$' "$ETC_MIMEAPPS")"

# ── the overrides are not root destinations outside test mode ────────────────
# A same-user process can export OMARCHY_TB_ETC_XDG_MIMEAPPS as easily as this suite can.
# Without OMARCHY_TB_TEST_ROOT the write must still target the fixed system path, so the
# recorded privileged argv names /etc/xdg/mimeapps.list and never the caller's tree.
printf 'overrides do not redirect a privileged write\n'
RECORD="$TMP/recorded-argv"
ARGV_BIN="$TMP/fakebin-argv"
mkdir -p "$ARGV_BIN"
printf '#!/bin/bash\nprintf "%%s\\n" "$*" >>"%s"\nexit 0\n' "$RECORD" >"$ARGV_BIN/sudo"
printf '#!/bin/bash\nexit 0\n' >"$ARGV_BIN/thunderbird"
printf '#!/bin/bash\nexit 0\n' >"$ARGV_BIN/update-desktop-database"
chmod +x "$ARGV_BIN/sudo" "$ARGV_BIN/thunderbird" "$ARGV_BIN/update-desktop-database"
env -u OMARCHY_TB_TEST_ROOT PATH="$ARGV_BIN:/usr/bin:/bin" bash "$INSTALL" --system-default >/dev/null 2>&1
fixed_hits="$(grep -c '/etc/xdg/mimeapps.list' "$RECORD" 2>/dev/null || true)"
caller_hits="$(grep -cF -- "$ETC_MIMEAPPS" "$RECORD" 2>/dev/null || true)"
(( fixed_hits > 0 )) && ok "the privileged write names the fixed /etc/xdg path ($fixed_hits calls)" \
  || bad "no privileged call named /etc/xdg/mimeapps.list"
check 'the caller-supplied path is never a root destination' '0' "${caller_hits:-0}"

printf '\ninstaller system-default contract: %d passed, %d failed\n' "$pass" "$fail"
(( fail == 0 ))
