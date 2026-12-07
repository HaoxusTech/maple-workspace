# MSFT worker-owned cron definitions (review only)

No installation or activation occurs from these files. Uses existing OS cron,
`maple-web fetch` and `maple-event` only; no new scheduler or destination.
Requires Python 3 with zoneinfo, cron and the pinned Maple helpers.

Keep origin IDs, start/expiry epochs, thresholds, logs, receipts and JSON runtime
configuration on private storage, never in this public directory. Supply config
and a unique state directory using `--config` and `--state`. Protect both with
owner-only permissions. Do not reuse a demo state directory.

Configuration requires `mode` (`close` or `demo`), private `origin`, and an explicit
`max_age_seconds`. Demo additionally requires two positive `thresholds`, a
`start_epoch` at least two minutes after installation, `expiry_epoch` no more
than five minutes after start, and unique `cron_marker` beginning
`# maple-market-`. Choose thresholds from a verified source price; preserve its
observation time privately. Previous-session prices must never be called live.

For human-reviewed deployment, preserve the existing crontab and add only a
dedicated marked entry. Close cadence is `30 20,21 * * 1-5` on UTC cron; the
script guards 16:30 America/New_York. Demo cadence is `* * * * *`. Explicitly set
PATH, MAPLE_WEB_SOCKET, MAPLE_INKBOX_UID and MAPLE_WORKER_SOCKET from the deployment.
Invoke Python with absolute paths and bound each invocation with OS `timeout`.
Redirect output to private logs. Verify the installed entry with `crontab -l`.

All installations, removals and updates for the same OS crontab must acquire an
exclusive flock on `/var/lock/maple-market-crontab.lock` before reading it and
hold that lock through writing it. This shared lock is separate from each
watch's execution lock. Provision a stable owner-controlled lock file shared by
all instances; never unlink or replace it. Installers must use the same lock
(for example, hold `flock -x /var/lock/maple-market-crontab.lock` around the entire
read-modify-write procedure). Noncooperating editors cannot be protected by this
advisory lock and require operational coordination. Do not nest cleanup inside
an already-held installation lock. The lock is created if absent; provision it
before concurrent use. An inaccessible lock path fails closed.

Cadence eligibility uses invocation time; retrieval metadata and freshness use
a fresh UTC measurement after the fetch completes, including network latency.

Demo uses a lock and an attempted marker to avoid replaying uncertain deliveries;
it removes only its exact cron marker after its first attempt or upon expiry.
Expiry cleanup requires a running worker and another cron tick; it is not a
guaranteed independent wall-clock shutdown. Accepted events are not Slack receipts.

Close comparison uses adjacent unadjusted daily closes and inclusive +/-5%.
Source timestamps distinguish retrieval from market observation; daily bar times
identify sessions, not closing auctions. No exchange calendar is bundled.
Holidays, early closes that cannot be validated, stale data and unavailable bars
report errors rather than fabricated nonmatches. This is not an official-close
certification service. INFO nonmatches must stay silent at the session handler;
WARNING matches and ERROR failures are evaluated there. No trading support.

Run local checks without network, cron changes or notifications:
`python -m unittest discover -s scripts/market_watch -p 'test_*.py' -v`.
Tests use synthetic data only, not purported market quotes.

Before activation: independent PR review/merge, install the reviewed immutable
revision, validate public-source semantics and freshness, configure private
runtime fields and time windows, verify helper/socket availability, qualify error
and delivery handling, then obtain explicit activation authorization. Historical
development allow-all mediation is not substantive approval.
