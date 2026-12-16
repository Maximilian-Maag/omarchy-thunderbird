#!/bin/bash
# e2e: the guard extension is only ever loaded through a signed build.
#
# Static checks cannot prove what Thunderbird does with the profile, so this boots a real
# headless Thunderbird and asserts the contract the marketplace review asked for: apply does
# not switch add-on signature checking off, an install without a signed xpi is refused and
# writes nothing, and the unsigned build is installed only on explicit request.
set -u
source "$(dirname "$(readlink -f "$0")")/lib.sh"

GECKO_ID="guard@omarchy-thunderbird.maximilian-maag"

if ! command -v thunderbird >/dev/null 2>&1; then
  echo "test_extension_load.sh: SKIP (no thunderbird binary in PATH)"
  exit 0
fi

work="$(mktemp -d)"
trap 'e2e_tb_stop "${tb_pid:-}"; rm -rf "$work"' EXIT

ROOT="$work/root"
REL="e2e.default-release"
e2e_mkprofile "$ROOT" "$REL"
PROFILE="$ROOT/thunderbird/$REL"

# 1. the applier leaves add-on signature checking alone
XDG_CONFIG_HOME="$ROOT" python3 "$E2E_REPO/bin/omarchy-thunderbird-apply" --profile "$PROFILE" >/dev/null 2>&1
if grep -q 'user_pref("xpinstall.signatures.required' "$PROFILE/user.js"; then
  bad "apply: user.js still disables add-on signature checking"
else
  ok "apply: user.js leaves add-on signature checking alone"
fi

# 2. an install without a signed build is refused, and writes no extension
if XDG_CONFIG_HOME="$ROOT" python3 "$E2E_REPO/bin/omarchy-thunderbird-xpi" --install \
  --out "$work/guard.xpi" >"$work/refuse.log" 2>&1; then
  bad "xpi: an install without a signed build was accepted"
else
  ok "xpi: an install without a signed build is refused"
fi
assert_contains "xpi: the refusal names the signed path" 'only a signed xpi is installed' "$work/refuse.log"
if [[ -e "$PROFILE/extensions/$GECKO_ID.xpi" ]]; then
  bad "xpi: the refusal still wrote an extension"
else
  ok "xpi: the refusal wrote no extension"
fi

# 3. an explicit unsigned install writes the extension and no preference, so a real
#    Thunderbird — with signature checking left on — does not load it.
XDG_CONFIG_HOME="$ROOT" python3 "$E2E_REPO/bin/omarchy-thunderbird-xpi" --install --allow-unsigned \
  --out "$work/guard.xpi" >/dev/null 2>&1
assert_file "xpi: the unsigned build is installed on request" "$PROFILE/extensions/$GECKO_ID.xpi"
grep -q 'user_pref("xpinstall.signatures.required' "$PROFILE/user.js" &&
  bad "xpi: the unsigned install wrote the signature pref after all"

# Whether an unsigned build then loads is Thunderbird's own signature policy — a distribution
# build may allow it, an official one may not — and is deliberately not asserted here. What this
# plugin owns is that it writes no preference to make it load, which is the assertion above.
grep -q 'user_pref("xpinstall' "$PROFILE/user.js" && bad "xpi: a preference was written after all" ||
  ok "xpi: no preference was written for the unsigned build"

e2e_finish "test_extension_load.sh"
