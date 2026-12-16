# omarchy-thunderbird

[Thunderbird](https://www.thunderbird.net/) configured for [Omarchy](https://omarchy.org/) — all 22 stock themes (chrome *and* message body), privacy and notification defaults, an unread-mail bar widget, and system-wide mailto registration.

## Features

| Feature | Details |
|---------|---------|
| **Omarchy themes** | Full chrome + message-body coverage for all 22 stock themes, plus any other theme (custom, or added later) derived from its own `colors.toml`. Applied by rendering the active theme into `userChrome.css`, so it works with **no userChromeJS loader** |
| **Instant reload** | `omarchy-thunderbird-reload` applies the current theme and restarts Thunderbird so the change is visible now (Thunderbird reads the stylesheet at startup) |
| **Unread bar widget** | Unread count in the Omarchy bar (`maximilian-maag.thunderbird`); click to open Thunderbird |
| **Guard extension** | Scores every message for scam/phishing risk; tags suspect mail `suspicious`, warns, and shows an in-message banner |
| **Auto-sort** | Rules tag and file arriving mail; an unmatched destination tags only, never guesses |
| **Comms widget** | Unread mail + next calendar event in the bar; pushed on change, not polled |
| **Config as code** | Tags and preferences declared in `config/`, rendered into the profile — reviewable and tested |
| **Privacy defaults** | Remote content blocked, telemetry off, crash reporter disabled |
| **Notification defaults** | No message preview on alerts, no Thunderbird chime, unread count in the badge |
| **Identity defaults** | No signature on replies, no OpenPGP reminder, system GnuPG allowed as OpenPGP backend, no start page |
| **System default** | Registers Thunderbird for mailto, message/rfc822, calendar, vCard at user, `/etc/xdg/`, and Omarchy system level |
| **Sane UI defaults** | Wide layout, threaded view, date-descending sort |
| **Policies** | The plugin's managed prefs are **merged** into `/usr/lib/thunderbird/distribution/policies.json`; an administrator's keys and values are kept |
| **Autostart + workspace** | Starts at login and opens on workspace 4 (silent — does not steal focus) |

## Plugin

| Field | Value |
|-------|-------|
| Plugin id | `maximilian-maag.thunderbird` |
| Kind | `bar-widget` — entry point `shell/BarWidget.qml` (the unread count) |
| Licence | MIT |
| Requires | Omarchy with `omarchy-shell`; `thunderbird` (installed by `install.sh`) |
| Elevates | `install.sh` needs sudo for the system-wide mail registrations only. The widget backends are linked onto the user's own `PATH` (`~/.local/bin`), and `policies.json` is merged in place. Each elevated step is a fixed-argv call from `install.sh`; no script in this checkout is ever run as root |

The id used to be `Maximilian-Maag.thunderbird`; the marketplace requires lowercase
community ids, so it changed before the listing existed. Re-running `install.sh` moves
an old install — the copy under the old id is removed and the id in
`~/.config/omarchy/shell.json` is renamed — so the widget keeps its place in the bar.
`omarchy plugin remove maximilian-maag.thunderbird` is the removal path for the plugin
itself; `install.sh --uninstall` reverses the configuration it wrote.

## Installation

### Via `omarchy plugin add` (recommended)

```bash
omarchy plugin add https://github.com/Maximilian-Maag/omarchy-thunderbird --yes
bash ~/.config/omarchy/plugins/maximilian-maag.thunderbird/install.sh
```

### Manual

```bash
git clone https://github.com/Maximilian-Maag/omarchy-thunderbird \
    ~/.config/omarchy/plugins/maximilian-maag.thunderbird
bash ~/.config/omarchy/plugins/maximilian-maag.thunderbird/install.sh
```

The install script:
1. Installs Thunderbird via `omarchy pkg add`
2. Finds or creates the default profile
3. Applies `user.js` preferences (merged non-destructively)
4. Renders `userChrome.css` + `userContent.css` for the current theme
5. Links the widget backends (`omarchy-thunderbird-unread` and its siblings) into
   `~/.local/bin`, on the user's own `PATH`
6. Merges the plugin's managed prefs into `/usr/lib/thunderbird/distribution/policies.json`
   (an existing file keeps every key and value it already has, a copy is kept beside it, and
   the entries the install inserted are recorded in `policies.json.omarchy-thunderbird` so
   `--uninstall` can take back exactly those — never an entry that was already there)
7. Installs the `theme-set` hook for automatic theme switching
8. Adds Thunderbird to Hyprland autostart (opens on workspace 4)
9. Sets Thunderbird as the default mail client (user + system levels)

To reverse it, `--uninstall` removes exactly what the install added and nothing else: the
`~/.local/bin` links (and a `/usr/local/bin` link an earlier release left there), the
`theme-set` hook, the bindings fragment and its `require` block, the autostart entries, the
mail MIME registrations (user, `/etc/xdg` and `/usr/share/applications` — restoring the
`.bak` it made and keeping it), the `x-email-client` link, and from `policies.json` the
entries whose value is still the one this plugin merged in — an entry someone edited
afterwards, or one that was there before, survives. A file or mime default that is not ours
is left alone.

```bash
bash ~/.config/omarchy/plugins/maximilian-maag.thunderbird/install.sh --uninstall
```

`--system-default` re-applies only the system-wide mail registrations, for when a desktop
environment or a package update has taken the mail handler back. It runs the same
fixed-argv writes the install does and touches nothing else:

```bash
bash ~/.config/omarchy/plugins/maximilian-maag.thunderbird/install.sh --system-default
```

## Themes

Switches with `omarchy theme set` — the hook renders the stylesheet immediately, and the
change is visible on the next launch:

```bash
omarchy theme set nord
omarchy-thunderbird-reload     # apply and restart Thunderbird now
```

All 22 stock themes supported:

catppuccin · catppuccin-latte · ethereal · everforest · flexoki-light ·
gruvbox · hackerman · kanagawa · last-horizon · lumon · lupine · matte-black ·
miasma · nord · osaka-jade · retro-82 · ristretto · rose-pine · solitude ·
tokyo-night · vantablack · white

Any *other* theme — your own, or one a later Omarchy release adds — is derived on the fly from
that theme's `colors.toml`, so a custom theme no longer silently falls back to catppuccin. The
22 stock palettes above are hand-tuned and take precedence over the derivation.

Thunderbird reads `chrome/userChrome.css` only when it starts, so a theme change lands on
the next launch. `omarchy-thunderbird-reload` restarts it for you when you want it now; set
`OMARCHY_THUNDERBIRD_AUTORELOAD=1` to have the `theme-set` hook do that on every switch.

### Thunderbird 155 compatibility

The theme blocks set the chrome variables the plugin was written against
(`--toolbar-bgcolor`, the `--*-pane-*` family, `--button-primary-bgcolor`, …).
**Thunderbird 155 replaced that layer** — the surfaces moved to a `--layout-*` system
(`--layout-background-N` / `--layout-color-N`), the button variables were renamed to
`--button-<variant>-<property>`, and selection and the accent are now *derived* from
`--selected-item-color` / `--color-accent-primary` / the `--button-primary-*` family. On a
stock 155 that made every theme render as Thunderbird's default blue-and-grey, because none
of the old names are read any more.

A compatibility `:root` block at the end of `themes/userChrome.css` now bridges the palette
onto the names 155 consumes, so the whole chrome follows the theme again. It is a no-op on
older releases (they ignore the new names) and is pinned by
`tests/test_regression_tb155_vars.py`, which also asserts every bridged source variable is
actually set — by the per-theme blocks and by the renderer's `derived_block` for custom
themes. If a future Thunderbird rename breaks it, that test fails rather than the window
quietly going grey.

The bridge also covers the **new-mail attention colour**: Thunderbird 155 hardcodes
`--new-folder-color` to blue, so a folder or account with unread mail was the last piece of
chrome still off-palette.

Note: Thunderbird 155's small **icons** (the spaces tray and the folder-pane glyphs) are
not driven by these variables, so they keep Thunderbird's own colours.

## Unread bar widget

```bash
omarchy plugin enable maximilian-maag.thunderbird
```

The widget polls `omarchy-thunderbird-unread`, which counts unread messages from the
profile's mbox `X-Mozilla-Status` read bit — Thunderbird's own on-disk record, no extension
or connection required:

```bash
omarchy-thunderbird-unread            # total, e.g. 3
omarchy-thunderbird-unread --json     # per-folder breakdown
omarchy-thunderbird-unread --verbose  # human-readable table
```

Only mbox stores are counted; messages that exist solely on the server (an IMAP account
with no offline copy) or in a maildir account leave no local read-state file, so they are not
counted. For the common local / offline case the count is exact.

## Structure

```
omarchy-thunderbird/
├── themes/
│   └── userChrome.css      — curated palettes for the 22 stock themes
├── config/
│   ├── tags.json           — declarative tag definitions
│   ├── settings.json       — declarative preference overrides
│   ├── rules.json          — declarative auto-sort rules
│   └── chat.json           — declarative chat accounts (credential-free)
├── extension/
│   ├── manifest.template.json — guard WebExtension manifest (packed as manifest.json)
│   ├── guard-engine.js     — pure scam/phishing scoring engine
│   ├── guard-rules.js      — shortener/TLD/brand lists and thresholds
│   ├── guard-banner-model.js — pure warning-banner wording
│   ├── guard-banner.js     — in-message banner (injected script)
│   ├── guard-banner.css    — banner styles
│   ├── sort-engine.js      — pure auto-sort rule matcher and folder resolver
│   └── background.js       — Thunderbird wiring (guarded display, sorted new mail)
├── profile/
│   └── user.js             — base profile preferences
├── hooks/
│   └── theme-set           — omarchy hook: renders + applies the theme on switch
├── bin/
│   ├── omarchy-tb-profile       — locate the Thunderbird profile
│   ├── omarchy-tb-render-css    — render applied userChrome.css / userContent.css
│   ├── omarchy-thunderbird-apply      — apply config/ into the profile's user.js
│   ├── omarchy-thunderbird-xpi        — build/install the guard extension
│   ├── omarchy-thunderbird-reload     — apply the theme and restart Thunderbird
│   ├── omarchy-thunderbird-unread     — unread-message count (bar widget backend)
│   ├── omarchy-thunderbird-calendar   — upcoming calendar events (bar widget backend)
│   ├── omarchy-thunderbird-chat       — configured chat accounts
│   ├── omarchy-thunderbird-watch      — push mail changes to the bar widget
│   ├── omarchy-thunderbird-rules      — validate the auto-sort rules
│   ├── policies.json            — managed preferences (allowlisted prefs only)
│   └── (no privileged helper: install.sh makes the root writes itself)
├── shell/
│   └── BarWidget.qml       — unread-mail bar widget
├── install.sh              — one-shot installer
└── manifest.json           — Omarchy plugin manifest (bar-widget)
```

## Declarative config

Tags and preferences live in files, not in the UI, and are applied to the profile by
`omarchy-thunderbird-apply`:

```bash
bin/omarchy-thunderbird-apply --print      # show the generated user.js
bin/omarchy-thunderbird-apply              # write it into the profile
```

- `config/tags.json` — tag keys, names and colours → `mailnews.tags.<key>.{tag,color}`
- `config/settings.json` — preference overrides
- `config/rules.json` — auto-sort rules (see below)

The merge is idempotent and preserves any pref you added by hand. A unit test checks
every configured pref actually differs from Thunderbird's built-in default (a pref equal
to the default is dropped from `prefs.js` and does nothing).

## Auto-sort

`config/rules.json` declares rules that tag and file arriving mail — orders, invoices,
newsletters/mailing lists, code-hosting notifications out of the box. Each rule matches
on From domain/substring, subject/To substrings, a List-Id header, or attachment
presence. Matching rules union their tags; the first matching destination wins, so the
result is order-stable.

```bash
bin/omarchy-thunderbird-rules --validate   # check rules against the tag definitions
```

Validation matters because a rule that tags with a tag that does not exist in
`config/tags.json` is a silent no-op. The engine (`extension/sort-engine.js`) is pure
and exhaustively tested; the extension applies it on new mail. A rule's `move_to` is
resolved against the real folder tree (`chooseFolder` — exact name before path segment)
and only then moved; if no folder matches, the message is tagged and left in place
rather than filed somewhere arbitrary.

## Chat accounts

`config/chat.json` declares chat accounts, rendered into the profile's `user.js` by
`omarchy-thunderbird-apply` under `messenger.account.<key>.*` (options such as the
nickname sit one level deeper, under `options.`, since every account option setter adds
that prefix).

Only credential-free accounts can be declared: a password is not a preference, it goes
to the system login store, so Matrix/XMPP still have to be added in Thunderbird's own
Chat tab. **IRC needs no password** (`passwordOptional`), so it is the protocol you can
provision this way — e.g. a `libera` account with
`"username": "yournick@irc.libera.chat"`. `omarchy-thunderbird-chat` reports what is
configured.

## Keeping the widget current

`omarchy-thunderbird-watch` watches the profile's mail stores (inotify, with an mtime
poll fallback) and calls the widget's IPC handler when mail changes:

```bash
qs ipc call maximilian-maag.thunderbird refresh
```

install.sh puts it on `PATH` and adds it to Hyprland's autostart, so the bar updates on
new mail; the widget's own timer is a five-minute safety net.

## Guard extension

The guard extension is installed from a **signed** build only, and the plugin never switches
add-on signature enforcement off (that pref is gone from `user.js`, and a re-apply strips it
from a profile that still carries it). Build the xpi, sign it through addons.mozilla.org's
unlisted channel, and point the installer at the signed file:

```bash
bin/omarchy-thunderbird-xpi --build                       # build/omarchy-thunderbird-guard.xpi
# submit that file at https://addons.mozilla.org/developers/ (unlisted channel), download
# the signed copy, then either
OMARCHY_TB_SIGNED_XPI=/path/to/signed.xpi ./install.sh
bin/omarchy-thunderbird-xpi --install --signed-xpi /path/to/signed.xpi
```

Without a signed build the extension is skipped and everything else works. `--allow-unsigned`
installs the unsigned build for a profile whose owner has already decided to run unsigned
add-ons; it writes no preference, so Thunderbird will only load it when that profile already
permits it.
It scores each displayed message with a pure heuristics engine (`extension/guard-engine.js`):

- links: insecure/odd schemes, IP-literal, punycode and non-ASCII hosts, shorteners,
  suspicious TLDs, deep subdomains, userinfo tricks, shown-text vs real-href mismatch;
- sender: brand impersonation, a display name hiding a different address, Reply-To
  mismatch, SPF/DKIM/DMARC failures, and lookalike domains of your known contacts.

On `warn`/`danger` it tags the message `suspicious`, raises a notification, and shows a
banner at the top of the message itself (registered via
`messageDisplayScripts.register()`). It is a heuristic aid, not a guarantee — it pairs
with Thunderbird's own spam detection.

## Calendar and chat

```bash
omarchy-thunderbird-calendar            # upcoming events (--days N, --json, --count)
omarchy-thunderbird-chat                # chat accounts configured in the profile
omarchy-thunderbird-unread              # unread mail count
```

All three read the real Thunderbird profile. The calendar backend reads
`calendar-data/*.sqlite` (times are microseconds, per Thunderbird's storage model) and
expands recurring events from `cal_recurrence.icalString` — a weekly meeting shows its
next occurrence, not a stale master date. A single occurrence you reschedule (a detached
exception) shows at its new time and its original slot is suppressed, so a moved meeting
does not appear twice. Zoned and UTC events render in the machine's local timezone;
all-day dates and floating events render exactly as stored (all-day dates with no time
of day), so neither is shifted by the local offset. Supported RRULE subset: FREQ
(DAILY/WEEKLY/MONTHLY/YEARLY), INTERVAL, COUNT, UNTIL, BYDAY, BYMONTHDAY; cancelled
occurrences (EXDATE) are excluded and extra ones (RDATE) added, and a UTC UNTIL/EXDATE
is converted to local time before comparison; anything else falls back to the master
occurrence. In a MONTHLY rule BYDAY may carry an ordinal (`2TU` is the second Tuesday,
`-1FR` the last Friday) and BYMONTHDAY may be negative (`-1` is the last day of the
month). The chat backend reports accounts stored under `messenger.account.<key>.*`.
`config/chat.json` provisions chat accounts: declare each one's Thunderbird account number
(`id`) and `omarchy-thunderbird-apply` registers it with Thunderbird's account manager (so
it appears in the Chat tab) and writes its config. Only credential-free accounts (IRC) can
be provisioned — a protocol that needs a password (Matrix, XMPP) still has to be added in
Thunderbird's own Chat tab, which has no command-line flag (unlike `-mail`, `-calendar`,
`-addressbook`, `-compose`).

## Testing

Every test kind runs locally and in CI (`bash tools/run_tests.sh`):

| Kind | What it covers |
|------|----------------|
| policy as code | `tools/policy_check.py` over the repo |
| unit | the renderer, profile finder, unread counter, prefs, CSS/policies |
| regression | the documented preference contract |
| integration | hook → profile → renderer → rendered stylesheet; unread backend → profile finder |
| **e2e** | a **real headless Thunderbird** booted against a throwaway profile |
| shell | the theme-set hook, the reload CLI (stubbed process tools), QML + manifest |
| js | `profile/user.js` evaluated in a `node:vm` sandbox |
| mutation | all plugin sources, floor 0.85 |

## License

MIT — see [LICENSE](LICENSE).

<!-- policy-as-code -->

## Policy as code

Policies that only live in prose drift. This repository enforces its own in
`tools/policy_check.py` (dependency-free), configured by `policy.json`:

    python3 tools/policy_check.py            # every tracked file
    python3 tools/policy_check.py --changed  # only what you changed (pre-commit)
    python3 tools/policy_check.py --ci       # changed vs the base branch (CI)

`--changed` is wired into `.githooks/pre-commit` and the checks also run in
`.github/workflows/policy.yml`, so a violation fails the commit or the pull
request. After cloning, enable the hook once:

    git config core.hooksPath .githooks

Documented exceptions belong in `policy.json` under `allow`, each with a reason —
an exception you can read is a decision; a check nobody runs is decoration.
