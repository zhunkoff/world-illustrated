English | [Русский](DEPLOYMENT.ru.md) | [Project overview](README.md)

# Deploy and recover the production site

Production uses the dedicated SFTP document root and pinned host key described
in [HOSTING.md](HOSTING.md). The **Deploy production** workflow reuses the CI
build and deploys its validated root-path artifact for the exact `main` commit.
Artifact generation uses the same pinned `linux/amd64` toolchain as pull-request
CI. See [the build environment update procedure](DEVELOPMENT.md#update-the-reference-build-environment).
The workflow also prepares a separate lightweight deployment runtime before
approval. Its [Dockerfile](deploy-env/Dockerfile) uses a digest-pinned Debian
base and the same signed Debian snapshot as the reference build. It contains
Python, Paramiko, the GitHub CLI and CA certificates. CI packages the runtime,
removes the build tag, reloads and authenticates the archive through the same
wrapper as production, exercises its non-root invocation, and runs its tests
without network access. The deployment run uploads the verified archive as an
authenticated Actions artifact for that run. Publication and recovery download it by artifact ID,
verify the archive SHA-256 and loaded image ID and run it without installing
dependencies from the network or pulling a missing image. The active deployment job includes runtime
download, loading and container startup. Source files and downloaded site
artifacts are mounted read-only; only the run's backup and metrics directory
and step summary are writable.
The deployment runs in the protected `production` environment, which permits
only the `main` branch and requires the repository owner's manual approval.
The environment secrets `SFTP_USERNAME` and `SFTP_PRIVATE_KEY` supply the
hosting account login and the dedicated CI key. Only the SFTP steps in the
production and recovery jobs receive them. Administrative bypass is disabled,
and `main` is protected against force pushes and deletion. The deployment and
recovery jobs share a concurrency group, with cancellation of running jobs
disabled.

To publish a release:

1. In GitHub **Actions → Deploy production → Run workflow**, select `main`
   and leave `rollback_run_id` empty. The workflow builds the selected commit,
   checks both base paths, and uploads `site-<commit SHA>`. It also builds and
   verifies the deployment runtime before approval.
2. Review the build result and source commit, then approve the `production`
   deployment in GitHub. The job downloads the exact artifact ID and requires
   matching archive and site checksums. It checks the SFTP server's pinned
   Ed25519 host key and acquires the exclusive SFTP operation lock
   `.world-illustrated-operation.json`. It verifies that the protected deployment
   belongs to the exact `main` commit, workflow run, attempt and job. It verifies
   the current release manifest against the last successful trusted release
   record in GitHub Deployments.
   Comparing that manifest with the new artifact's manifest by SHA-256 classifies
   files as added, changed, removed or unchanged. The job reads and backs up the
   original bytes of files to be replaced or removed, checks new paths for
   conflicts, records affected directories, and validates the recovery plan.
   It saves `production-backup-<run attempt>` and downloads it by its exact
   artifact ID with checksum verification before publication.
3. The publication step reacquires the same operation lock, which is also
   used by recovery from saved backups. It verifies the saved plan, the exact
   build and the previous release identity again, and stages and verifies only
   added and changed files and the new manifest in a temporary directory within
   the document root. Ordinarily, unchanged file contents are neither read over SFTP,
   backed up, staged nor replaced. It rechecks affected paths and directories
   after staging, rechecks the protected deployment ID and the trusted record,
   creates the release verification record in GitHub Deployments, then uses
   atomic SFTP overwrites for individual files.
   A new content-addressed stylesheet is installed and verified before HTML
   references it. A matching existing version can be reused after verifying
   its SHA-256. A file with different bytes at that path stops publication.
   An unchanged active stylesheet is checked by SHA-256 before reuse, with
   no backup, staging or replacement required.
   The hosting configuration and other unmanaged files are preserved. The
   release manifest records the commit and checksums of the active artifact.
   Obsolete managed files are removed, except for inactive content-addressed
   stylesheet versions, which follow the retention policy below.
   Before the first live file replacement,
   the workflow records the run and backup identity in an atomic transaction
   marker `.world-illustrated-pending.json`. A failure can leave a mixture of
   two releases, but another deployment is blocked until recovery completes.
4. Check the deployment result and the HTTP smoke checks for `/`, `/en/`, and
   `/ru/`. Each must return HTTP 200 with a response body matching the validated
   artifact. The job also checks the public manifest, the affected content and
   the absence of removed paths. For each target release containing a
   content-addressed stylesheet, it also checks `assets/site.<sha256>.css`
   even if the CSS is unchanged, requiring HTTP 200, `text/css` and a SHA-256
   matching the release manifest. For retained versions affected by the operation,
   the job also verifies the exact URL without cache-busting parameters.
   After verifying the affected files and manifest
   over SFTP and completing the HTTP checks, it removes the transaction marker
   and marks the release record as successful. The record contains the source
   commit, expected manifest SHA-256, exact recovery plan SHA-256 and the
   associated protected deployment ID.
   The job then attempts to clean up expired inactive stylesheet versions under
   the operation lock. Cleanup errors are reported as warnings and can be retried
   after a subsequent successful operation.
   The job releases the operation lock after recording completion. If cleanup
   loses the SFTP connection, it reconnects to release only its original lock.
   If reconnection or ownership verification fails, the release remains
   successful and the job reports a warning with the stale-lock recovery procedure.

The first release replaces the temporary `noindex` index and preserves the
host's `.htaccess` and default `index.php`. A release with identical content
still publishes its commit-bound manifest and records the new release identity.
A conflicting unmanaged file, a symlink on an affected path, a changed release
manifest or missing atomic rename support stops deployment. Managed assets
under `assets/` use explicitly allowed static file types and safe directory and
file names. Server-side executable extensions, including intermediate
extensions such as `.php.jpg`, are rejected before publication. The SFTP
client checks the canonical parent path before
uploads, renames, deletions and staging cleanup. Avoid changing the document root,
its ancestors or managed files through the hosting panel or other SFTP sessions
while a production job is running. SFTP path checks and individual file operations
are separate server requests.

For an existing nested directory, the client validates its full canonical path,
checks the directory type with `lstat` and revalidates the canonical path.
Missing directories still require the validated ancestor walk before creation.
Every nested file lookup retains a separate fresh immediate-parent check before
`lstat`. If `lstat` reports an absent file, the client rechecks the parent
before accepting that result. File reads also retain the parent check
immediately before opening and the file and parent checks after reading.
Publication can perform
independent SFTP checksum checks on up to three channels of the same authenticated
SSH connection. The operation owner holds the exclusive lock and performs
mutations sequentially after all admitted reads have finished. Failed checks
stop publication before the next mutation stage and leave the recovery protocol intact.
An explicitly rejected additional channel reduces the available concurrency.

The job logs and Actions summary report classification counts, phase wall times
(preparation and backup, staging and publication, verification, finalization),
SFTP content and control-file bytes transferred by completed reads and writes, and operation
counts by client call (including metadata calls such as `lstat` and `normalize`).
The publication summary combines both scripts and includes the elapsed time
between preparation and publication for the recovery artifact handoff. The
recovery summary includes the time from source-run verification through archive
download, backup verification and restoration. It reports counts in the reverse
direction, from the intended release to the previous one. The independent daily
audit performs full public content verification.

## Deployment performance benchmark

The [performance report](benchmarks/deployment-performance.md) records the
production baseline, isolated OpenSSH experiments, scaling results and the
remaining production measurements for Issue #120. Follow its reproducibility
instructions to repeat the scenarios with the CI artifact and its authenticated
artifact and workflow-run metadata. Invoke the host launcher directly with
`python3 -B scripts/run_deployment_benchmark.py` as shown in the report. It
locks the result and records an incomplete run before copying the required
code and locked build recipe into a private source-only snapshot. An isolated
Python interpreter with an unused bytecode cache inherits the same lock and
run identity, builds the locked Docker image and verifies the container's
identity, read-only snapshot mount and network isolation.
The worker uses the actual publication and recovery logic. It independently
checks the exact fixture payloads, expected transfer sizes, collection size,
file delta, complete scenario matrix and all parameters of the requested
queue profile. All completed SFTP reads and writes are observed independently
at the file-handle and protocol boundaries. Their actual paths, payloads,
classification and bytes must match the verified delta and control files.
The worker and host independently reconcile publication and recovery totals
with the measured operation steps, including the local artifact handoff.
Issue #153 adds a single nested HTML file scenario using the authenticated
`ru/right-triangle/index.html` fixture and a deterministic 496-byte change.
The `wan-110ms`, `wan-160ms` and `wan-180ms` profiles model the higher production
metadata-call latencies, including the conditions observed after Issue #112.
Before and after each profile, the benchmark records
individual metadata RTTs, verified transfer-probe bytes and durations, and queue
observations. The launcher checks the monotonic calibration and scenario windows,
the individual probe intervals, queue counter progression, and the configured
delay and transfer-rate bounds. The host independently rebuilds and validates
each requested workload from the authenticated archive at its requested size,
including both release manifests, the deterministic target commit, recovery plan
and marker, affected and canonical checksums, and file and byte inventories.
The host also verifies the workflow and artifact metadata.
For source artifacts with section homepages and recently published cards, the
fixture updates section counts and the recent list in both languages when
adding synthetic materials or constructing a scaled collection. Synthetic
additions represent a common new first-publication day later than the source
collection, with ties ordered by identifier and a maximum of four recent cards.
The original publication order is taken from the authenticated source homepage.
The verifier independently reconstructs localized section and recently
published cards from the authenticated source and checks all cloned card
markup and the exact homepage bytes. This includes scaled additions beyond
the four recent cards. Reverse deletion restores the source listing, and corrections
to an existing material preserve its position. Historical source artifacts
without the recent block remain supported.
It also derives the expected length of each payload from the reconstructed
files and control data, validates synthetic lock and retention JSON, and
matches every observed SFTP upload, download and public HTTP success body to
its verified checksum and length. Individual command and artifact handoff
durations are bound to absolute monotonic intervals within the sample. In
shaped profiles the actual synchronous SFTP, SSH and HTTP calls and command
transfer times must respect the configured latency and rate bounds.
Each SFTP protocol request and response is also retained with its channel,
native call, sequence number, path and transfer offset where applicable,
payload size and monotonic interval. The host reconciles request counters,
file handles, the pinned client's full-read/write chunk sequence and the
configured round-trip and transfer-rate bounds for each packet. Successful
HTTP bodies must respect the rate bound too. All overlapping positive-payload
SFTP and HTTP transfers share the shaped loopback queue. For every window
enclosing transfers within an overlapping group, their combined bytes must
fit the configured rate (with a 1 ms timing tolerance). The host matches native
metadata arguments to protocol paths, checks canonical directory identities
and real file/directory types, and requires `NO_SUCH_FILE` for each observed
absence at its exact verification path and time. It binds the fresh LSTAT and
REALPATH checks to the immediate parent before file access, after reads, and
around each directory or file mutation on the same channel and verification
pass. Each native read retains the checksum of its returned bytes at its own
call interval, including reads before the verification passes. The host
reconciles these checksums with the independently verified download payloads
and replays the authenticated initial file and directory state across prepare,
publish, interruption and restore. Every LSTAT status, exclusive create,
read, write, rename and removal must agree with the state at that operation;
read-back requires a successful file LSTAT before opening and after closing.
The validator derives the exact ordered live mutation set from the
authenticated fixture, including the planned interruption and rollback. It
requires completed staged read-backs, the successful empty atomic-overwrite
probe and durable marker before live mutation. After the private marker
read-back and before marker installation or recovery mutation, it independently
requires guarded checksum or absence checks for every affected file, manifest
and active stylesheet, followed by checks of the recovery plan's directory
inventory. Completed publication and recovery also require the first SFTP
checksum and absence pass, the public HTTPS checks and the final SFTP pass in
that order, with the full verified file set covered in both SFTP passes.
The host requires a fresh read of the durable transaction marker before live
file checks, then a completed checksum or absence check on the primary channel
for each live file after the preceding live mutation and before its own
mutation. It binds verification of a reused active stylesheet to the interval
after the marker check and before the first live mutation. A newly installed
active stylesheet must be read back and verified before the next live mutation
can start, so later public and final SFTP checks cannot replace this gate.
It requires assets/guides/sections/catalogs
before the manifest, and exact directory and file cleanup. The successful
removal of the pending marker and the last removal of the operation lock must
occur at their proper completion boundaries. Removing the operation lock requires
a fresh guarded checksum of its authenticated owner payload immediately before
the protected removal sequence. The pending marker requires the same fresh
protected read of the exact transaction checksum immediately before removal.
The host verifies the transaction entry gate before preparation and pre-staging
reads, including independent recovery authorization of the exact pending marker
and prior manifest before the restore preflight. The isolated fixtures require
their initial stylesheet registry absence check during prepare and preflight,
before the affected-file checks. Each pre-staging file checksum or absence
check and the independent directory inventory must complete before staging
begins. After the separate
post-staging verification, the coordinator must check the pending state,
the authenticated prior manifest, and the pending state again when authorizing
the release record. A distinct transaction gate must follow record authorization
before installing the marker or applying recovery mutations. The final SFTP
pass requires a fresh authenticated marker check after public verification.
Before live mutations, after durable marker authorization, stylesheet
activation independently checks the registry and previous manifest. The
retirement phase requires its own registry observation and verification of
the retired immutable stylesheet checksum before registry staging. The
restore directory inventory must be independently verified after cleanup and
before public verification, in addition to the final SFTP directory pass.
After marker removal, stylesheet cleanup requires a fresh lock ownership check,
pending absence and the expected active manifest before reading the registry.
These observations must precede the final lock removal.
The validator also checks effective permissions from the native and protocol
LSTAT responses: private staging directories `0700`, staged files including the
operation lock `0644`, and newly created public directories `0755`.
Renaming requires fresh guarded LSTAT checks of the source and destination
leaves, with a successful regular-file check for the source and either a
regular file or NO_SUCH_FILE for the destination. Removing a file requires a
successful guarded leaf check. The isolated CSS-change fixture starts without
a retention registry, so the host requires a distinct guarded absence check
after staging and a complete checksum read-back immediately after registry
installation, before continuing finalization. For an existing nested directory,
the initial exact REALPATH must precede the directory LSTAT and repeated
REALPATH, including directory checks before nested file reads and mutations
and the independent directory inventory passes. For a missing nested file with an existing
parent, an absence check includes the parent lookup, separate pre-stat guard,
NO_SUCH_FILE response and fresh canonical parent guard after the response, all
on the same channel and within the required boundary. Only the exact historical
pre-optimization deployment source identified by its SHA-256 predates the
existing-directory fast path and the added post-absence guard. The final SFTP pass also independently verifies the recovery
plan's directory inventory on the primary channel after all final file checks
have completed, including those on peer channels. The launcher retains each measured local
recovery ZIP in the adjacent `<result.json>.<run-id>.archives/` directory.
It verifies the ZIP size, SHA-256 and exact member inventory and contents
against the authenticated fixture, including the saved recovery plan and
both manifests. Keep this directory with the corresponding JSON result for
independent read-back verification.
The benchmark
matches measured and independently observed SFTP intervals on each serial
channel, checks open modes and prevents overlap with primary mutations. Final
checksum and absence observations are tied to native call intervals in the last
verification pass, after the public HTTPS verification.
The finalization phases must start after that SFTP verification finishes.
Issue #149 adds per-phase SFTP, SSH connection, HTTPS and GitHub API timing
evidence. The operation timings include attempted call counts, exceptions,
minimum, median, 95th percentile, maximum and summed durations. The elapsed
duration of overlapping requests is counted once. GitHub API calls are grouped
by method and endpoint class, with DNS/TCP/TLS connection setup measured separately,
without recording request targets or credentials.
The combined production summary retains the timing groups for each command;
workflow job and step
timestamps cover setup, runtime download and loading outside the scripts.
The GitHub API uses a persistent authenticated HTTPS connection in an isolated
worker process during the protected deployment. The parent enforces a 60-second
deadline across worker startup, DNS, connection, response and at most one retry
after a GET transport failure. A timed-out worker is terminated and reaped;
uncertain mutations are never replayed. The parent records supervised call time
and the worker reports request and connection timing boundaries. Recovery
source-run and artifact lookup use the same client, publishing their timing
summary immediately, even when lookup fails or restoration does not start.
Manual commands continue to use authenticated `gh`.
The canonical-page and exact active stylesheet requests run concurrently first.
Successful checks permit the bounded concurrent affected-path verification.
First-failure publication, scheduling and admission of each HTTP attempt share
a lock. A retry cancelled before admission sends no request and contributes no
GET attempt to the metrics. Retry waits are interrupted and already admitted
requests are drained concurrently. The initial and final manifest checks
bracket the entire successful workload. The benchmark
recomputes operation statistics and subsystem elapsed times from recorded
individual intervals, reconciles each with the independent native operation
intervals, and validates exclusive phase windows, successful SSH connection
before opening the SFTP session, session setup before any SFTP or HTTP call,
preparation and staging SFTP calls before public verification, and the
bracketing manifest checks. The host and worker also require all canonical-page
and exact active stylesheet responses to finish before affected-path requests
begin, reconcile HTTP event order with native timing intervals, and enforce
the eight-request concurrency limit in event order, native intervals and
instrumented GET intervals. The recorded GET intervals are partitioned by
the initial manifest, canonical-page/active-CSS gate, affected-path checks
and final manifest, and matched one-to-one with native observations within
each stage. All three timing representations must respect the same stage
boundaries, without overlap between stages. Its active interval includes the cost of
aggregating statistics and recording timing evidence. It uses in-memory release records,
so production API latency and the end-to-end production target must be measured
on approved runs.
The worker also checks the recovery backup, entire published
inventory and retained stylesheet versions. The independent full-file and
fixture checks run outside the measured deployment interval. The host certifies
completion only after inspecting the exited container and verifying the worker
result. Raw results and logs are written under `build/`.

## Stylesheet retention and cleanup

Each release manifest contains the single active stylesheet of its validated
artifact. Inactive `assets/site.<sha256>.css` versions remain on the host,
tracked separately in `.world-illustrated-css-retention.json` with UTC
deactivation times. The 90-day minimum retention period starts when a version
ceases to be active after publication or recovery. Reactivation clears its
expiration. A stylesheet installed during interrupted publication remains
available and is retired when recovery completes.

After a successful deployment or rollback, the production job uses the same
exclusive operation lock to check the verified manifest and retention registry.
It deletes a registered inactive stylesheet only after 90 days, if its path
is absent from the active release and its bytes match the filename hash.
Cleanup updates the registry after deleting files and can safely retry if
interrupted. After reverting a first publication, cleanup also removes the
originally absent `assets/` directory when its last retained stylesheet is
deleted and it becomes empty. In the state before the first managed release,
the directory may exist or be absent according to the retained history of any
publication. Reusing an earlier backup verifies the affected files and checks
the directory's current existence throughout staging. Repeated verification
and publication remain possible after the empty directory is removed or its
removal fails. The job reports cleanup failures without changing the successful
release status. Expired versions may remain longer until the next successful
operation. The cleanup policy covers content-addressed CSS files. The daily
integrity audit continues to verify the active release over HTTPS.

## Recover a failed deployment or roll back

The incremental pre-deployment recovery artifact contains `plan.json` with
both complete checksum inventories, the source commit, run ID and attempt,
and the presence of affected directories. The `files/` directory contains the
original bytes of updated and removed files and the exact prior release manifest
when present. `manifest-after.json` contains the exact intended release manifest,
including its commit. A metadata-only release needs only the two manifests and
plan. Legacy full-backup artifacts remain recoverable with the current scripts.
The validated site and recovery artifacts have a 90-day retention
period. Download and retain the relevant artifacts for longer-term recovery.
For a stylesheet-changing release, the backup contains the prior active
stylesheet bytes, even though its content-addressed file remains on the server.
The newer recovery-plan schema distinguishes the logical release inventories
from physically retained immutable stylesheets. Earlier incremental and
full-backup formats and releases using `assets/site.css` remain recoverable.

1. If publication fails or the site's smoke checks fail, find the run ID (the
   number in its Actions URL) and attempt number of the deployment to undo.
   Confirm that `production-backup-<run attempt>` exists. A failure before
   this artifact is saved cannot have changed the published files.
2. Run **Deploy production** manually on `main` with `rollback_run_id` and
   `rollback_attempt` set to those values. Approve the `production` job.
   It verifies the recovery artifact checksum, source run and attempt, and the
   completeness of its previous and intended release manifests and backup
   inventory. It acquires the same exclusive operation lock and verifies the
   exact protected recovery job and trusted release record. With a completed
   release and no pending marker, the live manifest must match that record.
   An incomplete record must identify the selected recovery plan even if its
   transaction marker is already absent. The job restores the affected original
   files and removes managed files that were absent before deployment, while
   retaining displaced content-addressed stylesheets. The target stylesheet
   is verified or restored from the backup before the HTML is restored.
   It checks the affected files and directories, the restored
   manifest, removed paths, publicly served canonical pages and exact versioned
   stylesheet URL when present. It then removes the transaction marker and marks the new
   release record as successful. The record describes the restored release,
   including its original source commit. Recovery removes
   directories absent before publication only if they are empty, starting with
   their deepest children. Pre-existing directories and directories containing
   unrelated files are preserved. Expired inactive CSS cleanup runs after
   successful recovery under the same lock.
3. Verify the outcome before rerunning deployment. Recovery can be repeated
   after an interrupted restoration. It refuses to overwrite a state that
   differs from both recorded versions. Without a pending marker, it requires
   the affected paths to match the complete recorded before or after state.
   With the matching marker, a mixture of the two states is expected after an
   interrupted operation. For a subsequent successful release, roll back releases
   in reverse order. If a transaction is pending, the workflow
   accepts only its matching recovery backup. Use the run ID and attempt reported
   in the error message. Keep the transaction marker until verified recovery.

A hard interruption may leave a temporary `.world-illustrated-stage-…`
subdirectory. Its name is logged before the directory is created. With no
deployment or recovery running, remove only the staging subdirectory identified
by the interrupted run from this site's document root
through SFTP or the hosting control panel. Keep host-managed files and backup
artifacts intact. For an older saved backup whose GitHub artifact has expired,
perform the following approved recovery while production workflows are idle.
Use the current scripts, an authenticated `gh` with deployment write and Actions
artifact read access, Paramiko, the dedicated key and the pinned host. The SFTP commands require
`SFTP_USERNAME` and `SFTP_PRIVATE_KEY`. Set `backup` to the saved directory.
The restore command holds the operation lock throughout restoration, HTTP and
SFTP verification, and release recording.

```sh
python3 scripts/deploy_site.py restore --repo zhunkoff/world-illustrated --backup "$backup"
```

If recording completion fails, retain the record ID from the log in `record`
and the backup directory in `backup`.
While production is idle, retry completion with the same record. Use `--state after`
for publication or `--state before` for recovery. The command reacquires the lock,
checks the record identity and exact recovery plan SHA-256, verifies the affected
target paths, manifest and canonical pages over HTTPS and SFTP, and completes the
transaction and record. For a legacy full backup it verifies the complete target
inventory. A legacy incomplete record without a plan digest requires either the
matching transaction marker or an available original GitHub backup artifact; in
the latter case the archive SHA-256 and the original plan are checked before
completion or recovery. A subsequent failed attempt that never created a new
release record does not prevent this retry.

```sh
python3 scripts/deploy_site.py finish --repo zhunkoff/world-illustrated --backup "$backup" --state before --record-id "$record"
```

A hard interruption can leave `.world-illustrated-operation.json`. Its owner
ID and, for GitHub Actions, run and attempt are printed when acquiring the lock.
Before removing a stale lock through SFTP or the hosting panel, confirm that the
owner has stopped and no production workflow or manual recovery is running.
Remove only that verified lock from this site's document root and retain any
pending transaction marker and recovery backup. Then resume the approved recovery
or completion. Locks have no automatic expiration.

Manual dispatch remains the production trigger following the decision on
25 December 2026. If the decision changes, automatic publication can be enabled by
adding a `push` trigger for `main` to `.github/workflows/deploy.yml` and allowing
its `build` and `deploy` jobs for push events as well as manual non-rollback
runs. Keep the `main` condition, the build dependency, the protected environment,
and manual dispatch with recovery inputs. A push-triggered deployment still
requires manual approval.

## Daily public integrity audit

The **Audit production integrity** workflow runs daily at 01:17 UTC and can
be dispatched manually on `main` from GitHub Actions. Its repository token has
read-only permissions, and it uses HTTPS exclusively. It has a separate
concurrency group so it cannot replace a queued production deployment.

The expected release identity is stored in GitHub Deployments under the
`production-release` environment. A new record is created from the verified
recovery plan after acquiring the exclusive operation lock, staging and verifying
the planned remote state, and before any live file changes. New records include
the recovery plan digest and the verified protected deployment ID. The audit
continues to accept the historical baseline and older full-backup release
records. A record receives a successful status only after SFTP and HTTP checks
and transaction completion.
These records do not expire with build and recovery artifacts. Keep them while
the corresponding release is active. The initial baseline is the successful
deployment `8842868888` from
[run 51781526991](https://github.com/zhunkoff/world-illustrated/actions/runs/51781526991),
whose expected manifest digest was verified against its recovery artifact.
The historical release was registered as deployment `8867124521` in the separate
`production-release-baseline` environment. To repeat the registration if necessary,
use an authenticated `gh` with deployment write access and the validated
`production-backup-1` directory from that run. Registration performs a
full public audit before writing the record and uses HTTPS only. The audit uses
the historical record until the first regular release record exists, with the
manifest checksum stored in GitHub in both cases. A rollback records the
restored manifest and its actual commit, even if it differs from the workflow's commit.

```sh
python3 scripts/production_integrity.py --repo zhunkoff/world-illustrated register-baseline --backup "$backup"
```

The audit verifies the public release manifest's structure, safe paths,
SHA-256 and source commit against the trusted record. Then it checks every
listed file with up to eight parallel HTTPS requests. Each request uses a
fresh query parameter and cache-revalidation headers to obtain current content,
and hashes the received body. The audit checks the production workflow, the
operation lock, transaction marker, release record and manifest at both ends of the scan.

The Actions job summary reports the release, checked files, downloaded bytes,
elapsed time and affected paths with HTTP status or expected and observed
checksums. `FAILED` means a stable release has integrity discrepancies or HTTP
verification errors and fails the workflow. A failed manifest request is reported
along with any already detected discrepancies. Use the approved recovery procedure
to remediate confirmed integrity failures.
`INCONCLUSIVE` is explicitly reported with a workflow warning when publication
or recovery is active, the operation lock or transaction marker is present, the release changed,
or a production deployment has no corresponding completed release record.
A failed deployment before creation of a new release record can leave the
previous release verifiable if no transaction is pending. Rerun after the
operation is verified and production is stable.
Only `VERIFIED` confirms the complete public file set. Publication and recovery
verify their affected file sets and canonical pages synchronously. A successful
release record supplies the trusted identity for the next independent full audit.

Use the following command to run the same read-only audit locally with an authenticated `gh`.

```sh
python3 scripts/production_integrity.py --repo zhunkoff/world-illustrated audit
```

The script exits with code 0 for `VERIFIED`, 1 for `FAILED` and 2 for
`INCONCLUSIVE`. The scheduled workflow records an inconclusive result as a
warning with an explicit summary.

## Publication dates for new materials

Before starting a deployment that introduces new materials, agree the intended
first public publication date for each material. Set the shared `publication_date`
in its `guide.toml` to that calendar date (`YYYY-MM-DD`) and validate the resulting
build. The date describes first public availability at `https://world-illustrated.com/`.
Keep the original date for already published materials, including during corrections
and other updates.

Before approving the production deployment, verify the intended date against the
scheduled publication day and the metadata of the exact source commit. If the first
publication is postponed to a different day, leave the outdated artifact undeployed,
update the metadata on a new commit and build and validate a new artifact. Approve
only the corrected build. After publication, confirm the date against the successful
production release record and verify that the new localized material pages are
publicly available. Check both homepages on desktop and mobile, including the
recently published cards, their order, links and previews. If production availability
began on a different day, establish the actual first public date from the release
records and correct the metadata in a subsequent validated deployment. Preserve that
confirmed date thereafter.

## First public deployment verification

The first production deployment was verified on 25 December 2026 for
[#84](https://github.com/zhunkoff/world-illustrated/issues/84).

- [Deploy production run 51602741049](https://github.com/zhunkoff/world-illustrated/actions/runs/51602741049),
  attempt 1, succeeded on 24 December 2026. Its source commit was
  `e57a3ddc5c7ef06ef3bf964af517ad3b629495f0`.
  The deployed artifact was `site-e57a3ddc5c7ef06ef3bf964af517ad3b629495f0`
  (ID `17776195715`). The calculated site digest matched the deploy job's
  `65404caa83858104816e132b3c9839eedd259f76e621b2158e9c165e624c8105`.
- [The public root](https://world-illustrated.com/) returned HTTP 200 over
  HTTPS and opened the English catalog in the browser. The HTTP and `www`
  variants returned HTTP 301 to the canonical HTTPS host, preserving the
  tested guide path. An absent URL returned HTTP 404.
- [The English catalog](https://world-illustrated.com/en/),
  [the Russian catalog](https://world-illustrated.com/ru/) and all 30 localized
  guide pages were reachable. All 128 files returned HTTP 200 with appropriate
  media types and matched the deployed artifact byte for byte, including 30
  PDFs, 30 SVGs and 32 PNGs. All 125 distinct internal link and image targets
  resolved. Every downloaded PDF contained one A4 page.
- [The sitemap](https://world-illustrated.com/sitemap.xml) contained exactly
  the 32 canonical catalog and guide URLs. The corresponding HTML had
  reciprocal English and Russian language links, consistent canonical URLs,
  descriptions and Open Graph metadata with reachable preview images.
  [The robots file](https://world-illustrated.com/robots.txt) allowed crawling
  and identified the production sitemap. No retrieved response had an
  `X-Robots-Tag` blocking indexing.
- Both catalogs and the [English](https://world-illustrated.com/en/abo-rhd-blood-groups/)
  and [Russian](https://world-illustrated.com/ru/abo-rhd-blood-groups/) blood
  guides were inspected in the browser at 1440 × 900 and 390 × 844 CSS pixels.
  Both standalone SVGs opened and rendered, and both downloaded PDFs were
  rendered and visually inspected. A long Russian heading overlapped the SVG
  on the desktop guide page. A stylesheet correction was verified locally
  across both catalogs and all 30 guide pages at widths of 320, 390, 672, 673,
  768, 1024 and 1440 CSS pixels without heading or page overflow. The local
  Docker build and check also passed for `/` and `/preview`, with all 43
  tests passing in each run. Publication and live verification of that
  correction are still pending.

The decision is to keep manual production deployment with manual approval.

Google Search Console, Yandex Webmaster and Bing Webmaster Tools were selected
for monitoring. The production sitemap submission results are as follows.

- [Google Search Console](https://search.google.com/search-console?resource_id=sc-domain%3Aworld-illustrated.com)
  verified the whole domain via a TXT record in the Sprinthost DNS zone on
  25 December 2026. The submitted sitemap was processed successfully, with
  32 discovered pages. Indexing reports are still being prepared.
- [Yandex Webmaster](https://webmaster.yandex.ru/site/https:world-illustrated.com:443/indexing/sitemap/)
  verified ownership of the canonical HTTPS site via a TXT record in the
  Sprinthost DNS zone on 25 December 2026. The sitemap was added successfully
  and queued for processing. The service temporarily keeps submitted files in
  this queue even after processing, so its processed URL count is not yet
  available.
- [Bing Webmaster Tools](https://www.bing.com/webmasters/sitemaps?siteUrl=https://world-illustrated.com/)
  verified the canonical HTTPS site through a CNAME record in the Sprinthost
  DNS zone on 25 December 2026. Sitemap submission succeeded. The status was
  `Processing`, with zero reported errors or warnings and no discovered URL
  count available yet.

Keep the TXT and CNAME verification records in the domain's DNS zone to retain
the verified ownership. All three webmaster tools have accepted the production
sitemap. Completion of the first launch verification remains pending until
the stylesheet correction is published and verified on the live site.
