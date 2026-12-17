# Changelog

All notable changes to omarchy-thunderbird are documented here.

## [Unreleased]

## [1.11.3] - 2026-12-16

## [1.11.2] - 2026-12-16

## [1.11.1] - 2026-12-16

## [1.11.0] - 2026-12-16

### Added
- `preview.png`, the card image the marketplace requires for a new submission.

### Security
- **An existing `policies.json` that cannot be read stops the install.** The merge used to read
  the file only when it was readable and otherwise start from an empty document — then write the
  result with elevated privileges, replacing a policy it had never seen. Absent is ours to
  create; unreadable is somebody else's, and the install now says which user could not read it
  and stops with the file intact, no record and no backup written.
- **The withdrawal removes only entries this installer inserted.** Matching a value is not
  proof of ownership: an administrator may have set `DisableTelemetry: true` before the plugin
  was ever installed, and the withdrawal would have deleted their entry. The merge now reports
  the entries it inserted (`merge_policies.py --json`), the install records that list beside the
  file (`policies.json.omarchy-thunderbird`, root-owned, unioned across installs), and
  `--uninstall` removes only those entries, only while their value is still the one the plugin
  wrote. Without a record nothing is withdrawn, with a warning. The backup of an administrator's
  original is now made only before the first merge — a re-install no longer copies our own work
  over it.
- **The retired signature override is reset in `prefs.js`, not only in `user.js`.** `user.js` is
  the *source* of a preference and Thunderbird persists the value into `prefs.js` when it runs,
  so a profile installed by an earlier release kept `xpinstall.signatures.required=false` — and
  the extension kept loading — after the line left `user.js`. `omarchy-thunderbird-apply` now
  removes the persisted entry as well (restoring Thunderbird's default), refuses to write under
  a running instance that would put its in-memory value back, and reports the refusal.
- **The installer merges `policies.json` instead of replacing it.** The file under
  `/usr/lib/thunderbird/distribution/` is Thunderbird's single managed-policy file and may
  already belong to an administrator, and the installer copied the plugin's over it: their
  managed preferences vanished on the next update, with no way back. The plugin's entries are
  now merged in (`tools/merge_policies.py`): a key that is already set to a different value is
  kept and reported, the administrator's original is kept beside the file as a
  `.pre-omarchy-thunderbird` copy, and `--uninstall` withdraws only the entries whose value is
  still the one the plugin wrote — restoring that copy when the withdrawal reproduces it.
- **The guard extension is installed only from a signed build.** `user.js` used to set
  `xpinstall.signatures.required=false` so a self-built, unsigned extension would load, which
  turns add-on signature checking off for the whole profile — a bigger hole than the extension
  closes. The pref is retired (and stripped from a profile that still has it, by
  `omarchy-thunderbird-apply`), and `omarchy-thunderbird-xpi --install` now refuses anything but
  a signed xpi (`--signed-xpi`, signature entries verified) or an explicit `--allow-unsigned`
  request that writes no preference at all. Sign the build through addons.mozilla.org's
  unlisted channel; without it the extension is skipped and the rest of the plugin works.
- **The widget backends are linked onto the user's own `PATH`.** They went into
  `/usr/local/bin` as symlinks into the plugin checkout: root-owned PATH space filled with
  commands that the checkout — and so the user's own process — can rewrite afterwards. They now
  live in `~/.local/bin`, and an install removes the system-wide link an earlier release left
  behind (only while it still points into the checkout).

- **The destinations of the privileged writes no longer come from the environment.** The
  `OMARCHY_TB_*` path overrides exist so the suites can drive the same code against a throwaway
  tree, but they were read unconditionally: a same-user process that exported one and waited for
  the authorization prompt had root write — and, on `--uninstall`, delete — at a path of its
  choosing (#17, carried over from the marketplace review). They are honoured only under
  `OMARCHY_TB_TEST_ROOT`, which the two shell suites set, so the production paths are the fixed
  system ones whatever the caller's environment says. `tests/shell/test_set_system_default.sh`
  records the privileged argv with the overrides set and no test mode and requires
  `/etc/xdg/mimeapps.list`, never the caller's tree; that case fails against the old `install.sh`.
- **`install.sh` no longer runs a script from its own checkout as root.** It ended with
  `as_root bash "$PLUGIN_DIR/bin/set-system-default"`, and the checkout is user-writable:
  a same-user process could replace that file while the sudo/pkexec authorization was
  pending and have root execute its code. The system-wide mail writes now happen in
  `install.sh` itself as fixed-argv calls (`install`, `tee`, `cp`, `ln`,
  `update-desktop-database`), with the new `mimeapps.list` computed in the unprivileged
  shell and handed to root through a pipe, so there is no file to swap. `bin/set-system-default`
  is gone; `install.sh --system-default` replaces it for a manual re-run.
  `tests/shell/test_set_system_default.sh` drives that path in a throwaway tree and fails
  if any `as_root` call names an interpreter or a pathname.
- **The system-wide `mimeapps.list` write is all or nothing.** `tee` into the destination
  truncates it before writing a byte, so a write that failed or was interrupted left the live
  file empty and the retry then read the damaged one — with no backup for `/etc/xdg/mimeapps.list`.
  The content is staged beside the destination in the same root-owned directory and renamed into
  place once complete. `install.sh` also stops reporting success when there is no Thunderbird
  binary to point at, or when the `x-email-client` link cannot be made.

## [1.10.1] — 2026-11-29

### Fixed
- **The guard extension's manifest made the repository unlistable.** Thunderbird looks
  for `manifest.json` at the archive root, and the marketplace reads any `manifest.json`
  under the repository as a *plugin* manifest, so a repo holding both was rejected with
  "new submissions require one plugin with `manifest.json` in the repository root". The
  WebExtension manifest is now `extension/manifest.template.json`, and the xpi builder
  renames it to `manifest.json` on the way into the archive (the packaged xpi is
  unchanged, byte-for-byte, apart from that name being one file either way).
  `tests/shell/test_qml_manifest.sh` now fails if a second `manifest.json` reappears
  anywhere in the tree, and the unit suite pins that the archive carries `manifest.json`
  and not the template.

## [1.10.0] — 2026-11-29

### Changed
- **The plugin id is lowercase: `maximilian-maag.thunderbird`.** The marketplace requires
  lowercase community ids, and an id is permanent once listed, so it moves before the
  listing exists. `install.sh` upgrades in place: it removes the plugin copy whose
  manifest claims the old id and renames the id in `~/.config/omarchy/shell.json`, so the
  unread widget keeps its bar placement. Everything that names the id at runtime
  (`moduleName`, the `qs ipc call … refresh` target, the docs) moved with it.
- **`kinds` is `["bar-widget"]`.** `mail-client` is not a shell plugin kind — the shell
  only loads `bar`, `bar-widget`, `menu`, `overlay`, `panel` and `service` — so declaring
  it made the manifest invalid for `omarchy plugin validate` while adding nothing. What
  the plugin does to Thunderbird is described in `description` and the README.
- `barWidget.defaultSection: right`, so enabling the widget without an explicit placement
  puts the unread count where the README shows it.

## [1.9.15] — 2026-11-02

### Fixed
- **A folder or account with new mail stayed blue under every theme.** Thunderbird 155
  hardcodes the new-mail attention colour
  (`--new-folder-color: light-dark(var(--color-blue-60), var(--color-blue-40))`), and the
  compat bridge did not cover it — so the one indicator that says "you have mail" was the
  last part of the chrome still on Thunderbird's own palette. The bridge now maps
  `--new-folder-color` onto the theme accent and `--new-focused-folder-color` onto the
  selection text.
- **The scam guard false-positived on legitimate GitHub notification mail.**
  `reply-to-mismatch` compared whole domains, so GitHub's `notifications@github.com` with
  `Reply-To: noreply.github.com` scored +25 and raised a "possible scam or phishing"
  banner. Every other domain check in the engine already compares the *registrable* domain
  (`registrable()`); this one now does too — a different subdomain of the sender's own
  domain is no longer flagged, while a reply-to on a genuinely different organisation still
  is. A new js test pins the GitHub case.
- **The message list showed no visible focus when you tabbed into it.** The compat bridge
  had set `--listbox-selected-bg` and `--listbox-focused-selected-bg` to a single flat
  colour, which erased Thunderbird's own distinction between a *selected* row (a subtle mix)
  and a *focused* row (solid accent) — so tabbing into the list highlighted nothing until you
  moved the cursor. Thunderbird already derives both from `--selected-item-color`, so those
  overrides were redundant and are removed (a note in the stylesheet says why).

## [1.9.14] — 2026-11-02

### Fixed
- **Thunderbird 155 renamed the chrome variables the theme blocks set, so no Omarchy theme
  reached Thunderbird at all** — the window rendered in Thunderbird's default blue-and-grey
  no matter the active theme. 155 replaced the surface variables with a `--layout-*` system
  (`--layout-background-0/1`, `--layout-color-0/1`), renamed the button variables to
  `--button-<variant>-<property>`, and now *derives* selection and the accent from
  `--selected-item-color` / `--color-accent-primary` / the `--button-primary-*` family. The
  old `--toolbar-bgcolor` / `--*-pane-*` names are simply not read any more — verified live:
  setting the old name (even with `!important`) left the toolbar its default grey, the
  current name repainted it immediately, and a first-load test rule proved `userChrome.css`
  itself *was* being loaded, which localised the fault to the variable names rather than the
  stylesheet. A compatibility `:root` block at the end of `themes/userChrome.css` now bridges
  the palette onto the names 155 consumes, so the toolbar, folder pane, thread list, message
  pane, buttons and selection follow the theme again. It is a no-op on older releases, which
  ignore the new names. New `tests/test_regression_tb155_vars.py` pins the mapping *and*
  asserts every bridged source variable is actually set — by the per-theme blocks and by the
  renderer's `derived_block` for custom themes — so a future rename fails the suite instead
  of silently greying the window. Thunderbird 155's small tray/folder icons are not
  variable-driven and keep Thunderbird's own colours (noted in the README).

## [1.9.13] — 2026-10-28

### Fixed
- **The `theme-set` hook was a silent no-op once installed, and its name collided** (#2).
  It self-located with `$(dirname "$BASH_SOURCE")/..`, which resolves to the hooks
  directory after `omarchy hook install` copies it there — so it never found
  `omarchy-tb-render-css`, hit the `|| true`-guarded profile lookup, and `exit 0`d
  having rendered nothing. Verified live on the installed machine: a theme switch
  returned 0 and left `omarchy-active-theme` unchanged. It now self-locates
  (`$OMARCHY_THUNDERBIRD_DIR` → the installed plugin dirs → the dev checkout) and
  fails loudly when it cannot. Separately, the hook shipped under the bare basename
  `theme-set`, which omarchy-keepassxc, omarchy-contacts and omarchy-qutebrowser also
  use, so installing any of them clobbered it (only one bare `theme-set` survives in
  `theme-set.d`). It is now `hooks/thunderbird-theme-set`. New shell tests run it from
  an installed layout and prove both the find and the loud failure.

## [1.9.12] — 2026-10-28

### Fixed
- **`profile/user.js` set two preferences Thunderbird does not implement, so the
  intended hardening silently did nothing** (#1). `app.normandy.enabled` exists in
  Firefox only — the Thunderbird binary carries just `app.normandy.user_id` — and the
  real crash pref is `browser.crashReports.unsubmittedCheck.autoSubmit2`, not
  `.enabled` (and it is itself gated on `MOZ_CRASHREPORTER`, which this build
  disables). Both were dropped from `prefs.js` while reading as configuration. The
  crash-submission intent is already covered by the real, honoured `breakpad.reportURL = ""`
  and the studies intent by the real `app.shield.optoutstudies.enabled`, so both lines
  are removed. `UNRESOLVABLE_BUT_REAL` — the test allowlist that had let the fiction
  through — is now empty, and the regression + e2e expectations were updated.

## [1.9.11] — 2026-10-11

### Fixed
- **The guard's brand check false-alarmed on real German bank mail.** Sparkassen and
  Volksbanken are federated — each institute runs its own domain
  (`berliner-sparkasse.de`, `sparkasse-koelnbonn.de`, `kreissparkasse-x.de`, `ksk-x.de`)
  — so a fixed domain list cannot describe them, and any message whose display name said
  "Sparkasse" from such a domain scored +40 and warned. Federated brands now carry a
  shape, matched against the registrable domain, so the classic phish shapes — the brand
  as a subdomain of someone else's domain (`sparkasse.evil.com`) or on another TLD — still
  flag.

### Changed
- guard extension 1.1.2 — the bundle changed, so Thunderbird reloads it.

## [1.9.10] — 2026-10-11

### Fixed
- **`omarchy-thunderbird-xpi` could ship an xpi with no bundled config.** The build
  silently skipped a missing `config/rules.json` or `config/tags.json`
  (`if source.is_file()`), producing an extension that loads — and then sorts nothing.
  The build now fails loudly instead. Its docstring also claimed
  `xpinstall.signatures.required=false` comes from policies.json; it is set in the
  profile's user.js, because `xpinstall.*` is outside the enterprise-policy allowlist.

### Testing
- A missing bundled config now has a test that asserts the build raises.

## [1.9.9] — 2026-10-11

### Fixed
- **user.js set prefs Thunderbird does not have, so they did nothing.**
  `mail.remote_content.blocked_by_default` — the "block remote content in messages" privacy
  default — is not a Thunderbird pref; the real one is
  `mailnews.message_display.disable_remote_image`, which already ships `true`, so there is
  nothing to set (the shipped policies.json pins it). `calendar.view.useSystemColors` is not
  declared or referenced anywhere in Thunderbird's calendar. Remote-content blocking itself
  was never in doubt — Thunderbird's own default does it — but the config claiming to
  implement it was inert, as in 1.9.8.

### Testing
- test_unit_userjs now checks that *every* pref user.js sets is one Thunderbird knows
  (scraped from omni.ja), with a documented exemption for the two that are real but
  unresolvable from that tree (one read via a pref branch, one shipped outside the
  messenger/toolkit trees). The scraper also learned that pref names may contain a hyphen —
  `layout.css.prefers-color-scheme.content-override` was invisible to it.

## [1.9.8] — 2026-10-11

### Fixed
- **`policies.json` set five policies Thunderbird does not have, plus one pref that does
  not exist** — all silently ignored, so the file read as configuration while doing
  nothing. `mail.remote_content.blocked_by_default` is not a Thunderbird pref (the real
  one is `mailnews.message_display.disable_remote_image`, whose shipped default is already
  true), and `DontCheckDefaultClient`, `NoDefaultBookmarks`, `OverrideFirstRunPage`,
  `OverridePostUpdatePage` and `DisableFirefoxAccounts` are Firefox-only policy names
  absent from Thunderbird's own `policies-schema.json`. The default-client prompt is now
  suppressed the way Thunderbird actually supports it — the pref
  `mail.shell.checkDefaultClient: false`.

### Testing
- `test_unit_assets` now checks every policy *name* against Thunderbird's shipped
  `policies-schema.json` (read from omni.ja) and every policy *pref* against its declared
  defaults and references. The prefix allowlist that existed before only checked a pref's
  shape, which is why a nonexistent one passed. Both new checks fail on the names fixed
  here; the TB-defaults scraper moved to `tests/tb_prefs.py`, shared with test_unit_userjs.

## [1.9.7] — 2026-10-11

### Added
- **Custom and future Omarchy themes now apply instead of silently rendering catppuccin.**
  A theme with no curated block is derived from its own `colors.toml` (mode, background,
  foreground, accent, selection, muted, the background shades) — so a user's own theme, or
  one a later Omarchy release adds, follows the machine instead of a bundled snapshot. The 22
  stock palettes are hand-tuned (their accent is deliberately not always the toml's) and still
  take precedence. `omarchy-tb-render-css` gained a `--theme-dir` to point the lookup at
  another theme root.

## [1.9.6] — 2026-10-11

### Fixed
- **False "warn" on links whose visible text is their own URL with a path or port.** The
  text/href mismatch check ran `registrable()` over the whole link text, so
  `example.com/path` reduced to the nonsense host `com/path` and was reported as a
  mismatch against its own `example.com` href — a benign `example.com/login` link warned.
  The host is now read out of the text first (`textHostOf`); a genuine mismatch whose text
  carries a path (`evil.example/login` shown as `example.com/login`) still fires.
- Bumped the guard extension to 1.1.1 so Thunderbird picks up the changed bundle.
- install.sh now prints the exact remediation (close Thunderbird, then re-run apply) only
  when the chat accounts were actually skipped, instead of an unconditional footnote.

## [1.9.5] — 2026-10-11

### Fixed
- **Two shipped auto-sort rules could never match.** The Invoices rule
  (`has_attachment: true`) and the Mailing-lists rule (`list_id: true`) were dead: the
  extension built the matcher context with `hasAttachment: false` and `listId: ""`
  hardcoded, because neither lives on the message header. The context is now built by
  `SortEngine.messageContext`, which takes To/Cc from the header and reads List-Id and the
  attachment flag from the MIME tree (`browser.messages.getFull`), so `list_id`,
  `has_attachment` and `to_contains` rules fire as documented.

### Testing
- The context-building logic (`messageContext`, `hasAttachmentPart`) lives in the pure
  sort engine — a mutation target — rather than the unmutatable background, and is covered
  by the js suite (attachment via Content-Disposition or a named non-inline part, List-Id
  from the MIME headers, missing fields).

## [1.9.4] — 2026-10-11

### Fixed
- **Monthly `BYDAY` and negative `BYMONTHDAY` were not expanded, though documented as
  supported.** `FREQ=MONTHLY;BYDAY=2TU` (the second Tuesday) was ignored and the event
  rendered on its master's day-of-month — the wrong weekday — while `BYMONTHDAY=-1` (the
  last day of the month) produced no occurrences at all. A MONTHLY rule now honours
  `BYDAY` with an ordinal (`2TU`, `-1FR`), with none (every Tuesday in the month), or with
  several tokens, and a negative `BYMONTHDAY` counts back from the month's end.

### Testing
- Cases for the nth/last weekday, multiple `BYDAY` tokens, an ordinal that does not exist
  in a given month, and the last-day `BYMONTHDAY`; the unexpandable-rule fallback is
  pinned through `upcoming`.

## [1.9.3] — 2026-10-11

### Added
- **Chat accounts are now actually provisioned.** `config/chat.json` declares each
  account by its Thunderbird account number (`id`); `omarchy-thunderbird-apply` registers
  it with Thunderbird's account manager — `mail.accountmanager.accounts`, a `type=im`
  incoming server with `imAccount = account<N>`, and the account's
  `messenger.account.account<N>.*` config — after which Thunderbird creates the account.
  Those prefs go into the profile's `prefs.js`, not `user.js`, on purpose: `user.js` is
  re-applied every startup and would override Thunderbird's own account management,
  silently dropping any account added later in the UI. `apply` refuses to write while
  Thunderbird is running. Verified end to end against Thunderbird 155: with the
  registration `blist.sqlite.accounts` gains the account, and with the
  `messenger.account.*` prefs alone it stays empty. Only credential-free accounts (IRC)
  can be provisioned.

## [1.9.2] — 2026-10-11

### Changed
- **Documented why the chat prefs alone do nothing.** Thunderbird enumerates chat accounts
  from its account manager (`imAccounts.sys.mjs` `initAccounts()` reads
  `MailServices.accounts`): a chat account is a *MailServices* account whose incoming
  server is type `im` with `imAccount = account<N>`. Writing the `messenger.account.<key>`.*
  prefs alone creates nothing — verified against Thunderbird 155, where
  `blist.sqlite.accounts` stays empty. 1.9.3 registers the account properly.

## [1.9.1] — 2026-10-11

### Fixed
- **The extension was missing the permissions its own features need, so tagging and
  filing silently did nothing.** `browser.messages.update` requires `messagesUpdate`
  and `browser.messages.move` requires `messagesMove` (Thunderbird's schemas/messages
  .json — the coarse `messagesModify` the manifest carried only gates script
  injection, not message mutation). Without them every `messages.update` call threw
  and was swallowed by the guard's defensive try/catch, so a suspect message was never
  tagged and an auto-sort rule never filed or tagged anything — the marquee 1.9.0
  features reported success in the tests while doing nothing in Thunderbird.

### Testing
- The manifest test now derives the required permission set from the API calls in
  `background.js` (a call→permission map) instead of listing the permissions the
  manifest already had, so a new call cannot be added without its permission.

## [1.9.0] — 2026-10-11

Closes the four gaps left after 1.8.0.

### Added
- **In-message warning banner.** The guard already tagged suspect mail and raised a
  notification, but nothing appeared in the message itself. The extension now registers
  a script and stylesheet with `messageDisplayScripts.register()`; the injected script
  asks the background for this message's verdict and renders a warn/danger banner. The
  wording lives in `guard-banner-model.js` (pure, tested, and a mutation target) and a
  cross-file test asserts every reason code the engine can emit has banner text — it
  immediately caught two drifts (`unparseable-url` misspelled, and the engine's separate
  `suspicious-sender-tld`).
- **Auto-sort actually files mail.** Previously it only tagged, and any `move_to` was
  left to Thunderbird's own filters. The engine now resolves the configured destination
  against the real folder tree (`chooseFolder`, exact name before path segment, `null`
  when nothing matches) and the background calls the verified `browser.messages.move`.
  An unresolvable destination still tags only rather than guessing a folder.
- **Push to the bar widget.** `omarchy-thunderbird-watch` watches the profile's mail
  stores (inotify, with an mtime-poll fallback) and calls the widget's own IPC handler
  (`qs ipc call Maximilian-Maag.thunderbird refresh`); the widget's timer drops to a
  five-minute safety net. Installed on PATH and added to Hyprland autostart.
- **Chat accounts as config.** `config/chat.json` (rendered by
  `omarchy-thunderbird-apply`) declares credential-free chat accounts under
  `messenger.account.<key>.*`. IRC is the usable case — it is `passwordOptional`.

### Fixed
- **All-day and floating calendar events were shown shifted by the local offset.**
  Thunderbird stores an all-day date as midnight *UTC* and a floating event as its wall
  clock "as if UTC", but the calendar backend rendered both with `fromtimestamp` — so a
  German machine showed a date-only event at 01:00/02:00 and a floating event two hours
  late. All-day dates now render as a date with no time of day and floating events keep
  their wall clock. A UTC `UNTIL`/`EXDATE` is likewise converted to local time before
  comparison, so the boundary occurrence of a series whose local time runs ahead of the
  UTC boundary is no longer dropped.
- **The chat backend looked for the wrong namespace.** It scanned
  `chat.prpls.<protocol>.<account>.<field>`, which is not where Thunderbird stores
  accounts: they live under `messenger.account.<key>.*`, read via
  `Services.prefs.getBranch("messenger.account." + key + ".")` in `imAccounts.sys.mjs`,
  with options one level deeper under `options.`. On a real profile it would have
  reported "no accounts" even when accounts existed.

### Testing
- js suites for the banner model and the folder resolver (both mutation targets); unit
  suites for the watcher and for chat-account validation/rendering. Wall-clock honesty:
  the banner's DOM injection and the move call cannot be exercised outside a real
  Thunderbird, so they are pinned by static assertions plus the e2e extension-load test,
  not by mutation.

## [1.8.0] — 2026-10-11

### Fixed
- **One cancelled occurrence of a series erased the whole recurrence.** Thunderbird
  stores recurrence *elements* one per `cal_recurrence` row — the `RRULE`, and separately
  each `EXDATE`/`RDATE` (CalStorageItemModel handles `RDATE`/`EXDATE`/`RRULE` as distinct
  item types). Reading the rows one-by-one and overwriting meant the `EXDATE` row, which
  carries no `RRULE`, wiped the rule, so an event with a single deleted occurrence
  stopped recurring and was shown as its master date alone.

  The rows are now combined per `item_id`: the `RRULE` is taken from whichever row has
  it, `EXDATE`s suppress those occurrences, and `RDATE`s add extra ones (deduplicated
  against the normal slots).

### Testing
- Unit cases for combining rows (rule survives an EXDATE row), EXDATE suppression
  keeping the series, RDATE addition, and RDATE-on-a-normal-slot deduplication.
  `bin/omarchy-thunderbird-calendar` remains the mutation target.

## [1.7.0] — 2026-10-11

### Fixed
- **A rescheduled occurrence of a recurring event showed twice.** Moving one instance
  of a series stores it as a *detached exception* — a second `cal_events` row sharing
  the master's `id` with a non-null `recurrence_id` (the original slot) and its own
  `event_start` (the new time), which is exactly how Thunderbird queries it
  (`WHERE id = :id AND cal_id = :cal_id AND recurrence_id IS NOT NULL`). The calendar
  backend now emits the exception at its new time and suppresses the master's original
  slot. It also refuses to expand an exception as its own series — `cal_recurrence` is
  keyed by the shared id, so without that guard an exception would inherit the master's
  rule and fan out.

### Testing
- Unit cases for the moved-occurrence path: the original slot is suppressed, the new
  time is used, the exception inherits no rule, and a lone exception without a resident
  master still shows. `bin/omarchy-thunderbird-calendar` remains the mutation target.

## [1.6.0] — 2026-10-11

### Fixed
- **Recurring calendar events were shown as their master occurrence only**, so a
  weekly meeting whose master is months old looked like a stale past event (and was
  filtered out entirely). The calendar backend now reads the RRULE from
  `cal_recurrence.icalString` and expands occurrences. Supported subset: FREQ
  (DAILY/WEEKLY/MONTHLY/YEARLY), INTERVAL, COUNT, UNTIL, BYDAY, BYMONTHDAY; a rule
  using anything else falls back to the master rather than disappearing. Also fixed:
  monthly occurrences were generated at midnight, dropping the event's time of day
  (which had excluded the master itself from its own series).

### Testing
- The recurrence expander is covered by 20+ unit cases (each FREQ, INTERVAL, BYDAY,
  BYMONTHDAY incl. months without that day, COUNT, UNTIL, unsupported freq, time-of-day
  preservation) plus a CLI-level case that seeds `cal_recurrence` and asserts expansion
  end to end. Still the `bin/omarchy-thunderbird-calendar` mutation target.

## [1.5.0] — 2026-10-11

### Added
- **Calendar backend** (`bin/omarchy-thunderbird-calendar`): upcoming events from
  Thunderbird's `calendar-data/*.sqlite`, with the timestamp unit pinned from source
  (microseconds — `USECS_PER_SECOND = 1000000` in `CalStorageItemModel`). Cancelled
  and past events are filtered; recurring events are shown as their master only.
- **Comms widget**: the bar widget now shows unread mail and the next calendar event
  (tooltip), polling both backends.
- **Chat backend** (`bin/omarchy-thunderbird-chat`): reports the chat accounts
  configured under `chat.prpls.*` in the profile. Account creation stays in
  Thunderbird's UI — credentials cannot be provisioned blindly, so this reports, it
  does not invent.
- Calendar keybinding switched to the verified `thunderbird -calendar` flag (plus a
  documented note that Chat has no CLI flag).

### Testing
- unit suites for both backends (synthetic calendar sqlite with the shipped schema;
  synthetic prefs.js); the e2e widget test now seeds a calendar store and asserts the
  calendar and chat backends against a real profile. Both CLIs are mutation targets.

## [1.4.0] — 2026-10-11

### Added
- **Auto-sort.** `config/rules.json` declares rules (from domain, subject/To
  substrings, List-Id presence, attachment) that tag and file arriving mail —
  orders, invoices, newsletters/mailing lists, code-hosting notifications. The matcher
  (`extension/sort-engine.js`) is pure and tested; the extension applies it on
  `onNewMailReceived`, unioning tags and letting the first matching destination win.
  `bin/omarchy-thunderbird-rules --validate` checks the rules before they ship, above
  all that every tag a rule applies exists in `config/tags.json`
  (otherwise the rule is a silent no-op).
- The rule and tag config is bundled into the guard `.xpi` under `config/`, so the
  extension reads the same files the repository reviews.

### Testing
- js (node:test) suite for the sort engine; unit + regression for the rules validator
  and the rule/tag cross-file contract; the xpi build test asserts the config is
  bundled. `sort-engine.js` and the rules CLI are mutation targets.

## [1.3.0] — 2026-10-11

### Added
- **Declarative config** (`config/tags.json`, `config/settings.json`) rendered into the
  profile's `user.js` by `bin/omarchy-thunderbird-apply`. Tags and preferences are now
  reviewed, diffed and tested as files, not clicked together in the UI. Merge is
  idempotent and preserves hand-added prefs.
- **Guard extension** (`extension/`, packaged by `bin/omarchy-thunderbird-xpi`): scores
  every displayed message for scam/phishing risk and, on warn/danger, tags it
  `suspicious` and raises a notification. The engine (`guard-engine.js`) is pure and
  exhaustively tested: insecure/odd schemes, IP-literal, punycode and non-ASCII hosts,
  shorteners, suspicious TLDs, deep subdomains, userinfo tricks, text-vs-href mismatch,
  and — on the sender — brand impersonation, name-hiding-address, reply-to mismatch,
  SPF/DKIM/DMARC failures and lookalike domains of known contacts.
  The extension loads because `profile/user.js` disables signature enforcement; the
  e2e suite proves a real Thunderbird loads it and marks it active.

### Fixed
- **Prefs that enterprise policy silently ignored.** `toolkit.*`, `xpinstall.*` and
  `datareporting.healthreport.*` are outside Thunderbird's policy allowlist — setting
  them via `policies.json` only logged "Preference not allowed for stability reasons".
  Those prefs now live in `user.js`, `policies.json` keeps only allowlisted prefs, and a
  unit test enforces that every policy pref is on the allowlist.

### Testing
- New e2e: the built `.xpi` is sideloaded and a real headless Thunderbird is asserted to
  load it (`extensions.json` active=true).
- Unit/regression/integration/e2e coverage for the applier, the xpi tool, the manifest,
  and the guard engine (node:test); all new sources registered as mutation targets except
  the WebExtension glue and the rules data, which are exempted with reasons.

## [1.2.0] — 2026-10-11

### Added
- **Themes now actually apply.** The stylesheet selected a theme with an attribute
  (`:root[data-omarchy-theme="nord"]`) that only a userChromeJS loader ever sets, so on
  a stock Thunderbird every theme silently fell back to catppuccin. The theme-set hook
  now renders `chrome/userChrome.css` with the active theme inlined straight into the
  `:root` block (`bin/omarchy-tb-render-css`), so no loader is required.
- **`omarchy-thunderbird-reload`** — applies the active theme and restarts Thunderbird
  so the change is visible immediately (Thunderbird reads `userChrome.css` only at
  startup). The `theme-set` hook can auto-reload on every switch with
  `OMARCHY_THUNDERBIRD_AUTORELOAD=1`.
- **Message body theming.** `userContent.css` is rendered from the same palette, so the
  reading pane (background, links, quoted text) follows the active theme instead of the
  fixed white default.
- **Unread-mail bar widget** (`Maximilian-Maag.thunderbird`, kind `bar-widget`). It shows
  the unread count in the Omarchy bar, backed by `bin/omarchy-thunderbird-unread`, which
  counts unread messages from the profile's mbox `X-Mozilla-Status` read bit. Left-click
  opens Thunderbird.
- **Notification and identity defaults.** No message preview on new-mail alerts, no
  Thunderbird notification sound, unread count in the badge, no signature on replies, no
  OpenPGP encryption reminder, the system GnuPG keyring allowed as an OpenPGP backend, and
  the start page disabled.
- **Supplementary chrome coverage** for the compose window, address book and calendar.

### Testing
- **New `e2e` test kind** — boots real headless Thunderbird against a throwaway profile
  and asserts the profile wiring and prefs actually take effect. The harness kind was
  added to the shared tooling and re-vendored here.
- Unit, regression, integration, e2e, shell and JS coverage added for every new source,
  with all new Python/shell tools registered as mutation targets.

### Fixed
- **`userChrome.css` could be overwritten through a symlink.** If a user already had
  `chrome/userChrome.css` symlinked at the plugin's own stylesheet, rendering followed the
  symlink and wrote into the plugin source. Rendering is now atomic and replaces the
  symlink instead of writing through it.

### Internal
- Re-vendored `tools/mutator.py` and `tools/run_tests.sh` from the shared tooling
  (equivalent-mutant matching fix; `e2e` kind).

## [1.1.1] — 2026-10-08

### Fixed
- **Two tests were skipped with a stale reason.** `tests/test_unit_mutator.py` carried the
  vendored copy of the mutator tests with their end-to-end cases `@unittest.skip`ped, and the
  reason pointed at notes from the session that wrote them — while the cause had since been
  fixed: the synthetic fixture returned `n + 1` where its own test asserted `10`, so the
  runner's baseline gate refused to score it. The fixture is corrected and both tests run
  again (the module now reports zero skips). A skip whose reason no longer applies is worse
  than no test: it hides coverage that is actually available.

## [1.1.0] — 2026-10-08

Feature set as of this release (earlier versions predate this changelog):

- All 22 stock Omarchy themes as full `userChrome.css` coverage, switching
  automatically with `omarchy theme set`.
- Privacy defaults: remote content blocked, telemetry off, crash reporter disabled.
- Registers Thunderbird as the system default for mailto, message/rfc822, calendar
  and vCard at user, `/etc/xdg/` and Omarchy system level.
- Sane UI defaults (wide layout, threaded view, date-descending) plus a system-wide
  `policies.json` in `/usr/lib/thunderbird/distribution/`.
- Starts at login and opens on workspace 4, silently.
