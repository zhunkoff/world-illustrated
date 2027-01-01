# Incremental deployment performance

Issue [#120 — Benchmark incremental deployment performance](https://github.com/zhunkoff/world-illustrated/issues/120). Controlled measurements on 27 December 2026 and production confirmation on 28 December 2026.

## Production baseline

The successful [production run 51781526991](https://github.com/zhunkoff/world-illustrated/actions/runs/51781526991) published source commit `8496f493da021f8f3289eebb9c9769e4dcfd9913` with 128 public files (15 bilingual materials, approximately 25 MB). The historical [build job](https://github.com/zhunkoff/world-illustrated/actions/runs/51781526991/job/160081897208) and [deployment job](https://github.com/zhunkoff/world-illustrated/actions/runs/51781526991/job/160083582246) provide the stage timestamps. Production deployment `8842868888` was `waiting` from 12:03:41 to 12:06:55 UTC, `queued` until 12:07:01 UTC, then `in_progress`.

| Phase | Observed duration |
| --- | ---: |
| Build and check job | 4 min 15 s |
| Waiting for production approval | 3 min 14 s |
| Runner queue after approval | 6 s |
| Back up the published site | 12 min 11 s |
| Publish the validated artifact over SFTP | 62 min 23 s |
| HTTP smoke check | 2 s |
| Complete the verified publication | 12 min 13 s |
| Active deployment job | 87 min 9 s |
| Entire workflow run | 94 min 55 s |

The baseline logs report 129 recovery paths including the release manifest, and an uploaded GitHub recovery artifact of 14,630,137 compressed bytes. The old deployment did not emit SFTP operation counts or separate file-content and manifest traffic. Those historical values are unavailable. The GitHub archive traffic is separate from SFTP traffic.

The current source commit `235116f5b912fafc82fa6329fde5bdf77e55a2d0` has a successful [build and check run 52102704280](https://github.com/zhunkoff/world-illustrated/actions/runs/52102704280). Its build job took 13 min 59 s, including a 13 min 29 s combined build, check and reproducibility step. This step includes the reproducibility experiments introduced after the historical baseline. The source artifact is `site-235116f5b912fafc82fa6329fde5bdf77e55a2d0`, ID `17974147429`.

## Isolated environment and methodology

The input is the authenticated CI ZIP (128 public files, 25,157,720 uncompressed bytes). The benchmark independently retrieves the SHA-256 and source commit from the saved GitHub artifact metadata, checks the successful workflow-run metadata and verifies the ZIP content **before** extracting it. It rejects a mismatched commit, inconsistent run repository or workflow identity, a failed source run, an incorrect artifact checksum, duplicate or unsafe archive paths and an incomplete bilingual material. The required source workflow is Build and check (`.github/workflows/build.yml`, ID `448573754`) in repository `1489765577`. Metadata is copied into a private input snapshot, read once, and hashed from the same bytes that were parsed and checked. The authenticated ZIP has SHA-256 `cd30cba8b5383c07168d61685efc09b2dff8fb6042ebc9ceb132c9f562737c85`. The resulting source release manifest has SHA-256 `6d693a7099c3cecfaa6f56032e18867158177c1eb714cef45a6af7b6d0ff329d`. Each result records the archive and metadata hashes, CI run and artifact IDs, input commit, actual deployment script hashes, pinned build-image reference and inspected Docker image/container IDs. The direct script entry copies only the required Python source files, launcher, benchmark Dockerfile and pinned build-image lock into a private snapshot. It imports the launcher and its dependencies from that snapshot in an isolated Python interpreter with bytecode writes disabled and an unused cache prefix. Docker builds from the same snapshot and mounts it read-only at `/work`. The worker likewise runs isolated Python with an unused cache prefix. The launcher obtains the immutable image ID from Docker build, creates the container from that ID and inspects its actual image identity, architecture, read-only snapshot mount and network mode before and after execution. It verifies both interpreters use source-only execution, verifies the worker source hashes, requested profile and measured queues, scenario matrix, transfer evidence, aggregate metrics and exit status before marking the host report complete. The worker has no Docker socket and cannot claim verified host completion or supply its own runtime image ID. The direct host entry uses only the standard library to acquire the exclusive output lock, reject symlink and hard-link aliases and initialize an atomic incomplete report with a new run identity before copying any source files. The snapshot launcher inherits the same open lock descriptor and verifies the initialized run identity before measuring. The host atomically checkpoints partial samples and records preparation or execution failures in the current result, including failures before the snapshot interpreter starts. The persistent lock file serializes benchmark ownership without truncating input or log aliases.

The reference build image is `ghcr.io/zhunkoff/world-illustrated-build-env@sha256:4232074a4a1c6cdd2b9373ed898981429e41d6e7072471c6a7dd10cf25b772a9`. The [benchmark image](../scripts/benchmark.Dockerfile) adds OpenSSH, Paramiko and iproute2 from the same Debian snapshot (`20261225T000000Z`). Runtime is Debian 13 on Docker Desktop Linux `6.12.54-linuxkit`, `linux/amd64` under emulation on an Apple M3 Pro (arm64, 18 GiB of host RAM), with 12 visible CPUs and 8.2 GB of Docker VM memory, Python 3.13.5, OpenSSH 10.0p2 Debian-7+deb13u4 and Paramiko 3.5.1. The SSH daemon uses freshly generated Ed25519 host and client keys, public-key authentication and a loopback-only listener. The disposable container has no external network, no production secrets and no mounted Docker socket. Its document root serves HTTP over the same loopback network. This tests real SSH encryption, SFTP packet handling and atomic overwrite support. GitHub records and statuses are supplied by an in-memory implementation of the release-record API. Production HTTPS, GitHub API calls, approval delays, artifact-service latency and actual WAN/hosting conditions require a real approved deployment to measure.

Each scenario starts from an independent physical copy of a verified fixture with a fresh simulated hosting directory. An independent expectation checks the precise set of bilingual materials, guide paths, scaled catalog and sitemap changes, and added/changed/removed paths for each scenario before measuring it. The fixture verifier checks the entire original payload and exact permitted annotation of every generated guide file independently of the generator, including PNG chunk length, text and CRC. It reconstructs the expected catalog insertions and sitemap entries from the source bytes and verifies the exact single-file and stylesheet changes. The fixture size, distinct content hashes, independent inodes and median/maximum source guide sizes must match the requested workload. After each operation, the measured counts and content upload bytes must match the verified delta and file sizes. A separate requested matrix enumerates every applicable collection size, scenario and repetition and must match the completed, verified samples exactly. CSS, addition, deletion and interruption are current-size scenarios only, so explicit selections with no applicable case are rejected. Every public file is checked by SHA-256 before timing and again after successful publication or recovery, including files that are unchanged by the operation. The exact expected file inventory, including removal and retained hashed CSS files, the stylesheet-retirement registry, the manifest, preserved hosting configuration, verified release record, and absence of unexpected files, pending marker, lock or staging directory are checked independently of deployment metrics. This full local audit runs outside the timing window and adds no SFTP traffic to the measured operation. The benchmark also checks exact previous content in the recovery artifact and independently observes every completed SFTP write at the file-handle boundary. It verifies the complete set of staging paths and payloads against the changed-file hashes, the exact source or target manifest, the transaction marker derived from the verified plan, the two empty atomic-rename probes, the canonical operation lock and the expected retained-stylesheet registry where applicable. These checks do not depend on the deployment's content-staging classification. Each logical write is recorded with its path, independent role, observed classification, checksum and bytes. The summed logical payload must match the SFTP protocol write bytes and the separately reported content/control upload counters. Extra paths, repeated writes, unexpected control payloads and incorrectly classified content cause the sample to fail. The same file-handle observer records all actual opens and completed reads independently of the deployment wrappers. It binds protocol READ request IDs to the observed file handles and reconciles every SFTP DATA response by path, classification, verification pass and payload length. Each logical read must match an expected content or control checksum. The allowed live content is limited to the affected paths and the active stylesheet versions. Every verified upload, including the lock and the zero-byte rename probes, must have a completed read-back with the same path, classification, payload length and SHA-256. A missing read-back fails verification even if the final published files are correct. The observer records the pass number for each logical SFTP read and each protocol DATA response during a verification phase. It also records actual SFTP lstat missing-path results during those phases. For a completed publication or recovery, the final pass must contain the expected checksums of the affected live files, the active and applicable retained stylesheet versions and the target manifest. Deleted paths require a missing file or ancestor in that same pass. Earlier live reads and staging read-backs cannot satisfy these expectations. The interrupted publication has no completed final verification pass and its recovery is checked against the prior release. Unclassified file-handle requests, unexpected paths, mismatched checksums, and differences between logical reads, protocol response bytes and reported content/control download counters cause the sample to fail.

Calls to the existing `prepare_release`, `publish_release` and `restore_release` lifecycle functions use real separate SSH connections for prepare and publish. The benchmark measures local compressed ZIP handoff separately and verifies the saved backup before publication. Host image build/inspection, fixture construction, input and post-release audit, latency calibration, queue configuration checks, matrix/delta checks and the independent backup and staging assertions take place outside the measured operation. The SFTP observer records the completed reads and writes and their protocol payload lengths during the operation, and hashes and validates the recorded payloads after timing. A separate observer wraps the SFTP client and file-handle APIs below the deployment metrics. It counts outermost calls by operation name, including failed attempts and direct metadata operations, and avoids double-counting nested Paramiko calls. Protocol requests outside these observed calls are rejected. The worker and host require exact agreement between the independently observed calls and the deployment counters for every step. The local HTTP client uses the exact canonical URLs for stylesheet checks and cache-busting query parameters for other checks, as in production. The HTTP server records the actual method, request target, response status, Content-Length, request start and verification pass. The client independently records its request start, response completion, response status, content SHA-256, actual response body bytes read before creating the deployment response object, received Content-Length, reported response size, body inclusion and content type. The observer assigns ordered event numbers across the server and client. For each request, the validators require its client start, server start and client completion in causal order and reconcile the server and client Content-Length. Successful response bodies must match that length and the reported response size; HTTP 404 bodies remain unread as in production. Both validators reconcile these observations and require the complete expected request multiset from the verified before/after inventory, including both manifest checks, the three canonical pages, each affected path, expected HTTP 404 responses and the exact active and retained stylesheet URLs. The requests must occur in the public verification pass before the final SFTP verification. The first manifest response must complete before every other public verification request starts, and the final manifest request must begin only after every other response completes. This establishes that the two manifest checks bracket the public content verification, including parallel checks. Prepare and interrupted publication require no public verification requests. The local profile rejects unexpected or missing requests and responses. Both validators also require the final full-audit summary to match the inventory count, manifest SHA-256 and retained stylesheets for the requested published or restored state. They also independently reconcile publication and recovery summaries with the original operation steps, including file classifications, phase durations, client and wire request counts, content/control payload bytes, and the local compressed backup handoff. A missing recovery summary, omitted stage or inconsistent aggregate prevents completion. Recovery uses the local archive already saved during the attempted publication. Fixture release identities are deterministic synthetic SHA-shaped identifiers. Both source and target fixture manifest SHA-256 values are recorded separately from the verified Git source commit.

At current size, repeat publication uses the same content under a new release identity. The single-file scenario appends a comment to `robots.txt`. The bilingual update changes all eight guide files, using the median-size `unit-conversion` material (1,321,199 bytes). The upper-size update uses `us-presidents`, the largest current material (5,954,581 bytes). The worker verifies both representative size ranks against the authenticated input inventory before timing. The addition introduces a clone of the median material, two catalog changes and a sitemap change. The delete scenario removes that addition again from the 16-material fixture. The catalog preview images remain unchanged. The CSS scenario modifies CSS, computes a new content-addressed URL and replaces the exact old URL in every HTML file. The previously active CSS is retained and its registry entry and content are verified. PDFs, SVGs and PNGs keep their checksums. The interrupted scenario raises an exception after the first specified live rename succeeds, verifies the changed file, previous manifest, durable marker and incomplete record, then restores and audits the entire prior release. These are isolated transformations of actual build outputs. The independent CI reproducibility check also validates CSS-only source changes and the resulting artifact hashes.

For scaling, collections of 100 and 1,000 materials include the original 15 and deterministic new guides sampled round-robin from all 15 real bilingual materials. Every clone has separate inodes and unique content annotations (valid PDF and SVG comments, HTML, and valid PNG ancillary chunks). All variant and remote-site trees use independent byte copies. The original size distribution is preserved approximately, including the upper tail. The single-file, median and upper-size guide updates have the same changed output bytes at each scale. Catalog and sitemap bytes do not change within those individual guide update scenarios. Addition or removal of a material that rewrites the catalog or sitemap can legitimately change larger public content files as the collection grows. The normal operating-system page cache remains enabled during repeated runs, including the full-file audit.

For source artifacts with section pages, guide additions, their reversed deletion and scaled collections also update the affected localized section listings. Each clone keeps the original section and localized title; the fixture updates the material count and sorts cards by localized title and stable material identifier. These additional HTML changes are included in the independently verified fixture delta and transfer expectations. Catalog and section preview PNGs remain unchanged in these synthetic transformations. Artifacts predating section pages keep the original workload.

The three network conditions are unshaped TCP loopback, Linux `netem` with a configured 3 ms one-way delay and 50 Mbit/s rate, and `netem` with a configured 10 ms one-way delay and 20 Mbit/s rate. The shaped profiles use a private loopback qdisc inside containers started with `--network none --cap-add NET_ADMIN`. Both directions and local HTTP traffic pass through this qdisc. The unshaped profile requires the default `noqueue` interface. Each measurement starts and ends with a check of the actual root queue against the independently requested profile. The validator requires the complete expected configuration, including delay, zero jitter and correlation, rate with zero overhead, queue limit of 10,000, no additional impairments or ECN, unchanged queue identity and options, and zero packet drops. Both queue snapshots are retained in each sample and checked again by the host. A different profile name or configured delay/rate is rejected even if its own queue is valid. The configured delay corresponds to nominal 6 ms and 20 ms round-trip delay, respectively. The rate applies to the shared loopback queue. Each run records the actual qdisc configuration and statistics, twenty SFTP `lstat` RTT probes and separate observed upload/download goodput for a 1 MiB SFTP payload outside timing. The profiles are controlled sensitivity cases and the hosting RTT and goodput are unknown until separately measured on an approved production run.

Counters distinguish four quantities:

- Deployment client operations, including metadata calls, file opens, reads, writes and closes. Each count is independently checked against the outermost SFTP API calls.
- SFTP protocol requests sent by Paramiko after subsystem negotiation. One client call may result in several protocol requests. File-handle requests are classified as content or control and other path operations as metadata.
- SFTP payload bytes from completed file reads and writes by direction and content/control category. Control traffic includes the full commit-bound manifest, transaction marker, lock and stylesheet registry. SSH and TCP framing overhead are outside this metric.
- Local backup size split into affected previous content and metadata (`plan.json`, before and after manifests), plus compressed ZIP size and local handoff duration.

The fixed active stylesheet is checked by SHA-256 during publication even in the repeat scenario. All other unchanged public content files must remain unopened over SFTP. Exact staged content checks prevent uploads of unchanged data, and the independent full audit detects unexpected changes or removal even if a file was never opened. The scaling check compares client operation counts, non-control wire request counts and content bytes for equivalent changes across collections. The host independently recalculates those comparisons from the complete verified sample matrix and rejects an absent or inconsistent worker scalability summary. Full control traffic and manifest sizes are reported separately.

## Measurements

All four host launchers saved complete, verified results from read-only source snapshots after inspecting the exited Docker containers. Both host and worker reported isolated source-only Python execution. Each sample records and matches its verified content upload size and requested queue profile. All SFTP reads and writes were independently classified and verified, including reconciliation of logical read payloads against the per-path, per-verification-pass SFTP DATA response bytes. The worker and host also reconciled independent client API call counts against the deployment metrics, required a matching read-back for every uploaded path, including empty probes, and checked the required live file checksums and deleted-file absence in the final SFTP verification pass. The worker and host also checked the actual HTTP server GET requests and completed client responses against the required public verification workload, including canonical pages, manifests, changed and removed paths and exact stylesheet URLs. The validators verified the first manifest response completed before all other requests started and the last manifest request began after all other responses completed. Each observed HTTP response length was checked against both server and client Content-Length and the size reported by the deployment response object. They independently checked the full release audit summary against the requested final state. Every publication and recovery aggregate was independently checked against all measured steps. The host independently recalculated the scalability summary from the verified samples and required exact agreement with the worker summary. The actual matrices exactly match all requested applicable scenarios and repetitions. The 48 full-matrix publication attempts included three intentional interruptions and three verified recoveries. The additional controlled-network experiments measured 15 successful publications. The full audit verified every expected public file after each successful publication and each recovery, including unchanged content.

Benchmark image ID: `sha256:69c8bb2a751d8b36d636c9ee444f4c2c14f051571f8dbe3b0120864611bb0bf4`. Executed code SHA-256 values:

- `benchmark_deployment.py` — `e5c05fe21250e791903791386620cf6943e90baa115e7bb3fb87828c974bde8a`
- `deploy_site.py` — `74d735c3197824436b4c73969dd28004b16a7e2f962e092b0b0a759edda5c3de`
- `production_integrity.py` — `5f9d29412265373023ddffb753bc8c02e77a4f04fc699b02fb11377101e7624d`
- `run_deployment_benchmark.py` — `d626de70f77bc214c4d1284626146caeb33baa367130ba613a03772e55879ba7`
- `stylesheet.py` — `2c6c6f84aa38d50692bbbdeaaac47e9dccf44159709f2e97eb3906a3eea8a9d8`
- `benchmark.Dockerfile` — `e439bc49348e96eb5e9b84ca32f6eef1002afa6ada147e7f0e18d0fd70ed7220`

Transfer audit across 129 prepare, publish and recovery operations: 904 completed writes (109,901,633 protocol payload bytes) and 5,082 completed reads (784,273,388 DATA response payload bytes). Every transfer was verified and reconciled with the independent content/control classification. Each upload had a matching verified read-back.

Independent client operation audit: 117,829 outermost client API calls, with exact agreement by operation name in every step.

Final SFTP verification audit: 63 completed publication or recovery passes, 607 required live file checksum checks and 24 required deleted-path absence checks. Every required check had matching evidence from the final verification pass.

Public HTTP verification audit: 895 observed GET requests with matching completed client responses (136,523,450 response body bytes read by the client, 24 expected HTTP 404 responses and 69 exact stylesheet URL requests). All 63 completed public verification passes had the manifest requests in the required order, and all 871 successful HTTP body lengths matched the independent Content-Length and received-byte evidence. Every required check was completed in the public verification pass; prepare and interrupted publication steps emitted no HTTP requests. All 63 final release audit summaries agreed with their expected file inventory, manifest and retained stylesheet paths.

Raw result files under `build/deployment-benchmark/http-sequence-review/` (SHA-256 of exact JSON bytes):

- `loopback.json` — `e8c69977c45795fe35b057e69ee33ec11cfbe3d588d90fe3f63d20ab0ef89ea1` (48 samples, host run `e18de9af90a0431da56cd6764ca1dcd2`, worker run `4bde82a7ba1b4e5ba4a0bc2ce184a17e`, inspected container `2f93c1a4fd2cceb6094bb0907322d3d3fb2e7c2bce3d279c0e708a5930cf4a4e`)
- `wan-6ms.json` — `0200f9ab6163d608d1c98342b9fbb42b878eba8aaf09bf600270aefa5129fc21` (12 samples, host run `cc815ba2caa04c13801dee890ae05d72`, worker run `48428fc7159f4824971f7deb7a54c365`, inspected container `e77e3a820efcace6acb1dd0b3c4c73bad890f4c9e3bc18308a1307eba850ad87`)
- `wan-6ms-scale.json` — `461a70cf1094b5b311fb2515ca87b1c74544b0a3539d287119509da49946c8da` (2 samples, host run `63810783b71a4282ad7a1544903f4d69`, worker run `eb3a6a73d2c5466a9e68bbb32b4c36e9`, inspected container `d50bc51ecaa0d51e679314d7e6489b053e054a3a234b63856afd9fd5172b210c`)
- `wan-20ms.json` — `87bf0a44f9e693aa9caac50754677e4ff5ab148cc3d9cb5efa5731b20324afce` (1 sample, host run `39f1d68135124dd0adfbd6ef2e4b2d13`, worker run `96599ebbbdd14aefb90adaa6c893654d`, inspected container `222a5de1b91330b1a0d56489028f1256a2caf6f9f01007dd86ddc15aff6eba22`)

### Network calibration

| Run | Configured one-way delay (ms) | Configured rate (Mbit/s) | Median SFTP lstat RTT (ms) | RTT range (ms) | 1 MiB up (s) | 1 MiB down (s) | Queue drops |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| loopback | 0 | Unshaped | 0.113 | 0.089–0.177 | 0.896 | 0.246 | 0 |
| wan-6ms | 3 | 50 | 9.463 | 8.121–10.347 | 1.693 | 1.724 | 0 |
| wan-6ms-scale | 3 | 50 | 9.874 | 8.417–10.545 | 1.761 | 1.758 | 0 |
| wan-20ms | 10 | 20 | 27.141 | 24.987–29.712 | 3.050 | 4.287 | 0 |

Calibration was performed after the first sample, outside measurement, and before any remaining samples. RTT is the observed median of 20 SFTP metadata round trips. Goodput includes actual SFTP request/response behavior and is expressed as elapsed seconds for the same 1 MiB payload in each direction. The configured queue rate and observed application payload throughput are different measurements.

### Current-size scenarios and recovery (unshaped)

The local active time includes both deployment scripts and the local compressed backup handoff. Recovery uses the saved backup. Phase values are medians, in seconds. Other script time includes connections and uncategorized work.

| Before size | Scenario | Added / changed / removed / unchanged | Prep & backup | Stage & publish | Verification | Finalization | Other script | Local handoff | Active median | Three active times |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 15 | Repeat | 0 / 0 / 0 / 128 | 0.171 | 0.065 | 0.041 | 0.020 | 0.367 | 0.002 | 0.675 | 0.675 / 0.712 / 0.654 |
| 15 | Single file | 0 / 1 / 0 / 127 | 0.181 | 0.077 | 0.048 | 0.021 | 0.361 | 0.002 | 0.687 | 0.676 / 0.687 / 0.707 |
| 15 | Median bilingual update | 0 / 8 / 0 / 120 | 0.900 | 2.360 | 0.827 | 0.035 | 0.378 | 0.033 | 4.525 | 4.525 / 4.507 / 4.562 |
| 15 | Largest bilingual update | 0 / 8 / 0 / 120 | 3.420 | 10.445 | 3.318 | 0.087 | 0.387 | 0.157 | 17.815 | 17.913 / 17.763 / 17.815 |
| 15 | Bilingual addition | 8 / 3 / 0 / 125 | 0.214 | 1.688 | 0.843 | 0.026 | 0.365 | 0.003 | 3.142 | 3.183 / 3.142 / 3.117 |
| 15 | CSS | 1 / 33 / 1 / 94 | 0.602 | 0.855 | 0.500 | 0.042 | 0.372 | 0.012 | 2.394 | 2.366 / 2.402 / 2.394 |
| 16 | Bilingual removal | 0 / 3 / 8 / 125 | 0.902 | 0.943 | 0.126 | 0.026 | 0.368 | 0.032 | 2.395 | 2.415 / 2.388 / 2.395 |
| 15 | Interrupted publication | 0 / 8 / 0 / 120 | 0.897 | 1.996 | 0.000 | 0.000 | 0.362 | 0.031 | 3.286 | 3.343 / 3.227 / 3.286 |
| 15 | Recovery | 0 / 8 / 0 / 120 | 0.400 | 2.329 | 0.825 | 0.034 | 0.202 | — | 3.783 | 3.814 / 3.774 / 3.783 |

The guide deletion returned the 16-material fixture to its prior 15-material inventory. Each interrupted publication left the selected live change and matching pending marker and was followed by successful recovery and a full checksum audit.

| Scenario | Client operations | Wire requests | Content up (B) | Content down (B) | Control up (B) | Control down (B) | Backup content (B) | Backup metadata (B) | ZIP (B) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Repeat | 522 | 554 | 0 | 16,275 | 15,072 | 148,290 | 0 | 59,077 | 18,566 |
| Single file | 633 | 672 | 89 | 16,846 | 15,072 | 148,290 | 76 | 59,077 | 18,792 |
| Median bilingual update | 1,850 | 3,073 | 1,321,423 | 9,265,340 | 15,072 | 148,290 | 1,321,199 | 59,175 | 642,368 |
| Largest bilingual update | 1,850 | 7,171 | 5,954,805 | 41,699,014 | 15,072 | 148,290 | 5,954,581 | 59,171 | 4,267,891 |
| Bilingual addition | 1,837 | 2,435 | 1,350,460 | 4,178,095 | 16,068 | 152,274 | 27,610 | 61,681 | 27,733 |
| CSS | 6,706 | 7,082 | 267,929 | 1,885,184 | 15,197 | 148,665 | 267,901 | 60,305 | 101,341 |
| Bilingual removal | 1,897 | 2,624 | 27,610 | 5,500,945 | 15,072 | 154,266 | 1,350,460 | 61,679 | 651,791 |
| Interrupted publication | 1,121 | 1,848 | 1,321,423 | 5,389,697 | 15,072 | 88,988 | 1,321,199 | 59,175 | 642,367 |
| Recovery | 1,561 | 2,622 | 1,321,199 | 7,943,529 | 14,984 | 149,039 | — | — | — |

Counts and byte sizes are medians of the respective repetitions. Recovery reuses the already saved backup.

### HTTP verification workload (current-size, unshaped)

Counts and response body bytes read by the client are medians. An HTTP 404 response is required for a removed public path; the deployment client does not read the error-response body. Recovery uses its own HTTP verification after the interrupted publication.

| Scenario | Server GETs | Completed responses | Body bytes read | Expected HTTP 404 | Exact CSS GETs |
| --- | ---: | ---: | ---: | ---: | ---: |
| Repeat | 6 | 6 | 58,549 | 0 | 1 |
| Single file | 7 | 7 | 58,638 | 0 | 1 |
| Median bilingual update | 14 | 14 | 1,379,972 | 0 | 1 |
| Largest bilingual update | 14 | 14 | 6,013,354 | 0 | 1 |
| Bilingual addition | 17 | 17 | 1,411,876 | 0 | 1 |
| CSS | 42 | 42 | 333,016 | 0 | 2 |
| Bilingual removal | 17 | 17 | 86,159 | 8 | 1 |
| Interrupted publication | 0 | 0 | 0 | 0 | 0 |
| Recovery | 14 | 14 | 1,379,748 | 0 | 1 |

### Scaling of independent files (unshaped)

| Materials | Public files | Unique inodes | Distinct SHA-256 | Public bytes | Before manifest bytes |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 15 | 128 | 128 | 128 | 25,157,720 | 14,711 |
| 100 | 808 | 808 | 808 | 161,074,066 | 91,041 |
| 1000 | 8,008 | 8,008 | 8,008 | 1,648,379,506 | 899,241 |

All files in these collections have independent inodes and distinct payload hashes. The equivalent changed content bytes and SFTP operation patterns are checked across the three collection sizes.

| Materials | Scenario | Client operations | Non-control wire requests | Control wire requests | Content up (B) | Content down (B) | Control up (B) | Control down (B) | Backup metadata (B) |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 15 | Repeat | 522 | 440 | 114 | 0 | 16,275 | 15,072 | 148,290 | 59,077 |
| 15 | Single file | 633 | 558 | 114 | 89 | 16,846 | 15,072 | 148,290 | 59,077 |
| 15 | Median bilingual update | 1,850 | 2,959 | 114 | 1,321,423 | 9,265,340 | 15,072 | 148,290 | 59,175 |
| 15 | Largest bilingual update | 1,850 | 7,057 | 114 | 5,954,805 | 41,699,014 | 15,072 | 148,290 | 59,171 |
| 100 | Repeat | 522 | 440 | 216 | 0 | 16,275 | 91,402 | 911,590 | 364,397 |
| 100 | Single file | 633 | 558 | 216 | 89 | 16,846 | 91,402 | 911,590 | 364,397 |
| 100 | Median bilingual update | 1,850 | 2,959 | 216 | 1,321,423 | 9,265,340 | 91,402 | 911,590 | 364,495 |
| 100 | Largest bilingual update | 1,850 | 7,057 | 216 | 5,954,805 | 41,699,014 | 91,402 | 911,590 | 364,491 |
| 1000 | Repeat | 522 | 440 | 1,221 | 0 | 16,275 | 899,602 | 8,993,590 | 3,597,197 |
| 1000 | Single file | 633 | 558 | 1,221 | 89 | 16,846 | 899,602 | 8,993,590 | 3,597,197 |
| 1000 | Median bilingual update | 1,850 | 2,959 | 1,221 | 1,321,423 | 9,265,340 | 899,602 | 8,993,590 | 3,597,295 |
| 1000 | Largest bilingual update | 1,850 | 7,057 | 1,221 | 5,954,805 | 41,699,014 | 899,602 | 8,993,590 | 3,597,291 |

For each equivalent workload the client operation count, non-control wire request count and content bytes remain constant at all three collection sizes. In the single-file case there are 633 client operations and 558 non-control wire requests, while total control payload grows from 163,362 bytes to 9,893,192 bytes. Manifest serialization and transfer, backup metadata and local inventory processing therefore still grow with collection size.

For the same equivalent scaling workloads the observed public HTTP GET counts are also constant at all three collection sizes: 6 for repeat publication, 7 for a single-file change, and 14 and 14 for the median and largest bilingual updates, respectively. The manifest response bodies still grow with the collection.


### Stage duration, scaling and network profiles

The complete loopback matrix uses three repeated measurements. The 6 ms current-size profile uses two repetitions. Its larger-collection tests and the 20 ms CSS sensitivity test each use a single observation. Single observations provide additional profile sensitivity evidence without estimating their variability.

| Run | Materials | Scenario | Prep & backup (s) | Stage & publish (s) | Verification (s) | Finalization (s) | Other script (s) | Handoff (s) | Active median (s) | Individual active times (s) |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| loopback | 100 | Repeat | 0.953 | 0.314 | 0.215 | 0.121 | 0.406 | 0.008 | 2.017 | 2.102 / 2.017 / 1.989 |
| loopback | 100 | Single file | 0.969 | 0.309 | 0.214 | 0.119 | 0.407 | 0.009 | 2.027 | 2.027 / 1.977 / 2.049 |
| loopback | 100 | Median bilingual update | 1.643 | 2.665 | 1.000 | 0.086 | 0.407 | 0.038 | 5.853 | 5.863 / 5.853 / 5.818 |
| loopback | 100 | Largest bilingual update | 4.185 | 10.562 | 3.496 | 0.143 | 0.424 | 0.156 | 18.946 | 18.831 / 18.946 / 19.021 |
| loopback | 1000 | Repeat | 11.288 | 3.079 | 2.026 | 0.856 | 0.845 | 0.080 | 18.072 | 18.072 / 17.823 / 18.821 |
| loopback | 1000 | Single file | 12.290 | 3.128 | 2.047 | 0.907 | 0.841 | 0.080 | 19.182 | 18.959 / 19.182 / 21.193 |
| loopback | 1000 | Median bilingual update | 14.573 | 5.407 | 2.844 | 0.925 | 0.893 | 0.108 | 24.813 | 24.688 / 24.856 / 24.813 |
| loopback | 1000 | Largest bilingual update | 16.754 | 13.460 | 5.269 | 0.847 | 0.859 | 0.232 | 37.548 | 37.548 / 37.610 / 37.478 |
| wan-6ms | 15 | Repeat | 1.323 | 2.697 | 0.847 | 0.687 | 1.112 | 0.006 | 6.672 | 6.701 / 6.643 |
| wan-6ms | 15 | Single file | 1.616 | 3.375 | 1.167 | 0.693 | 1.085 | 0.003 | 7.939 | 7.896 / 7.982 |
| wan-6ms | 15 | Median bilingual update | 9.705 | 18.270 | 9.195 | 0.705 | 1.103 | 0.039 | 39.017 | 38.903 / 39.131 |
| wan-6ms | 15 | Largest bilingual update | 25.319 | 49.182 | 25.455 | 0.710 | 1.107 | 0.166 | 101.939 | 102.194 / 101.684 |
| wan-6ms | 15 | Bilingual addition | 3.998 | 14.430 | 10.752 | 0.761 | 1.149 | 0.010 | 31.101 | 30.777 / 31.426 |
| wan-6ms | 15 | CSS | 21.946 | 35.494 | 18.046 | 1.603 | 1.114 | 0.021 | 78.226 | 77.539 / 78.912 |
| wan-6ms-scale | 100 | Single file | 2.684 | 4.208 | 1.664 | 0.918 | 1.154 | 0.014 | 10.642 | 10.642 |
| wan-6ms-scale | 1000 | Single file | 14.520 | 13.479 | 6.232 | 2.784 | 1.563 | 0.077 | 38.655 | 38.655 |
| wan-20ms | 15 | CSS | 53.187 | 86.408 | 45.703 | 4.120 | 2.424 | 0.020 | 191.862 | 191.862 |

For the shaped profiles, the measured client operation and SFTP payload counts are recorded below. This includes the complete control traffic in the same way as the unshaped runs.

| Run | Materials | Scenario | Added / changed / removed / unchanged | Client operations | Wire requests | Content up (B) | Content down (B) | Control up (B) | Control down (B) |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| wan-6ms | 15 | Repeat | 0 / 0 / 0 / 128 | 522 | 554 | 0 | 16,275 | 15,072 | 148,290 |
| wan-6ms | 15 | Single file | 0 / 1 / 0 / 127 | 633 | 672 | 89 | 16,846 | 15,072 | 148,290 |
| wan-6ms | 15 | Median bilingual update | 0 / 8 / 0 / 120 | 1,850 | 3,073 | 1,321,423 | 9,265,340 | 15,072 | 148,290 |
| wan-6ms | 15 | Largest bilingual update | 0 / 8 / 0 / 120 | 1,850 | 7,171 | 5,954,805 | 41,699,014 | 15,072 | 148,290 |
| wan-6ms | 15 | Bilingual addition | 8 / 3 / 0 / 125 | 1,837 | 2,435 | 1,350,460 | 4,178,095 | 16,068 | 152,274 |
| wan-6ms | 15 | CSS | 1 / 33 / 1 / 94 | 6,706 | 7,082 | 267,929 | 1,885,184 | 15,197 | 148,665 |
| wan-6ms-scale | 100 | Single file | 0 / 1 / 0 / 807 | 633 | 774 | 89 | 16,846 | 91,402 | 911,590 |
| wan-6ms-scale | 1000 | Single file | 0 / 1 / 0 / 8007 | 633 | 1,779 | 89 | 16,846 | 899,602 | 8,993,590 |
| wan-20ms | 15 | CSS | 1 / 33 / 1 / 94 | 6,706 | 7,082 | 267,929 | 1,885,184 | 15,197 | 148,665 |

Every shaped sample reproduced the file classification, client operations, protocol requests and content/control bytes of the corresponding unshaped workload. Differences in elapsed time therefore reflect the configured network profile and measured run variability.


### Observed target comparison at current size

| Run | Scenario | Target active (s) | Worst observed active (s) | Observed result |
| --- | --- | ---: | ---: | --- |
| loopback | Repeat | 120 | 0.712 | Within target in this profile |
| loopback | Single file | 120 | 0.707 | Within target in this profile |
| loopback | Median bilingual update | 300 | 4.562 | Within target in this profile |
| loopback | Largest bilingual update | 300 | 17.913 | Within target in this profile |
| loopback | Bilingual addition | 300 | 3.183 | Within target in this profile |
| loopback | CSS | 600 | 2.402 | Within target in this profile |
| wan-6ms | Repeat | 120 | 6.701 | Within target in this profile |
| wan-6ms | Single file | 120 | 7.982 | Within target in this profile |
| wan-6ms | Median bilingual update | 300 | 39.131 | Within target in this profile |
| wan-6ms | Largest bilingual update | 300 | 102.194 | Within target in this profile |
| wan-6ms | Bilingual addition | 300 | 31.426 | Within target in this profile |
| wan-6ms | CSS | 600 | 78.912 | Within target in this profile |
| wan-20ms | CSS | 600 | 191.862 | Within target in this profile |

The target comparison describes each controlled local profile. The production repeat-publication measurement and the remaining production targets are documented below.

## Reproduce the isolated benchmark

From the repository root, retrieve the retained artifact of the successful source CI run together with its authenticated GitHub API metadata. Retain the ZIP and both metadata files if the artifact subsequently expires. The benchmark verifies archive digest and its association with the successful source run before the first measurement.

```sh
set -e
mkdir -p build
benchmark_dir=$(mktemp -d build/deployment-benchmark.XXXXXX)
gh api repos/zhunkoff/world-illustrated/actions/artifacts/17974147429 \
  > "$benchmark_dir/artifact.json"
gh api repos/zhunkoff/world-illustrated/actions/runs/52102704280 \
  > "$benchmark_dir/run.json"
gh api repos/zhunkoff/world-illustrated/actions/artifacts/17974147429/zip \
  > "$benchmark_dir/source.zip"

benchmark() {
  python3 -B scripts/run_deployment_benchmark.py \
    --artifact "$benchmark_dir/source.zip" --artifact-metadata "$benchmark_dir/artifact.json" \
    --run-metadata "$benchmark_dir/run.json" \
    --commit 235116f5b912fafc82fa6329fde5bdf77e55a2d0 "$@"
}
benchmark --output "$benchmark_dir/loopback.json" --repeats 3
benchmark --output "$benchmark_dir/wan-6ms.json" --profile wan-6ms --repeats 2 --sizes 15 \
  --scenarios repeat single-file guide-update guide-update-large guide-add css
benchmark --output "$benchmark_dir/wan-6ms-scale.json" --profile wan-6ms --repeats 1 --sizes 100 1000 \
  --scenarios single-file
benchmark --output "$benchmark_dir/wan-20ms.json" --profile wan-20ms --repeats 1 --sizes 15 \
  --scenarios css
```

The launcher uses the locked reference base to build the benchmark image on the host. Docker may reuse the image build cache. It supplies the extra network-administration capability only for shaped profiles, within the container's private network namespace. The artifact and run metadata are mounted read-only and the worker results use a private temporary directory. The host runs the launcher and worker from one private source-only snapshot under `build/`, using isolated Python and fresh unused cache prefixes. Direct script entry bypasses any previously compiled launcher bytecode. The snapshot is mounted read-only and the rest of the checkout is outside the worker mount. The host acquires the exclusive result lock and writes an incomplete report before preparing the source snapshot. The snapshot launcher inherits that lock and run identity, writes the report and log atomically, and inspects the exact container before launch and after it exits. Use `--repeats 1 --sizes 15` for a quick smoke test. Each JSON result contains the requested profile, scenario set, repetitions, source and run identities, collection size and unique inode/hash counts, expected delta and verified upload size, network queue snapshots before and after each sample, counters by phase and operation, independent client API call counts, complete verified upload and download events with mandatory read-backs, protocol write bytes, per-path and per-verification-pass DATA response bytes, affected and canonical before/after checksums, final-pass live checksum and absence evidence, ordered HTTP server requests and completed client responses with independent Content-Length and actual and reported body lengths, validated final release audit summary, and independently reconciled aggregates for each step, backup/staging evidence, full inventory verification and observed timings. Check the launcher exit status, current benchmark run identity, exact matrix, `launcher_source_only_python: true`, worker `source_only_python: true`, `runtime.code_snapshot_readonly: true`, `worker_complete: true` and host-verified `complete: true`. A new run resets completion before the code snapshot, source inputs or SSH service are accessed. A snapshot preparation failure leaves the current result incomplete with an error. An overlapping invocation fails without touching the active report. The corresponding `.json.log` contains lifecycle logs copied from the isolated worker. The persistent `.json.lock` provides exclusive ownership for each result path. Results remain isolated under `build/`.

## Correctness verification

The complete `just check` suite ran in the locked reference image, with the authenticated CI site artifact mounted as `dist/`. All 202 unit tests passed, including 48 benchmark regression tests. The new tests cover a premature second manifest request, overlap with the initial or final manifest check, independently recorded response body lengths and server Content-Length, incorrect response-reported byte counts, host rejection of inconsistent HTTP byte evidence, and a valid zero-length response. Existing regression tests continue to cover the complete public HTTP workload, final release audit summaries, the scalability summary, final SFTP checksums and deleted-file absence, client API counts, required staging read-backs, and publication and recovery aggregates. The site check passed for all 15 guides in English and Russian.

Sixty-four additional fault-injection probes passed (39 isolated worker and 25 host probes). With the actual CI artifact, a no-op scale generator claiming 1,000 guides, a no-op bilingual update, explicit CSS at an unsupported size, shortened clone payloads and shortened bilingual update payloads all failed. The worker also rejected a requested WAN profile that applied unshaped loopback, 5% packet duplication, an incorrect queue limit and a pre-shaped interface requested as loopback. During a real OpenSSH repeat publication, removing the unchanged `en/right-triangle/right-triangle.en.pdf` triggered the independent inventory audit while the reference fixture remained intact. The harness rejected an all-zero source SHA. Additional writes of an unchanged 94,912-byte PDF through normal staging were rejected on collections of 15 and 100 materials, including attempts to disguise the payload as a numbered staging file or the empty overwrite probe. Direct reads of the same unchanged PDF through the SFTP client were also rejected on collections of 15 and 100 materials. A publication summary omitting the preparation step and an interrupted publication with a missing recovery aggregate both failed. Each failed worker invocation preserved an incomplete current run with zero accepted samples. A real OpenSSH publication from a private source snapshot still used the verified 120-second target and original code hash despite stale bytecode and subsequent live edits in the input checkout. An overlapping host launcher and a hard-linked log path were rejected while preserving the active report and input metadata. Failure to copy a required snapshot source file or import the child source replaced a previous successful result with a new incomplete run and the actual error. The host rejected independently modified copies of the measured results that omitted the preparation metrics or recovery aggregate. Five additional real OpenSSH probes rejected ten direct, unreported metadata calls at each of 15 and 100 materials, a raw protocol metadata request outside an observed client operation, omission of the changed content staging read-back, and omission of the empty overwrite probe read-back. Both omitted-read-back probes reached the post-publication evidence checks and left the measurement incomplete with zero accepted samples. Two additional host probes rejected independently modified copies of the actual measured report containing unreported metadata calls or a missing zero-byte staging read-back. Five new worker probes preserved staging and earlier successful checks but omitted the final changed-file checksum at 15 or 100 materials, the final restored-guide checksum, the final deleted-file absence check, or the final active-stylesheet checksum. Each was rejected with zero accepted samples. Six host probes rejected an absent scalability summary, an inaccurate summary, internally consistent growth from 633 to 1,633 client operations at 1,000 materials, omission of a required final checksum expectation, removal of final live checksum evidence with earlier successful reads preserved, and missing final deleted-path absence evidence. Five additional worker probes rejected complete omission of the HTTP verification during a guide update, CSS publication and interrupted-release recovery, omission of the precise stylesheet GET while preserving other HTTP checks, and omission of the final release audit summary. Each invalidated the current measurement with zero accepted samples. Six additional host probes rejected omitted HTTP verification, a completed response with no corresponding server request, removal of an exact stylesheet GET, absent final audit evidence, incorrect public file count and manifest hash in the audit summary, and a recovery audit identifying the wrong manifest. Four new worker probes rejected moving the second manifest request to the beginning of public verification during publication and recovery, reporting zero HTTP body bytes despite successful reads, and inconsistent server Content-Length evidence. Five new host probes rejected premature and overlapping final manifest requests, an incorrect response-reported byte count, an incorrect actual byte count with matching reported size, and disagreement between server and client Content-Length. These tests used temporary local files and disposable containers. The detailed verification logs are `check.log`, `regression.log` and `host-regression.log` alongside the four raw JSON results.

The full measured matrix contains 63 publication attempts, including three intentional interruptions with successful recovery and complete release audits. Every host result has both `worker_complete: true` and `complete: true`, a verified read-only source snapshot, source-only Python execution flags and matching measured and expected content upload sizes. All 904 completed writes (109,901,633 protocol payload bytes) and 5,082 completed reads (784,273,388 DATA response payload bytes) across 129 operation steps matched the verified content and control payloads. Every one of the 904 uploads had a matching completed read-back with the expected checksum and length. The 117,829 independently counted client calls matched the deployment counters by operation name in all 129 steps. The worker and host independently reconciled the per-step transfer evidence and all publication and recovery aggregates. The host recalculated all scalability results from the verified samples and found exact agreement with the worker summaries. The 63 completed publication or recovery operations recorded matching final-pass evidence for all 607 required live file checksums and 24 deleted-path absence checks. The independent HTTP checks reconciled all 895 server GET requests with completed client responses, including 24 expected HTTP 404 responses and 69 exact stylesheet URL requests. All 63 completed public verification passes bracketed the other requests with distinct manifest checks. All 871 successful HTTP body lengths matched the server Content-Length, client Content-Length, bytes received and the deployment response-reported lengths. A separate cross-check of the saved successful response lengths against the authenticated source archive, reconstructed scaled catalogs, manifest sizes and verified SFTP payload lengths also matched every response. Both validators confirmed all 63 final release audit summaries against the expected public file counts, release manifest digests and retained stylesheet paths. All 63 samples recorded their requested queue configuration before and after the operation, with zero queue drops. The observed operation and payload counts are reproducible across equivalent network profiles. The new measurement matrix reproduced the previous verified run’s file classifications, client and protocol counts, content/control payload bytes, HTTP response counts and response body bytes for all 63 corresponding publications. The approved repeat publication below supplies a separate production timing and integrity result.

## Production confirmation

### Previous mixed update (27 December 2026)

The approved [production run 52105201809](https://github.com/zhunkoff/world-illustrated/actions/runs/52105201809) at `235116f5b912fafc82fa6329fde5bdf77e55a2d0` used the incremental deployment implementation for the transition from the historical release. The authenticated [recovery archive 17974897878](https://github.com/zhunkoff/world-illustrated/actions/runs/52105201809/artifacts/17974897878) contained the prior contents of the affected paths and the two manifests and plan. Comparing those manifests confirmed one added hashed CSS file, 33 changed HTML files, 30 changed PDFs, one removed legacy `assets/site.css` and 64 unchanged files. The backup contained 4,731,964 bytes of previous public content, 60,118 bytes of metadata, and a 3,984,960-byte compressed ZIP. The release completed with verified record `8880949259`. A subsequent independent read-only audit checked all 128 public files with zero mismatches.

That mixed update took 31 min 23 s of active deployment job time versus 87 min 9 s in the historical baseline. The workloads and file deltas differ between these releases. The mixed update also changed all 30 PDFs, so the 10-minute target for a CSS-only update still requires a corresponding production observation.

### Repeat publication (28 December 2026)

The approved [production run 52244632974](https://github.com/zhunkoff/world-illustrated/actions/runs/52244632974) (attempt 1) published main commit `3ba52bc28627c07fe4cb8bf9ccfb1e42abb4f836` successfully. The preceding release was `235116f5b912fafc82fa6329fde5bdf77e55a2d0`. Both releases contained 128 public files, 15 bilingual materials and 25,157,720 bytes of public content. The [post-merge CI run 52242066832](https://github.com/zhunkoff/world-illustrated/actions/runs/52242066832) and the deployment's own [build job](https://github.com/zhunkoff/world-illustrated/actions/runs/52244632974/job/161561760050) passed all 202 tests, site verification for all 15 materials in both languages and all five reproducibility checks. The build used the pinned reference image `ghcr.io/zhunkoff/world-illustrated-build-env@sha256:4232074a4a1c6cdd2b9373ed898981429e41d6e7072471c6a7dd10cf25b772a9`. The GitHub-hosted build and deployment jobs ran on Ubuntu 26.04.1 LTS, runner image `ubuntu-26.04` version `20261214.36.1`. The deployment runner was in Azure `westus`; the build runner was in `eastus2`. Actual SFTP RTT and goodput to the hosting server during the production deployment were not measured separately.

The [validated site artifact 18030955113](https://github.com/zhunkoff/world-illustrated/actions/runs/52244632974/artifacts/18030955113) has SHA-256 `5eb049773d18f9c467851bec99073f75aec80715acc83fa85d6e1525fe79a582` and compressed size 14,615,437 bytes. The downloaded archive matched that digest, and all 128 extracted file checksums matched the authenticated benchmark source artifact. The new source commit changed the release manifest SHA-256 from `6d693a7099c3cecfaa6f56032e18867158177c1eb714cef45a6af7b6d0ff329d` to `6d564c36b6c5de270b615dd0fe5520132d101e6d9ac13e3567bae3ac84c9a10d`. The [recovery archive 18029977044](https://github.com/zhunkoff/world-illustrated/actions/runs/52244632974/artifacts/18029977044) has SHA-256 `01d9deb5093e407943a91bef1fda020d6acf864e4685abf0a0be10d61e095419`. The downloaded backup and plan were authenticated against their archive digest and recorded plan SHA-256 `ef7e9fcbf4bc79a2512b399b18494cd1f0c77d372e8c243e2b87234e56968f0c`. Both 14,711-byte manifests listed identical public file checksums. The recovery plan changed only the manifest, and the archive contained only its prior version, the new manifest and `plan.json`. Backup public-content bytes were zero; backup metadata totaled 59,085 bytes, with a compressed ZIP size of 17,345 bytes.

Production deployment `8897101078` entered `waiting` at 07:16:02 UTC, `queued` at 07:16:13 after the recorded approval, and `in_progress` at 07:16:24. Its [deploy job](https://github.com/zhunkoff/world-illustrated/actions/runs/52244632974/job/161567046031) started at 07:16:23 and completed successfully at 07:18:51.

| Workflow timing | Previous mixed update | Repeat publication |
| --- | ---: | ---: |
| Build and check job | 14 min 1 s | 11 min 42 s |
| Waiting for production approval | 52 s | 11 s |
| Runner queue after approval | 6 s | 11 s |
| Active deployment job | 31 min 23 s | 2 min 28 s |
| Entire workflow run | 46 min 33 s | 14 min 40 s |

Job durations use the GitHub Actions job timestamps. Approval and post-approval queue durations use the deployment status timestamps. The repeat build, check and reproducibility step took 11 min 18 s. The actual deployment's two scripts and artifact handoff are reported separately below, using the final combined `Production operation summary` from each deployment log.

| Instrumented deployment metric | Previous mixed update | Repeat publication |
| --- | ---: | ---: |
| Added / changed / removed / unchanged | 1 / 63 / 1 / 64 | 0 / 0 / 0 / 128 |
| Preparation and backup (s) | 488.968 | 23.918 |
| Staging and publication (s) | 883.396 | 48.860 |
| Verification (s) | 476.640 | 17.770 |
| Finalization (s) | 9.295 | 13.485 |
| Other script time (s) | 11.440 | 16.529 |
| Total script time (s) | 1,869.739 | 120.562 |
| Artifact handoff (s) | 1.830 | 2.824 |
| Total active script and handoff time (s) | 1,871.569 | 123.386 |
| SFTP client operations | 11,224 | 522 |
| Content uploaded (B) | 4,723,977 | 0 |
| Content downloaded (B) | 33,103,042 | 16,275 |
| Control uploaded (B) | 15,096 | 15,096 |
| Control downloaded (B) | 147,972 | 148,362 |

The repeat publication reproduced the isolated workload's exact SFTP client operation counts by operation name and content payload volume. The 16,275 downloaded content bytes came from checks of the active content-addressed stylesheet. The verified unchanged public inventory accounted for zero additional content uploads. Control payloads were 24 bytes higher on upload and 72 bytes higher on download than the isolated repeat runs, which used synthetic run identifiers. The production summary provides client operation and payload totals; protocol-level request counts are available for the isolated measurements. The protected release record `8897131617` recorded the new commit and manifest digest, and the publication log confirmed HTTP 200, the expected CSS checksum, `text/css` and `Cache-Control: max-age=604800` for `assets/site.84f8045c737486e09fa93211e4673e70f3a691f8a2941c42ff0ebbdd6b616118.css`.

The independent [production integrity audit run 52246760842](https://github.com/zhunkoff/world-illustrated/actions/runs/52246760842) on the same main SHA completed with `Production integrity: VERIFIED`. It verified release record `8897131617`, the expected new manifest SHA-256 and all 128 public files, with zero mismatches. It downloaded 25,187,142 bytes including manifest checks in 22.3 s. This full audit ran after the publication and is outside the active deployment timing.

### Production target assessment

| Scenario | Active job target (s) | Production observation (s) | Observed result |
| --- | ---: | ---: | --- |
| Repeat publication | 120 | 148 | 28 s over target |
| One changed output file | 120 | Pending | Production observation required |
| Add or update one bilingual material | 300 | Pending | Production observation required |
| CSS-only update at current size | 600 | Pending | Production observation required |

The repeat publication exceeded the active deployment target by 28 s (23.3%). Even the instrumentation interval comparable to the isolated benchmark exceeded 120 s by 3.386 s. Real staging/publication took 48.860 s, preparation/backup took 23.918 s, verification took 17.770 s and finalization took 13.485 s. Other script work and artifact handoff added 19.353 s. The remaining approximately 24.6 s of job time includes runner setup, artifact download, the 15 s SFTP client installation step and job cleanup. SFTP operation counts and content transfer volume match the isolated repeat case, while the actual phase durations are substantially higher (6.701 s was the maximum isolated repeat time). The production workflow includes real hosting SFTP and HTTPS, GitHub release-record API operations and artifact-service handoff. The measured stage costs explain the overall overrun. Attribution between network latency, server response time and GitHub API calls requires separate instrumentation or controlled production measurements. A single observed production repeat provides evidence of the deviation, with variability still to be measured.

Issue #120 remains open. Record further approved production publications with real single-file, bilingual-material and CSS-only changes, including actual elapsed times, transfer metrics, checksum deltas and full integrity audits. Repeat the no-content-change publication after investigating the measured overrun to assess the two-minute target again. Keep the 100- and 1,000-material tests isolated. For the CSS-only scenario, include the old and new hashed stylesheet paths and all changed HTML references, verifying that unchanged PDF, SVG and PNG inputs retain their output checksums.

Useful read-only queries after the approved publication are:

```sh
gh run view "$run_id" -R zhunkoff/world-illustrated \
  --json headSha,url,status,conclusion,jobs,createdAt,startedAt,updatedAt
gh run view "$run_id" -R zhunkoff/world-illustrated --log | \
  rg 'Production operation summary|Production release record|Verified stylesheet'
gh api "repos/zhunkoff/world-illustrated/deployments?sha=$source_sha&environment=production"
gh api "repos/zhunkoff/world-illustrated/deployments/$deployment_id/statuses" --paginate
```

Match the deployment status log URL to the exact run job because retries and multiple workflow runs can share a SHA.

## Issue #149 — Deployment latency optimization (28 December 2026)

The production repeat publication above established a 148 s active-job baseline, including 123.386 s inside the two scripts and recovery-artifact handoff, against the 120 s target. The measured staging/publication and preparation/backup phases consumed 72.778 s combined. The production summary counted 411 `lstat` and `normalize` operations out of 522 client SFTP calls. A local replay of the protected lifecycle identified 37 GitHub API calls (35 GET and two POST) and six public HTTP requests. It did not measure the individual durations of those production requests. The dependency installation step in the active production job took 15 s. The historical build job ran from 07:04:19 to 07:16:01 UTC (702 s), followed by 22 s between build completion and the protected deployment job start at 07:16:23 UTC. That gap includes approval and scheduling; the available job timestamps do not isolate the approval wait. The deployment job completed at 07:18:51 UTC (148 s active). Build/runtime preparation and approval waiting are outside the 120 s active-job interval; runtime download, load and initialization inside the approved job are included.

The follow-up implementation adds the following measurements and changes, including the corrections from all five review rounds.

- The deployment summary retains per-command, per-phase operation counts, exceptions, minimum, median, 95th percentile, maximum, summed durations and the union of elapsed intervals. It measures SFTP operations (including file-handle closure), SSH authentication/session setup, GitHub API endpoint classes and DNS/TCP/TLS connection setup, and HTTPS attempts and retry waits. Expected missing-file SFTP results can be counted as exceptions. Request arguments, URLs and credentials are excluded from the timing evidence. The active deployment job still includes runner setup, artifact downloads, runtime initialization and the script invocations. GitHub job and step timestamps supply the timing of work outside the scripts. The measured script interval now includes timing-statistics aggregation; a controlled-clock regression test verifies this boundary.
- Root-level reads reuse the immediate parent validation performed by `read_file`; directory traversal validates an existing component from the same fresh `lstat` result and checks its canonical path with `normalize`. The rename preflight validates a shared parent once immediately before the rename. Fresh checks of types, symlinks, canonical parents around actual reads and mutations, staging read-backs, checksums, lock ownership and release/transaction states remain part of the operation. Unchanged public content remains outside the transfer and backup set.
- The protected deployment uses a persistent, authenticated HTTPS connection in an isolated worker process. The parent enforces a single 60 s deadline for the call across worker startup, DNS, TCP/TLS, response transfer and at most one retry after a GET transport failure. On a timeout it terminates and reaps the worker, including when DNS is blocked in native code; an uncertain POST is never replayed. Bounded worker teardown follows deadline expiration. The process receives only the API token and necessary non-secret runtime settings; SFTP credentials stay with the protected parent. The private IPC channel carries bounded metadata frames, and the parent records complete supervised call timing plus individual worker request and connection intervals, including observed unfinished attempts on timeout. Existing protected workflow/job, release and recovery-plan identity checks remain in place. Regression tests exercise actual loopback connection reuse, slow response expiration, the shared retry budget, a worker blocked in DNS, an incomplete IPC frame and oversized frames. The controlled DNS probe below additionally confirms the behavior against an actual local resolver. Recovery source-run and artifact lookup use the same timed client with strict identity and digest checks. The preparation step publishes its summary to stderr and the job step summary and persists the metrics before returning, including upon a failed lookup or when restoration never starts. Tests exercise a successful lookup and a transport failure with a retry, with the output fields kept separate. Local/manual execution retains `gh`. The isolated benchmark continues to use in-memory release records, so actual production API and TLS durations remain a production measurement.
- The canonical pages and exact active stylesheet URL are checked concurrently first. Their success permits the affected-path verification, with at most eight outstanding checks and no further scheduling after a failure. First-failure publication, scheduling, and admission of each HTTP attempt share a lock. Admission occurs at the timing entry boundary, before network work and before the attempted GET is counted. An admitted request can finish concurrently; a rejected attempt contributes no GET and retry backoff is interruptible. Tests verify the failed canonical gate leaves the affected workload unstarted, a failed affected check leaves subsequent work unscheduled, a concurrent transient failure stops retrying during backoff, and a worker paused during initialization of its second GET is rejected when it resumes after the canonical failure. The original failure and pending transaction remain intact. The initial manifest response completes before the other requests begin, and the final manifest check follows completion of all successful responses. Worker and host independently validate the manifest brackets, required response identities and body lengths. The fourth-review validator requires all canonical-page and exact active stylesheet responses to finish before affected-path requests in both event order and observed intervals. For publication and recovery it identifies the active CSS from the corresponding release state; the cache-busting and exact checks of the retained version remain affected-path work. It checks consistency of client/server sequence marks with the independent observation windows without assuming identical start order for concurrent workers. The eight-worker concurrency limit is enforced in event order, native intervals and instrumented GET intervals. Four new regression tests simulate reordered canonical and affected checks, distinguish active and retained CSS in both directions, accept eight and reject nine concurrent requests independently in all three views, and reject sequence marks that contradict non-overlapping native intervals. The exact previously accepted mutations of a real single-file and CSS sample were also rejected in memory. The fifth-review validator assigns instrumented GET intervals to the initial manifest, canonical-page/active-CSS gate, affected-path group and final manifest using chronological boundaries and the verified group counts. It requires disjoint stages and matches native observations one-to-one within the corresponding group, permitting concurrent and differently ordered intervals inside each group. This closes the gap where a logically impossible overlap in the instrumentation alone could otherwise pass while native intervals and event order remain correct. Two new regression tests recompute valid statistics after extending intervals across each of the three stage boundaries in either direction, and distinguish active and retained stylesheet timing groups for publication and recovery. The previously accepted manifest and canonical-gate mutations of actual fourth-round data were rejected in memory. An initial regression run detected a change in diagnostic precedence for the scalability check; the prior host validation order was preserved before any final measurements, and the complete profile suite was rerun successfully.
- The worker records actual operation intervals and inclusive phase spans alongside separate native SFTP client call intervals, SSH connection/session intervals and independently observed HTTP response time intervals. Worker and host reconstruct disjoint phase windows, recompute counts, exception counts, extrema, median, nearest-rank p95, duration sums and interval unions, match each timed call with its independently observed interval, verify non-overlap for serial SFTP/SSH and across subsystems, require successful SSH connection before opening the SFTP session and session setup before any SFTP or HTTP call, require preparation and staging SFTP calls to precede public verification, and verify chronological bracketing by the HTTP manifest intervals. Reports use compact JSON to reduce the overhead of repeated report writes with the extra evidence. Tests reject missing timing evidence, impossible statistics, fabricated exception counts, HTTP intervals moved before SSH setup, overlapping serial subsystem intervals and inconsistent phase windows. The third-review host regression also shifts both independently observed and instrumented intervals together while preserving individual durations, aggregates and valid phase windows. It checks reversed SSH setup, failed connection evidence, SSH after all SFTP/HTTP, HTTP before SSH, and HTTP before staging. All are rejected for the intended chronology constraint.
- The normal CI runtime job now packages, reloads and authenticates the actual image archive with the same production wrapper, exercises a real non-root invocation with writable run-data and read-only source, and runs its offline test suite against the verified image. Image pulls are disabled during wrapper execution with `--pull=never`; production retains its protected credentials and artifact identity checks.

The final DNS probe used the pinned reference container with external networking disabled and a loopback DNS server that dropped all queries. The raw log is `dns-probe.log` in the final evidence directory.

```text
Deadline 1.0s, elapsed 1.014 DNS packets 2 worker reaped True
Timing counts: {'GET deployments': (1, 1), 'call': (1, 1), 'connect': (1, 1)}
```

A separate local loopback HTTP/1.1 probe compared the direct client and supervised worker using identical requests, with three independent connections per implementation and 20 reused requests after the first request on each connection. Each trial retained the same peer for all 21 requests. This measures local worker startup and IPC overhead without external DNS, TLS or GitHub traffic.

| Client | First request times (s) | Reused request median (ms) | Reused request p95 (ms) |
| --- | --- | ---: | ---: |
| direct | 0.004 / 0.001 / 0.001 | 0.121 | 0.187 |
| supervised_worker | 0.134 / 0.130 / 0.130 | 0.206 | 0.305 |

The full local observations are retained in `api-worker-overhead.log`. The subsequent approved production measurement of GitHub HTTPS latency and active-job timing is documented below.

### Prepared deployment runtime

The [deployment runtime recipe](../deploy-env/Dockerfile) uses `debian:trixie-slim@sha256:8aa5a7bf5a1955bddbe7d74fcdd0b91ab30e74362a8b73af672b0481b35b44a0` and the same signed Debian snapshot (`20261225T000000Z`) as the reference build. The separate runtime job builds, packages, reloads and verifies the image before production approval, and supplies the artifact ID, archive SHA-256 and immutable image ID to the protected job. The job authenticates the archive and loaded image, including its `linux/amd64` identity, then invokes publication or recovery with a read-only source checkout, a dedicated writable backup/metrics directory and the protected job's credentials. The normal workflow no longer runs a network package installation inside the active deployment job.

| Current local runtime CI measurement | Observed value |
| --- | ---: |
| Build the locked deployment runtime | 1.663 s |
| Package the deployment runtime | 2.271 s |
| Verify the packaged runtime through the protected wrapper | 1.202 s |
| Verify the deployment runtime without network access | 13.587 s |
| Image size (uncompressed) | 167,954,745 B |
| Compressed archive | 64,815,037 B |
| Offline runtime tests | 126 passed (12.720 s) |

The final local runtime image ID was `sha256:7093ab897c392470c1a5da8d8db7fee5ac263700b9e026c65bfa9ac33c6101a8` and the tested archive SHA-256 was `97b2f4efa25057641c6538d5a8a688b5956cecc93bee93aa455842c2a83a41fd`. It contained Python 3.13.5, Paramiko 3.5.1 and GitHub CLI 2.46.0, with its installed package inventory recorded in the image. Every runtime workflow shell step was executed locally from the workflow definition with separate runner-temporary and step-summary files and without production credentials. The offline test tmpfs permits execution for the test-only Docker substitute. The production wrapper retains its restricted tmpfs. The final runtime job was repeated after the fifth review corrections. The actual archive was loaded via the production wrapper after removing its build tag, its non-root command wrote the expected recovery timing file, and the same loaded image passed the offline test suite. Runtime unit tests also reject incorrect archive SHA-256 and image identity and verify that the image cannot be pulled during execution.

Recipe SHA-256 was `a2d8b2b0ad9c37d5d7d48c8eb18a33010c5f9e25352b0ed1dead3e89c8cd1fa0`. Debian snapshot configuration SHA-256 was `b88aec53b419e711dba6d3094e773548a22ea43549d255ade1aad284738fb76d`. Runtime wrapper SHA-256 was `955fdf55d57681d039b78f0bffc869e0d3999d11e1744ec8f9b1183e81e3fbe3`. Runtime workflow SHA-256 was `56006cb5998e4d91a81840353ffc12e7ba2c32b01f31c8f0b71b17c8ae05fd9d`.

The local setup observations used Docker Desktop on the Apple M3 Pro under `linux/amd64` emulation with its existing image/layer cache. The initial pre-review experiments measured a 40 s runtime build and verified local loads of 0.704, 0.776 and 0.681 s; they are retained separately in the earlier evidence directory. The final round-trip step includes removing the build tag, archive authentication/load, protected-wrapper startup and checking its output. Preparing the image before approval moves dependency download and installation outside the active deployment job. The production target includes the download, load and startup costs there. The subsequent approved run measures those costs below.

### Isolated before/after comparison

The immutable baseline is the complete previously verified 63-sample matrix of an independent `git archive` of the branch base `eedf6d9ba8320af20d5ab092e36b6be1ea35e1fe`. The full optimized matrix was repeated after the review corrections using the final source-only snapshot. Both used the same reference benchmark image ID `sha256:69c8bb2a751d8b36d636c9ee444f4c2c14f051571f8dbe3b0120864611bb0bf4`, the same authenticated [CI source artifact 17974147429](https://github.com/zhunkoff/world-illustrated/actions/runs/52102704280/artifacts/17974147429) for `235116f5b912fafc82fa6329fde5bdf77e55a2d0` (archive SHA-256 `cd30cba8b5383c07168d61685efc09b2dff8fb6042ebc9ceb132c9f562737c85`), and the same scenario definitions, fixtures, scaling and network settings as Issue #120. The source fixture contained 128 files, all with distinct SHA-256 digests and inodes, totaling 25,157,720 bytes. Both matrices ran sequentially in disposable containers. Some lightweight local tests overlapped part of the original baseline. The final matrix ran without a concurrent benchmark or CI build. Four additional final smoke samples passed and are excluded from the comparison. The second review round initially rejected a preflight smoke because the new API transport module was missing from the worker's code hash inventory; that excluded evidence remains in `build/issue-149-review-round2.PwQoTK/preflight-optimized/`. The corrected previous 63-sample matrix passed the new interval validator before the third-round measurements. The third-round 63-sample matrix and four smoke samples passed the newly enforced gate, event-order and concurrency checks before the fourth-round measurements. The fourth and fifth reviews changed benchmark validation and regression fixtures, without changing production deployment operations or the measured script boundary. The fourth-round 63-sample matrix and four smoke samples passed the final stage-partitioned validation before the fifth-round measurements. All reported final optimized samples were measured using the final source identity.

Each matrix includes 48 loopback samples (three repetitions), 12 current-size nominal 6 ms WAN samples (two repetitions), two additional scale samples in the same WAN profile and one nominal 20 ms CSS sample. The active interval is the benchmark's publication (or recovery) interval, including the local recovery-artifact handoff when applicable. It excludes CI runner startup and actual artifact-service, GitHub API and production hosting delays. Both implementations used real OpenSSH/SFTP and the same local HTTP server; GitHub records and statuses remained simulated. Timing collection, aggregation, independent observations and serialization of interval evidence into the sample structure are included in the final measured optimized interval. Independent evidence validation and JSON file serialization remain outside the timed interval; compact JSON reduces report-write overhead. The baseline uses the original instrumentation and does not contain the new per-operation evidence.

The observed times and SFTP operation counts were as follows. The recovery rows describe the three interrupted-publication samples' separate recovery operations, so they do not add to the sample count.

| Profile | Materials | Scenario | Before individual times (s) | After individual times (s) | Median before → after (s) | SFTP calls before → after |
| --- | ---: | --- | --- | --- | --- | ---: |
| loopback | 15 | Repeat | 0.720 / 0.676 / 0.674 | 0.689 / 0.710 / 0.679 | 0.676 → 0.689 | 522 → 463 |
| loopback | 15 | Single file | 0.674 / 0.667 / 0.993 | 0.704 / 0.692 / 0.684 | 0.674 → 0.692 | 633 → 562 |
| loopback | 15 | Median bilingual update | 4.780 / 4.538 / 4.488 | 4.571 / 4.547 / 4.549 | 4.538 → 4.549 | 1,850 → 1,655 |
| loopback | 15 | Interrupted publication | 3.344 / 3.299 / 3.293 | 3.297 / 3.355 / 3.400 | 3.299 → 3.355 | 1,121 → 1,014 |
| loopback | 15 | Recovery | 3.848 / 3.826 / 3.822 | 3.899 / 3.882 / 3.853 | 3.826 → 3.882 | 1,561 → 1,400 |
| loopback | 15 | Largest bilingual update | 17.811 / 18.003 / 18.023 | 18.360 / 18.383 / 18.288 | 18.003 → 18.360 | 1,850 → 1,655 |
| loopback | 15 | Bilingual addition | 3.169 / 3.192 / 3.125 | 3.196 / 3.245 / 3.214 | 3.169 → 3.214 | 1,837 → 1,646 |
| loopback | 16 | Bilingual removal | 2.411 / 2.384 / 2.414 | 3.511 / 2.549 / 2.596 | 2.411 → 2.596 | 1,897 → 1,676 |
| loopback | 15 | CSS | 2.340 / 3.543 / 2.401 | 2.297 / 3.321 / 2.257 | 2.401 → 2.297 | 6,706 → 5,936 |
| loopback | 100 | Repeat | 2.013 / 2.012 / 2.058 | 2.047 / 2.024 / 2.022 | 2.013 → 2.024 | 522 → 463 |
| loopback | 100 | Single file | 2.072 / 2.138 / 1.969 | 2.052 / 2.075 / 2.008 | 2.072 → 2.052 | 633 → 562 |
| loopback | 100 | Median bilingual update | 5.903 / 5.847 / 5.826 | 6.115 / 5.978 / 6.063 | 5.847 → 6.063 | 1,850 → 1,655 |
| loopback | 100 | Largest bilingual update | 19.152 / 19.088 / 19.171 | 19.946 / 19.772 / 19.473 | 19.152 → 19.772 | 1,850 → 1,655 |
| loopback | 1000 | Repeat | 24.349 / 23.814 / 24.177 | 23.830 / 20.231 / 19.031 | 24.177 → 20.231 | 522 → 463 |
| loopback | 1000 | Single file | 28.475 / 23.421 / 21.229 | 21.833 / 20.143 / 19.680 | 23.421 → 20.143 | 633 → 562 |
| loopback | 1000 | Median bilingual update | 24.993 / 24.924 / 23.622 | 24.492 / 23.343 / 24.309 | 24.924 → 24.309 | 1,850 → 1,655 |
| loopback | 1000 | Largest bilingual update | 39.079 / 37.009 / 36.344 | 37.675 / 37.387 / 37.134 | 37.009 → 37.387 | 1,850 → 1,655 |
| wan-6ms | 15 | Repeat | 6.662 / 6.612 | 6.975 / 6.894 | 6.637 → 6.935 | 522 → 463 |
| wan-6ms | 15 | Single file | 7.982 / 8.188 | 8.255 / 8.229 | 8.085 → 8.242 | 633 → 562 |
| wan-6ms | 15 | Median bilingual update | 38.196 / 38.467 | 41.477 / 40.310 | 38.331 → 40.894 | 1,850 → 1,655 |
| wan-6ms | 15 | Largest bilingual update | 102.418 / 102.181 | 109.372 / 109.928 | 102.299 → 109.650 | 1,850 → 1,655 |
| wan-6ms | 15 | Bilingual addition | 29.233 / 29.088 | 30.451 / 30.270 | 29.160 → 30.360 | 1,837 → 1,646 |
| wan-6ms | 15 | CSS | 74.035 / 74.519 | 74.713 / 74.666 | 74.277 → 74.690 | 6,706 → 5,936 |
| wan-6ms-scale | 100 | Single file | 10.654 | 10.573 | 10.654 → 10.573 | 633 → 562 |
| wan-6ms-scale | 1000 | Single file | 44.941 | 39.504 | 44.941 → 39.504 | 633 → 562 |
| wan-20ms | 15 | CSS | 190.572 | 181.595 | 190.572 → 181.595 | 6,706 → 5,936 |

The current-size shaped-network changes relative to the unchanged baseline and the optimized median after the fourth review fixes are shown below. Those previous optimized measurements remain in `build/issue-149-review-round4.gOYStm/optimized/`, the third-round measurements in `build/issue-149-review-round3.Gc80k1/optimized/`, the second-round measurements in `build/issue-149-review-round2.PwQoTK/optimized/`, and the first-round measurements in `build/issue-149-review-fixes.6HqDj6/optimized/`. A positive percentage is a reduction in elapsed time from the baseline.

| Profile | Scenario | Previous optimized median (s) | Final optimized median (s) | Reduction vs baseline |
| --- | --- | ---: | ---: | ---: |
| wan-6ms | Repeat | 6.163 | 6.935 | -4.5% |
| wan-6ms | Single file | 7.357 | 8.242 | -1.9% |
| wan-6ms | Median bilingual update | 37.170 | 40.894 | -6.7% |
| wan-6ms | Largest bilingual update | 100.391 | 109.650 | -7.2% |
| wan-6ms | Addition | 27.944 | 30.360 | -4.1% |
| wan-6ms | CSS | 69.122 | 74.690 | -0.6% |
| wan-20ms | CSS | 172.466 | 181.595 | 4.7% |

The current-size loopback removal median was 2.411 s before and 2.596 s after. The 100-material largest update took 19.152 s before and 19.772 s after. The 15-material loopback single-file median was 0.674 s before and 0.692 s after, with fewer remote calls. The current-size loopback CSS median changed from 2.401 s to 2.297 s and the 1,000-material largest bilingual update median changed from 37.009 s to 37.387 s. The individual-results table retains the direction and spread of the latest measurements, including all 1,000-material repeat timings and the current slower nominal 6 ms results. All six current-size nominal 6 ms medians exceeded the original baseline in the fifth round, whereas the fourth-round medians were lower. This is a material deviation in the observed latency result despite identical workload, verified transfer bytes and reduced SFTP call counts. The calibration below shows the different realized request latency and data transfer time during these runs. Because the fifth review changes validation outside the timed interval, the difference between the fourth and fifth optimized timings cannot be attributed to an additional deployment optimization. Local timings are sensitive to CPU, cache, fixture processing and overlapping HTTP work. The largest bilingual update remains dominated by transferred payload. The individual repetitions are retained to show variability; single-observation sensitivity cases do not estimate dispersion. These descriptive comparisons do not provide statistical confidence intervals or isolate every effect of the changes.

For the nominal 6 ms no-change case, the phase medians were:

| Phase | Before (s) | After (s) |
| --- | ---: | ---: |
| Preparation/backup | 1.311 | 1.315 |
| Staging/publication | 2.685 | 2.927 |
| Verification | 0.839 | 0.835 |
| Finalization | 0.677 | 0.673 |

The optimized samples' median summed per-phase subsystem wall intervals were 0.510 s for SSH setup, 5.850 s for SFTP and 0.079 s for public HTTP. Subsystem wall intervals count overlapping requests once within each phase; local processing and other work are also included in the broader phase totals. The baseline has phase totals and independently counted calls, without comparable per-operation durations. For the final repeat measurements, the largest SFTP operation contributions by median summed duration were:

| SFTP operation | Calls per publication | Median summed duration (s) |
| --- | ---: | ---: |
| `lstat` | 214 | 2.500 |
| `normalize` | 138 | 1.622 |
| `read` | 26 | 0.737 |
| `open` | 32 | 0.389 |
| `close` | 32 | 0.379 |

The repeat publication reduced `lstat` calls from 246 to 214 and `normalize` calls from 165 to 138; the other SFTP operation counts were identical. The nominal 6 ms repeat samples' maximum number of outstanding HTTP requests was 1 before and 4 after. The response checksums and transfer lengths remained identical, with the initial and final manifest checks still bracketing the other requests.

#### Scaling and integrity evidence

All corresponding samples matched the exact expected file delta, before/after fixture, release audit, manifest sizes, publication and recovery content/control payload bytes. Additional comparison of the independent HTTP response records found identical multisets of paths, statuses, body lengths, reported bytes, Content-Length values, SHA-256 checksums and exact-URL flags. Worker and host validation succeeded for every final sample. Every queue snapshot had zero drops, and every optimized per-subsystem timing interval was bounded by its measured phase or the separately reported other-script-work interval. The final validator independently recomputed operation statistics from individual intervals, matched each against the native SFTP, SSH or HTTP observation, checked the exclusive phase spans, SSH connection/session chronology and preparation/staging-before-HTTPS ordering, and verified the HTTP bracketing intervals.

| Equivalent delta at 15, 100 and 1,000 materials | SFTP calls before → after | Non-control wire requests before → after | Content upload (B) | Content download (B) |
| --- | ---: | ---: | ---: | ---: |
| Repeat | 522 → 463 | 440 → 381 | 0 | 16,275 |
| Single file | 633 → 562 | 558 → 487 | 89 | 16,846 |
| Median bilingual update | 1,850 → 1,655 | 2,959 → 2,764 | 1,321,423 | 9,265,340 |
| Largest bilingual update | 1,850 → 1,655 | 7,057 → 6,862 | 5,954,805 | 41,699,014 |

The same counts and content bytes hold at every size for these deltas. Control payloads may grow with the size of the release manifest, and their measured sizes at each given size match before and after.

| Aggregate over 63 samples and recovery operations per matrix | Before | After |
| --- | ---: | ---: |
| Independently counted client SFTP calls | 117,829 | 104,925 |
| SFTP `lstat` and `normalize` calls | 97,822 | 84,918 |
| SFTP wire requests | 219,180 | 206,276 |
| Verified read events | 5,082 | 5,082 |
| Verified write events | 904 | 904 |
| Public HTTP requests | 895 | 895 |
| Required final live checksums | 607 | 607 |
| Required final deleted-path absence checks | 24 | 24 |
| Content uploaded (B) | 96,410,235 | 96,410,235 |
| Content downloaded (B) | 649,710,009 | 649,710,009 |
| Control uploaded (B) | 13,491,398 | 13,491,398 |
| Control downloaded (B) | 134,563,379 | 134,563,379 |
| Completed release audits | 63 | 63 |
| Intentional interruptions followed by verified recovery | 3 | 3 |

The aggregate reduction was 12,904 metadata calls, or 10.95% of the original client calls and 5.89% of the original wire requests. The final timing validator reconciled 129 operation steps and 3,321 per-operation timing groups, recomputing statistics from 106,078 individual recorded and matching native intervals across 576 phase spans. Counts and bytes provide direct evidence for the reduction in remote metadata work and preservation of the observed transfer and integrity workload. A separate check of the raw native intervals found successful SSH/session setup before every SFTP and HTTP call, preparation/staging before every public verification workload and completion of each canonical/stylesheet gate before any affected-path requests. Across 63 public verification steps, the independently counted maxima were 8 in event order, 8 in native intervals and 8 in instrumented GET intervals. The independent match of the instrumented GET intervals to their native observations confirmed both manifest brackets in all 63 public verification steps and the canonical/stylesheet gate in the 52 steps containing affected-path requests. The independent check is retained in `verify-final.log`.

#### Network calibration

The nominal 6 ms profile uses a 3 ms one-way configured delay with a 50 Mbit/s shared queue; the nominal 20 ms profile uses 10 ms and 20 Mbit/s. Observed RTTs include protocol handling and scheduling. The 1 MiB probes ran outside the timed scenarios. These are controlled network sensitivity cases; production network characteristics still require measurement.

| Matrix | Profile | Median lstat RTT (ms) | Min–max RTT (ms) | 1 MiB upload (s) | 1 MiB download (s) |
| --- | --- | ---: | ---: | ---: | ---: |
| baseline | loopback | 0.177 | 0.165–0.211 | 0.949 | 0.260 |
| baseline | wan-6ms | 8.826 | 7.993–10.387 | 1.705 | 1.736 |
| baseline | wan-6ms-scale | 9.940 | 8.795–10.259 | 1.724 | 1.759 |
| baseline | wan-20ms | 26.432 | 23.706–28.964 | 3.039 | 4.157 |
| optimized | loopback | 0.161 | 0.146–0.203 | 0.933 | 0.244 |
| optimized | wan-6ms | 10.102 | 8.573–13.013 | 1.844 | 1.972 |
| optimized | wan-6ms-scale | 10.083 | 8.858–12.469 | 1.793 | 1.952 |
| optimized | wan-20ms | 28.215 | 23.963–31.992 | 3.216 | 4.391 |

For the latest current-size nominal 6 ms replay, the measured median SFTP lstat RTT increased from 8.826 ms to 10.102 ms (14.5%). The 1 MiB upload probe changed from 1.705 s to 1.844 s and the download probe from 1.736 s to 1.972 s. Both runs used the same configured queue profile. Their different realized calibration limits attribution of the elapsed-time differences to the implementation. All measured outcomes are retained, including the slower current-size WAN cases; the operation-count and byte comparisons remain directly comparable.

#### Provenance and local evidence

The baseline raw JSON reports, launcher logs and lifecycle logs are retained under `build/issue-149-benchmark.Dr2K8d/`. The final optimized reports and the corresponding comparison and CI logs are retained under `build/issue-149-review-round5.iE6yqX/`. All eight reports have `complete: true`, `worker_complete: true`, `launcher_source_only_python: true`, `environment.source_only_python: true` and `runtime.code_snapshot_readonly: true`. Each raw file is identified here by its SHA-256 and independent host/worker run IDs.

| Report path (relative to its evidence directory) | SHA-256 | Host run ID | Worker run ID |
| --- | --- | --- | --- |
| `baseline/loopback.json` | `47a7746987a6853e38b85840403066bc932e8f250e7b202fedccb96157b5de58` | `6509697afed1423c94527bd1cfd42c69` | `2989350c6252493f9b654969b2b2c376` |
| `baseline/wan-6ms.json` | `b88b4cc11e5ce67565930bd7670ea9034a31a34a601cec55fd6efb0ed8e098dc` | `aed04196b58d4393a17cb8cbcf9d851f` | `b237397d8ac642b5a719b1ff95723c76` |
| `baseline/wan-6ms-scale.json` | `1a26955e68ae3994ecca9626a169549a41b281353d69fc00b07d957000cc62f9` | `a87380b67d0e4380966f32ff988f09d1` | `e6bb925f4c5148b79b062aa35f8890ec` |
| `baseline/wan-20ms.json` | `4617b24cf1fda7d5de326e5f6b7e08208199503753aeca804bc26bd84b14944e` | `04f1025025df4155acfac11599ec89e8` | `d585011b635043cf897ebfd49bcd98b2` |
| `optimized/loopback.json` | `ac63c555ba59ca5c571e6d7e20905692d8a228de0e8c46f3095afb6ffab8424b` | `965e767f24c24997b8901bf96596733a` | `7e0811a9322840c6af375d2ec85672d1` |
| `optimized/wan-6ms.json` | `65a2b8142cfc6060202c0a4248f4af62742d65b1aed85833ec0a55d3cd84cf1a` | `a5f6bb880578449ea6c1393b47bf1b47` | `182bbb33ad4242659741b573a269e598` |
| `optimized/wan-6ms-scale.json` | `bda5af34f665d93fff376dabcb82df728989735c687146a25d4db393b58b5273` | `52b3932595084c4ca93796f8695df153` | `f5f23e7e7b54440586b1710d8e91b884` |
| `optimized/wan-20ms.json` | `32b9b07d42cc57d19c2ccfcecb54287f12972075184a1945b6f83d0a10ee5db8` | `69355ed0e1bb4803893dc150985dcfea` | `63d2a2b3e5a346e1a08cfee69e838edf` |

The executed Python source hashes were independently compared with the archived baseline and final optimized checkout.

| Source file | Baseline SHA-256 | Final optimized SHA-256 |
| --- | --- | --- |
| `benchmark_deployment.py` | `e5c05fe21250e791903791386620cf6943e90baa115e7bb3fb87828c974bde8a` | `ffdc84375455ba018e26aecd86ea339090d28e60681c6060fec5526481d9c1a8` |
| `deploy_site.py` | `74d735c3197824436b4c73969dd28004b16a7e2f962e092b0b0a759edda5c3de` | `d7de275ddd0ca71860bf7d19d42c88d0192a8ced5035fdf49ffc8acd6fc58e69` |
| `github_api_transport.py` | Absent from baseline | `2a52e039d43e036c0d8903edcf535ab7eebc067570da5bf93cb4a10564c91d95` |
| `production_integrity.py` | `5f9d29412265373023ddffb753bc8c02e77a4f04fc699b02fb11377101e7624d` | `605d1ca1a867cc05e87afdd281429c173bddedac7322566e596763f59a156954` |
| `run_deployment_benchmark.py` | `d626de70f77bc214c4d1284626146caeb33baa367130ba613a03772e55879ba7` | `f1f5375688908243ea30cdbdb46a700c78e1e5ae73cd0a14e3f3870628cb8a76` |
| `stylesheet.py` | `2c6c6f84aa38d50692bbbdeaaac47e9dccf44159709f2e97eb3906a3eea8a9d8` | `2c6c6f84aa38d50692bbbdeaaac47e9dccf44159709f2e97eb3906a3eea8a9d8` |

### Final CI-equivalent correctness verification

The full `just build check reproducibility` suite passed in the locked `linux/amd64` reference build image `ghcr.io/zhunkoff/world-illustrated-build-env@sha256:4232074a4a1c6cdd2b9373ed898981429e41d6e7072471c6a7dd10cf25b772a9`. The Docker image built from the final implementation contained the same reference image lock. All 236 unit tests passed (48.231 s), including two new regression tests from the fifth review round, four from the fourth, two from the third, seven from the second, eight from the first and eleven from the initial Issue #149 implementation. The site check passed for all 15 materials in both languages. The CI log contained neither a Python traceback nor the expected invalid-source-SHA exception text. The five reproducibility checks all passed:

| Check | Files | Expected changes | Removed | Added |
| --- | ---: | ---: | ---: | ---: |
| Independent clean build | 128 | 0 | 0 | 0 |
| CSS change | 128 | 33 | 1 | 1 |
| Single material change | 128 | 8 | 0 | 0 |
| Base path override | 128 | 33 | 0 | 0 |
| Independent preview build | 128 | 0 | 0 | 0 |

All 128 built site file digests matched the authenticated benchmark reference archive. The CI artifact-digest step gave `66d1362d8ec05c0b6cc9db74a048e49bf8b6a31da093c84d6b16d07453ad6438` in the reference image and on the host for the checkout base commit `eedf6d9ba8320af20d5ab092e36b6be1ea35e1fe`. The final prepared runtime CI cycle, including actual package/load and wrapper invocation, passed; all 126 offline runtime tests passed. Actionlint and `bash -n scripts/deployment-runtime.sh` passed on the final workflow and wrapper files. The logs are `ci-image-build.log`, `ci-check.log`, `ci-artifact-digest.log`, `runtime-ci-1.log` through `runtime-ci-4.log`, `runtime-ci-summary.json`, `regression.log`, `dns-probe.log`, `api-worker-overhead.log` and the raw evidence listed above.

GitHub CI also passed on [PR #151](https://github.com/zhunkoff/world-illustrated/pull/151), head `0a68566863cd95152452daa06c9468b3ca8c4570` ([run 52348954512](https://github.com/zhunkoff/world-illustrated/actions/runs/52348954512)), and on the identical source tree of its squash commit `e1d7a3518379fe6c4bfa2329eb9b652d1376a0c4` in `main` ([run 52354274277](https://github.com/zhunkoff/world-illustrated/actions/runs/52354274277)). Both passed 236 build-suite tests, 126 offline runtime tests, checks for all 15 materials in both languages and all five reproducibility checks. The SHA-256 checksums of every public file in the PR and main CI artifacts matched the authenticated reference artifact.

### Approved repeat publication after optimization (28 December 2026)

[Production run 52359039905](https://github.com/zhunkoff/world-illustrated/actions/runs/52359039905), attempt 1, successfully published the verified `main` commit `e1d7a3518379fe6c4bfa2329eb9b652d1376a0c4` through the manually approved production environment. The previous trusted release was `3ba52bc28627c07fe4cb8bf9ccfb1e42abb4f836` (run 52244632974). Both manifests list the same 128 public files, corresponding to 15 bilingual materials and 25,157,720 bytes. The exact public-content delta was zero added, zero changed, zero removed and 128 unchanged. Only the commit-bound release manifest changed.

The production run rebuilt the site with the same locked reference toolchain (`ghcr.io/zhunkoff/world-illustrated-build-env@sha256:4232074a4a1c6cdd2b9373ed898981429e41d6e7072471c6a7dd10cf25b772a9`). Its build passed 236 tests, both language inventories and all five reproducibility checks. Its separate runtime job passed 126 offline tests and the authenticated package/load round trip. The GitHub-hosted jobs used Ubuntu 26.04.1 LTS, runner image `ubuntu-26.04` version `20261214.36.1`. The site build and protected deploy ran in Azure `centralus`, and the runtime build ran in `westus`. The preceding protected deploy ran in `westus`. The different runner region and the absence of independent production RTT and goodput probes limit causal comparison of elapsed times. The recorded SFTP metadata-call durations include hosting and network response time.

#### Artifact and release verification

| Artifact | ID | ZIP SHA-256 | ZIP bytes |
| --- | ---: | --- | ---: |
| [Validated site](https://github.com/zhunkoff/world-illustrated/actions/runs/52359039905/artifacts/18077393096) | 18077393096 | `b8bd7536ef85ec3f74a0991a6dc8de0ce1cb16acec014d3d13f84d2edf33d6e0` | 14,615,437 |
| [Prepared deployment runtime](https://github.com/zhunkoff/world-illustrated/actions/runs/52359039905/artifacts/18075049849) | 18075049849 | `900927e7632e17c21bb0d43c2436932770bf8e20a66d35f360b8a4e5ccfbe99e` | 58,498,362 |
| [Recovery backup](https://github.com/zhunkoff/world-illustrated/actions/runs/52359039905/artifacts/18077103557) | 18077103557 | `9adb16730bf20f465745c7dd492d954b68033b7bd8a83bb906741c9dd221e574` | 17,343 |

All three downloaded archives matched their GitHub artifact digests. All 128 site file checksums matched the authenticated benchmark reference and the previously verified CI artifact. The runtime's inner `deployment-runtime.tar.gz` was 58,498,198 bytes, with SHA-256 `f4753bed5be1972a02a4c2aa27f4bf57cdd2b1320b096739a961c2700f066291` and image ID `sha256:96d632c55d937ec4424b3c8891eabd7f096ef9f4272f2fa46b2bcdcbb12a77e0`. The independent archive check verified its OCI image index, `linux/amd64` image configuration, layer digests and attestation. The prepared runtime and protected job reported matching archive and image identities. The runtime contained Python 3.13.5, Paramiko 3.5.1 and GitHub CLI 2.46.0.

The saved recovery plan was independently validated against the source commit, run ID and attempt. The archive contained precisely `plan.json`, `manifest-after.json` and `files/.world-illustrated-release.json`. Backup public-content bytes were zero, and uncompressed metadata was 59,085 bytes. The prior manifest matched the trusted release checksum `6d564c36b6c5de270b615dd0fe5520132d101e6d9ac13e3567bae3ac84c9a10d`. The intended and published manifest digest was `f619ac56f1c32e594c2a3265f3c6424323bf586f3a872968dc98225ea4bc6bf1`. The new successful release record `8911354855` binds that manifest, protected deployment `8911325266`, run 52359039905 attempt 1 and recovery plan SHA-256 `b031a26ab088cdf79083a7c28ecc8d58a6c6da6f6c63abc003b33dd056005647`. The plan digest independently calculated from the downloaded backup matched the record.

#### Production timing comparison

The new workflow started at 18:32:55 UTC. The runtime and site build jobs completed at 18:33:57 and 18:46:12, respectively. The protected deployment entered `waiting` at 18:46:13, `queued` after approval at 18:46:30 and `in_progress` at 18:46:35. The [deploy job](https://github.com/zhunkoff/world-illustrated/actions/runs/52359039905/job/161953860575) ran from 18:46:34 to 18:48:20, and the workflow completed at 18:48:21. The approval history confirms the required approval for `production`.

| Workflow timing | Baseline repeat | Optimized repeat |
| --- | ---: | ---: |
| Build and check job | 702 s | 785 s |
| Separate runtime preparation job (parallel) | — | 49 s |
| Waiting for production approval | 11 s | 17 s |
| Runner queue after approval | 11 s | 5 s |
| Active deployment job | 148 s | 106 s |
| Entire workflow run | 14 min 40 s | 15 min 26 s |

The runtime preparation job built the image in 21 s, packaged it in 2 s, authenticated and exercised it in 2 s, ran the offline verification step in 17 s and uploaded the archive in 2 s, using whole-second step timestamps. In the approved deployment job the site download took 2 s, the runtime artifact download 2 s and runtime authentication and loading 4 s. The previous deployment installed Paramiko in 15 s. Both script invocations and the recovery artifact upload and download are included in active deployment time. The new prepare step took 16 s and publication/verification 75 s, including their container startup costs. The two runtime download/load steps took 6 s compared with the previous 15 s installation step. Whole-second job/step and deployment-status timestamps have different resolution from script metrics, and the measured script handoff includes intervening workflow and container overhead.

| Instrumented deployment metric | Baseline repeat | Optimized repeat |
| --- | ---: | ---: |
| Added / changed / removed / unchanged | 0 / 0 / 0 / 128 | 0 / 0 / 0 / 128 |
| Preparation and backup (s) | 23.918 | 15.551 |
| Staging and publication (s) | 48.860 | 36.963 |
| Verification (s) | 17.770 | 12.240 |
| Finalization (s) | 13.485 | 9.004 |
| Other script time (s) | 16.529 | 12.947 |
| Total script time (s) | 120.562 | 86.705 |
| Artifact handoff (s) | 2.824 | 2.319 |
| Total script and handoff time (s) | 123.386 | 89.024 |
| Additional active-job overhead (s) | 24.614 | 16.976 |
| SFTP client operations | 522 | 463 |
| `lstat` calls | 246 | 214 |
| `normalize` calls | 165 | 138 |
| Content uploaded (B) | 0 | 0 |
| Content downloaded (B) | 16,275 | 16,275 |
| Control uploaded (B) | 15,096 | 15,096 |
| Control downloaded (B) | 148,362 | 148,362 |

The active job took **106 s**, a reduction of 42 s (28.4%) from the previous 148 s and 14 s below the 120 s target. Script and handoff time decreased by 34.362 s (27.8%). Other active-job overhead decreased by 7.638 s. All phases were shorter in this observed repeat publication. The 59 fewer SFTP metadata calls reduced client calls by 11.30% and reproduced the isolated optimized repeat count of 463. Other SFTP operation counts and both content and control payload volumes matched the production baseline exactly. The unchanged active stylesheet accounted for the content read-back bytes. The whole workflow took longer because the site build and approval took longer. Both production observations are single samples, and the active-job target uses the protected job duration alone.

#### Measured production operation timings

The following wall times sum the separately reported subsystem interval unions across both commands and their exclusive phases. The `github_api` wall duration includes supervised calls and their nested HTTP request and connection intervals once. HTTPS wall time counts overlapping public requests once. The historical production run did not record comparable per-operation durations.

| Subsystem | Preparation/backup (s) | Staging/publication (s) | Verification (s) | Finalization (s) | Other (s) | Total wall (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| SFTP | 13.560 | 34.863 | 8.569 | 7.681 | 8.419 | 73.093 |
| SSH connection/session | — | — | — | — | 3.909 | 3.909 |
| GitHub API | 1.905 | 2.074 | 1.162 | 1.312 | 0.521 | 6.974 |
| Public HTTPS | — | — | 2.489 | — | — | 2.489 |

The sum of these measured wall intervals is approximately 86.465 s of the 86.705 s script time. SFTP remains the largest measured contributor. Its `lstat` and `normalize` calls alone consumed 51.870 s (71.0% of SFTP wall time). The measured metadata-call medians were approximately 144–148 ms across phase groups. These measurements include client/protocol processing, network transit and hosting response time, and do not establish isolated network RTT.

| SFTP operation | Calls | Exceptions | Summed duration (s) | Min–max per call (ms) |
| --- | ---: | ---: | ---: | ---: |
| `lstat` | 214 | 17 | 31.535 | 144.3–149.9 |
| `normalize` | 138 | 0 | 20.335 | 144.3–149.3 |
| `read` | 26 | 0 | 8.839 | 147.5–445.4 |
| `open` | 32 | 0 | 4.721 | 144.5–149.8 |
| `close` | 32 | 0 | 4.716 | 144.3–150.5 |
| Remaining SFTP calls | 21 | 0 | 2.946 | — |

The 17 `lstat` exceptions were handled within the successful operation as expected missing-file checks. For the publication staging phase, 102 `lstat` calls had a median of 147.60 ms and p95 of 148.36 ms, and 66 `normalize` calls had a median of 147.62 ms and p95 of 148.81 ms. The two SSH authentication/connection intervals were 1.316 s and 1.329 s, and the two SFTP session opens 0.625 s and 0.639 s. These measured durations account for the 3.909 s total SSH wall time. The production summary retains the individual per-command, per-phase distributions. A combined median or p95 cannot be reconstructed from grouped quantiles alone.

| GitHub API operation | Calls | Summed duration (s) | Min–max per call (ms) |
| --- | ---: | ---: | ---: |
| GET deployments | 19 | 3.693 | 151.4–420.7 |
| GET deployment status | 10 | 1.530 | 110.9–212.6 |
| GET job | 6 | 1.113 | 146.7–258.6 |
| POST deployments | 1 | 0.222 | 221.6 |
| POST deployment status | 1 | 0.333 | 333.1 |
| Connection setup (nested in requests) | 2 | 0.109 | 27.7–81.2 |

The 37 supervised API calls (35 GET and two POST) took 6.974 s including worker overhead, with no exceptions or additional attempts. Two connections were opened across preparation and publication. Their durations of 81.2 ms and 27.7 ms are included in the request intervals. The request-duration sum was approximately 6.890 s. The six public HTTPS GETs took 4.520 s when summed and 2.489 s in elapsed request intervals (min 0.666 s, median 0.721 s, p95/max 0.940 s). No retry waits or HTTPS exceptions occurred. The two manifests bracketed the successful canonical and exact stylesheet checks. The 2.032 s difference between the summed and elapsed intervals quantifies overlapping requests in this run. The baseline has no comparable per-operation HTTPS intervals.

The remote metadata-call count and removal of the network dependency installation explain concrete reductions in required work. The observed 9 s difference between the runtime download/load and prior installation step durations accounts for part of the active-job improvement. The baseline had no per-operation API, SFTP or HTTPS timings, and the production runners were in different regions, so the 42 s total reduction cannot be apportioned precisely among all individual changes from these observations. The first optimized production observation therefore establishes the repeat-publication target under its measured conditions and identifies SFTP metadata work as the largest remaining latency contributor. Further approved observations are needed to quantify variability.

#### Independent integrity verification and remaining measurements

The independent [production integrity audit 52361784766](https://github.com/zhunkoff/world-illustrated/actions/runs/52361784766) on the same SHA completed with `Production integrity: VERIFIED`. It verified release record `8911354855`, manifest digest `f619ac56f1c32e594c2a3265f3c6424323bf586f3a872968dc98225ea4bc6bf1`, all 128 managed files and zero mismatches, downloading 25,187,142 bytes including manifest checks in 21.4 s. The audit ran after publication, outside the active-job timing. A separate public HTTPS check matched the exact intended manifest, `/`, `/en/`, `/ru/` and the exact content-addressed stylesheet URL against the artifact checksums. The stylesheet returned HTTP 200, `text/css` and `Cache-Control: max-age=604800`. The pending transaction and operation-lock paths both returned HTTP 404. The manifest remained identical across these checks. All observed deployment and audit credential assignments in the logs were masked, and no private-key or token-like patterns or Python tracebacks were found. The existing upload-artifact Node.js deprecation warning did not affect the successful run.

| Active production scenario | Target (s) | Observed (s) | Assessment |
| --- | ---: | ---: | --- |
| Repeat publication | 120 | 106 / 87 / 86 | Met in all three optimized production runs (14 s, 33 s and 34 s below target) |
| One changed output file | 120 | 145 | Exceeded by 25 s (20.8%); further optimization or representative measurements required |
| Add or update one bilingual material | 300 | Pending | Approved production observation required |
| CSS-only update at current size | 600 | Pending | Approved production observation required |

The complete logs, approval and deployment-status metadata, artifact metadata, authenticated site/runtime/backup ZIPs, validated recovery plan, expected manifests and parsed `metrics.json` (SHA-256 `d484b6a37d5a3fae5a0597ab4b3ac945166aad05f81d7b6e1df57926a32c216c`) are retained locally under `build/issue-149-production.Co3UgI/`. This first optimized production repeat publication met the two-minute active-job target while preserving the trusted release and full-file integrity checks. The second observation below measures variability using another commit-bound manifest publication with the same public content and deployment implementation.

### Second approved repeat publication after optimization (29 December 2026)

[Production run 52453225285](https://github.com/zhunkoff/world-illustrated/actions/runs/52453225285), attempt 1, successfully published the `main` commit `d3df281fe7523c66af4607915ada2ab19b9a8848` (the squash commit of PR #152, which updated this report). Its preceding production release was `e1d7a3518379fe6c4bfa2329eb9b652d1376a0c4` from run 52359039905. The verified source-tree delta between those commits was confined to this Markdown report, and the two public manifests contained the same 128 files, 15 bilingual materials and 25,157,720 bytes. The exact publication delta was zero added, zero changed, zero removed and 128 unchanged. The new commit-bound manifest changed, and the operation created a new trusted release record.

[Post-merge CI 52368947506](https://github.com/zhunkoff/world-illustrated/actions/runs/52368947506) passed on this exact SHA. Its site artifact and the existing public release manifest were independently compared before dispatch to establish the zero-content-change workload. The production workflow again used the pinned reference build image `ghcr.io/zhunkoff/world-illustrated-build-env@sha256:4232074a4a1c6cdd2b9373ed898981429e41d6e7072471c6a7dd10cf25b772a9`. The production build passed 236 tests, validation of all 15 materials in both languages and all five reproducibility checks. The prepared runtime passed 126 offline tests and the authenticated package/load round trip, with Python 3.13.5, Paramiko 3.5.1 and GitHub CLI 2.46.0. All jobs ran on GitHub-hosted Ubuntu 26.04.1 LTS (`ubuntu-26.04`, runner image version `20261214.36.1`). The build ran in Azure `centralus`, the runtime job in `westus2` and the protected deploy in `eastus`. The preceding optimized deploy ran in `centralus`, and the baseline repeat ran in `westus`.

#### Artifact and release verification

| Artifact | ID | ZIP SHA-256 | ZIP bytes |
| --- | ---: | --- | ---: |
| [Validated site](https://github.com/zhunkoff/world-illustrated/actions/runs/52453225285/artifacts/18117905063) | 18117905063 | `82a3edcda451efff3d9454210fa9d1e57b4c278f8fcf64e806042a9055531d78` | 14,615,437 |
| [Prepared deployment runtime](https://github.com/zhunkoff/world-illustrated/actions/runs/52453225285/artifacts/18117000899) | 18117000899 | `8f63fc04fdd4769dde9fa674dc6a0b25dc07b1d3b93052826df6d8aa50ce2321` | 58,498,892 |
| [Recovery backup](https://github.com/zhunkoff/world-illustrated/actions/runs/52453225285/artifacts/18116238298) | 18116238298 | `b4e391cf2d0d4fb081baee8acac864ad4a9033bed37db071e2125ffe6610f7f6` | 17,346 |

All three independently downloaded archives matched their GitHub artifact digests. The 128 site file checksums matched the authenticated CI and previous production manifests. The inner deployment archive was 58,498,728 bytes with SHA-256 `3db3c01b0a99f32dadbb7a82bc30dd2c9ebbcf78a9bde4278b1a46bb6ac0c414` and image ID `sha256:c176a5a6cdc422c9df7cf287c10a32287f7a18e4388b0ccd7cf0b19e03933b12`. Independent verification of the OCI image index, configuration, layers and attestation established the `linux/amd64` image identity, which matched the image loaded in the protected job.

The recovery archive again contained only `plan.json`, `manifest-after.json` and `files/.world-illustrated-release.json` (zero public-content backup bytes, 59,085 uncompressed metadata bytes). The validated plan matched the exact run, attempt and target commit. Its prior manifest had digest `f619ac56f1c32e594c2a3265f3c6424323bf586f3a872968dc98225ea4bc6bf1`, and the intended and published manifest digest was `467f5a2542ddf9de3c719269540277af74fa9f53698a7eac5e3aea11a257fef0`. Successful release record `8922543141` binds those release operations to protected deployment `8922517701`, run 52453225285 attempt 1, the new manifest and the independently calculated plan digest `ec6570b530ebd095edbfdafa82bae6a6544e13b503772ecf16bd78f19f4d2cae`.

#### Repeated production timing comparison

The workflow started at 05:01:47 UTC. The parallel runtime job completed at 05:02:41 and the site build at 05:14:51. The protected deployment entered `waiting` at 05:14:53, `queued` after approval at 05:15:35 and `in_progress` at 05:15:41. The [approved deploy job](https://github.com/zhunkoff/world-illustrated/actions/runs/52453225285/job/162269678741) started at 05:15:40 and completed successfully at 05:17:07. The approval history confirms the required approval for `production`.

| Workflow timing | Baseline repeat | First optimized repeat | Second optimized repeat |
| --- | ---: | ---: | ---: |
| Build and check job (s) | 702 | 785 | 776 |
| Separate runtime preparation (parallel, s) | — | 49 | 46 |
| Waiting for approval (s) | 11 | 17 | 42 |
| Runner queue after approval (s) | 11 | 5 | 6 |
| Site artifact download (s) | 2 | 2 | 1 |
| Runtime artifact download (s) | — | 2 | 1 |
| Runtime authentication/load (s) | — | 4 | 3 |
| Paramiko installation (s) | 15 | — | — |
| Active deployment job (s) | 148 | 106 | 87 |
| Entire workflow run | 14 min 40 s | 15 min 26 s | 15 min 20 s |

Runtime preparation ran in parallel with the site build. Its image build, packaging, package/load verification, offline test and upload steps took 21 s, 1 s, 3 s, 14 s and 2 s respectively, using GitHub's whole-second step timestamps. In the approved job, the prepare step took 15 s and the publication/verification step took 61 s including their container startup overhead. The second runtime download and loading steps together took 4 s, compared with 6 s in the first optimized run and the baseline's 15 s installation step. All runtime download/load costs and artifact handoff remain inside the active-job timing boundary.

| Instrumented deployment metric | Baseline repeat | First optimized repeat | Second optimized repeat |
| --- | ---: | ---: | ---: |
| Added / changed / removed / unchanged | 0 / 0 / 0 / 128 | 0 / 0 / 0 / 128 | 0 / 0 / 0 / 128 |
| Preparation and backup (s) | 23.918 | 15.551 | 12.821 |
| Staging and publication (s) | 48.860 | 36.963 | 29.652 |
| Verification (s) | 17.770 | 12.240 | 10.063 |
| Finalization (s) | 13.485 | 9.004 | 7.384 |
| Other script time (s) | 16.529 | 12.947 | 11.245 |
| Total script time (s) | 120.562 | 86.705 | 71.165 |
| Artifact handoff (s) | 2.824 | 2.319 | 1.786 |
| Total script and handoff time (s) | 123.386 | 89.024 | 72.951 |
| Additional active-job overhead (s) | 24.614 | 16.976 | 14.049 |
| SFTP client operations | 522 | 463 | 463 |
| `lstat` calls | 246 | 214 | 214 |
| `normalize` calls | 165 | 138 | 138 |
| Content uploaded (B) | 0 | 0 | 0 |
| Content downloaded (B) | 16,275 | 16,275 | 16,275 |
| Control uploaded (B) | 15,096 | 15,096 | 15,096 |
| Control downloaded (B) | 148,362 | 148,362 | 148,362 |

The second optimized active job took **87 s**, 33 s below the 120 s target, 61 s (41.2%) below the baseline and 19 s (17.9%) below the first optimized run. The two optimized observations have a median of 96.5 s, a range of 87–106 s and a spread of 19 s. Both meet the target. Their median is 34.8% below the single 148 s baseline observation. Script and handoff time decreased from 89.024 s to 72.951 s, and additional active-job overhead from 16.976 s to 14.049 s. The operation vector by name and every content/control payload counter were identical in both optimized runs, so the 11.30% reduction in SFTP operations relative to the baseline is reproducible in production. Two observations provide an initial measure of variability and are insufficient for estimating reliable tail percentiles or guaranteeing future job duration.

#### Operation timings and observed variability

| Subsystem | Preparation/backup (s) | Staging/publication (s) | Verification (s) | Finalization (s) | Other (s) | Second run wall (s) | First run wall (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| SFTP | 10.940 | 27.692 | 6.806 | 6.109 | 6.691 | 58.238 | 73.093 |
| SSH connection/session | — | — | — | — | 3.852 | 3.852 | 3.909 |
| GitHub API | 1.764 | 1.925 | 1.167 | 1.261 | 0.596 | 6.715 | 6.974 |
| Public HTTPS | — | — | 2.059 | — | — | 2.059 | 2.489 |

The subsystem values are summed interval unions over the commands and exclusive phases, with nested API timings and concurrent public requests counted once. Their unrounded sum is 70.863 s of the 71.165 s script duration. The largest elapsed-time difference between the two optimized publications is the 14.855 s decrease in SFTP wall time, about 78% of the 19 s active-job difference. Both runs executed the same 463 SFTP calls. The new runner's SFTP metadata calls were faster as observed from client timings.

| SFTP operation | Calls (both runs) | Exceptions (second run) | First summed duration (s) | Second summed duration (s) | Second min–max (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| `lstat` | 214 | 17 | 31.535 | 25.127 | 117.0–119.5 |
| `normalize` | 138 | 0 | 20.335 | 16.201 | 117.0–119.7 |
| `read` | 26 | 0 | 8.839 | 7.044 | 117.1–352.8 |
| `open` | 32 | 0 | 4.721 | 3.760 | 117.0–120.5 |
| `close` | 32 | 0 | 4.716 | 3.759 | 117.1–118.9 |
| Remaining SFTP calls | 21 | 0 | 2.946 | 2.346 | — |

Both runs had the same 17 handled `lstat` missing-file exceptions. In the staging phase, the 102 `lstat` calls had a median of 117.28 ms and p95 of 117.92 ms, compared with 147.60 ms and 148.36 ms in the first run. The 66 `normalize` calls had a median of 117.32 ms and p95 of 117.78 ms, compared with 147.62 ms and 148.81 ms. Combined metadata-call durations were 41.328 s, down from 51.870 s (20.3%), accounting for 71% of the second run's SFTP wall time. These client-observed durations include network transit and server/protocol response time. Neither run independently measured production RTT or goodput. The different Azure runner regions (`centralus` and `eastus`) are recorded context, and their contribution to the difference is unknown. No deployment-code change occurred between the two optimized publications.

| API / HTTPS metric | First optimized repeat | Second optimized repeat |
| --- | ---: | ---: |
| Supervised GitHub API calls (GET / POST) | 37 (35 / 2) | 37 (35 / 2) |
| Supervised GitHub API elapsed (s) | 6.974 | 6.715 |
| GET deployments, 19 calls (s, summed) | 3.693 | 3.086 |
| GET deployment status, 10 calls (s, summed) | 1.530 | 1.722 |
| GET job, 6 calls (s, summed) | 1.113 | 1.334 |
| POST deployments, 1 call (s) | 0.222 | 0.235 |
| POST deployment status, 1 call (s) | 0.333 | 0.233 |
| API connections, 2 (s, nested) | 0.109 | 0.039 |
| SSH authentication/connection, 2 (s) | 2.645 | 2.818 |
| SFTP session opens, 2 (s) | 1.264 | 1.034 |
| Public HTTPS GETs | 6 | 6 |
| Public HTTPS summed request durations (s) | 4.520 | 4.181 |
| Public HTTPS elapsed union (s) | 2.489 | 2.059 |
| Public HTTPS median request (s) | 0.721 | 0.778 |
| Public HTTPS min–max request (s) | 0.666–0.940 | 0.465–0.841 |

The second run recorded no GitHub API exceptions or additional attempts and no public HTTPS retries or exceptions. Its two API connects took 16.8 ms and 22.6 ms, nested within the request intervals. The HTTPS sum-minus-union difference of 2.122 s measures overlapping request time in that run. The measured timings demonstrate variability despite identical production work, and the 148 s baseline lacked this per-operation instrumentation. The measured reduction in metadata-call count and the shorter prepared-runtime setup are reproducible. The full baseline-to-optimized elapsed-time difference still cannot be attributed precisely to individual changes under differing realized network conditions. The next repeat measurement will extend the production sample, while paired controlled comparisons can improve attribution.

#### Independent integrity verification and remaining measurements

The independent [production integrity audit 52455273579](https://github.com/zhunkoff/world-illustrated/actions/runs/52455273579) on commit `d3df281fe7523c66af4607915ada2ab19b9a8848` reported `Production integrity: VERIFIED` for release record `8922543141` and manifest digest `467f5a2542ddf9de3c719269540277af74fa9f53698a7eac5e3aea11a257fef0`. It verified all 128 managed files with zero mismatches, downloading 25,187,142 bytes including manifest checks in 19.6 s. The audit was outside the active-job interval. Separate public HTTPS requests confirmed the exact manifest before and after the checks, the checksums of the three canonical routes and the exact active stylesheet URL, HTTP 200, `text/css` and `Cache-Control: max-age=604800`. The pending transaction and operation-lock URLs both returned HTTP 404. The observed credential assignments in the logs were masked and no private-key or token-like patterns or Python tracebacks were found. The existing upload-artifact Node.js deprecation warning was also present in this successful run.

The authenticated site/runtime/backup ZIPs, validated plan, expected manifests, all four job logs, approval/deployment status metadata and parsed `metrics.json` (SHA-256 `16b1ffd487f598b8286d6786f2ab0c0f7e948d9e272646d3a4d26314ebb5152d`) are retained locally under `build/issue-149-production-repeat2.2ybjJl/`.

With the first additional measurement in the production plan complete, there were two successful optimized repeat observations within 120 s. The third approved observation below extends that sample with another commit-bound manifest publication and an unchanged public inventory.

### Third approved repeat publication after optimization (29 December 2026)

[Production run 52461272072](https://github.com/zhunkoff/world-illustrated/actions/runs/52461272072), attempt 1, successfully published the `main` commit `7ce8f0b6039ed6f6ad48d084600f7d2736f28d95`, which updated this report. The preceding trusted production release was `d3df281fe7523c66af4607915ada2ab19b9a8848` from run 52453225285. The verified source-tree delta was confined to this Markdown report. All 128 public files (15 bilingual materials, 25,157,720 bytes) matched across the previous manifest, the authenticated CI artifact and the new production build. The publication delta was zero added, zero changed, zero removed and 128 unchanged. Only the commit-bound manifest changed, and a new trusted release record was created.

[CI 52458592465](https://github.com/zhunkoff/world-illustrated/actions/runs/52458592465) passed on this exact SHA. Before dispatch, its site artifact `18119740514` (ZIP SHA-256 `15ee682b2df93ce29930a657482ad79777230e6265c08181a5c942ef17e24582`) was authenticated and all file checksums were compared against the successful prior release record and public manifest. The pending transaction and operation-lock URLs returned HTTP 404. The production workflow again used the pinned reference build image `ghcr.io/zhunkoff/world-illustrated-build-env@sha256:4232074a4a1c6cdd2b9373ed898981429e41d6e7072471c6a7dd10cf25b772a9`. The production build passed 236 tests, validation of all 15 materials in both languages and all five reproducibility checks. The prepared runtime passed 126 offline tests and its authenticated package/load round trip, with Python 3.13.5, Paramiko 3.5.1 and GitHub CLI 2.46.0. All jobs used GitHub-hosted Ubuntu 26.04.1 LTS (`ubuntu-26.04`, image version `20261214.36.1`). The build ran in Azure `eastus2`, runtime preparation in `westus` and the protected deploy in `canadaeast`.

#### Artifact and release verification

| Artifact | ID | ZIP SHA-256 | ZIP bytes |
| --- | ---: | --- | ---: |
| [Validated site](https://github.com/zhunkoff/world-illustrated/actions/runs/52461272072/artifacts/18118764666) | 18118764666 | `ae6d32ad9268fc477d0381361610e25d5586066b3d1e2a711c64994fbdb36fbf` | 14,615,437 |
| [Prepared deployment runtime](https://github.com/zhunkoff/world-illustrated/actions/runs/52461272072/artifacts/18118624291) | 18118624291 | `b8028785c45619a08339fd6f4810c23532dfe541da84b3f5b47e4bf514678628` | 58,495,536 |
| [Recovery backup](https://github.com/zhunkoff/world-illustrated/actions/runs/52461272072/artifacts/18120401820) | 18120401820 | `ee5b04a74cfce04fae3524fcb0658698988f968b61d39c597c94de145b6ecc51` | 17,345 |

All three downloaded ZIPs matched their GitHub artifact digests and passed ZIP integrity checks. Independent site checksum verification established the same 128-file inventory. The inner deployment archive was 58,495,372 bytes with SHA-256 `8fd988e8858e7038fc3a6d3e33c9ce810897792795105503ec5d26fe68bde017`. The independently validated OCI index, `linux/amd64` image configuration, layer digests and attestation matched image ID `sha256:c6fcd4459bf7b7e77dcde3f1a1ea90dc7df7fb410a43406f8593ff5299899aea`. The prepared runtime and protected job reported those exact archive and image identities.

The downloaded recovery archive contained exactly `plan.json`, `manifest-after.json` and `files/.world-illustrated-release.json` (zero public-content backup bytes, 59,085 uncompressed metadata bytes). The validated plan matched the exact source SHA, run and attempt. The saved prior manifest matched release record `8922543141` and digest `467f5a2542ddf9de3c719269540277af74fa9f53698a7eac5e3aea11a257fef0`. The intended and published manifest digest was `1001145c27f3efdaeef6d8b1f849bda32de473904d9261ffd6bcb89841b71635`. The new successful release record `8923516370` binds the manifest to protected deployment `8923483349`, run 52461272072 attempt 1 and the independently calculated plan SHA-256 `318d8b3cf99e981bf2932ffae85a4cddfeb9cb532e91ba52d7cb66959c9d3240`.

#### Repeated production timing comparison

The workflow started at 06:03:55 UTC. The parallel runtime job completed at 06:04:53 and the site build at 06:18:25. The protected deployment entered `waiting` at 06:18:26, `queued` after approval at 06:19:31 and `in_progress` at 06:19:37. The [approved deploy job](https://github.com/zhunkoff/world-illustrated/actions/runs/52461272072/job/162296964875) started at 06:19:37 and completed successfully at 06:21:03. The workflow completed at 06:21:04. The approval history confirms the required approval for `production`.

| Workflow timing | Baseline repeat | First optimized repeat | Second optimized repeat | Third optimized repeat |
| --- | ---: | ---: | ---: | ---: |
| Build and check job (s) | 702 | 785 | 776 | 861 |
| Separate runtime preparation (parallel, s) | — | 49 | 46 | 49 |
| Waiting for approval (s) | 11 | 17 | 42 | 65 |
| Runner queue after approval (s) | 11 | 5 | 6 | 6 |
| Site artifact download (s) | 2 | 2 | 1 | 1 |
| Runtime artifact download (s) | — | 2 | 1 | 3 |
| Runtime authentication/load (s) | — | 4 | 3 | 2 |
| Paramiko installation (s) | 15 | — | — | — |
| Active deployment job (s) | 148 | 106 | 87 | 86 |
| Entire workflow run | 14 min 40 s | 15 min 26 s | 15 min 20 s | 17 min 9 s |

The runtime preparation image build, packaging, package/load verification, offline test and upload steps took 20 s, 2 s, 1 s, 17 s and 3 s, respectively, according to whole-second GitHub step timestamps. In the approved job, prepare took 14 s and publish/verify took 60 s including their container startup overhead. The third runtime download/load cost was 5 s, compared with 6 s and 4 s in the preceding optimized runs and 15 s for baseline Paramiko installation. The entire workflow took longer due to the longer build and approval wait. All runtime setup and artifact handoff costs remain within the active-job timing boundary.

| Instrumented deployment metric | Baseline repeat | First optimized repeat | Second optimized repeat | Third optimized repeat |
| --- | ---: | ---: | ---: | ---: |
| Added / changed / removed / unchanged | 0 / 0 / 0 / 128 | 0 / 0 / 0 / 128 | 0 / 0 / 0 / 128 | 0 / 0 / 0 / 128 |
| Preparation and backup (s) | 23.918 | 15.551 | 12.821 | 12.366 |
| Staging and publication (s) | 48.860 | 36.963 | 29.652 | 29.141 |
| Verification (s) | 17.770 | 12.240 | 10.063 | 9.784 |
| Finalization (s) | 13.485 | 9.004 | 7.384 | 7.153 |
| Other script time (s) | 16.529 | 12.947 | 11.245 | 10.784 |
| Total script time (s) | 120.562 | 86.705 | 71.165 | 69.228 |
| Artifact handoff (s) | 2.824 | 2.319 | 1.786 | 2.214 |
| Total script and handoff time (s) | 123.386 | 89.024 | 72.951 | 71.442 |
| Additional active-job overhead (s) | 24.614 | 16.976 | 14.049 | 14.558 |
| SFTP client operations | 522 | 463 | 463 | 463 |
| `lstat` calls | 246 | 214 | 214 | 214 |
| `normalize` calls | 165 | 138 | 138 | 138 |
| Content uploaded (B) | 0 | 0 | 0 | 0 |
| Content downloaded (B) | 16,275 | 16,275 | 16,275 | 16,275 |
| Control uploaded (B) | 15,096 | 15,096 | 15,096 | 15,096 |
| Control downloaded (B) | 148,362 | 148,362 | 148,362 | 148,362 |

The third optimized active job took **86 s**, 34 s below the 120 s target, 62 s (41.9%) below the baseline, 20 s (18.9%) below the first optimized run and 1 s below the second. All three optimized observations met the target (106, 87 and 86 s), with a median of 87 s, mean of 93 s and range of 86–106 s (20 s spread). The median is 41.2% below the single 148 s baseline observation. All three optimized runs executed the same per-operation SFTP counts and identical content/control byte counters, reproducing the 11.30% reduction in client calls relative to the baseline. This verifies the repeat-publication target across three observed runs. The sample remains too small to estimate reliable tail percentiles or guarantee future latency.

#### Operation timings and observed variability

| Subsystem | Preparation/backup (s) | Staging/publication (s) | Verification (s) | Finalization (s) | Other (s) | Third run wall (s) | Second run wall (s) | First run wall (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| SFTP | 10.344 | 26.179 | 6.433 | 5.767 | 6.335 | 55.058 | 58.238 | 73.093 |
| SSH connection/session | — | — | — | — | 3.535 | 3.535 | 3.852 | 3.909 |
| GitHub API | 1.907 | 2.928 | 1.317 | 1.373 | 0.807 | 8.332 | 6.715 | 6.974 |
| Public HTTPS | — | — | 2.002 | — | — | 2.002 | 2.059 | 2.489 |

The subsystem timings again sum interval unions across commands and exclusive phases, with nested API connections and concurrent public requests counted once. Their unrounded sum is 68.927 s of 69.228 s total script time. SFTP wall time decreased by 3.180 s compared with the second optimized run, while GitHub API elapsed time increased by 1.617 s. Script time decreased by 1.937 s, artifact handoff increased by 0.428 s and additional active-job overhead increased by 0.509 s, yielding the measured 1 s active-job reduction. Compared with the first optimized observation, SFTP wall time decreased by 18.035 s, the largest measured contribution to the 20 s active-job difference.

| SFTP operation | Calls (all three runs) | Exceptions (third run) | First summed duration (s) | Second summed duration (s) | Third summed duration (s) | Third min–max (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `lstat` | 214 | 17 | 31.535 | 25.127 | 23.761 | 110.6–115.9 |
| `normalize` | 138 | 0 | 20.335 | 16.201 | 15.312 | 110.6–113.0 |
| `read` | 26 | 0 | 8.839 | 7.044 | 6.657 | 110.8–333.9 |
| `open` | 32 | 0 | 4.721 | 3.760 | 3.552 | 110.7–112.2 |
| `close` | 32 | 0 | 4.716 | 3.759 | 3.549 | 110.6–112.2 |
| Remaining SFTP calls | 21 | 0 | 2.946 | 2.346 | 2.226 | — |

All three runs had the same 17 handled `lstat` missing-file exceptions and no other SFTP exceptions. The 102 staging `lstat` calls had a median of 110.79 ms and p95 of 111.83 ms, down from 147.60/148.36 ms and 117.28/117.92 ms in the first two runs. The 66 staging `normalize` calls had a median of 110.83 ms and p95 of 111.16 ms, compared with 147.62/148.81 ms and 117.32/117.78 ms. Combined metadata duration was 39.074 s (71% of third-run SFTP time), compared with 51.870 s and 41.328 s. The operation vector and public file inventory remained constant. The client-observed durations include network transit and server/protocol response time. The differing runner regions (`centralus`, `eastus`, `canadaeast`) are context and their individual contribution is unknown. No independent production RTT or goodput probes were made and there were no deployment-code changes between these optimized publications.

| API / HTTPS metric | First optimized repeat | Second optimized repeat | Third optimized repeat |
| --- | ---: | ---: | ---: |
| Supervised GitHub API calls (GET / POST) | 37 (35 / 2) | 37 (35 / 2) | 37 (35 / 2) |
| Supervised GitHub API elapsed (s) | 6.974 | 6.715 | 8.332 |
| GET deployments, 19 calls (s, summed) | 3.693 | 3.086 | 3.572 |
| GET deployment status, 10 calls (s, summed) | 1.530 | 1.722 | 1.809 |
| GET job, 6 calls (s, summed) | 1.113 | 1.334 | 2.272 |
| POST deployments, 1 call (s) | 0.222 | 0.235 | 0.295 |
| POST deployment status, 1 call (s) | 0.333 | 0.233 | 0.277 |
| API connections, 2 (s, nested) | 0.109 | 0.039 | 0.148 |
| SSH authentication/connection, 2 (s) | 2.645 | 2.818 | 2.553 |
| SFTP session opens, 2 (s) | 1.264 | 1.034 | 0.982 |
| Public HTTPS GETs | 6 | 6 | 6 |
| Public HTTPS summed request durations (s) | 4.520 | 4.181 | 3.550 |
| Public HTTPS elapsed union (s) | 2.489 | 2.059 | 2.002 |
| Public HTTPS median request (s) | 0.721 | 0.778 | 0.538 |
| Public HTTPS min–max request (s) | 0.666–0.940 | 0.465–0.841 | 0.473–0.919 |

The third run recorded no GitHub API exceptions or extra attempts and no public HTTPS retries or exceptions. Its two API connects took 68.6 ms and 79.2 ms, nested within the request intervals. The public HTTPS sum-minus-union difference of 1.548 s measures concurrent overlap. The increase in API elapsed time relative to the second run came principally from the six job queries (2.272 s versus 1.334 s). The three observations establish variability of realized production operation durations for the same workload. The repeatable reduction of metadata-call counts and the lower active runtime initialization cost are directly measured. Precise causal attribution of the full baseline-to-optimized elapsed-time difference still requires controlled comparison under comparable realized network conditions, because the single 148 s baseline lacked per-operation timings.

#### Independent integrity verification and remaining measurements

The independent [production integrity audit 52463665507](https://github.com/zhunkoff/world-illustrated/actions/runs/52463665507) on commit `7ce8f0b6039ed6f6ad48d084600f7d2736f28d95` reported `Production integrity: VERIFIED` for release record `8923516370` and manifest digest `1001145c27f3efdaeef6d8b1f849bda32de473904d9261ffd6bcb89841b71635`. It verified all 128 managed files with zero mismatches, downloading 25,187,142 bytes including manifest checks in 24.5 s. The audit was outside the active-job timing. Separate public HTTPS requests confirmed the exact manifest before and after the checks, the checksums of the three canonical routes and active stylesheet URL, HTTP 200 responses, `text/css` and `Cache-Control: max-age=604800` for the stylesheet. The pending transaction and operation-lock URLs both returned HTTP 404. The observed credential fields in the logs were masked and no private-key or token-like patterns, Python tracebacks or error annotations were found. Existing upload-artifact Node.js deprecation warnings and expected simulated failure warnings in test jobs were present.

The authenticated CI/site/runtime/backup ZIPs, validated recovery plan, expected and public manifests, all four job logs, approval and deployment-status metadata and parsed `metrics.json` (SHA-256 `f731f0cde254b31f56d5780749d2c625e9bac8c00926f03fc241176463ab3138`) are retained locally under `build/issue-149-production-repeat3.1nlp6J/`.

The planned three optimized repeat-publication observations are complete, with all three meeting the 120 s active deployment target and full independent production integrity checks. The next section records the approved single-file observation.

### Approved single-file publication after optimization (29 December 2026)

[Production run 52475335546](https://github.com/zhunkoff/world-illustrated/actions/runs/52475335546), attempt 1, successfully published the `main` commit `7fe2878562411e336701a140904547fcd3d91d2c`. The preceding trusted production release was `7ce8f0b6039ed6f6ad48d084600f7d2736f28d95` from run 52461272072. The source delta consists of the third-repeat benchmark report and the Russian alternative text in `materials/right-triangle/guide.toml`, which now includes the Pythagorean calculation for screen reader users. The authenticated CI and production build inventories both contain the same 128 public files and 15 bilingual materials. The exact publication delta was zero added, one changed, zero removed and 127 unchanged, with the commit-bound manifest also updated. Total public-content size increased from 25,157,720 to 25,158,216 bytes.

| Changed public output | Previous SHA-256 | New SHA-256 | Previous bytes | New bytes |
| --- | --- | --- | ---: | ---: |
| `ru/right-triangle/index.html` | `5acd702dd58747cf6803c78e8c13dab1f1a64088f6fd04abcf35f25414061cab` | `6c509d3fb84a235698a47764e748ff1fa55caffeb3432d4b09d802cc65646928` | 3,720 | 4,216 |

The change had passed the full local CI-equivalent Docker suite (236 unit tests, 126 deployment-runtime tests and all five reproducibility checks) with an independently verified one-file delta. [Post-push CI 52472959625](https://github.com/zhunkoff/world-illustrated/actions/runs/52472959625) passed on this exact SHA. Its authenticated site artifact `18125361455` (ZIP SHA-256 `732c2f1b0d0565dbaff067b27ab5db54750e7b1d3807fa58672e1172fbf7e881`) matched all 128 local output checksums and the intended single-file delta against the prior manifest. Before dispatch, the previous release identity and manifest digest were independently confirmed, and the pending transaction and operation-lock URLs returned HTTP 404. The production build again used the pinned reference image `ghcr.io/zhunkoff/world-illustrated-build-env@sha256:4232074a4a1c6cdd2b9373ed898981429e41d6e7072471c6a7dd10cf25b772a9`. The production build passed 236 tests, validation of all 15 materials in both languages and all five reproducibility checks. The prepared runtime passed 126 offline tests and its authenticated package/load round trip, with Python 3.13.5, Paramiko 3.5.1 and GitHub CLI 2.46.0. All jobs ran on GitHub-hosted Ubuntu 26.04.1 LTS (`ubuntu-26.04`, image version `20261214.36.1`). The build ran in Azure `southcentralus`, runtime preparation in `westus3` and the protected deploy in `westcentralus`.

#### Artifact and release verification

| Artifact | ID | ZIP SHA-256 | ZIP bytes |
| --- | ---: | --- | ---: |
| [Validated site](https://github.com/zhunkoff/world-illustrated/actions/runs/52475335546/artifacts/18126690656) | 18126690656 | `62de2d12116f7b19acbf4e6bc4776a7c1254794204821571b25a1637f3322f89` | 14,615,548 |
| [Prepared deployment runtime](https://github.com/zhunkoff/world-illustrated/actions/runs/52475335546/artifacts/18125232844) | 18125232844 | `1864452b2e055c2f4f7ced1a6c12cf0290834cd38a9fb934a0d29ea74bca420a` | 58,499,142 |
| [Recovery backup](https://github.com/zhunkoff/world-illustrated/actions/runs/52475335546/artifacts/18125572978) | 18125572978 | `d41f885f91ea8313d8efbd92e0ff7e261b4ae7908155b276b779647ef33d854f` | 18,808 |

All three independently downloaded ZIPs matched their GitHub artifact digests and passed ZIP integrity checks. The production site's 128 file checksums matched the authenticated CI and local build inventories. The inner deployment archive was 58,498,978 bytes with SHA-256 `42651fe3f04a69466849adae53bfc3bb67952fed11592ddcf76fe10272093818`. The independently validated OCI index, `linux/amd64` image configuration, layer digests and attestation matched image ID `sha256:d037e250121db12adc9423eff0b9dc25f95a2b2e5ee35180ab5a44ab4288c667`. The prepared runtime and protected job reported those exact archive and image identities.

The authenticated recovery plan validated against the exact run, attempt and target commit. The backup contained exactly `plan.json`, `manifest-after.json`, `files/.world-illustrated-release.json` and `files/ru/right-triangle/index.html`. The prior public file was 3,720 bytes, with SHA-256 matching the previous manifest. The backup contained only the previous version of the changed public file and the required recovery metadata (59,134 metadata bytes, 62,854 uncompressed bytes in total). The prior manifest matched release record `8923516370` and digest `1001145c27f3efdaeef6d8b1f849bda32de473904d9261ffd6bcb89841b71635`. The intended and published manifest digest was `063c123281a47f938ee3cec51120266611504baef28596c5d34b9edaae0bd0ef`. Successful release record `8925255818` binds that manifest to protected deployment `8925205723`, run 52475335546 attempt 1 and the independently calculated plan SHA-256 `006559de2caff295ad6bf8036e79516ab7f3ed9095026392f03be77c15cd715e`.

#### Production timing and target assessment

The workflow started at 07:44:30 UTC. The parallel runtime job completed at 07:45:23 and site build at 07:59:34. The protected deployment entered `waiting` at 07:59:36, `queued` after approval at 08:00:50 and `in_progress` at 08:00:57. The [approved deploy job](https://github.com/zhunkoff/world-illustrated/actions/runs/52475335546/job/162343578645) started at 08:00:56 and completed successfully at 08:03:21. The workflow completed at 08:03:22. The approval history confirms the required approval for `production`.

| Workflow timing | Third optimized repeat | Optimized single file |
| --- | ---: | ---: |
| Build and check job (s) | 861 | 895 |
| Separate runtime preparation (parallel, s) | 49 | 46 |
| Waiting for approval (s) | 65 | 74 |
| Runner queue after approval (s) | 6 | 7 |
| Site artifact download (s) | 1 | 2 |
| Runtime artifact download (s) | 3 | 3 |
| Runtime authentication/load (s) | 2 | 4 |
| Active deployment job (s) | 86 | 145 |
| Entire workflow run | 17 min 9 s | 18 min 52 s |

Runtime preparation ran in parallel with the site build. Its image build, packaging, package/load verification, offline test and upload steps took 21 s, 1 s, 3 s, 13 s and 2 s respectively, according to whole-second GitHub step timestamps. In the approved job, prepare took 22 s and publish/verify took 107 s including container startup overhead. Runtime download and authentication/load took 7 s combined, and the recovery backup upload and download steps took 1 s each. All these costs remain inside the active-job timing boundary.

| Instrumented deployment metric | Third optimized repeat | Optimized single file | Difference |
| --- | ---: | ---: | ---: |
| Added / changed / removed / unchanged | 0 / 0 / 0 / 128 | 0 / 1 / 0 / 127 | One changed path |
| Preparation and backup (s) | 12.366 | 25.992 | +13.626 |
| Staging and publication (s) | 29.141 | 52.843 | +23.702 |
| Verification (s) | 9.784 | 21.254 | +11.470 |
| Finalization (s) | 7.153 | 9.934 | +2.781 |
| Other script time (s) | 10.784 | 14.057 | +3.273 |
| Total script time (s) | 69.228 | 124.080 | +54.852 |
| Artifact handoff (s) | 2.214 | 2.625 | +0.411 |
| Total script and handoff time (s) | 71.442 | 126.705 | +55.263 |
| Additional active-job overhead (s) | 14.558 | 18.295 | +3.737 |
| SFTP client operations | 463 | 642 | +179 |
| `lstat` calls | 214 | 299 | +85 |
| `normalize` calls | 138 | 206 | +68 |
| Content uploaded (B) | 0 | 4,216 | +4,216 |
| Content downloaded (B) | 16,275 | 43,803 | +27,528 |
| Control uploaded (B) | 15,096 | 15,096 | 0 |
| Control downloaded (B) | 148,362 | 148,362 | 0 |

The active deployment job took **145 s**, exceeding the 120 s single-file target by 25 s (20.8%). It took 59 s longer than the most recent unchanged repeat publication and 58 s longer than the median of the three optimized repeat observations. The latter are different workloads, so this is a descriptive comparison of production observations. There is one approved single-file observation and no equivalent pre-optimization production single-file baseline. The 4,216 uploaded public-content bytes exactly match the changed output file size. The additional 27,528 downloaded content bytes are consistent with repeated prior/new content verification and read-back, while the control payload counters were unchanged. The production target has not been met for this measured workload.

#### Operation timings and causes of the target deviation

| Subsystem | Preparation/backup (s) | Staging/publication (s) | Verification (s) | Finalization (s) | Other (s) | Single-file wall (s) | Third repeat wall (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| SFTP | 23.114 | 50.451 | 16.528 | 8.509 | 9.046 | 107.649 | 55.058 |
| SSH connection/session | — | — | — | — | 4.034 | 4.034 | 3.535 |
| GitHub API | 2.757 | 2.353 | 1.282 | 1.410 | 0.869 | 8.671 | 8.332 |
| Public HTTPS | — | — | 3.409 | — | — | 3.409 | 2.002 |

The subsystem values are summed interval unions across commands and exclusive phases, with nested API timings and concurrent public requests counted once. Their unrounded sum is 123.762 s of the 124.080 s script time. SFTP accounted for 74.2% of the 145 s active job. Its elapsed time increased by 52.591 s relative to the preceding repeat publication, accounting for about 89% of the 59 s observed active-job difference. The largest absolute phase increase was staging/publication (+23.702 s), followed by preparation/backup (+13.626 s) and verification (+11.470 s).

| SFTP phase | Third repeat calls | Single-file calls | Difference | `lstat` difference | `normalize` difference |
| --- | ---: | ---: | ---: | ---: | ---: |
| Preparation/backup | 86 | 140 | +54 | +26 | +22 |
| Staging/publication | 223 | 304 | +81 | +38 | +29 |
| Verification | 52 | 96 | +44 | +21 | +17 |
| Finalization | 48 | 48 | 0 | 0 | 0 |
| Other | 54 | 54 | 0 | 0 | 0 |
| Total | 463 | 642 | +179 | +85 | +68 |

The single-file workload required 179 more SFTP client operations than the third optimized repeat (38.7% increase), including 153 additional metadata checks. The new public file is in a nested directory. Its prior version must be backed up and validated, the newly staged bytes read back, the live path and parents validated around publication and the changed file verified after publication. This is additional work beyond a manifest-only repeat.

| SFTP operation | Third repeat calls | Single-file calls | Single-file exceptions | Third repeat summed duration (s) | Single-file summed duration (s) | Single-file min–max (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `lstat` | 214 | 299 | 18 | 23.761 | 47.112 | 152.8–162.3 |
| `normalize` | 138 | 206 | 0 | 15.312 | 32.442 | 152.8–161.4 |
| `read` | 26 | 33 | 0 | 6.657 | 11.869 | 157.5–678.8 |
| `open` | 32 | 40 | 0 | 3.552 | 6.307 | 153.0–161.2 |
| `close` | 32 | 40 | 0 | 3.549 | 6.301 | 152.8–160.8 |
| Remaining SFTP calls | 21 | 24 | 0 | 2.226 | 3.619 | — |

The single-file publication recorded 18 handled `lstat` missing-file exceptions and no other SFTP exceptions. The 140 staging `lstat` calls had a median of 157.50 ms and p95 of 158.61 ms, compared with 110.79 ms and 111.83 ms in the third repeat. The 95 staging `normalize` calls had a median of 157.53 ms and p95 of 158.66 ms, compared with 110.83 ms and 111.16 ms. Combined `lstat` and `normalize` durations were 79.554 s, which is 73.9% of SFTP elapsed time, compared with 39.074 s in the preceding repeat. An arithmetic decomposition of the 40.481 s increase in combined metadata duration yields 16.983 s for the extra calls at the previous per-operation mean durations and 23.498 s for the change in mean durations at the new counts. This describes the observed count and rate differences under an explicit reference convention. The latter is not a measured causal network effect. The client-observed durations include network transit and server/protocol response time, and independent production RTT or goodput measurements were unavailable. The deploy runner regions differ (`canadaeast` and `westcentralus`), and the code implementing deployment was unchanged.

The isolated optimized single-file scenario changed the small root-level `robots.txt` file (89 uploaded and 16,846 downloaded public-content bytes, 562 SFTP client operations), while the production workload changed `ru/right-triangle/index.html` (4,216 uploaded and 43,803 downloaded bytes, 642 SFTP operations). Both scenarios have one changed file and preserve the collection size, but file location, parent-path validation work and payload size differ. The 80 additional calls and differing transfer volumes therefore require a matched isolated nested-path workload before attributing the difference to an implementation regression or scheduling a further optimization. The production observation demonstrates that a successful root-level isolated single-file benchmark does not establish the 120 s active-job target for a nested output file under actual hosting conditions.

| API / HTTPS metric | Third optimized repeat | Optimized single file |
| --- | ---: | ---: |
| Supervised GitHub API calls (GET / POST) | 37 (35 / 2) | 37 (35 / 2) |
| Supervised GitHub API elapsed (s) | 8.332 | 8.671 |
| GET deployments, attempts (s, summed) | 19 (3.572) | 20 (4.688) |
| GET deployment status, 10 calls (s, summed) | 1.809 | 1.904 |
| GET job, 6 calls (s, summed) | 2.272 | 1.400 |
| POST deployments, 1 call (s) | 0.295 | 0.297 |
| POST deployment status, 1 call (s) | 0.277 | 0.272 |
| API connections, count (s, nested) | 2 (0.148) | 3 (0.221) |
| SSH authentication/connection, 2 (s) | 2.553 | 2.695 |
| SFTP session opens, 2 (s) | 0.982 | 1.339 |
| Public HTTPS GETs | 6 | 7 |
| Public HTTPS summed request durations (s) | 3.550 | 5.608 |
| Public HTTPS elapsed union (s) | 2.002 | 3.409 |
| Public HTTPS median request (s) | 0.538 | 0.808 |
| Public HTTPS min–max request (s) | 0.473–0.919 | 0.698–0.930 |

There was one handled GitHub API transport exception on `GET deployments` in staging/publication, followed by a successful retry on a new connection. All 37 supervised API calls succeeded (38 underlying request attempts, including the failed GET), and the two POSTs each had one attempt. The connection timings were nested within the API request intervals. No public HTTPS retries or exceptions were recorded. There was one additional public GET for the changed output, and a summed-minus-union difference of 2.199 s measured HTTPS overlap. GitHub API and public HTTPS elapsed time increased by 0.339 s and 1.407 s respectively compared with the third repeat. The largest observed contributor to the target deviation remains SFTP metadata work and its realized latency.

#### Independent integrity verification and remaining measurements

The independent [production integrity audit 52478061518](https://github.com/zhunkoff/world-illustrated/actions/runs/52478061518) on commit `7fe2878562411e336701a140904547fcd3d91d2c` reported `Production integrity: VERIFIED` for release record `8925255818` and manifest digest `063c123281a47f938ee3cec51120266611504baef28596c5d34b9edaae0bd0ef`. It verified all 128 managed files with zero mismatches, downloading 25,187,638 bytes including manifest checks in 24.1 s. The audit was outside the active-job timing. Separate public HTTPS requests confirmed the exact manifest before and after the checks, the checksums of the three canonical routes, the changed `/ru/right-triangle/` page and exact active stylesheet URL, HTTP 200 responses, `text/css` and `Cache-Control: max-age=604800` for the stylesheet. The new Russian image alternative text and Open Graph image alternative text on the public page matched the intended source. The pending transaction and operation-lock URLs both returned HTTP 404. The observed credential fields in the logs were masked and no private-key or token-like patterns, Python tracebacks or error annotations were found. Existing upload-artifact Node.js deprecation warnings and expected simulated failure warnings in test jobs were present.

The authenticated CI/site/runtime/backup ZIPs, validated recovery plan, expected and public manifests, all four job logs, approval and deployment-status metadata and parsed `metrics.json` (SHA-256 `41956aa4dd1aab353f80758aa8c6784f877d4e823e931595e4630c4733d554c8`) are retained locally under `build/issue-149-production-single-file.0MNeAZ/`.

The real single-file publication produced the intended site change and preserved the full integrity and recovery evidence. The 145 s observation exceeds the active-job target and must be retained in the acceptance evidence. The three optimized repeat observations met the target. Further matched-workload measurement and analysis of the nested-path validation costs are needed to determine which additional optimization, if any, can meet the single-file target while preserving the existing guarantees. The bilingual-material and CSS-only scenarios still require approved production measurements. Issues #149 and #120 remain open for the outstanding performance targets and comparative attribution work.

## Nested-path publication latency (Issue #153)

This section retains the original pre-review implementation measurements and their evidence. The review subsequently identified a nested-path race and several gaps in independent timing, chronology, provenance and calibration verification. Its timings remain historical observations; the corrected implementation and fresh acceptance evidence are documented in the following review section.

### Workload and measurement method

The production reference remains the 145 s nested-file publication above. Its before artifact is the authenticated CI site artifact `18119740514` for commit `7ce8f0b6039ed6f6ad48d084600f7d2736f28d95`, with archive SHA-256 `15ee682b2df93ce29930a657482ad79777230e6265c08181a5c942ef17e24582`. The controlled nested fixture appends an exact 496-byte HTML comment to `ru/right-triangle/index.html`. Its before and after sizes are 3,720 and 4,216 B, matching the production delta. The before SHA-256 is `5acd702dd58747cf6803c78e8c13dab1f1a64088f6fd04abcf35f25414061cab`; the controlled after SHA-256 is `97014b9a9a5123d068c8ebabf26b5b7e0c9e13ca4f487938edfc521fe04c6020`. The after payload differs from the production edit at the same path and size. The worker verifies the exact suffix, affected path and complete file inventory; the host independently derives both hashes from the authenticated input archive and controlled edit. The existing root-level `robots.txt` delta (89 B uploaded) serves as the path-depth comparison.

The baseline deployment implementation is the unchanged `f158cdbe8cdf04f690bc4b64b4d8244be634b4a0` version of `scripts/deploy_site.py` (file SHA-256 `d7de275ddd0ca71860bf7d19d42c88d0192a8ced5035fdf49ffc8acd6fc58e69`). Its benchmark snapshot includes the new nested fixture and network profiles. The directory-only snapshot adds the existing-directory fast path and removes the duplicate initial parent validation while preserving fresh checks before and after the read. The final snapshot additionally enables bounded independent SFTP verification reads on up to three separate channels of the same authenticated SSH transport during publication. It retains serial live mutations, serial staging, and serial recovery. An explicit rejection of an additional channel allows the available channels to be used. Other transport failures stop the operation.

The isolated profiles retain the unshaped loopback, nominal 6 ms and nominal 20 ms queues. The two higher-delay profiles use configured one-way delays of 55 and 80 ms, both with a 50 Mbit/s shared queue. The calibration comprises twenty independent `lstat` observations and a verified 1 MiB upload/download probe outside the timed samples. Actual client-observed latencies include SFTP protocol processing and scheduling. Local active time includes SSH connection and all session opens, preparation, backup, the local recovery artifact handoff, publication, HTTPS verification against the local server, final SFTP verification and metric collection. The independent final inventory audit and calibration run outside this interval. The local GitHub release registry is in memory. Production runner setup, artifact service latency, GitHub API and public HTTPS latency remain separate real-world costs.

The paired matrix comprises 84 samples per implementation: 57 loopback samples (three repetitions of the nine current-size scenarios and five scaling scenarios at each of 100 and 1,000 materials), 14 current-size nominal 6 ms samples (two repetitions), four nominal 6 ms scaling samples, one nominal 20 ms CSS sample, and four root/nested single-file samples in each of the 110 and 160 ms profiles. A two-sample 160 ms nested-only intermediate comparison isolates directory consolidation. The benchmark uses the same locked `linux/amd64` image in local Docker Desktop on an ARM64 host, Python 3.13.5, Paramiko 3.5.1 and OpenSSH 10.0p2. Sequential timing profiles use separate isolated containers; lightweight host regression checks and the separate functional smoke run overlapped part of the baseline WAN collection. The calibration probes, individual samples and all variability are retained to support interpretation of the results. The experiment does not reserve dedicated CPU resources or measure the production hosting endpoint.

The initial 160 ms baseline attempt stopped during the SSH readiness probe before measuring any scenario. Raising its connection timeout from 0.1 s to 1 s allowed the complete profile to run. The failed run and its diagnostic logs are retained; every paired timing-matrix sample uses the corrected readiness probe. The earlier unshaped smoke run needed only the original timeout and supplies the baseline operation-count check.

Before changing the deployment implementation, real isolated OpenSSH reproduced exactly 562 root-file and 642 nested-file client operations, including the production nested vector of 299 `lstat` and 206 `normalize` calls. The nested workload uploaded 4,216 B of content and downloaded 43,803 B, both equal to the real deployment. It uploaded 15,072 B and downloaded 148,290 B of control data, respectively 24 B and 72 B less than production because the synthetic run identity is shorter. The initial local replay of directory consolidation using the actual before/after production payloads reduced the nested count to 578 (`lstat` −42, `normalize` −22), preserving the full content and control payloads. The OpenSSH repetitions below measure the corresponding elapsed-time savings, including the added channels in the final variant.

A successful existing-directory lookup now uses exact REALPATH identity, `lstat` of the directory itself, and a second REALPATH check. An existing two-level parent therefore needs three requests instead of six for a complete ancestor walk. Reusing the newly validated parent for the initial file lookup removes another two requests from the nested read. The separate canonical check before opening and the checks after reading remain in place. The second REALPATH check also detects a substituted ancestor during the directory `lstat`; the larger preliminary 84-call saving would have required omitting that check. Missing or conflicting paths retain validated traversal or fail before accessing content. Validation is fresh for every boundary and no directory identity is cached.

In the nominal 160 ms profile the directory-only intermediate measured 114.069 and 114.332 s for the nested file, compared with the original 121.379 and 121.692 s. The median reduction was 7.335 s (6.0%). All four samples produced exactly the expected content and control bytes. The intermediate calibration's median `lstat` RTT was 175.458 ms, compared with 168.853 ms in the baseline (+3.9%); the elapsed-time difference reflects both the removed calls and the different realized network and scheduling conditions. The 64-call reduction was reproduced exactly in real OpenSSH.

With read concurrency enabled the 160 ms nested scenario measured 106.529 and 106.504 s, a median of 106.517 s (15.019 s or 12.4% below the original, 7.683 s below directory consolidation alone). The final vector has 584 SFTP client calls. The six additional calls relative to the directory-only variant are the independent home/document-root checks on the two extra channels. The two added session opens are measured separately in SSH setup. The median SFTP elapsed union fell from 108.365 s in the directory-only variant to 99.682 s in the final variant, although the median sum of individual durations increased to 135.137 s. Concurrent calls overlap by about 35.455 s in the final variant and experience shared transport/scheduling costs. Median total SSH setup increased from 3.823 to 4.898 s. The measured improvement in elapsed active work therefore includes the channel setup costs and increased individual call duration; subtracting the full overlap from the serial time would overstate the improvement. The final calibration median was 176.424 ms. The root-file median fell from 107.948 to 102.033 s, and the difference between root and nested medians decreased from 13.588 to 4.484 s.

In the nominal 110 ms profile, final nested-file times were 74.679 and 75.073 s, compared with 85.288 and 84.229 s for the baseline. The median decreased from 84.759 to 74.876 s (11.7%). The root-file median decreased from 75.352 to 71.191 s. The realized median `lstat` RTT was 117.807 ms for the baseline and 122.705 ms for the final variant. The final root and nested counts and byte vectors matched the corresponding 160 ms samples. Both high-delay final configurations completed every measured single-file workload in less than 120 s of controlled active work. Actual end-to-end production acceptance remains dependent on the protected-job costs and realized hosting conditions.

Both implementations completed all 57 loopback samples and independently verified scaling. Across 15, 100 and 1,000 materials, final client calls remain exactly 454 for manifest-only repeats, 553 for the root-file delta, 584 for the nested-file delta and 1,350 for each bilingual update. The corresponding non-control SFTP wire-request counts are also invariant within each scenario, as are all content bytes. At 1,000 materials, the same nested change still uploads 4,216 B of content and downloads 43,803 B; control traffic grows to 899,602 B uploaded and 8,993,590 B downloaded because of the larger manifest and related metadata. The complete release and recovery checks passed, including the interrupted-publication scenario and the retained stylesheet inventory.

The nominal 6 ms current-size samples show workload-dependent effects. Median nested-file time improved from 7.934 to 7.403 s, the largest bilingual update from 106.055 to 93.298 s, and CSS from 72.436 to 49.088 s. Repeat time increased from 6.097 to 6.451 s and the root-file time from 6.973 to 7.055 s. For the repeat case, the observed median SFTP elapsed union increased from 5.060 to 5.355 s and SSH setup from 0.487 to 0.565 s, despite a lower calibration median (8.445 ms versus 9.896 ms). These small elapsed-time regressions are consistent with the cost of channel setup and concurrent protocol handling for small low-latency workloads; they remain within the controlled targets. The loopback matrix also retains five slightly slower medians (all below 1% relative change), for the current-size guide update, largest guide update, addition and interrupted publication, and the 100-material largest guide update. These local medians and two- or three-sample ranges are descriptive measurements without statistical significance claims.

The benchmark reconciles observed payloads and wire requests, native SFTP intervals on each distinct channel, file open modes, operation counts and interval unions with the deployment metrics. It checks read-only verification channels and disallows overlap with primary mutation calls. The ordinary publication and interrupted-recovery scenarios verify the recovery archive, staged contents, every affected checksum, HTTP gate and manifest ordering, final public inventory and retained CSS. Additional disposable OpenSSH checks exercised existing, missing, escaped and dangling paths on the primary and verification channels, including rejection before opening a file through a substituted directory and safe creation after removing the conflict.

The earlier production observations provide evidence of substantial client-observed latency variation at fixed request counts (staging `lstat` medians of 147.60, 117.28 and 110.79 ms for repeat publications, and 157.50 ms for the one changed file). The controlled queue experiments vary network delay while holding the fixture, server and deployment implementation constant within each variant. They quantify delay sensitivity without attributing the production variation to runner location, transit or hosting service load individually. At the time of this experiment the public repository had an individual owner and zero registered self-hosted runners, as verified through the GitHub API. Both protected deployment and rollback select `ubuntu-latest`; the documented [standard runner labels](https://docs.github.com/en/actions/reference/runners/github-hosted-runners) select an OS/image and hardware class and do not provide a geographic placement setting. [Larger runners](https://docs.github.com/en/actions/concepts/runners/larger-runners) require an eligible organization or enterprise plan. A geographically controlled self-hosted runner would require separate provisioning, security review and latency measurements. No runner or workflow credential configuration was changed. The next approved production observations should retain region and per-operation measurements and evaluate latency variation independently of the exact file delta.

### Controlled single-file results

| Profile | Path | Baseline individual times (s) | Directory-only individual times (s) | Final individual times (s) | Baseline median (s) | Final median (s) | Change (%) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| wan-110ms | single-file | 75.347, 75.356 | — | 71.181, 71.202 | 75.352 | 71.191 | -5.5% |
| wan-110ms | single-nested-file | 85.288, 84.229 | — | 74.679, 75.073 | 84.759 | 74.876 | -11.7% |
| wan-160ms | single-file | 107.794, 108.102 | — | 102.173, 101.894 | 107.948 | 102.033 | -5.5% |
| wan-160ms | single-nested-file | 121.379, 121.692 | 114.069, 114.332 | 106.529, 106.504 | 121.536 | 106.517 | -12.4% |

### Calibration and setup

| Profile | Variant | Median lstat (ms) | Min–max (ms) | 1 MiB upload (s / Mbit/s) | 1 MiB download (s / Mbit/s) |
| --- | --- | ---: | ---: | ---: | ---: |
| loopback | baseline | 0.140 | 0.133–0.188 | 0.931 / 9.011 | 0.246 / 34.150 |
| loopback | optimized | 0.163 | 0.155–0.198 | 0.926 / 9.062 | 0.260 / 32.233 |
| wan-6ms | baseline | 9.896 | 8.050–10.575 | 1.717 / 4.885 | 1.722 / 4.870 |
| wan-6ms | optimized | 8.445 | 7.812–10.730 | 1.791 / 4.685 | 1.899 / 4.417 |
| wan-6ms-scale | baseline | 11.227 | 8.488–12.932 | 1.836 / 4.568 | 2.001 / 4.193 |
| wan-6ms-scale | optimized | 10.537 | 8.086–12.322 | 1.832 / 4.579 | 1.899 / 4.417 |
| wan-20ms | baseline | 27.817 | 23.108–34.458 | 3.244 / 2.586 | 4.471 / 1.876 |
| wan-20ms | optimized | 27.790 | 22.735–32.900 | 3.237 / 2.591 | 4.492 / 1.867 |
| wan-110ms | baseline | 117.807 | 113.701–123.816 | 8.854 / 0.947 | 16.229 / 0.517 |
| wan-110ms | optimized | 122.705 | 117.671–130.146 | 9.230 / 0.909 | 16.910 / 0.496 |
| wan-160ms | baseline | 168.853 | 166.261–173.379 | 12.167 / 0.689 | 23.319 / 0.360 |
| wan-160ms | directory-only | 175.458 | 168.085–182.692 | 12.484 / 0.672 | 24.242 / 0.346 |
| wan-160ms | optimized | 176.424 | 168.245–183.382 | 12.580 / 0.667 | 24.164 / 0.347 |

The nested-file phase counts below include both commands. Each cell gives total client calls (lstat/normalize), median summed SFTP seconds and median elapsed SFTP seconds. Phase medians are calculated independently across individual samples.

| Profile | Phase | Baseline calls / sum / elapsed | Directory-only calls / sum / elapsed | Final calls / sum / elapsed |
| --- | --- | ---: | ---: | ---: |
| wan-110ms | other | 54 (23/17) / 6.704 / 6.704 | — | 60 (25/21) / 7.702 / 7.702 |
| wan-110ms | preparation_backup | 140 (67/47) / 17.480 / 17.480 | — | 119 (53/40) / 20.398 / 14.108 |
| wan-110ms | staging_publish | 304 (140/95) / 37.669 / 37.669 | — | 281 (125/87) / 40.764 / 34.475 |
| wan-110ms | verification | 96 (45/33) / 12.326 / 12.326 | — | 76 (32/26) / 19.627 / 7.123 |
| wan-110ms | finalization | 48 (24/14) / 6.294 / 6.294 | — | 48 (24/14) / 6.304 / 6.304 |
| wan-160ms | other | 54 (23/17) / 9.656 / 9.656 | 54 (23/17) / 9.982 / 9.982 | 60 (25/21) / 11.060 / 11.060 |
| wan-160ms | preparation_backup | 140 (67/47) / 25.279 / 25.279 | 119 (53/40) / 22.497 / 22.497 | 119 (53/40) / 29.028 / 20.124 |
| wan-160ms | staging_publish | 304 (140/95) / 54.114 / 54.114 | 281 (125/87) / 51.860 / 51.860 | 281 (125/87) / 58.260 / 49.390 |
| wan-160ms | verification | 96 (45/33) / 17.655 / 17.655 | 76 (32/26) / 14.701 / 14.701 | 76 (32/26) / 27.738 / 10.058 |
| wan-160ms | finalization | 48 (24/14) / 9.043 / 9.043 | 48 (24/14) / 9.325 / 9.325 | 48 (24/14) / 9.051 / 9.051 |

Median exclusive phase wall times for the nested-file workload (seconds). Other includes work outside the explicit phases of each command, including SSH setup; the separately timed local handoff is listed below.

| Profile | Phase | Baseline | Directory-only | Final |
| --- | --- | ---: | ---: | ---: |
| wan-110ms | other | 9.461 | — | 11.384 |
| wan-110ms | preparation_backup | 17.766 | — | 14.373 |
| wan-110ms | staging_publish | 37.799 | — | 34.582 |
| wan-110ms | verification | 13.389 | — | 8.188 |
| wan-110ms | finalization | 6.339 | — | 6.346 |
| wan-160ms | other | 13.479 | 13.846 | 15.998 |
| wan-160ms | preparation_backup | 25.576 | 22.782 | 20.390 |
| wan-160ms | staging_publish | 54.250 | 51.994 | 49.508 |
| wan-160ms | verification | 19.132 | 16.201 | 11.514 |
| wan-160ms | finalization | 9.091 | 9.371 | 9.101 |

Per-phase operation counts for the 160 ms nested scenario are shown as baseline → directory-only → final. The two samples in each variant have the same counts.

| Operation | Other | Preparation and backup | Staging and publication | Verification | Finalization |
| --- | ---: | ---: | ---: | ---: | ---: |
| `chmod` | 1 → 1 → 1 | 1 → 1 → 1 | 5 → 5 → 5 | 0 → 0 → 0 | 0 → 0 → 0 |
| `close` | 4 → 4 → 4 | 8 → 8 → 8 | 19 → 19 → 19 | 6 → 6 → 6 | 3 → 3 → 3 |
| `lstat` | 23 → 23 → 25 | 67 → 53 → 53 | 140 → 125 → 125 | 45 → 32 → 32 | 24 → 24 → 24 |
| `mkdir` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `normalize` | 17 → 17 → 21 | 47 → 40 → 40 | 95 → 87 → 87 | 33 → 26 → 26 | 14 → 14 → 14 |
| `open` | 4 → 4 → 4 | 8 → 8 → 8 | 19 → 19 → 19 | 6 → 6 → 6 | 3 → 3 → 3 |
| `posix_rename` | 0 → 0 → 0 | 0 → 0 → 0 | 3 → 3 → 3 | 0 → 0 → 0 | 0 → 0 → 0 |
| `read` | 3 → 3 → 3 | 7 → 7 → 7 | 14 → 14 → 14 | 6 → 6 → 6 | 3 → 3 → 3 |
| `remove` | 1 → 1 → 1 | 1 → 1 → 1 | 1 → 1 → 1 | 0 → 0 → 0 | 1 → 1 → 1 |
| `rename` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `rmdir` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `write` | 1 → 1 → 1 | 1 → 1 → 1 | 5 → 5 → 5 | 0 → 0 → 0 | 0 → 0 → 0 |

| Profile | Variant | SSH connections (count / median s) | SFTP session opens (count / median s) | Local artifact handoff, median s | Public HTTP union, median s |
| --- | --- | ---: | ---: | ---: | ---: |
| wan-110ms | baseline | 2 / 1.986 | 2 / 0.729 | 0.006 | 0.968 |
| wan-110ms | optimized | 2 / 2.117 | 4 / 1.527 | 0.004 | 0.989 |
| wan-160ms | baseline | 2 / 2.742 | 2 / 1.043 | 0.007 | 1.378 |
| wan-160ms | directory-only | 2 / 2.740 | 2 / 1.083 | 0.006 | 1.408 |
| wan-160ms | optimized | 2 / 2.764 | 4 / 2.133 | 0.006 | 1.381 |

Nested and root operation counts and transferred bytes in the WAN scenarios (15 materials). The per-variant observations agree across the two profiles and both repetitions.

| Variant | Path | Total | lstat | normalize | open/close | read/write | mkdir/rmdir | chmod | posix_rename/rename/remove | Content up/down (B) | Control up/down (B) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| baseline | single-file | 562 | 259 | 166 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 89 / 16,846 | 15,072 / 148,290 |
| baseline | single-nested-file | 642 | 299 | 206 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 4,216 / 43,803 | 15,072 / 148,290 |
| directory-only | single-nested-file | 578 | 257 | 184 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 4,216 / 43,803 | 15,072 / 148,290 |
| optimized | single-file | 553 | 251 | 165 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 89 / 16,846 | 15,072 / 148,290 |
| optimized | single-nested-file | 584 | 259 | 188 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 4,216 / 43,803 | 15,072 / 148,290 |

### Full matched scenario matrix and scaling

The entries list every individual measured active interval. The operation and content-transfer counts are invariant within each set of repetitions. Recovery integrity is verified separately in the interrupted scenario.

| Profile | Materials | Scenario | Baseline times (s) | Final times (s) | Median change | Baseline → final calls | Content up/down (B), baseline → final |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| loopback | 15 | repeat | 0.750, 0.706, 0.710 | 0.628, 0.606, 0.619 | -12.7% | 463 → 454 | 0 / 16,275 (both) |
| loopback | 15 | single-file | 0.703, 0.697, 0.704 | 0.634, 0.635, 0.651 | -9.7% | 562 → 553 | 89 / 16,846 (both) |
| loopback | 15 | single-nested-file | 0.792, 0.722, 0.722 | 0.645, 0.640, 0.637 | -11.4% | 642 → 584 | 4,216 / 43,803 (both) |
| loopback | 15 | guide-update | 4.371, 4.453, 4.533 | 4.317, 4.476, 4.474 | +0.5% | 1655 → 1350 | 1,321,423 / 9,265,340 (both) |
| loopback | 15 | interrupted | 3.285, 3.162, 3.221 | 3.176, 3.288, 3.251 | +0.9% | 1014 → 859 | 1,321,423 / 5,389,697 (both) |
| loopback | 15 | guide-update-large | 17.725, 17.889, 17.751 | 17.681, 18.019, 17.823 | +0.4% | 1655 → 1350 | 5,954,805 / 41,699,014 (both) |
| loopback | 15 | guide-add | 3.108, 3.093, 3.103 | 3.129, 3.137, 3.123 | +0.8% | 1646 → 1525 | 1,350,460 / 4,178,095 (both) |
| loopback | 16 | guide-delete | 2.382, 3.489, 2.409 | 2.287, 2.206, 2.193 | -8.4% | 1676 → 1333 | 27,610 / 5,500,945 (both) |
| loopback | 15 | css | 2.231, 2.231, 2.315 | 1.915, 1.910, 1.887 | -14.4% | 5936 → 4502 | 267,929 / 1,885,184 (both) |
| loopback | 100 | repeat | 2.118, 2.192, 2.078 | 1.925, 2.008, 1.936 | -8.6% | 463 → 454 | 0 / 16,275 (both) |
| loopback | 100 | single-file | 2.231, 4.144, 2.686 | 1.907, 1.918, 1.929 | -28.6% | 562 → 553 | 89 / 16,846 (both) |
| loopback | 100 | single-nested-file | 2.280, 2.563, 2.214 | 1.876, 1.862, 1.872 | -17.9% | 642 → 584 | 4,216 / 43,803 (both) |
| loopback | 100 | guide-update | 5.769, 5.764, 5.791 | 5.710, 5.711, 5.623 | -1.0% | 1655 → 1350 | 1,321,423 / 9,265,340 (both) |
| loopback | 100 | guide-update-large | 19.253, 19.034, 19.056 | 19.220, 19.392, 19.065 | +0.9% | 1655 → 1350 | 5,954,805 / 41,699,014 (both) |
| loopback | 1000 | repeat | 27.372, 19.389, 20.531 | 17.087, 16.554, 16.639 | -19.0% | 463 → 454 | 0 / 16,275 (both) |
| loopback | 1000 | single-file | 21.605, 21.840, 21.988 | 19.502, 18.339, 19.777 | -10.7% | 562 → 553 | 89 / 16,846 (both) |
| loopback | 1000 | single-nested-file | 21.604, 24.977, 25.345 | 19.746, 19.699, 19.229 | -21.1% | 642 → 584 | 4,216 / 43,803 (both) |
| loopback | 1000 | guide-update | 28.401, 26.495, 25.611 | 23.643, 23.531, 23.940 | -10.8% | 1655 → 1350 | 1,321,423 / 9,265,340 (both) |
| loopback | 1000 | guide-update-large | 39.927, 37.664, 38.072 | 36.611, 36.356, 36.595 | -3.9% | 1655 → 1350 | 5,954,805 / 41,699,014 (both) |
| wan-6ms | 15 | repeat | 5.933, 6.260 | 6.511, 6.391 | +5.8% | 463 → 454 | 0 / 16,275 (both) |
| wan-6ms | 15 | single-file | 7.014, 6.932 | 7.092, 7.018 | +1.2% | 562 → 553 | 89 / 16,846 (both) |
| wan-6ms | 15 | single-nested-file | 7.861, 8.006 | 7.361, 7.444 | -6.7% | 642 → 584 | 4,216 / 43,803 (both) |
| wan-6ms | 15 | guide-update | 36.538, 36.650 | 32.574, 32.737 | -10.8% | 1655 → 1350 | 1,321,423 / 9,265,340 (both) |
| wan-6ms | 15 | guide-update-large | 103.963, 108.146 | 93.026, 93.570 | -12.0% | 1655 → 1350 | 5,954,805 / 41,699,014 (both) |
| wan-6ms | 15 | guide-add | 29.736, 29.839 | 26.065, 26.405 | -11.9% | 1646 → 1525 | 1,350,460 / 4,178,095 (both) |
| wan-6ms | 15 | css | 71.051, 73.821 | 49.824, 48.352 | -32.2% | 5936 → 4502 | 267,929 / 1,885,184 (both) |
| wan-6ms-scale | 100 | single-file | 10.939 | 9.713 | -11.2% | 562 → 553 | 89 / 16,846 (both) |
| wan-6ms-scale | 100 | single-nested-file | 11.398 | 9.800 | -14.0% | 642 → 584 | 4,216 / 43,803 (both) |
| wan-6ms-scale | 1000 | single-file | 40.074 | 39.183 | -2.2% | 562 → 553 | 89 / 16,846 (both) |
| wan-6ms-scale | 1000 | single-nested-file | 42.689 | 41.249 | -3.4% | 642 → 584 | 4,216 / 43,803 (both) |
| wan-20ms | 15 | css | 185.398 | 122.267 | -34.1% | 5936 → 4502 | 267,929 / 1,885,184 (both) |

| Materials | Scenario | Baseline → final control upload (B) | Baseline → final control download (B) | Manifest before/after (B) |
| ---: | --- | ---: | ---: | ---: |
| 15 | repeat | 15,072 → 15,072 | 148,290 → 148,290 | 14,711/14,711 |
| 15 | single-file | 15,072 → 15,072 | 148,290 → 148,290 | 14,711/14,711 |
| 15 | single-nested-file | 15,072 → 15,072 | 148,290 → 148,290 | 14,711/14,711 |
| 100 | repeat | 91,402 → 91,402 | 911,590 → 911,590 | 91,041/91,041 |
| 100 | single-file | 91,402 → 91,402 | 911,590 → 911,590 | 91,041/91,041 |
| 100 | single-nested-file | 91,402 → 91,402 | 911,590 → 911,590 | 91,041/91,041 |
| 1000 | repeat | 899,602 → 899,602 | 8,993,590 → 8,993,590 | 899,241/899,241 |
| 1000 | single-file | 899,602 → 899,602 | 8,993,590 → 8,993,590 | 899,241/899,241 |
| 1000 | single-nested-file | 899,602 → 899,602 | 8,993,590 → 8,993,590 | 899,241/899,241 |

| Interrupted rollback (15 materials) | Baseline individual times (s) | Final individual times (s) | Baseline → final calls |
| --- | ---: | ---: | ---: |
| loopback | 4.851, 3.735, 3.789 | 3.797, 3.887, 3.857 | 1400 → 1150 |

Every paired sample (84 out of 84) has identical baseline/final affected paths and SHA-256 sets, classification, canonical checksums, final audit record and both content and control transfer vectors. The three rollback byte vectors also match. Recovery remained serial and its median elapsed time changed from 3.789 to 3.857 s (+1.8%), with 250 fewer calls. All completed recovery inventory checks passed. The single-observation 20 ms CSS sensitivity case improved from 185.398 to 122.267 s, a 34.1% reduction at very similar realized median metadata RTTs (27.817 and 27.790 ms). Both one-file scaling scenarios improved at 100 and 1,000 materials under the nominal 6 ms profile. Those scaling and CSS experiments have one observation per variant, so their differences have no estimated sampling variability.

### Controlled targets and remaining production evidence

| Current-size workload | Target (s) | Slowest final observation (s) | Profile |
| --- | ---: | ---: | --- |
| Repeat | 120 | 6.511 | wan-6ms |
| Root-level single file | 120 | 102.173 | wan-160ms |
| Nested single file | 120 | 106.529 | wan-160ms |
| Bilingual guide update | 300 | 32.737 | wan-6ms |
| Largest bilingual guide update | 300 | 93.570 | wan-6ms |
| Bilingual guide addition | 300 | 26.405 | wan-6ms |
| CSS | 600 | 122.267 | wan-20ms |

All measured final scenarios remain within their controlled target budgets. The representative 110 and 160 ms profiles were specifically applied to the root and nested single-file workload. Repeat was measured with loopback and nominal 6 ms delay; the guide and CSS targets also require separate real hosting observations. The high-delay nested median improvement of 15.019 s is established under the isolated workload. A production job has additional and variable costs, and the historical single production observation was 145 s. The remaining production target therefore requires a separately approved deployment and independent audit under the existing protected workflow. Subtracting local savings directly from the 145 s historical job is only an illustrative arithmetic estimate and would not establish target achievement or attribute runner/hosting variability.

### Raw measurement evidence and reproduction

The results, per-operation timing intervals, independent file/protocol observations, lifecycle logs, input archive and authenticated API metadata are retained locally under `build/issue-153-benchmark.egA3n2/`. Each complete result has `worker_complete: true`, host-verified `complete: true`, an inspected immutable container image and a read-only source snapshot with the recorded code hashes. The one failed startup report is retained with zero measurements. The paired matrix ran with benchmark image ID `sha256:69c8bb2a751d8b36d636c9ee444f4c2c14f051571f8dbe3b0120864611bb0bf4`, based on `ghcr.io/zhunkoff/world-illustrated-build-env@sha256:4232074a4a1c6cdd2b9373ed898981429e41d6e7072471c6a7dd10cf25b772a9`. The source run ID is `52458592465`. Its artifact metadata SHA-256 is `81241b048a3c6239c27592a732b034f1a4316064690d90aa3c71b91fd7741e73`, and workflow-run metadata SHA-256 is `fea0af9ee82034da9f32c5c35198e2dcd5778c77775b9adc3245ba75b450d2da`.

| Result | Samples | Host verification | SHA-256 |
| --- | ---: | --- | --- |
| `baseline/loopback.json` | 57 | complete | `1516e578dd55b662991895f84bfd25a58aa11aaf671c8cd7ae5ab84e3b676b9a` |
| `baseline/wan-6ms.json` | 14 | complete | `7ba212353142bc8459f243e04adc0ffe63fdcbacb6dc3dadd23169925c414672` |
| `baseline/wan-6ms-scale.json` | 4 | complete | `99fbc616fc486edf6aae18749dc637d31889a9b227a9c42eccb7bbcb63483a45` |
| `baseline/wan-20ms.json` | 1 | complete | `4486f35b3715340e912221455b43e66cf26a855c7505db283268e84ac9b4fd76` |
| `baseline/wan-110ms.json` | 4 | complete | `80afff47e08e445a2f15f23ac621ff77e2fd4d594f14f847a8e0d74f4c86e821` |
| `baseline/wan-160ms.json` | 4 | complete | `0bcde3dcab4f057e0fa7a0d69235bdaa1bf3923545046f3a67c6dd83c2a1dbe6` |
| `optimized/loopback.json` | 57 | complete | `3791c8d06f07f338a29749125b6dd796c5888e9dcf8e5513dc5a9d74f88773ac` |
| `optimized/wan-6ms.json` | 14 | complete | `72ad6140cff40420ee86044bc1953a15d5825a56a41589955cb9e36c82ff3c95` |
| `optimized/wan-6ms-scale.json` | 4 | complete | `655256e2f93ab4adf6c0a1601b7b168b5297c318d46eb3be4bde8bf25106d253` |
| `optimized/wan-20ms.json` | 1 | complete | `65dbf44ee9c69b4d78ca8b88189e2661562b63a6d21ab9a8f42b30b8527023c7` |
| `optimized/wan-110ms.json` | 4 | complete | `fa03f45d9bddf30b3698ac82bc55fecbae7908c65e0975b392b0ed5e01d65193` |
| `optimized/wan-160ms.json` | 4 | complete | `9eafa64ce8a1da923586fdc60ec565c52ca88f1ba340c0979b7a59d2f6989119` |
| `directory-only/wan-160ms.json` | 2 | complete | `5602ac10db9252c4b2e77159c566beb42546cfee80ba872c40d2dd49e8719b05` |
| `baseline/smoke.json` | 2 | complete | `22d4f9e763e7c309682cfd19c0b4e96c85fecbb04df4e566d936b5926a834454` |
| `optimized/smoke.json` | 7 | complete | `57bbb7f86177877a95ebbec97faeda7ead2ae0d6b26d4e4a96fbcbe136d2b498` |
| `baseline/wan-160ms-startup-failed.json` | 0 | incomplete | `b56a3d3099bb5b08f8cb5232152886b1d37c745d95d1ce5c9c0dca780140ff55` |

| Source variant | `deploy_site.py` SHA-256 | `benchmark_deployment.py` SHA-256 |
| --- | --- | --- |
| baseline | `d7de275ddd0ca71860bf7d19d42c88d0192a8ced5035fdf49ffc8acd6fc58e69` | `8575693cdfdc44c6b680fdb12ffb7613150464a01c84336d2201e606a803534a` |
| directory-only | `7b91926af111b627646f507d0e61f0a82d9abb2a60aa2a2e3af7ebc1be8a0161` | `8575693cdfdc44c6b680fdb12ffb7613150464a01c84336d2201e606a803534a` |
| optimized | `d9edae76d631bba9f8b2d7fa799a2c89e5e98a09b4a97201c212a79f7aded123` | `50c08aac10b81e28f3a365e6544aa020416751e2915f410dde4e7768a8a089d0` |

The retained `baseline-source`, `directory-source` and `optimized-source` directories contain the exact code snapshots used for the paired matrix. The baseline uses the unchanged deployment code with the extended fixture and network profiles. The launcher source SHA-256 for all three variants is `f27a13181287692ffcb11c64adc4602639ac7147b0167476469d130ec49ae82a`; the deployment-integrity, GitHub transport and stylesheet sources retain their original identities. The included `run-optimized.sh` reproduces the directory-only and final matrix. To rerun both complete variants using a new result directory and the retained authenticated inputs:

```bash
evidence_dir="$PWD/build/issue-153-benchmark.egA3n2"
result_dir=$(mktemp -d "$PWD/build/issue-153-replay.XXXXXX")
benchmark() {
  local variant=$1 result=$2
  shift 2
  python3 -B "$evidence_dir/$variant-source/scripts/run_deployment_benchmark.py" \
    --artifact "$evidence_dir/inputs/source.zip" \
    --artifact-metadata "$evidence_dir/inputs/artifact.json" \
    --run-metadata "$evidence_dir/inputs/run.json" \
    --commit 7ce8f0b6039ed6f6ad48d084600f7d2736f28d95 \
    --output "$result_dir/$variant-$result.json" "$@"
}
run_matrix() {
  local variant=$1
  benchmark "$variant" wan-160ms --profile wan-160ms --repeats 2 --sizes 15 \
    --scenarios single-file single-nested-file
  benchmark "$variant" wan-110ms --profile wan-110ms --repeats 2 --sizes 15 \
    --scenarios single-file single-nested-file
  benchmark "$variant" loopback --repeats 3
  benchmark "$variant" wan-6ms --profile wan-6ms --repeats 2 --sizes 15 \
    --scenarios repeat single-file single-nested-file guide-update guide-update-large guide-add css
  benchmark "$variant" wan-6ms-scale --profile wan-6ms --repeats 1 --sizes 100 1000 \
    --scenarios single-file single-nested-file
  benchmark "$variant" wan-20ms --profile wan-20ms --repeats 1 --sizes 15 --scenarios css
}
run_matrix baseline
benchmark directory wan-160ms --profile wan-160ms --repeats 2 --sizes 15 --scenarios single-nested-file
run_matrix optimized
```

The local input derives from the GitHub [artifact 18119740514](https://github.com/zhunkoff/world-illustrated/actions/runs/52458592465) and its authenticated metadata retrieved with `gh api`. The raw JSON reports contain the inspected container IDs, host and worker run IDs, source hashes and individual observations. The local `summarize.py` recomputes the comparison tables from complete reports; `evidence-manifest.py` computes the evidence hashes.

### Regression and CI-equivalent verification

The new tests exercise the canonical fast path and exact request counts, missing/dangling/conflicting ancestor handling, substitution during directory and file checks, distinct shared-root SFTP channels, optional channel refusal and transport failure, admission and draining after a worker failure, staging cleanup and retry, publication and restoration with the optimized verification boundaries, authenticated nested fixture payloads, and rejection of forged channel intervals, open modes and session counts. The separate real OpenSSH security smoke test also passed for existing, missing and substituted paths through primary and secondary channels. The production integrity, release identity, CSS retention, transaction and recovery logic remained covered by the existing tests and the paired benchmark.

The local CI-equivalent run used the locked reference `linux/amd64` build image and the existing deployment runtime build recipe. The full `just build check reproducibility` command passed all 250 unit tests (50.539 s), validated 15 guides in both languages and passed all five reproducibility comparisons. The independent clean build and independent preview build had zero unexpected differences across 128 paths; the CSS change, material change and base-path override had exactly the expected differences. A separate inventory comparison authenticated the production [CI site artifact 18125361455](https://github.com/zhunkoff/world-illustrated/actions/runs/52472959625) and confirmed SHA-256 equality for all 128 generated output files. The artifact-digest command also passed using the current base commit as the local test's source identity; no application content was changed by this implementation.

The deployment runtime image was built, packaged by immutable ID, loaded and independently verified through `scripts/deployment-runtime.sh`; the wrapper's recovery-metrics smoke test passed. The network-isolated, read-only runtime test suite passed all 135 tests (13.485 s). Its immutable image ID was `sha256:7093ab897c392470c1a5da8d8db7fee5ac263700b9e026c65bfa9ac33c6101a8`, and the tested runtime archive SHA-256 was `317fd2c8e2d9be4f5dd578baec6d183bb1ea58db8d16c8c3b262cff040384ca4`. Neither test log contained a Python traceback. The local validation and runtime packaging logs, generated site inventory and runtime identity are retained under `build/issue-153-benchmark.egA3n2/ci/`. These are local workflow-equivalent checks on the implementation working tree; a GitHub CI run on a committed revision is a later delivery step.

### Additional private staging experiment

Since the historical production nested-file job exceeded its target by 25 s, private-stage parallelism was evaluated separately. The isolated experiment used the final implementation's existing authenticated SSH transport and channels, the nominal 160 ms profile and a calibrated median `lstat` RTT of 169.938 ms. Each trial staged the exact 4,216 B nested fixture payload and a 14,711 B commit-bound manifest, then staged the two empty files used for the atomic overwrite probe and performed the probe rename. The concurrent variant used two distinct SFTP client channels for each pair and drained both workers before the next stage. All files were created exclusively, chmodded and read back with SHA-256 verification; an independent local inventory confirmed payloads, permissions, the probe result and complete removal of the temporary directory. The experiment contained no live publication, release-record or transaction-marker mutation. The timed interval includes the staged-file operations, the atomic probe rename and worker setup, with common already-open channels and private-directory creation/cleanup outside it. Serial and concurrent trials alternate order.

| Private staging variant | Individual times (s) | Median (s) | Median summed SFTP (s) | Median SFTP union (s) | Calls |
| --- | ---: | ---: | ---: | ---: | ---: |
| Serial | 13.262, 13.205, 13.163 | 13.205 | 13.185 | 13.185 | 77 |
| Two channels | 13.225, 13.175, 13.137 | 13.175 | 24.443 | 13.167 | 77 |

All six samples passed and their operation and byte vectors are equal. The median wall difference is 0.030 s (0.23%), with substantially increased summed client durations during overlap. The result provides no substantial measured saving for this small staging workload. Private-file upload/read-back remains serial in the selected implementation, avoiding the additional concurrent-write admission, ownership and interrupted-stage cleanup complexity. The experiment is retained in `staging-evaluation.py` and `optimized/staging-evaluation.log` under the evidence directory (log SHA-256 `89b473ed96e0a3ccbb150258b8cb9044252c6078570b85be93f59585155712c6`).

The original implementation produced controlled benchmark, regression and local CI-equivalent evidence for [Issue #153](https://github.com/zhunkoff/world-illustrated/issues/153). The subsequent review required corrections before this evidence could support acceptance. The real production nested-file and repeat-publication observations remain pending, as do the applicable outstanding production targets in [Issue #149](https://github.com/zhunkoff/world-illustrated/issues/149) and [Issue #120](https://github.com/zhunkoff/world-illustrated/issues/120). This implementation session did not execute a production deployment or modify the issue states.

## Issue #153 review corrections and repeated benchmark

This section records the first review correction and its matched observations. The subsequent review reproduced three additional gaps in host-side validation. The saved observations remain historical measurements; the further validation corrections and their repeated results are documented in the next section.

### Corrected implementation and evidence requirements

The directory fast path retains the full lexical/canonical identity and real-directory type checks. It additionally performs a separate, fresh immediate-parent check before the nested file `lstat`, as in the original implementation. If that lookup reports an absent file and its parent was present, it checks the parent again before returning absence. This rejects the reproduced substitution after a completed directory walk and substitution during a missing-file lookup. Missing ancestor handling, the pre-open and post-read checks, validation before mutations, serial staging, and recovery are preserved. No directory result is cached.

The benchmark now associates instrumented SFTP timings and native observations with the same individual channel, matches each call one-to-one, independently requires serial execution on each channel, and checks primary mutations against peer-channel operations in both timing representations. The reconciled aggregates and open modes remain independently checked. Native read and missing-file observations in verification phases carry the channel, actual call interval, verification pass and path; successful reads carry their payload SHA-256 and length. These are reconciled against the verified downloads and absence evidence. Ordered verification spans bind public HTTP checks to the penultimate pass and checked final SFTP evidence to the last pass. This rejects both a fabricated overlapping sequence of primary writes and a consistent timestamp relocation of final SFTP verification before HTTPS.

The host independently authenticates the input archive and both GitHub metadata documents and reconstructs the complete source manifest. Artifact ID, workflow run ID, source manifest and metadata digests must match the worker's provenance. For each profile, the shared harness now performs calibration before the measured scenarios and after their completion. Each calibration retains all 20 individual metadata RTTs, the calculated minimum/median/maximum, a verified 1 MiB probe with independent wire bytes in both directions, payload SHA-256, transfer durations and before/after queue observations. The host checks both calibrations and recomputes their statistics. This makes the calibration evidence mandatory and permits inspection of drift over each run.

New regression tests reproduce both directory races, invalid measured channel overlap, swapped verification timing, forged source identity, malformed or missing calibration and misattributed native verification evidence. The production CLI test explicitly verifies that only publication enables the parallel-read connection policy. The protected lifecycle regression injects a peer read failure after public HTTPS verification and checks that the transaction marker remains, success is withheld, the owned lock is released and a serial resume completes safely. The full targeted, network-isolated test suite passed 208 tests before the repeated matrix began.

### Repeated measurement design

The new comparison uses the same hardened benchmark harness for every source snapshot, the same authenticated input ZIP (`18119740514`, source SHA `7ce8f0b6039ed6f6ad48d084600f7d2736f28d95`) and the same exact 496-byte nested-file edit. The baseline uses the unchanged deployment code at `f158cdbe8cdf04f690bc4b64b4d8244be634b4a0`; the directory-only intermediate uses the corrected directory implementation with a single SFTP channel; the final implementation uses three channels where supported. The paired matrix retains the original 84 scenarios and repetitions per variant and adds two repeat-publication observations at each of the 110 and 160 ms profiles, for 88 samples per implementation. The directory-only intermediate repeats the nested-file scenario twice at nominal 160 ms. The full paired measurements run sequentially in isolated OpenSSH containers. The local active interval includes the shared timing instrumentation and interval aggregation; archive authentication, calibration, evidence reconciliation and the independent final inventory audit run outside it. The historical pre-review measurements used a different evidence harness and calibration schedule, so differences from those observations are descriptive rather than an isolated estimate of the effect of the race fix.

The preliminary unshaped functional checks passed on both variants. The new harness reproduced all three original counts (463 repeat, 562 root file, 642 nested file); the corrected implementation measured 464, 563 and 606 respectively, with unchanged content and control bytes. The separate current-size smoke also passed addition, deletion, CSS publication and interrupted-publication recovery. These functional checks are distinct from the paired timing matrix.

The host validator was also exercised against in-memory copies of that real OpenSSH smoke report. It rejected four primary writes with overlapping instrumented intervals after both measured timing views and summaries were changed together. It rejected a consistent relocation of the final SFTP and public HTTPS intervals, including all per-channel and native-evidence timestamps. It rejected changed source artifact/run/manifest identity, missing trailing calibration and an invalid calibration observation count. The original smoke report still passed. No saved result was modified during these checks.

The corrected serial directory-only intermediate reproduced 600 calls, a reduction of 42 compared with the original 642 (`lstat` −31, `normalize` −11). This retains the fresh checks that the original pre-review optimization omitted. At nominal 160 ms, its individual active times were 114.692 and 114.592 s, compared with the fresh baseline's 124.709 and 124.849 s. The median reduction is 10.137 s. Calibration medians before/after were 174.688/174.739 ms for the baseline and 170.173/169.299 ms for the intermediate; the difference in realized RTT contributes to the elapsed comparison. The exact call count and unchanged payload vectors independently establish that directory consolidation still removes redundant work.

At nominal 160 ms the corrected parallel implementation completed the nested-file workload in 107.512 and 107.105 s, a median of 107.309 s. The observed median elapsed reduction relative to the fresh original baseline was 17.470 s (14.0%); the difference from directory consolidation alone was 7.333 s. The final count was 606 client operations, including the six additional channel-home/document-root checks. The median SFTP elapsed union fell from 108.761 s in the single-channel corrected variant to 100.546 s in the parallel variant, compared with a final summed duration of 137.356 s. Median SSH setup increased from 3.799 to 4.801 s. Final bracketing RTT medians were 168.961 and 164.047 ms, and the two actual nested staging `lstat` medians were 169.574 and 169.893 ms. The original staging `lstat` medians were 173.604 and 174.544 ms. These realized latency differences matter when attributing elapsed savings; the recorded overlap and operation counts demonstrate the work reduction independently of this variation. The high-delay repeat median was 89.973 s (original 91.377 s), and the root-file median was 100.368 s (original 110.695 s). Their final counts were 464 and 563, respectively, one call above their corresponding original counts. All six final controlled observations were under 120 s.

At nominal 110 ms the corrected nested-file samples measured 75.103 and 75.325 s, compared with the rematched baseline's 87.597 and 86.978 s. The median decreased from 87.287 to 75.214 s (13.8%). The corrected repeat and root-file medians were 63.245 and 70.727 s, compared with 64.363 and 77.461 s respectively. The operation vectors matched those measured at nominal 160 ms. Before/after median calibration RTTs were 123.648/122.664 ms for the baseline and 118.648/117.772 ms for the corrected implementation. Both high-delay series reproduce the controlled repeat and single-file target budgets, including the additional pre-stat and absence checks. The original production nested-file job took 145 s; local elapsed improvements alone cannot establish the remaining production target.

### Corrected high-delay repeat and single-file results

| Profile | Path | Baseline individual times (s) | Directory-only individual times (s) | Final individual times (s) | Baseline median (s) | Final median (s) | Change (%) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| wan-110ms | repeat | 64.577, 64.150 | — | 63.142, 63.348 | 64.363 | 63.245 | -1.7% |
| wan-110ms | single-file | 77.477, 77.445 | — | 70.773, 70.680 | 77.461 | 70.727 | -8.7% |
| wan-110ms | single-nested-file | 87.597, 86.978 | — | 75.103, 75.325 | 87.287 | 75.214 | -13.8% |
| wan-160ms | repeat | 91.087, 91.667 | — | 90.194, 89.751 | 91.377 | 89.973 | -1.5% |
| wan-160ms | single-file | 110.698, 110.692 | — | 100.187, 100.550 | 110.695 | 100.368 | -9.3% |
| wan-160ms | single-nested-file | 124.709, 124.849 | 114.692, 114.592 | 107.512, 107.105 | 124.779 | 107.309 | -14.0% |

### Calibration and setup

| Profile | Variant | Calibration | Median lstat (ms) | Min–max (ms) | 1 MiB upload (s / Mbit/s) | 1 MiB download (s / Mbit/s) |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| loopback | baseline | before | 0.163 | 0.130–0.228 | 0.961 / 8.728 | 0.254 / 33.034 |
| loopback | baseline | after | 0.146 | 0.083–0.224 | 0.938 / 8.943 | 0.245 / 34.176 |
| loopback | optimized | before | 0.141 | 0.132–0.195 | 0.933 / 8.989 | 0.245 / 34.211 |
| loopback | optimized | after | 0.122 | 0.089–0.214 | 0.931 / 9.015 | 0.246 / 34.050 |
| wan-6ms | baseline | before | 9.529 | 8.429–10.382 | 1.749 / 4.795 | 1.712 / 4.901 |
| wan-6ms | baseline | after | 9.835 | 8.590–10.484 | 1.770 / 4.740 | 1.722 / 4.872 |
| wan-6ms | optimized | before | 9.527 | 7.961–18.940 | 1.697 / 4.944 | 1.710 / 4.905 |
| wan-6ms | optimized | after | 10.408 | 8.798–11.233 | 1.733 / 4.841 | 1.748 / 4.800 |
| wan-6ms-scale | baseline | before | 10.017 | 7.869–10.358 | 1.701 / 4.931 | 1.703 / 4.925 |
| wan-6ms-scale | baseline | after | 9.852 | 8.628–10.754 | 1.709 / 4.910 | 1.744 / 4.810 |
| wan-6ms-scale | optimized | before | 9.530 | 7.603–10.234 | 1.698 / 4.940 | 1.709 / 4.908 |
| wan-6ms-scale | optimized | after | 9.889 | 7.980–11.149 | 1.769 / 4.742 | 1.818 / 4.615 |
| wan-20ms | baseline | before | 25.680 | 24.184–28.091 | 3.074 / 2.729 | 4.173 / 2.010 |
| wan-20ms | baseline | after | 25.596 | 23.998–27.538 | 3.012 / 2.785 | 4.139 / 2.027 |
| wan-20ms | optimized | before | 26.529 | 23.086–29.541 | 3.083 / 2.721 | 4.261 / 1.969 |
| wan-20ms | optimized | after | 25.616 | 23.823–28.738 | 3.022 / 2.775 | 4.181 / 2.006 |
| wan-110ms | baseline | before | 123.648 | 116.846–130.201 | 9.176 / 0.914 | 16.870 / 0.497 |
| wan-110ms | baseline | after | 122.664 | 117.694–128.061 | 9.172 / 0.915 | 16.917 / 0.496 |
| wan-110ms | optimized | before | 118.648 | 115.091–121.082 | 8.825 / 0.951 | 16.243 / 0.516 |
| wan-110ms | optimized | after | 117.772 | 115.177–152.160 | 8.636 / 0.971 | 16.124 / 0.520 |
| wan-160ms | baseline | before | 174.688 | 164.439–182.388 | 12.507 / 0.671 | 23.096 / 0.363 |
| wan-160ms | baseline | after | 174.739 | 168.670–182.379 | 12.595 / 0.666 | 24.004 / 0.349 |
| wan-160ms | directory-only | before | 170.173 | 166.973–173.579 | 12.166 / 0.690 | 23.250 / 0.361 |
| wan-160ms | directory-only | after | 169.299 | 166.299–172.235 | 12.123 / 0.692 | 23.272 / 0.360 |
| wan-160ms | optimized | before | 168.961 | 164.595–176.880 | 12.184 / 0.688 | 23.369 / 0.359 |
| wan-160ms | optimized | after | 164.047 | 162.038–168.455 | 12.019 / 0.698 | 23.198 / 0.362 |

The nested-file phase counts below include both commands. Each cell gives total client calls (lstat/normalize), median summed SFTP seconds and median elapsed SFTP seconds. Phase medians are calculated independently across individual samples.

| Profile | Phase | Baseline calls / sum / elapsed | Directory-only calls / sum / elapsed | Final calls / sum / elapsed |
| --- | --- | ---: | ---: | ---: |
| wan-110ms | other | 54 (23/17) / 6.930 / 6.930 | — | 60 (25/21) / 7.494 / 7.494 |
| wan-110ms | preparation_backup | 140 (67/47) / 18.102 / 18.102 | — | 125 (56/43) / 20.829 / 14.386 |
| wan-110ms | staging_publish | 304 (140/95) / 38.740 / 38.740 | — | 289 (129/91) / 40.837 / 34.452 |
| wan-110ms | verification | 96 (45/33) / 12.613 / 12.613 | — | 84 (36/30) / 20.708 / 7.802 |
| wan-110ms | finalization | 48 (24/14) / 6.487 / 6.487 | — | 48 (24/14) / 6.149 / 6.149 |
| wan-160ms | other | 54 (23/17) / 9.932 / 9.932 | 54 (23/17) / 9.700 / 9.700 | 60 (25/21) / 10.691 / 10.691 |
| wan-160ms | preparation_backup | 140 (67/47) / 25.994 / 25.994 | 125 (56/43) / 22.815 / 22.815 | 125 (56/43) / 29.758 / 20.567 |
| wan-160ms | staging_publish | 304 (140/95) / 55.608 / 55.608 | 289 (129/91) / 51.569 / 51.569 | 289 (129/91) / 58.543 / 49.316 |
| wan-160ms | verification | 96 (45/33) / 18.178 / 18.178 | 84 (36/30) / 15.626 / 15.626 | 84 (36/30) / 29.545 / 11.154 |
| wan-160ms | finalization | 48 (24/14) / 9.227 / 9.227 | 48 (24/14) / 9.052 / 9.052 | 48 (24/14) / 8.818 / 8.818 |

Median exclusive phase wall times for the nested-file workload (seconds). Other includes work outside the explicit phases of each command, including SSH setup; the separately timed local handoff is listed below.

| Profile | Phase | Baseline | Directory-only | Final |
| --- | --- | ---: | ---: | ---: |
| wan-110ms | other | 9.842 | — | 10.959 |
| wan-110ms | preparation_backup | 18.358 | — | 14.662 |
| wan-110ms | staging_publish | 38.861 | — | 34.565 |
| wan-110ms | verification | 13.690 | — | 8.829 |
| wan-110ms | finalization | 6.532 | — | 6.196 |
| wan-160ms | other | 13.836 | 13.555 | 15.535 |
| wan-160ms | preparation_backup | 26.260 | 23.154 | 20.860 |
| wan-160ms | staging_publish | 55.739 | 51.711 | 49.444 |
| wan-160ms | verification | 19.664 | 17.112 | 12.594 |
| wan-160ms | finalization | 9.274 | 9.103 | 8.869 |

Per-phase operation counts for the 160 ms nested scenario are shown as baseline → directory-only → final. The two samples in each variant have the same counts.

| Operation | Other | Preparation and backup | Staging and publication | Verification | Finalization |
| --- | ---: | ---: | ---: | ---: | ---: |
| `chmod` | 1 → 1 → 1 | 1 → 1 → 1 | 5 → 5 → 5 | 0 → 0 → 0 | 0 → 0 → 0 |
| `close` | 4 → 4 → 4 | 8 → 8 → 8 | 19 → 19 → 19 | 6 → 6 → 6 | 3 → 3 → 3 |
| `lstat` | 23 → 23 → 25 | 67 → 56 → 56 | 140 → 129 → 129 | 45 → 36 → 36 | 24 → 24 → 24 |
| `mkdir` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `normalize` | 17 → 17 → 21 | 47 → 43 → 43 | 95 → 91 → 91 | 33 → 30 → 30 | 14 → 14 → 14 |
| `open` | 4 → 4 → 4 | 8 → 8 → 8 | 19 → 19 → 19 | 6 → 6 → 6 | 3 → 3 → 3 |
| `posix_rename` | 0 → 0 → 0 | 0 → 0 → 0 | 3 → 3 → 3 | 0 → 0 → 0 | 0 → 0 → 0 |
| `read` | 3 → 3 → 3 | 7 → 7 → 7 | 14 → 14 → 14 | 6 → 6 → 6 | 3 → 3 → 3 |
| `remove` | 1 → 1 → 1 | 1 → 1 → 1 | 1 → 1 → 1 | 0 → 0 → 0 | 1 → 1 → 1 |
| `rename` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `rmdir` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `write` | 1 → 1 → 1 | 1 → 1 → 1 | 5 → 5 → 5 | 0 → 0 → 0 | 0 → 0 → 0 |

| Profile | Variant | SSH connections (count / median s) | SFTP session opens (count / median s) | Local artifact handoff, median s | Public HTTP union, median s |
| --- | --- | ---: | ---: | ---: | ---: |
| wan-110ms | baseline | 2 / 2.113 | 2 / 0.762 | 0.004 | 0.987 |
| wan-110ms | optimized | 2 / 1.976 | 4 / 1.450 | 0.004 | 0.953 |
| wan-160ms | baseline | 2 / 2.798 | 2 / 1.064 | 0.006 | 1.386 |
| wan-160ms | directory-only | 2 / 2.738 | 2 / 1.061 | 0.009 | 1.386 |
| wan-160ms | optimized | 2 / 2.729 | 4 / 2.072 | 0.007 | 1.361 |

Repeat, nested and root operation counts and transferred bytes in the WAN scenarios (15 materials). The per-variant observations agree across the two profiles and both repetitions.

| Variant | Path | Total | lstat | normalize | open/close | read/write | mkdir/rmdir | chmod | posix_rename/rename/remove | Content up/down (B) | Control up/down (B) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| baseline | repeat | 463 | 214 | 138 | 32/32 | 26/6 | 1/1 | 6 | 2/1/4 | 0 / 16,275 | 15,072 / 148,290 |
| baseline | single-file | 562 | 259 | 166 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 89 / 16,846 | 15,072 / 148,290 |
| baseline | single-nested-file | 642 | 299 | 206 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 4,216 / 43,803 | 15,072 / 148,290 |
| directory-only | single-nested-file | 600 | 268 | 195 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 4,216 / 43,803 | 15,072 / 148,290 |
| optimized | repeat | 464 | 211 | 142 | 32/32 | 26/6 | 1/1 | 6 | 2/1/4 | 0 / 16,275 | 15,072 / 148,290 |
| optimized | single-file | 563 | 256 | 170 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 89 / 16,846 | 15,072 / 148,290 |
| optimized | single-nested-file | 606 | 270 | 199 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 4,216 / 43,803 | 15,072 / 148,290 |

### Repeated matched scenario matrix and scaling

The entries list every individual measured active interval. The operation and content-transfer counts are invariant within each set of repetitions. Recovery integrity is verified separately in the interrupted scenario.

| Profile | Materials | Scenario | Baseline times (s) | Final times (s) | Median change | Baseline → final calls | Content up/down (B), baseline → final |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| loopback | 15 | repeat | 0.612, 0.605, 0.596 | 0.633, 0.665, 0.676 | +10.0% | 463 → 464 | 0 / 16,275 (both) |
| loopback | 15 | single-file | 0.622, 0.616, 0.661 | 0.689, 0.692, 0.676 | +10.8% | 562 → 563 | 89 / 16,846 (both) |
| loopback | 15 | single-nested-file | 0.676, 0.690, 0.684 | 0.697, 0.708, 0.666 | +1.8% | 642 → 606 | 4,216 / 43,803 (both) |
| loopback | 15 | guide-update | 4.615, 4.540, 4.576 | 4.224, 4.263, 4.300 | -6.8% | 1655 → 1456 | 1,321,423 / 9,265,340 (both) |
| loopback | 15 | interrupted | 3.298, 3.281, 3.182 | 3.151, 3.116, 3.082 | -5.0% | 1014 → 915 | 1,321,423 / 5,389,697 (both) |
| loopback | 15 | guide-update-large | 18.365, 18.251, 18.264 | 17.182, 17.463, 16.939 | -5.9% | 1655 → 1456 | 5,954,805 / 41,699,014 (both) |
| loopback | 15 | guide-add | 3.121, 3.105, 3.142 | 3.015, 2.998, 4.116 | -3.4% | 1646 → 1615 | 1,350,460 / 4,178,095 (both) |
| loopback | 16 | guide-delete | 2.406, 2.371, 3.509 | 2.348, 2.342, 3.376 | -2.4% | 1676 → 1495 | 27,610 / 5,500,945 (both) |
| loopback | 15 | css | 2.209, 3.231, 2.198 | 2.117, 2.246, 2.311 | +1.7% | 5936 → 4920 | 267,929 / 1,885,184 (both) |
| loopback | 100 | repeat | 1.898, 1.897, 1.863 | 1.988, 2.061, 2.188 | +8.6% | 463 → 464 | 0 / 16,275 (both) |
| loopback | 100 | single-file | 1.927, 1.922, 1.945 | 2.129, 2.523, 2.070 | +10.5% | 562 → 563 | 89 / 16,846 (both) |
| loopback | 100 | single-nested-file | 1.930, 1.932, 1.935 | 2.070, 1.963, 1.917 | +1.6% | 642 → 606 | 4,216 / 43,803 (both) |
| loopback | 100 | guide-update | 5.874, 5.846, 5.895 | 5.813, 5.905, 7.002 | +0.5% | 1655 → 1456 | 1,321,423 / 9,265,340 (both) |
| loopback | 100 | guide-update-large | 19.726, 19.493, 20.583 | 19.078, 18.711, 18.825 | -4.6% | 1655 → 1456 | 5,954,805 / 41,699,014 (both) |
| loopback | 1000 | repeat | 25.392, 18.213, 24.002 | 27.022, 19.878, 17.581 | -17.2% | 463 → 464 | 0 / 16,275 (both) |
| loopback | 1000 | single-file | 20.648, 20.790, 20.613 | 19.482, 19.631, 20.615 | -4.9% | 562 → 563 | 89 / 16,846 (both) |
| loopback | 1000 | single-nested-file | 22.100, 22.978, 23.216 | 20.555, 21.833, 22.499 | -5.0% | 642 → 606 | 4,216 / 43,803 (both) |
| loopback | 1000 | guide-update | 25.840, 25.760, 23.796 | 32.723, 26.464, 23.744 | +2.7% | 1655 → 1456 | 1,321,423 / 9,265,340 (both) |
| loopback | 1000 | guide-update-large | 39.401, 40.211, 37.564 | 38.191, 46.106, 40.668 | +3.2% | 1655 → 1456 | 5,954,805 / 41,699,014 (both) |
| wan-6ms | 15 | repeat | 6.124, 6.109 | 6.205, 5.953 | -0.6% | 463 → 464 | 0 / 16,275 (both) |
| wan-6ms | 15 | single-file | 7.456, 7.168 | 6.587, 6.802 | -8.4% | 562 → 563 | 89 / 16,846 (both) |
| wan-6ms | 15 | single-nested-file | 8.191, 8.515 | 7.096, 6.934 | -16.0% | 642 → 606 | 4,216 / 43,803 (both) |
| wan-6ms | 15 | guide-update | 37.502, 37.405 | 30.745, 31.032 | -17.5% | 1655 → 1456 | 1,321,423 / 9,265,340 (both) |
| wan-6ms | 15 | guide-update-large | 99.801, 99.894 | 88.547, 89.240 | -11.0% | 1655 → 1456 | 5,954,805 / 41,699,014 (both) |
| wan-6ms | 15 | guide-add | 27.849, 27.878 | 24.854, 24.969 | -10.6% | 1646 → 1615 | 1,350,460 / 4,178,095 (both) |
| wan-6ms | 15 | css | 67.294, 66.464 | 48.285, 47.329 | -28.5% | 5936 → 4920 | 267,929 / 1,885,184 (both) |
| wan-6ms-scale | 100 | single-file | 10.004 | 9.294 | -7.1% | 562 → 563 | 89 / 16,846 (both) |
| wan-6ms-scale | 100 | single-nested-file | 10.842 | 9.562 | -11.8% | 642 → 606 | 4,216 / 43,803 (both) |
| wan-6ms-scale | 1000 | single-file | 44.351 | 41.614 | -6.2% | 562 → 563 | 89 / 16,846 (both) |
| wan-6ms-scale | 1000 | single-nested-file | 44.080 | 41.358 | -6.2% | 642 → 606 | 4,216 / 43,803 (both) |
| wan-20ms | 15 | css | 170.455 | 124.141 | -27.2% | 5936 → 4920 | 267,929 / 1,885,184 (both) |

| Materials | Scenario | Baseline → final control upload (B) | Baseline → final control download (B) | Manifest before/after (B) |
| ---: | --- | ---: | ---: | ---: |
| 15 | repeat | 15,072 → 15,072 | 148,290 → 148,290 | 14,711/14,711 |
| 15 | single-file | 15,072 → 15,072 | 148,290 → 148,290 | 14,711/14,711 |
| 15 | single-nested-file | 15,072 → 15,072 | 148,290 → 148,290 | 14,711/14,711 |
| 100 | repeat | 91,402 → 91,402 | 911,590 → 911,590 | 91,041/91,041 |
| 100 | single-file | 91,402 → 91,402 | 911,590 → 911,590 | 91,041/91,041 |
| 100 | single-nested-file | 91,402 → 91,402 | 911,590 → 911,590 | 91,041/91,041 |
| 1000 | repeat | 899,602 → 899,602 | 8,993,590 → 8,993,590 | 899,241/899,241 |
| 1000 | single-file | 899,602 → 899,602 | 8,993,590 → 8,993,590 | 899,241/899,241 |
| 1000 | single-nested-file | 899,602 → 899,602 | 8,993,590 → 8,993,590 | 899,241/899,241 |

| Interrupted rollback (15 materials) | Baseline individual times (s) | Final individual times (s) | Baseline → final calls |
| --- | ---: | ---: | ---: |
| loopback | 3.824, 3.868, 3.825 | 3.704, 3.750, 3.771 | 1400 → 1240 |

The independent read-back check revalidated all 178 matrix observations against their original input, source snapshot and requested profile. All 88 baseline/final pairs have identical expected deltas, affected and canonical hashes, final release audit records, file counts and transferred content/control bytes; the rollback content/control counters also match. Together with the ten separate functional smoke observations, the repeated run retains 188 completed observations. The loopback and 6 ms results show that remote client calls and content transfer remain bounded by the changed working set across 15, 100 and 1,000 materials. Control traffic still scales with the manifest. The repeat and root-file changes each add one client call, while the nested-file change removes 36, and the guide update and CSS cases remove 199 and 1,016 respectively.

The local overhead is visible in the unshaped series. At 15 materials, median repeat and root publication increased by 0.060 and 0.067 s (10.0% and 10.8%); at 100 materials they increased by 0.164 and 0.202 s (8.6% and 10.5%). Median nested publication increased by 0.013 and 0.031 s at those sizes. The loopback CSS and the largest-collection guide-update medians also increased slightly, as shown above. The longer trials show substantial wall-time variation, and the lower-delay WAN runs show improvements despite the added checks. Nominal 6 ms CSS decreased from 66.879 to 47.807 s; nominal 20 ms CSS decreased from 170.455 to 124.141 s. The measured absolute loopback overhead is small relative to the existing budgets, but the result does not establish a universal latency improvement or a reliable tail percentile.

| Current-size workload | Slowest corrected controlled observation (s) | Existing budget (s) |
| --- | ---: | ---: |
| Repeat | 90.194 | 120 |
| Single root file | 100.550 | 120 |
| Single nested file | 107.512 | 120 |
| Guide update | 31.032 | 300 |
| Large guide update | 89.240 | 300 |
| Guide addition | 24.969 | 300 |
| CSS | 124.141 | 600 |

These maxima are for the workloads and network profiles actually exercised (15 materials); the high-delay profiles cover repeat and single-file publication. The local interval covers the deployment commands and their local artifact handoff. The protected production job also includes runner and artifact overhead, and the observed production network can differ from the calibrated local network. The repeated matrix therefore supports the controlled targets while leaving the production acceptance measurements open.

### Repeated benchmark evidence and reproduction

The second benchmark ran on December 29, 2026 in the same pinned `linux/amd64` benchmark environment (OpenSSH 10.0p2 Debian-7+deb13u4, Python 3.13.5, Paramiko 3.5.1, Linux 6.12.54-linuxkit, x86_64 on Docker Desktop). It used build image `ghcr.io/zhunkoff/world-illustrated-build-env@sha256:4232074a4a1c6cdd2b9373ed898981429e41d6e7072471c6a7dd10cf25b772a9`, benchmark image `sha256:69c8bb2a751d8b36d636c9ee444f4c2c14f051571f8dbe3b0120864611bb0bf4` and benchmark Dockerfile SHA-256 `e439bc49348e96eb5e9b84ca32f6eef1002afa6ada147e7f0e18d0fd70ed7220`. The source archive SHA-256 is `15ee682b2df93ce29930a657482ad79777230e6265c08181a5c942ef17e24582`; the reconstructed source manifest SHA-256 is `1001145c27f3efdaeef6d8b1f849bda32de473904d9261ffd6bcb89841b71635`. The artifact and run metadata hashes are `81241b048a3c6239c27592a732b034f1a4316064690d90aa3c71b91fd7741e73` and `fea0af9ee82034da9f32c5c35198e2dcd5778c77775b9adc3245ba75b450d2da` respectively.

The completed reports and exact frozen source snapshots are retained in `build/issue-153-review-fix.Ow9aSE/`.

| Result | Samples | Host verification | SHA-256 |
| --- | ---: | --- | --- |
| `baseline/loopback.json` | 57 | complete | `68830cc018999f3649ce312c6ff64cb6252a3c2b9fa7475366a9247f73a78209` |
| `baseline/wan-6ms.json` | 14 | complete | `46fab7655922a84d511ba0cf905b4a480ebcec6b71fa6785923c514cfbf6755f` |
| `baseline/wan-6ms-scale.json` | 4 | complete | `b354e5f892035ec5dff254c0bf226876cb157feb5e37a660cb7f050962e6fdd4` |
| `baseline/wan-20ms.json` | 1 | complete | `a0674d3965f58162472e8e4a94c7ca84e81bbfd310413ffd4fa56a89324690a5` |
| `baseline/wan-110ms.json` | 6 | complete | `6aa3f2fd11b4de3bfa80ee5581d3f7e5e3e4d0c311bf2e923ec8c92aefd39afe` |
| `baseline/wan-160ms.json` | 6 | complete | `9466708973f6d1e4dd59362ebba1bc47698145ae01d02998488802f9079949d5` |
| `optimized/loopback.json` | 57 | complete | `818b9981d175bd8707813063ae1004e25641c4cc27912055062e90220b337fb1` |
| `optimized/wan-6ms.json` | 14 | complete | `da4465d084a1aaba5a2461869e6b6ff3a76fc2facc71e6b6bae9b39227970895` |
| `optimized/wan-6ms-scale.json` | 4 | complete | `f01a78bb8bc762f6226d31065323fa32116146a71f84cab6599de0762494b0d7` |
| `optimized/wan-20ms.json` | 1 | complete | `78aa31e9ce43a4ccf77947e7fa6a950700f80176f5e0816d1165a13f2ccb9c11` |
| `optimized/wan-110ms.json` | 6 | complete | `93976cc444c1a8d1a32b45965764c4ccdd24ada219e7b2e954e0edd2a3e621ca` |
| `optimized/wan-160ms.json` | 6 | complete | `7bcd8160e5f4851d28da55d6e7b96dd7eda802618a640463b070e91d3db532e9` |
| `directory-only/wan-160ms.json` | 2 | complete | `8c0df52f49715f52431023ee86a283c3a5ad8df169cc0f9c69248d0fb167f232` |
| `baseline/smoke.json` | 3 | complete | `a0adfc337e52b948a3974fb8995ece5f6274ea16ef4b9eec351e2a20f606d1fb` |
| `optimized/smoke.json` | 7 | complete | `0797c2f276f692e4d248681599bd665fb666bc51a542207bfff0a51be5c91663` |

| Source variant | `deploy_site.py` SHA-256 | `benchmark_deployment.py` SHA-256 |
| --- | --- | --- |
| baseline | `d7de275ddd0ca71860bf7d19d42c88d0192a8ced5035fdf49ffc8acd6fc58e69` | `03e552f7d8b488214624fa7f06381e2d420d9e1372be2991d9703ff3e476d861` |
| directory-only | `d0226317ec4fed5ca172e28fd124c50a942b68c0cc0a935fb8171fae13adf620` | `03e552f7d8b488214624fa7f06381e2d420d9e1372be2991d9703ff3e476d861` |
| optimized | `36d683d908acab99191c7a10344f695d16cfcd8013f850dbc0f19b12a1cccc80` | `03e552f7d8b488214624fa7f06381e2d420d9e1372be2991d9703ff3e476d861` |

The launcher SHA-256 for all three variants is `72510c0ab6c00b664fc85e0b891d334a7ec07ae1d8d19ff2c8c568aba2f85808`. The remaining source identities match between variants. The retained `run-matrix.sh` records the full invocation order, `verify-evidence.py` independently revalidates the reports and matches the workloads, `summarize.py` generates the comparison tables, and `evidence-manifest.py` calculates the raw result and snapshot hashes. The local `verify-evidence.log` records the successful read-back. To rerun both complete variants using a fresh output directory and the retained authenticated inputs:

```bash
evidence_dir="$PWD/build/issue-153-review-fix.Ow9aSE"
result_dir=$(mktemp -d "$PWD/build/issue-153-review-replay.XXXXXX")
benchmark() {
  local variant=$1 result=$2
  shift 2
  python3 -B "$evidence_dir/$variant-source/scripts/run_deployment_benchmark.py" \
    --artifact "$evidence_dir/inputs/source.zip" \
    --artifact-metadata "$evidence_dir/inputs/artifact.json" \
    --run-metadata "$evidence_dir/inputs/run.json" \
    --commit 7ce8f0b6039ed6f6ad48d084600f7d2736f28d95 \
    --output "$result_dir/$variant-$result.json" "$@"
}
run_matrix() {
  local variant=$1
  benchmark "$variant" wan-160ms --profile wan-160ms --repeats 2 --sizes 15 \
    --scenarios repeat single-file single-nested-file
  benchmark "$variant" wan-110ms --profile wan-110ms --repeats 2 --sizes 15 \
    --scenarios repeat single-file single-nested-file
  benchmark "$variant" loopback --repeats 3
  benchmark "$variant" wan-6ms --profile wan-6ms --repeats 2 --sizes 15 \
    --scenarios repeat single-file single-nested-file guide-update guide-update-large guide-add css
  benchmark "$variant" wan-6ms-scale --profile wan-6ms --repeats 1 --sizes 100 1000 \
    --scenarios single-file single-nested-file
  benchmark "$variant" wan-20ms --profile wan-20ms --repeats 1 --sizes 15 --scenarios css
}
run_matrix baseline
benchmark directory wan-160ms --profile wan-160ms --repeats 2 --sizes 15 --scenarios single-nested-file
run_matrix optimized
```

### Repeated regression and CI-equivalent verification

The separate real OpenSSH regression used the frozen corrected source in a network-isolated container. Both parent-substitution cases were rejected on the primary channel and on each of the two additional read channels; the outside directory remained unchanged. The production connection policy was also exercised against authenticated throwaway OpenSSH servers with `MaxSessions` set to 1, 2 and 10. Publication connections successfully verified the same three files through one, two and three channels respectively, including the expected optional-channel refusal and fallback. The real server test log is `optimized/openssh-race-regression.log` (SHA-256 `12f97e2304aa1d3cc7157130b5d83859e011808e910a827589fb02b26cf34a28`).

The full local CI-equivalent `just build check reproducibility` command passed in the locked `linux/amd64` build image with networking disabled. All 259 unit tests passed (53.048 s); the site check validated 15 guides in both languages. All five independent reproducibility comparisons passed over 128 paths:

| Reproducibility check | Expected differences | Removed | Added |
| --- | ---: | ---: | ---: |
| Independent clean build | 0 | 0 | 0 |
| CSS change | 33 | 1 | 1 |
| Single material change | 8 | 0 | 0 |
| Base path override | 33 | 0 | 0 |
| Independent preview build | 0 | 0 | 0 |

The generated site was independently compared with authenticated production [CI artifact 18125361455](https://github.com/zhunkoff/world-illustrated/actions/runs/52472959625). The full path inventory and SHA-256 values match for all 128 output files. The artifact-digest command also passed using the current base commit as the local test source identity, producing digest `87e4b9ba2bdaf33e43cd28456ea865dbc054c8fd32df96c7128fb6260a724134`.

The separate deployment-runtime job built the immutable image `sha256:7093ab897c392470c1a5da8d8db7fee5ac263700b9e026c65bfa9ac33c6101a8`, packaged the archive (SHA-256 `bf95d69ece79da505b9a63808bf3a87ee9da38ac2bf94f5805c1aab21128d626`), authenticated and loaded it through the protected wrapper and passed the recovery-metrics smoke test. All 138 network-isolated read-only runtime tests passed (13.691 s). Neither full test log contained a Python traceback. The exact local CI commands are retained in `run-ci.sh`, with the logs, output inventory and runtime identity retained under `ci/` in the repeated benchmark evidence directory. These checks reproduce the executable workflow steps on the implementation working tree; the hosted GitHub CI and production measurements require a later committed and approved revision.

### Repeated private staging experiment

The separate private-stage comparison was repeated using the corrected source and the shared native timing instrumentation, the nominal 160 ms profile and a calibrated median `lstat` RTT of 169.353 ms. The two variants staged the identical 4,216 B nested payload, 14,711 B commit-bound manifest and two empty probe files. Each trial independently checked exclusive creation, read-back hashes, mode bits, the atomic probe rename and full private-directory cleanup. Trial order alternated; the common channel setup and private-directory creation/cleanup remain outside the timed interval. The calibration evidence was validated before the trial series and each variant was evaluated in the same disposable OpenSSH environment.

| Private staging variant | Individual times (s) | Median (s) | Median summed SFTP (s) | Median SFTP union (s) | Calls |
| --- | ---: | ---: | ---: | ---: | ---: |
| Serial | 13.307, 13.306, 13.330 | 13.307 | 13.284 | 13.284 | 77 |
| Two channels | 13.198, 13.191, 13.334 | 13.198 | 24.484 | 13.183 | 77 |

All six trials passed with identical operation and transfer vectors. The median wall difference was 0.109 s (0.82%), while the summed client duration during concurrent staging increased substantially. This repeats the previous finding of a very small observed saving for this workload; the production implementation retains serial private staging and the existing serial mutation/recovery boundaries. The script `staging-evaluation.py` and its result `optimized/staging-evaluation.log` (SHA-256 `13f2f754021a6fedd52ecb3050aaf9661c499b9f4b4d811464317906a8644057`) are retained with the repeated benchmark evidence.

The corrected implementation and its independently validated repeat benchmark address the six review findings for [Issue #153](https://github.com/zhunkoff/world-illustrated/issues/153). The regression and local CI-equivalent checks passed, and the controlled measurements meet the applicable budgets with the restored parent checks, preserved read-only concurrency boundaries and unchanged output bytes. The full protected production job still needs repeat-publication and one-nested-file measurements including its runner and artifact overhead, along with the applicable outstanding production criteria of [Issue #149](https://github.com/zhunkoff/world-illustrated/issues/149) and [Issue #120](https://github.com/zhunkoff/world-illustrated/issues/120). This correction session did not execute a production deployment or change any issue state.

## Issue #153 second review corrections and repeated benchmark

This section records the second review corrections and their matched observations. The third review reproduced two further gaps involving payload lengths and physically impossible operation timings. The previous observations remain historical measurements; the strengthened validation and fresh matrix are documented in the next section.

### Independent verification of calibration, workload and finalization

The second review replayed the saved result through the host validator with three consistent changes to its evidence. The original validator accepted a repeated or physically implausible calibration, mutually consistent but fabricated release-manifest and canonical-page identities, and a finalization phase relocated ahead of the last SFTP verification span. The production deployment implementation is unchanged from the first review correction. The following validation changes address the three gaps in the benchmark itself.

Each calibration now records monotonic begin and end timestamps for the complete probe, every metadata call and both transfer operations. The isolated worker and host recompute durations from those ordered intervals, verify that the intervals fit within the enclosing measurement window and keep the raw RTT statistics and verified transfer bytes. For a shaped profile, the measured RTT and payload transfer duration must respect the configured delay and rate bounds (with a one-millisecond timer tolerance). Both probe transfers must be accounted for by the increase in the shaped queue's byte and packet counters. The complete profile and every sample also retain their monotonic measurement windows. The validators require the chronological sequence from initial calibration through all samples to closing calibration, nondecreasing queue counters across every boundary and enough counter growth in each shaped sample to account for the measured SFTP and HTTP payloads. The unshaped `noqueue` profile exposes zero queue counters; its chronology and durations are checked without imposing a shaped-link rate bound.

The host authenticates the original ZIP and workflow metadata, independently regenerates and validates all requested fixture collections and scenarios on its own temporary filesystem, and derives the complete before and after inventories from those files. For every repetition it derives both release manifests, deterministic target commit, recovery plan and marker, affected and canonical hashes, delta, content lengths, fixture inventories and expected backup bytes. These values must match the corresponding sample, and the existing per-operation SFTP, HTTPS and final release checks then reconcile against those authenticated expectations. A consistent alteration of worker-supplied checksums, target commit or backup inventory can no longer pass by changing the related result fields together. Host reconstruction and validation run outside the measured interval; the fixture generator is also checked with the independent scenario and scaling verifiers.

The chronological SFTP and HTTP checks from the first correction now also require finalization spans to follow the last successful SFTP verification span. This covers the transition that removes the durable pending marker and records completion. The native and instrumented interval views still have to match on each channel. New regression tests exercise complete evidence substitutions rather than relying solely on mismatches within one view. They include duplicated initial calibration, stale/reset queue counters, implausible but internally consistent RTT and transfer timings, consistent release and canonical hash substitutions at current and scaled sizes, forged fixture and backup inventories, and relocation of the finalization intervals before the last SFTP pass.

The repeated matrix uses the same authenticated source artifact `18119740514`, the same three deployment source variants and the same scenario/profile/repetition matrix as the first correction. The baseline uses the unchanged deployment code at `f158cdbe8cdf04f690bc4b64b4d8244be634b4a0`, the intermediate uses the corrected directory path with one channel, and the optimized variant uses the original three-channel implementation from the first correction. All three execute the same new evidence harness. No production deployment is part of these controlled checks.

### Completed measurement and independent evidence validation

The complete repeated benchmark ran on December 29, 2026 on Docker Desktop with the pinned `linux/amd64` build image `ghcr.io/zhunkoff/world-illustrated-build-env@sha256:4232074a4a1c6cdd2b9373ed898981429e41d6e7072471c6a7dd10cf25b772a9`. The benchmark image was `sha256:69c8bb2a751d8b36d636c9ee444f4c2c14f051571f8dbe3b0120864611bb0bf4`, recipe SHA-256 `e439bc49348e96eb5e9b84ca32f6eef1002afa6ada147e7f0e18d0fd70ed7220`. It used Linux 6.12.54-linuxkit, Python 3.13.5, Paramiko 3.5.1 and OpenSSH 10.0p2 Debian-7+deb13u4. The source archive SHA-256 is `15ee682b2df93ce29930a657482ad79777230e6265c08181a5c942ef17e24582`; the source manifest hash is `1001145c27f3efdaeef6d8b1f849bda32de473904d9261ffd6bcb89841b71635`. The artifact and run metadata hashes are `81241b048a3c6239c27592a732b034f1a4316064690d90aa3c71b91fd7741e73` and `fea0af9ee82034da9f32c5c35198e2dcd5778c77775b9adc3245ba75b450d2da` respectively.

An initial smoke attempt was stopped before the main matrix while tightening the shaped sample queue payload check. It retained three completed baseline smoke observations and five partial optimized smoke observations in `build/issue-153-review-verification.f4eo4k58/`. Those observations are excluded from the following comparison. The final harness was frozen and the entire run started afresh, including both smoke series. The final 3 baseline and 7 optimized smoke scenarios passed the host reconstruction, with operation counts of 463/562/642 before and 464/563/606 after for repeat/root/nested publication. Addition, deletion, CSS and interrupted recovery also passed the corrected validator. The targeted regression suite passed all 213 tests (29.347 s) in the pinned deployment runtime before the matrix started, with no Python traceback.

The full matrix completed 88 baseline, 2 serial directory-only and 88 optimized observations across the six profile/size combinations. The separate read-back verification verified the complete 178 matrix observations again with the exact source snapshots. All 88 baseline/optimized pairs have identical expected deltas, affected and canonical hashes, final release audit records, classification and transferred content/control bytes; the rollback content/control counters also match. Together with the ten separate smoke observations, the final result set contains 188 completed observations. The strengthened chronological validation checked 218 calibration and sample windows plus their profile boundaries, including 22 shaped calibration probes. The minimum shaped calibration queue-byte increase was 2,168,561 B (required at least 2,097,152 B), the minimum packet increase was 505, and the smallest excess of shaped sample queue bytes over measured application payload was 231,523 B. The workflow recorded its actual queues and all individual time intervals.

The real optimized 160 ms report was independently revalidated and copied in memory for negative checks. The host rejected all seven attempted changes: reused initial calibration, 1 ns round trips, 1 ns upload of 1 MiB, frozen shaped sample queue counters, consistent replacement of both release identities and target commit, replacement of the root canonical checksum and its public HTTPS response, and consistent relocation of both finalization spans and their timing evidence ahead of the final SFTP verification. The unchanged original report was accepted. The negative check did not modify any saved JSON. Its log SHA-256 is `6429fefc9e3930b3e1341b139fcce6952504094546974638555fabddbcb2a149`; the read-back verification log SHA-256 is `beae15e301ad658860407ba0883a8f6e1bf26a4a223c735059f2a0d40c42d123`.

### Corrected high-delay repeat and single-file results

| Profile | Path | Baseline individual times (s) | Directory-only individual times (s) | Final individual times (s) | Baseline median (s) | Final median (s) | Change (%) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| wan-110ms | repeat | 62.756, 62.652 | — | 63.748, 63.582 | 62.704 | 63.665 | +1.5% |
| wan-110ms | single-file | 75.840, 75.781 | — | 70.181, 70.674 | 75.810 | 70.427 | -7.1% |
| wan-110ms | single-nested-file | 85.231, 85.540 | — | 75.161, 75.437 | 85.386 | 75.299 | -11.8% |
| wan-160ms | repeat | 89.549, 89.583 | — | 90.601, 90.693 | 89.566 | 90.647 | +1.2% |
| wan-160ms | single-file | 107.867, 107.863 | — | 100.762, 100.987 | 107.865 | 100.874 | -6.5% |
| wan-160ms | single-nested-file | 121.595, 121.844 | 114.652, 114.507 | 107.344, 107.328 | 121.719 | 107.336 | -11.8% |

### Calibration and setup

| Profile | Variant | Calibration | Median lstat (ms) | Min–max (ms) | 1 MiB upload (s / Mbit/s) | 1 MiB download (s / Mbit/s) |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| loopback | baseline | before | 0.167 | 0.155–0.208 | 0.893 / 9.397 | 0.242 / 34.684 |
| loopback | baseline | after | 0.172 | 0.166–0.226 | 0.965 / 8.692 | 0.255 / 32.884 |
| loopback | optimized | before | 0.165 | 0.146–0.192 | 0.904 / 9.284 | 0.258 / 32.562 |
| loopback | optimized | after | 0.169 | 0.157–0.203 | 0.962 / 8.721 | 0.261 / 32.141 |
| wan-6ms | baseline | before | 11.185 | 8.629–12.755 | 1.826 / 4.593 | 1.891 / 4.435 |
| wan-6ms | baseline | after | 11.012 | 8.874–12.479 | 1.814 / 4.625 | 1.937 / 4.330 |
| wan-6ms | optimized | before | 10.595 | 8.253–12.725 | 1.844 / 4.550 | 1.937 / 4.330 |
| wan-6ms | optimized | after | 10.709 | 8.992–12.507 | 1.815 / 4.621 | 1.931 / 4.344 |
| wan-6ms-scale | baseline | before | 10.524 | 8.762–12.520 | 1.838 / 4.563 | 1.902 / 4.411 |
| wan-6ms-scale | baseline | after | 11.330 | 8.396–12.719 | 1.828 / 4.590 | 1.937 / 4.330 |
| wan-6ms-scale | optimized | before | 10.747 | 8.208–12.592 | 1.824 / 4.599 | 1.933 / 4.340 |
| wan-6ms-scale | optimized | after | 10.100 | 9.006–12.395 | 1.856 / 4.520 | 1.888 / 4.444 |
| wan-20ms | baseline | before | 26.567 | 22.847–32.737 | 3.225 / 2.601 | 4.456 / 1.883 |
| wan-20ms | baseline | after | 26.553 | 23.758–28.214 | 3.040 / 2.759 | 4.186 / 2.004 |
| wan-20ms | optimized | before | 27.498 | 24.226–31.313 | 3.294 / 2.546 | 4.567 / 1.837 |
| wan-20ms | optimized | after | 27.908 | 23.922–31.546 | 3.295 / 2.546 | 4.503 / 1.863 |
| wan-110ms | baseline | before | 118.437 | 114.518–122.794 | 8.884 / 0.944 | 16.362 / 0.513 |
| wan-110ms | baseline | after | 119.849 | 116.310–122.515 | 8.860 / 0.947 | 16.444 / 0.510 |
| wan-110ms | optimized | before | 118.936 | 114.575–123.680 | 8.873 / 0.945 | 16.387 / 0.512 |
| wan-110ms | optimized | after | 119.137 | 114.801–122.708 | 8.870 / 0.946 | 16.407 / 0.511 |
| wan-160ms | baseline | before | 171.078 | 169.274–175.224 | 12.229 / 0.686 | 23.347 / 0.359 |
| wan-160ms | baseline | after | 167.867 | 164.303–172.335 | 12.149 / 0.690 | 23.296 / 0.360 |
| wan-160ms | directory-only | before | 170.010 | 166.374–173.583 | 12.129 / 0.692 | 23.273 / 0.360 |
| wan-160ms | directory-only | after | 170.006 | 166.311–173.939 | 12.180 / 0.689 | 23.344 / 0.359 |
| wan-160ms | optimized | before | 170.377 | 165.639–175.075 | 12.159 / 0.690 | 23.273 / 0.360 |
| wan-160ms | optimized | after | 171.226 | 166.545–174.177 | 12.195 / 0.688 | 23.354 / 0.359 |

The nested-file phase counts below include both commands. Each cell gives total client calls (lstat/normalize), median summed SFTP seconds and median elapsed SFTP seconds. Phase medians are calculated independently across individual samples.

| Profile | Phase | Baseline calls / sum / elapsed | Directory-only calls / sum / elapsed | Final calls / sum / elapsed |
| --- | --- | ---: | ---: | ---: |
| wan-110ms | other | 54 (23/17) / 6.761 / 6.761 | — | 60 (25/21) / 7.494 / 7.494 |
| wan-110ms | preparation_backup | 140 (67/47) / 17.713 / 17.713 | — | 125 (56/43) / 20.796 / 14.355 |
| wan-110ms | staging_publish | 304 (140/95) / 37.846 / 37.846 | — | 289 (129/91) / 40.935 / 34.547 |
| wan-110ms | verification | 96 (45/33) / 12.318 / 12.318 | — | 84 (36/30) / 20.629 / 7.790 |
| wan-110ms | finalization | 48 (24/14) / 6.341 / 6.341 | — | 48 (24/14) / 6.168 / 6.168 |
| wan-160ms | other | 54 (23/17) / 9.706 / 9.706 | 54 (23/17) / 9.679 / 9.679 | 60 (25/21) / 10.711 / 10.711 |
| wan-160ms | preparation_backup | 140 (67/47) / 25.307 / 25.307 | 125 (56/43) / 22.758 / 22.758 | 125 (56/43) / 29.689 / 20.490 |
| wan-160ms | staging_publish | 304 (140/95) / 54.144 / 54.144 | 289 (129/91) / 51.619 / 51.619 | 289 (129/91) / 58.583 / 49.387 |
| wan-160ms | verification | 96 (45/33) / 17.674 / 17.674 | 84 (36/30) / 15.584 / 15.584 | 84 (36/30) / 29.474 / 11.126 |
| wan-160ms | finalization | 48 (24/14) / 9.041 / 9.041 | 48 (24/14) / 9.042 / 9.042 | 48 (24/14) / 8.817 / 8.817 |

Median exclusive phase wall times for the nested-file workload (seconds). Other includes work outside the explicit phases of each command, including SSH setup; the separately timed local handoff is listed below.

| Profile | Phase | Baseline | Directory-only | Final |
| --- | --- | ---: | ---: | ---: |
| wan-110ms | other | 9.561 | — | 10.945 |
| wan-110ms | preparation_backup | 18.042 | — | 14.628 |
| wan-110ms | staging_publish | 38.001 | — | 34.675 |
| wan-110ms | verification | 13.386 | — | 8.828 |
| wan-110ms | finalization | 6.390 | — | 6.218 |
| wan-160ms | other | 13.555 | 13.520 | 15.563 |
| wan-160ms | preparation_backup | 25.613 | 23.133 | 20.816 |
| wan-160ms | staging_publish | 54.293 | 51.770 | 49.512 |
| wan-160ms | verification | 19.160 | 17.053 | 12.572 |
| wan-160ms | finalization | 9.092 | 9.094 | 8.864 |

Per-phase operation counts for the 160 ms nested scenario are shown as baseline → directory-only → final. The two samples in each variant have the same counts.

| Operation | Other | Preparation and backup | Staging and publication | Verification | Finalization |
| --- | ---: | ---: | ---: | ---: | ---: |
| `chmod` | 1 → 1 → 1 | 1 → 1 → 1 | 5 → 5 → 5 | 0 → 0 → 0 | 0 → 0 → 0 |
| `close` | 4 → 4 → 4 | 8 → 8 → 8 | 19 → 19 → 19 | 6 → 6 → 6 | 3 → 3 → 3 |
| `lstat` | 23 → 23 → 25 | 67 → 56 → 56 | 140 → 129 → 129 | 45 → 36 → 36 | 24 → 24 → 24 |
| `mkdir` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `normalize` | 17 → 17 → 21 | 47 → 43 → 43 | 95 → 91 → 91 | 33 → 30 → 30 | 14 → 14 → 14 |
| `open` | 4 → 4 → 4 | 8 → 8 → 8 | 19 → 19 → 19 | 6 → 6 → 6 | 3 → 3 → 3 |
| `posix_rename` | 0 → 0 → 0 | 0 → 0 → 0 | 3 → 3 → 3 | 0 → 0 → 0 | 0 → 0 → 0 |
| `read` | 3 → 3 → 3 | 7 → 7 → 7 | 14 → 14 → 14 | 6 → 6 → 6 | 3 → 3 → 3 |
| `remove` | 1 → 1 → 1 | 1 → 1 → 1 | 1 → 1 → 1 | 0 → 0 → 0 | 1 → 1 → 1 |
| `rename` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `rmdir` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `write` | 1 → 1 → 1 | 1 → 1 → 1 | 5 → 5 → 5 | 0 → 0 → 0 | 0 → 0 → 0 |

| Profile | Variant | SSH connections (count / median s) | SFTP session opens (count / median s) | Local artifact handoff, median s | Public HTTP union, median s |
| --- | --- | ---: | ---: | ---: | ---: |
| wan-110ms | baseline | 2 / 2.010 | 2 / 0.742 | 0.007 | 0.968 |
| wan-110ms | optimized | 2 / 1.958 | 4 / 1.451 | 0.007 | 0.963 |
| wan-160ms | baseline | 2 / 2.756 | 2 / 1.046 | 0.007 | 1.383 |
| wan-160ms | directory-only | 2 / 2.745 | 2 / 1.041 | 0.010 | 1.379 |
| wan-160ms | optimized | 2 / 2.725 | 4 / 2.084 | 0.008 | 1.366 |

Repeat, nested and root operation counts and transferred bytes in the WAN scenarios (15 materials). The per-variant observations agree across the two profiles and both repetitions.

| Variant | Path | Total | lstat | normalize | open/close | read/write | mkdir/rmdir | chmod | posix_rename/rename/remove | Content up/down (B) | Control up/down (B) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| baseline | repeat | 463 | 214 | 138 | 32/32 | 26/6 | 1/1 | 6 | 2/1/4 | 0 / 16,275 | 15,072 / 148,290 |
| baseline | single-file | 562 | 259 | 166 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 89 / 16,846 | 15,072 / 148,290 |
| baseline | single-nested-file | 642 | 299 | 206 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 4,216 / 43,803 | 15,072 / 148,290 |
| directory-only | single-nested-file | 600 | 268 | 195 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 4,216 / 43,803 | 15,072 / 148,290 |
| optimized | repeat | 464 | 211 | 142 | 32/32 | 26/6 | 1/1 | 6 | 2/1/4 | 0 / 16,275 | 15,072 / 148,290 |
| optimized | single-file | 563 | 256 | 170 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 89 / 16,846 | 15,072 / 148,290 |
| optimized | single-nested-file | 606 | 270 | 199 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 4,216 / 43,803 | 15,072 / 148,290 |

### Repeated matched scenario matrix and scaling

The entries list every individual measured active interval. The operation and content-transfer counts are invariant within each set of repetitions. Recovery integrity is verified separately in the interrupted scenario.

| Profile | Materials | Scenario | Baseline times (s) | Final times (s) | Median change | Baseline → final calls | Content up/down (B), baseline → final |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| loopback | 15 | repeat | 0.754, 0.650, 0.629 | 0.668, 0.636, 0.623 | -2.1% | 463 → 464 | 0 / 16,275 (both) |
| loopback | 15 | single-file | 0.974, 0.714, 0.670 | 0.655, 0.656, 0.646 | -8.2% | 562 → 563 | 89 / 16,846 (both) |
| loopback | 15 | single-nested-file | 0.737, 0.728, 0.731 | 0.667, 0.664, 0.654 | -9.2% | 642 → 606 | 4,216 / 43,803 (both) |
| loopback | 15 | guide-update | 4.523, 4.508, 4.489 | 4.292, 4.364, 4.302 | -4.6% | 1655 → 1456 | 1,321,423 / 9,265,340 (both) |
| loopback | 15 | interrupted | 3.278, 3.249, 3.331 | 3.151, 3.163, 3.066 | -3.9% | 1014 → 915 | 1,321,423 / 5,389,697 (both) |
| loopback | 15 | guide-update-large | 17.762, 17.879, 17.819 | 16.859, 17.422, 17.775 | -2.2% | 1655 → 1456 | 5,954,805 / 41,699,014 (both) |
| loopback | 15 | guide-add | 3.115, 3.082, 3.121 | 3.098, 3.177, 4.289 | +2.0% | 1646 → 1615 | 1,350,460 / 4,178,095 (both) |
| loopback | 16 | guide-delete | 2.382, 2.400, 2.392 | 2.327, 2.380, 2.358 | -1.4% | 1676 → 1495 | 27,610 / 5,500,945 (both) |
| loopback | 15 | css | 3.307, 2.270, 2.590 | 2.092, 2.029, 2.004 | -21.7% | 5936 → 4920 | 267,929 / 1,885,184 (both) |
| loopback | 100 | repeat | 2.122, 1.963, 1.949 | 1.955, 1.923, 1.977 | -0.4% | 463 → 464 | 0 / 16,275 (both) |
| loopback | 100 | single-file | 2.049, 2.041, 1.966 | 1.959, 1.997, 1.960 | -4.0% | 562 → 563 | 89 / 16,846 (both) |
| loopback | 100 | single-nested-file | 2.057, 2.153, 1.993 | 1.897, 1.928, 1.932 | -6.3% | 642 → 606 | 4,216 / 43,803 (both) |
| loopback | 100 | guide-update | 5.829, 5.835, 5.903 | 5.823, 5.796, 5.818 | -0.3% | 1655 → 1456 | 1,321,423 / 9,265,340 (both) |
| loopback | 100 | guide-update-large | 19.452, 20.283, 20.650 | 19.099, 19.027, 19.353 | -5.8% | 1655 → 1456 | 5,954,805 / 41,699,014 (both) |
| loopback | 1000 | repeat | 25.922, 17.202, 17.573 | 24.718, 18.080, 17.889 | +2.9% | 463 → 464 | 0 / 16,275 (both) |
| loopback | 1000 | single-file | 19.767, 19.572, 19.119 | 21.284, 18.032, 17.624 | -7.9% | 562 → 563 | 89 / 16,846 (both) |
| loopback | 1000 | single-nested-file | 18.596, 18.452, 18.775 | 18.054, 17.812, 17.866 | -3.9% | 642 → 606 | 4,216 / 43,803 (both) |
| loopback | 1000 | guide-update | 22.060, 22.870, 24.031 | 22.902, 24.514, 22.580 | +0.1% | 1655 → 1456 | 1,321,423 / 9,265,340 (both) |
| loopback | 1000 | guide-update-large | 36.148, 37.177, 37.036 | 36.119, 35.858, 35.577 | -3.2% | 1655 → 1456 | 5,954,805 / 41,699,014 (both) |
| wan-6ms | 15 | repeat | 6.614, 6.616 | 6.605, 6.570 | -0.4% | 463 → 464 | 0 / 16,275 (both) |
| wan-6ms | 15 | single-file | 8.090, 7.968 | 7.217, 7.302 | -9.6% | 562 → 563 | 89 / 16,846 (both) |
| wan-6ms | 15 | single-nested-file | 8.862, 8.896 | 7.664, 7.726 | -13.3% | 642 → 606 | 4,216 / 43,803 (both) |
| wan-6ms | 15 | guide-update | 39.998, 40.086 | 33.843, 33.962 | -15.3% | 1655 → 1456 | 1,321,423 / 9,265,340 (both) |
| wan-6ms | 15 | guide-update-large | 109.079, 108.655 | 98.415, 98.241 | -9.7% | 1655 → 1456 | 5,954,805 / 41,699,014 (both) |
| wan-6ms | 15 | guide-add | 30.445, 30.248 | 27.389, 27.160 | -10.1% | 1646 → 1615 | 1,350,460 / 4,178,095 (both) |
| wan-6ms | 15 | css | 74.563, 74.186 | 53.094, 53.237 | -28.5% | 5936 → 4920 | 267,929 / 1,885,184 (both) |
| wan-6ms-scale | 100 | single-file | 10.570 | 9.953 | -5.8% | 562 → 563 | 89 / 16,846 (both) |
| wan-6ms-scale | 100 | single-nested-file | 11.306 | 10.235 | -9.5% | 642 → 606 | 4,216 / 43,803 (both) |
| wan-6ms-scale | 1000 | single-file | 39.323 | 38.706 | -1.6% | 562 → 563 | 89 / 16,846 (both) |
| wan-6ms-scale | 1000 | single-nested-file | 41.749 | 42.165 | +1.0% | 642 → 606 | 4,216 / 43,803 (both) |
| wan-20ms | 15 | css | 180.368 | 133.849 | -25.8% | 5936 → 4920 | 267,929 / 1,885,184 (both) |

| Materials | Scenario | Baseline → final control upload (B) | Baseline → final control download (B) | Manifest before/after (B) |
| ---: | --- | ---: | ---: | ---: |
| 15 | repeat | 15,072 → 15,072 | 148,290 → 148,290 | 14,711/14,711 |
| 15 | single-file | 15,072 → 15,072 | 148,290 → 148,290 | 14,711/14,711 |
| 15 | single-nested-file | 15,072 → 15,072 | 148,290 → 148,290 | 14,711/14,711 |
| 100 | repeat | 91,402 → 91,402 | 911,590 → 911,590 | 91,041/91,041 |
| 100 | single-file | 91,402 → 91,402 | 911,590 → 911,590 | 91,041/91,041 |
| 100 | single-nested-file | 91,402 → 91,402 | 911,590 → 911,590 | 91,041/91,041 |
| 1000 | repeat | 899,602 → 899,602 | 8,993,590 → 8,993,590 | 899,241/899,241 |
| 1000 | single-file | 899,602 → 899,602 | 8,993,590 → 8,993,590 | 899,241/899,241 |
| 1000 | single-nested-file | 899,602 → 899,602 | 8,993,590 → 8,993,590 | 899,241/899,241 |

| Interrupted rollback (15 materials) | Baseline individual times (s) | Final individual times (s) | Baseline → final calls |
| --- | ---: | ---: | ---: |
| loopback | 3.793, 3.794, 3.786 | 3.753, 3.789, 3.713 | 1400 → 1240 |

### Interpretation of the repeated observations

At nominal 160 ms, the fresh nested-file median was 121.719 s for the baseline, 114.580 s for directory consolidation with the single channel, and 107.336 s for the optimized deployment. The measured median saving was 7.140 s from the original baseline to consolidation and a further 7.244 s from consolidation to the optimized variant, for a combined 14.384 s (11.8%). The corrected call counts were reproduced exactly (642, 600 and 606). For the nested case, median SFTP elapsed union fell from 115.872 to 108.683 and 100.531 s; the final sum was 137.274 s, with 36.743 s of overlap. Median SSH setup including the session opens was 3.802, 3.786 and 4.809 s. The two measured staging `lstat` medians were 169.341/169.825 ms for baseline, 169.600/168.649 ms for directory-only and 170.363/169.310 ms for final. Bracketing calibration medians were 171.078/167.867, 170.010/170.006 and 170.377/171.226 ms respectively. The independently verified call reductions, overlap and completed work support the improvement; small realized latency and scheduling differences still contribute to the elapsed observations. The same optimized deployment code in the preceding matrix gave a 107.309 s median, while the preceding baseline median was 124.779 s. The difference in the observed percentage improvement therefore reflects measurement conditions as well as workload structure, and is not an isolated change in deployment implementation.

At nominal 110 ms the nested median decreased from 85.386 to 75.299 s (11.8%) and the root-file median decreased from 75.810 to 70.427 s (7.1%). The corresponding before/after calibration medians were 118.437/119.849 ms and 118.936/119.137 ms. All twelve current-size optimized repeat, root and nested observations at both high-delay profiles were below 120 s. Repeat publication regressed slightly in both high-delay series: 62.704 to 63.665 s at 110 ms and 89.566 to 90.647 s at 160 ms. The two extra channel opens and associated checks, scheduling and realized network variation are relevant to these elapsed differences. The root and repeat call counts each increased by one. The new comparison preserves these observations without treating them as proof of a universal speedup.

At nominal 6 ms the nested median decreased from 8.879 to 7.695 s, the ordinary guide update from 40.042 to 33.902 s, the large guide update from 108.867 to 98.328 s and CSS from 74.374 to 53.166 s. Nominal 20 ms CSS improved from 180.368 to 133.849 s. At nominal 6 ms and 1,000 materials the single nested sample increased from 41.749 to 42.165 s despite the reduced operation count; a single observation is insufficient to distinguish scheduling variability from a systematic effect. The loopback series has three slower medians (15-material addition 3.115 to 3.177 s, 1,000-material repeat 17.573 to 18.080 s, 1,000-material guide update 22.870 to 22.902 s). Other individual timings and traffic are in the complete tables above. The content-transfer and SFTP operation vectors remain collection-independent for the verified small deltas, with growing manifest metadata costs. The update, deletion, CSS and rollback checks also retain their verified inventories. These small replicated samples are descriptive and do not estimate tail percentiles or guarantee future latency.

| Current-size workload | Slowest optimized controlled observation (s) | Existing budget (s) |
| --- | ---: | ---: |
| Repeat | 90.693 | 120 |
| Single root file | 100.987 | 120 |
| Single nested file | 107.344 | 120 |
| Guide update | 33.962 | 300 |
| Large guide update | 98.415 | 300 |
| Guide addition | 27.389 | 300 |
| CSS | 133.849 | 600 |

These are maxima for the controlled scenarios actually exercised at current size. The measured interval includes the two deployment commands, all channel setup and the local recovery-artifact handoff, including the production-code timing instrumentation. Additional runner overhead, real artifact service and GitHub API calls, and production HTTPS and hosting conditions require the actual protected job. The previous production nested-file job took 145 s. Its two-minute acceptance condition and the repeat comparison remain to be verified on separately approved production runs.

### Evidence and reproduction

The final raw reports, source snapshots, authenticated input ZIP and metadata, console logs and reproducibility scripts are retained in `build/issue-153-review-verification.rsp7ciso/`.

| Result | Samples | Host verification | SHA-256 |
| --- | ---: | --- | --- |
| `baseline/loopback.json` | 57 | complete | `cdfaf21e31a051778f3937a69b09661e8cb4d6e8f5355c3078790002d66ec29d` |
| `baseline/wan-6ms.json` | 14 | complete | `572e9c76c4a8167d10718f4d10b26dfb7451dac760c5900dd764055917f5713b` |
| `baseline/wan-6ms-scale.json` | 4 | complete | `93bcfeddc0c9d62f42d110703bc2382dd54b020d5e204b985bc99fdec5fc3db9` |
| `baseline/wan-20ms.json` | 1 | complete | `70271d986a8215975f1116f47cf5d7ca223694913b9a8fe40648d541bfe78e37` |
| `baseline/wan-110ms.json` | 6 | complete | `28e75136fe4e4e6543404ef072e8a6f1350600cd6269dc343510579e99e9489f` |
| `baseline/wan-160ms.json` | 6 | complete | `8277f32ae6bf116a786388af900b5623d812471b9976f6c6ec11aa3a1587415f` |
| `optimized/loopback.json` | 57 | complete | `46dcb7c17312ad52b2b282f10a0daccd9b148758788c9ff8587c11293a0444b3` |
| `optimized/wan-6ms.json` | 14 | complete | `684c9b95b9018300b5a1fd767f37c56d2d164e459b6776c59b24cea5d360232e` |
| `optimized/wan-6ms-scale.json` | 4 | complete | `d6145aef686e4f19b18e0c056c3c8255f25b9acfb1b1ab4a6c48fdde9f97bdb9` |
| `optimized/wan-20ms.json` | 1 | complete | `1ea3c252fbbf4a14d9b166b6984a37470a21aea99fa6fde5b965a65a2e09a5de` |
| `optimized/wan-110ms.json` | 6 | complete | `65e06ad172c3fa05ae54cf985d3c62c1707866941d29bdaa9ba8530ce4704a81` |
| `optimized/wan-160ms.json` | 6 | complete | `38f527cac1609b2fc6a4d2f19b84a040abf73b079a08b84db527ceab587f623c` |
| `directory-only/wan-160ms.json` | 2 | complete | `aa4ad5b09d5357fc5056cf71bc6948fdfa8be1a2c39b3d0081fb10f79079d1f6` |
| `baseline/smoke.json` | 3 | complete | `1abd07ab900a1dc636d8d13677c0dd506c323bf2425f7110995a1ad92557852a` |
| `optimized/smoke.json` | 7 | complete | `e7e933aac652de99deedf30c4f2eecf13bb67787e5f9c150130c0366d0fb669d` |

| Source variant | `deploy_site.py` SHA-256 | `benchmark_deployment.py` SHA-256 |
| --- | --- | --- |
| baseline | `d7de275ddd0ca71860bf7d19d42c88d0192a8ced5035fdf49ffc8acd6fc58e69` | `bac3fb68530f8273411fad61e49855dec862826a1d6297339ce8efb0319aa233` |
| directory-only | `d0226317ec4fed5ca172e28fd124c50a942b68c0cc0a935fb8171fae13adf620` | `bac3fb68530f8273411fad61e49855dec862826a1d6297339ce8efb0319aa233` |
| optimized | `36d683d908acab99191c7a10344f695d16cfcd8013f850dbc0f19b12a1cccc80` | `bac3fb68530f8273411fad61e49855dec862826a1d6297339ce8efb0319aa233` |

All three variants use the identical launcher SHA-256 `75d069d66ab980494a645cc2f6ce3817df2cff378a6d35f7b6c3d255f0ae0167`; their other dependency source identities also match. The deployment source file identities are identical to the first review correction. `run-matrix.sh` records the full invocation order, including both smoke series; `run-all.sh` records sequential execution of the matrix, read-back and CI-equivalent checks. `verify-evidence.py` independently revalidates the completed reports against the exact snapshots and pairs workloads. `verify-negative-evidence.py` reproduces the review exploits on copies of the real report. `summarize.py` generates the comparison tables and `evidence-manifest.py` calculates the source and result hashes. To rerun both complete variants using a fresh result directory and the retained inputs:

```bash
evidence_dir="$PWD/build/issue-153-review-verification.rsp7ciso"
result_dir=$(mktemp -d "$PWD/build/issue-153-review-verification-replay.XXXXXX")
benchmark() {
  local variant=$1 result=$2
  shift 2
  python3 -B "$evidence_dir/$variant-source/scripts/run_deployment_benchmark.py" \
    --artifact "$evidence_dir/inputs/source.zip" \
    --artifact-metadata "$evidence_dir/inputs/artifact.json" \
    --run-metadata "$evidence_dir/inputs/run.json" \
    --commit 7ce8f0b6039ed6f6ad48d084600f7d2736f28d95 \
    --output "$result_dir/$variant-$result.json" "$@"
}
run_matrix() {
  local variant=$1
  benchmark "$variant" wan-160ms --profile wan-160ms --repeats 2 --sizes 15 \
    --scenarios repeat single-file single-nested-file
  benchmark "$variant" wan-110ms --profile wan-110ms --repeats 2 --sizes 15 \
    --scenarios repeat single-file single-nested-file
  benchmark "$variant" loopback --repeats 3
  benchmark "$variant" wan-6ms --profile wan-6ms --repeats 2 --sizes 15 \
    --scenarios repeat single-file single-nested-file guide-update guide-update-large guide-add css
  benchmark "$variant" wan-6ms-scale --profile wan-6ms --repeats 1 --sizes 100 1000 \
    --scenarios single-file single-nested-file
  benchmark "$variant" wan-20ms --profile wan-20ms --repeats 1 --sizes 15 --scenarios css
}
run_matrix baseline
benchmark directory wan-160ms --profile wan-160ms --repeats 2 --sizes 15 \
  --scenarios single-nested-file
run_matrix optimized
```

### Regression and CI-equivalent verification after the second review

The full `just build check reproducibility` command passed in the locked `linux/amd64` build image with networking disabled. All 264 unit tests passed (58.024 s), and the site check validated 15 guides in both languages. The five independent reproducibility comparisons all passed over 128 paths:

| Reproducibility check | Expected differences | Removed | Added |
| --- | ---: | ---: | ---: |
| Independent clean build | 0 | 0 | 0 |
| CSS change | 33 | 1 | 1 |
| Single material change | 8 | 0 | 0 |
| Base path override | 33 | 0 | 0 |
| Independent preview build | 0 | 0 | 0 |

The full site output inventory matches authenticated production [CI artifact 18125361455](https://github.com/zhunkoff/world-illustrated/actions/runs/52472959625) on all 128 paths and SHA-256 values. The artifact-digest command also passed using the current base commit as the local test source identity, producing digest `87e4b9ba2bdaf33e43cd28456ea865dbc054c8fd32df96c7128fb6260a724134`.

The separate deployment runtime job built image `sha256:7093ab897c392470c1a5da8d8db7fee5ac263700b9e026c65bfa9ac33c6101a8`, packaged the archive (SHA-256 `3bd06e7ac3c6653d0256cf3d7f123d901783d6e81b60c7a9d54cad1a50353c18`), authenticated and loaded it through the protected wrapper and passed the recovery-metrics smoke test. All 138 network-isolated read-only runtime tests passed (13.434 s). Neither full CI test log contains a Python traceback. The local CI commands and raw logs are retained in `run-ci.sh` and `ci/` within the final evidence directory.

The separate, network-isolated real OpenSSH regression again rejected both parent-substitution cases on all three channels and left the outside directory intact. The genuine production connection policy verified files through one, two and three channels with throwaway OpenSSH servers configured for `MaxSessions` 1, 2 and 10 respectively. The expected optional-channel refusals were handled through fallback. The regression log `optimized/openssh-race-regression.log` has SHA-256 `12f97e2304aa1d3cc7157130b5d83859e011808e910a827589fb02b26cf34a28`. These are local workflow-equivalent checks on the implementation working tree. A hosted CI run requires a later committed revision.

### Repeated private staging experiment

The optional private-stage comparison was also repeated with the unchanged corrected deployment code, in the same disposable OpenSSH environment, at nominal 160 ms with a verified median `lstat` RTT of 176.500 ms. Its calibration passed the new interval, configured-profile and transfer-counter checks. The two variants each staged the identical 4,216 B nested payload, 14,711 B commit-bound manifest and two empty probe files. Trial order alternated. Checks covered exclusive creation, read-back hashes, mode bits, the atomic probe rename and full private-directory cleanup. Common channel setup and private-directory creation/cleanup were outside each timed interval.

| Private staging variant | Individual times (s) | Median (s) | Median summed SFTP (s) | Median SFTP union (s) | Calls |
| --- | ---: | ---: | ---: | ---: | ---: |
| Serial | 13.758, 13.709, 13.742 | 13.742 | 13.720 | 13.720 | 77 |
| Two channels | 13.541, 13.469, 13.543 | 13.541 | 25.096 | 13.529 | 77 |

All six trials passed with identical operation and transfer vectors. The median wall difference was 0.201 s (1.46%), with substantially increased summed client durations during overlap. The repeated experiment supports retaining serial private staging for this workload and preserving the existing mutation and recovery boundaries. The script `staging-evaluation.py` and raw result `optimized/staging-evaluation.log` (SHA-256 `8e0c48a98cee180052da1c6b45264fe22c07fb1d0171d751413070acbf038281`) are retained with the final evidence.

The second-review regressions address all three reported validation defects in [Issue #153](https://github.com/zhunkoff/world-illustrated/issues/153). The independently verified matrix and full local CI-equivalent checks passed with the deployment implementation unchanged and identical generated site output. The controlled measurements meet the applicable budgets, while the actual protected production active-job target still requires separately approved nested-file and repeat-publication observations. Other outstanding production criteria in [Issue #149](https://github.com/zhunkoff/world-illustrated/issues/149) and [Issue #120](https://github.com/zhunkoff/world-illustrated/issues/120) remain pending. No production deployment or issue-state change was performed in this session.

## Issue #153 third review corrections and repeated benchmark

These observations remain historical measurements. The fourth review reproduced further gaps in the validation of protocol request counts, individual transfer timings, staging identity and recovery archives. The corrected harness and fresh measurements are recorded in the next section.

### Verified payload lengths and physical timing bounds

The third review reproduced two additional gaps in the host-side benchmark validation. In memory, a real report could claim zero bytes for nonempty successful SFTP reads or HTTP responses while retaining the genuine checksums and making all recorded byte aggregates agree. It could also compress all relative timings of the 160 ms nested-file deployment by a factor of ten, including the native and instrumented views, and still pass the original calibration and phase checks. The production deployment implementation remains identical to the first review correction.

The host now derives a SHA-256-to-length inventory from the authenticated and independently reconstructed before/after fixture files, both release manifests, the deterministic transaction marker and the empty atomic-overwrite probes. The worker retains the actual canonical JSON of the benchmark's synthetic operation lock and stylesheet-retirement registry because their UUID or timestamp cannot be predicted by the host. The host independently verifies the two dynamic control payloads, including lock identity shape, null synthetic run and attempt, canonical UTC retirement timestamps and the exact expected retired stylesheet paths. It derives their byte lengths and hashes and reconciles them against the staged uploads. Every verified upload, download, timestamped native verification read and successful public HTTP response must report the exact byte length associated with its verified checksum. The existing independent wire totals, path/role associations and read-back checks remain mandatory. Consequently consistent alterations of per-file lengths, including alterations that preserve the total upload size, cannot pass by modifying all measured counters together.

The benchmark also retains an absolute monotonic measurement window for each preparation, publication, recovery and local archive handoff operation. It verifies the exact duration of each window, their ordering and containment in the scenario window, and the existing equality of aggregated active time and measured steps. For a shaped profile, the native synchronous SFTP metadata, open/close and mutation calls, SSH connection/session setup and HTTP requests must respect the configured round-trip delay (allowing the same one-millisecond timer tolerance as the calibration). Each measured command must also take at least the time needed to carry its payload at the configured queue rate. Local buffered read/write calls are not independently assigned a round trip, and the unshaped profile has no configured rate or delay floor. These checks complement the already verified call intervals, channel seriality and concurrency boundaries, calibration windows and queue-counter reconciliation.

Five additional regression tests reproduce consistent zero-length claims, staged control substitutions and per-file content-size swaps that preserve aggregate bytes, a coherent compression of all measured timings even with a rewritten absolute window, and overlapping command or inconsistent handoff intervals. The existing synthetic timing fixtures use an unshaped profile unless the test specifically requires shaping; their shaped variants have physically valid durations. The complete repeated matrix uses the same authenticated CI artifact and the same three deployment variants, profiles and scenario repetitions as the previous correction. The additional validation and fixture reconstruction run outside the measured deployment intervals. The work does not include production publication.

### Completed measurement and independent evidence validation

The complete repeated benchmark ran on December 29, 2026 on Docker Desktop with the pinned `linux/amd64` build image `ghcr.io/zhunkoff/world-illustrated-build-env@sha256:4232074a4a1c6cdd2b9373ed898981429e41d6e7072471c6a7dd10cf25b772a9`. The benchmark image was `sha256:69c8bb2a751d8b36d636c9ee444f4c2c14f051571f8dbe3b0120864611bb0bf4`, recipe SHA-256 `e439bc49348e96eb5e9b84ca32f6eef1002afa6ada147e7f0e18d0fd70ed7220`. It used Linux 6.12.54-linuxkit, Python 3.13.5, Paramiko 3.5.1 and OpenSSH 10.0p2 Debian-7+deb13u4. The unchanged authenticated input ZIP (`18119740514`, source commit `7ce8f0b6039ed6f6ad48d084600f7d2736f28d95`, workflow run `52458592465`) has SHA-256 `15ee682b2df93ce29930a657482ad79777230e6265c08181a5c942ef17e24582`; its reconstructed source manifest SHA-256 is `1001145c27f3efdaeef6d8b1f849bda32de473904d9261ffd6bcb89841b71635`. The artifact and run metadata hashes are `81241b048a3c6239c27592a732b034f1a4316064690d90aa3c71b91fd7741e73` and `fea0af9ee82034da9f32c5c35198e2dcd5778c77775b9adc3245ba75b450d2da` respectively.

The full targeted, network-isolated regression suite passed all 218 tests (30.406 s) before the benchmark began, without a Python traceback. On the final frozen source, the three baseline and seven optimized functional smoke observations passed, reproducing 463/562/642 and 464/563/606 SFTP operations respectively for repeat/root/nested publication. Addition, deletion, CSS and interrupted recovery passed the expanded payload and timing checks.

The complete matched matrix contains 88 baseline, 2 serial directory-only and 88 optimized observations. The separate read-back verification independently revalidated the complete 178 matrix observations and matched all 88 baseline/optimized pairs, including expected deltas, affected and canonical hashes, final release audit records, classification and transferred content/control bytes; the rollback content/control counters also match. Together with the ten smoke observations there are 188 completed observations. The host verified the expected lengths of 2,298 SFTP uploads, 12,550 SFTP downloads, 2,884 timestamped native verification reads and 2,220 successful HTTP response bodies. It validated 396 dynamic synthetic control payloads. The 383 deployment command and 188 local artifact handoff measurement windows reproduce their recorded durations exactly. The shaped observations include 72,580 synchronous SFTP calls, 318 SSH operations and 742 HTTP requests. All exceed their nominal round-trip delays, with the smallest observed excess of 0.604 ms; even before applying the timer tolerance, the minimum command duration margin over its payload's configured transfer-rate lower bound is 0.940 s.

The final real optimized 160 ms report passed all checks. On in-memory copies of that report the host rejected the seven previously reproduced calibration, source and finalization alterations. It additionally rejected seven third-review alterations: zero-length canonical HTTP body with matching counters, zero-length final SFTP manifest read, zero-length final nested-file SFTP read, a zero-length staged manifest and read-back, a substituted synthetic operation lock, tenfold compression of every command's relative timing with its original absolute intervals, and the same compression even with the absolute command intervals rewritten consistently. All original payload hashes and timings remained unchanged on disk. The negative check log SHA-256 is `b741d44112b7433400191dc82d741728106b4877d48e75cfdce7dc9fb03a537f`; the independent read-back log SHA-256 is `53efab180d37972984f29032e4f3344b9a0eb110973bd4c960ff2f451d7d600e`.

### Corrected high-delay repeat and single-file results

| Profile | Path | Baseline individual times (s) | Directory-only individual times (s) | Final individual times (s) | Baseline median (s) | Final median (s) | Change (%) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| wan-110ms | repeat | 63.039, 62.785 | — | 63.702, 63.410 | 62.912 | 63.556 | +1.0% |
| wan-110ms | single-file | 75.943, 75.285 | — | 70.482, 70.669 | 75.614 | 70.575 | -6.7% |
| wan-110ms | single-nested-file | 85.281, 84.831 | — | 75.231, 75.458 | 85.056 | 75.345 | -11.4% |
| wan-160ms | repeat | 89.349, 89.612 | — | 90.499, 90.392 | 89.480 | 90.445 | +1.1% |
| wan-160ms | single-file | 108.090, 107.990 | — | 100.480, 100.689 | 108.040 | 100.585 | -6.9% |
| wan-160ms | single-nested-file | 121.818, 121.589 | 114.429, 114.396 | 107.552, 107.131 | 121.704 | 107.342 | -11.8% |

### Calibration and setup

| Profile | Variant | Calibration | Median lstat (ms) | Min–max (ms) | 1 MiB upload (s / Mbit/s) | 1 MiB download (s / Mbit/s) |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| loopback | baseline | before | 0.101 | 0.095–0.143 | 0.940 / 8.924 | 0.247 / 33.899 |
| loopback | baseline | after | 0.162 | 0.141–0.222 | 0.940 / 8.926 | 0.247 / 33.905 |
| loopback | optimized | before | 0.177 | 0.157–0.227 | 0.949 / 8.836 | 0.259 / 32.392 |
| loopback | optimized | after | 0.194 | 0.159–0.352 | 0.952 / 8.809 | 0.237 / 35.407 |
| wan-6ms | baseline | before | 9.822 | 7.214–10.604 | 1.723 / 4.870 | 1.745 / 4.807 |
| wan-6ms | baseline | after | 9.850 | 7.640–11.069 | 1.735 / 4.835 | 1.746 / 4.806 |
| wan-6ms | optimized | before | 9.925 | 7.546–10.477 | 1.760 / 4.765 | 1.801 / 4.658 |
| wan-6ms | optimized | after | 9.965 | 7.727–10.818 | 1.741 / 4.817 | 1.744 / 4.810 |
| wan-6ms-scale | baseline | before | 10.013 | 8.380–10.742 | 1.710 / 4.906 | 1.755 / 4.780 |
| wan-6ms-scale | baseline | after | 10.006 | 8.061–10.497 | 1.720 / 4.877 | 1.732 / 4.842 |
| wan-6ms-scale | optimized | before | 9.832 | 8.093–10.543 | 1.739 / 4.824 | 1.756 / 4.778 |
| wan-6ms-scale | optimized | after | 9.904 | 8.106–12.340 | 1.726 / 4.859 | 1.780 / 4.712 |
| wan-20ms | baseline | before | 25.340 | 24.057–29.114 | 3.022 / 2.776 | 4.143 / 2.025 |
| wan-20ms | baseline | after | 26.140 | 23.327–28.160 | 3.044 / 2.756 | 4.183 / 2.005 |
| wan-20ms | optimized | before | 25.746 | 22.984–28.884 | 3.055 / 2.746 | 4.224 / 1.986 |
| wan-20ms | optimized | after | 26.126 | 24.235–29.477 | 3.081 / 2.723 | 4.229 / 1.984 |
| wan-110ms | baseline | before | 118.729 | 114.375–122.565 | 8.856 / 0.947 | 16.417 / 0.511 |
| wan-110ms | baseline | after | 118.956 | 115.451–122.835 | 8.828 / 0.950 | 16.367 / 0.513 |
| wan-110ms | optimized | before | 118.555 | 115.729–122.511 | 8.873 / 0.945 | 16.365 / 0.513 |
| wan-110ms | optimized | after | 118.768 | 114.896–123.405 | 8.863 / 0.946 | 16.409 / 0.511 |
| wan-160ms | baseline | before | 172.131 | 166.111–175.069 | 12.170 / 0.689 | 23.361 / 0.359 |
| wan-160ms | baseline | after | 171.616 | 167.554–173.779 | 12.174 / 0.689 | 23.340 / 0.359 |
| wan-160ms | directory-only | before | 169.925 | 165.379–172.668 | 12.168 / 0.689 | 23.241 / 0.361 |
| wan-160ms | directory-only | after | 171.040 | 165.294–173.865 | 12.130 / 0.692 | 23.220 / 0.361 |
| wan-160ms | optimized | before | 169.559 | 165.924–174.055 | 12.158 / 0.690 | 23.289 / 0.360 |
| wan-160ms | optimized | after | 169.422 | 165.719–174.772 | 12.205 / 0.687 | 23.321 / 0.360 |

The nested-file phase counts below include both commands. Each cell gives total client calls (lstat/normalize), median summed SFTP seconds and median elapsed SFTP seconds. Phase medians are calculated independently across individual samples.

| Profile | Phase | Baseline calls / sum / elapsed | Directory-only calls / sum / elapsed | Final calls / sum / elapsed |
| --- | --- | ---: | ---: | ---: |
| wan-110ms | other | 54 (23/17) / 6.768 / 6.768 | — | 60 (25/21) / 7.483 / 7.483 |
| wan-110ms | preparation_backup | 140 (67/47) / 17.653 / 17.653 | — | 125 (56/43) / 20.783 / 14.367 |
| wan-110ms | staging_publish | 304 (140/95) / 37.730 / 37.730 | — | 289 (129/91) / 41.018 / 34.559 |
| wan-110ms | verification | 96 (45/33) / 12.288 / 12.288 | — | 84 (36/30) / 20.714 / 7.817 |
| wan-110ms | finalization | 48 (24/14) / 6.287 / 6.287 | — | 48 (24/14) / 6.147 / 6.147 |
| wan-160ms | other | 54 (23/17) / 9.684 / 9.684 | 54 (23/17) / 9.668 / 9.668 | 60 (25/21) / 10.706 / 10.706 |
| wan-160ms | preparation_backup | 140 (67/47) / 25.271 / 25.271 | 125 (56/43) / 22.716 / 22.716 | 125 (56/43) / 29.689 / 20.503 |
| wan-160ms | staging_publish | 304 (140/95) / 54.197 / 54.197 | 289 (129/91) / 51.618 / 51.618 | 289 (129/91) / 58.393 / 49.338 |
| wan-160ms | verification | 96 (45/33) / 17.679 / 17.679 | 84 (36/30) / 15.641 / 15.641 | 84 (36/30) / 29.515 / 11.144 |
| wan-160ms | finalization | 48 (24/14) / 9.026 / 9.026 | 48 (24/14) / 9.002 / 9.002 | 48 (24/14) / 8.802 / 8.802 |

Median exclusive phase wall times for the nested-file workload (seconds). Other includes work outside the explicit phases of each command, including SSH setup; the separately timed local handoff is listed below.

| Profile | Phase | Baseline | Directory-only | Final |
| --- | --- | ---: | ---: | ---: |
| wan-110ms | other | 9.509 | — | 10.953 |
| wan-110ms | preparation_backup | 17.978 | — | 14.661 |
| wan-110ms | staging_publish | 37.868 | — | 34.679 |
| wan-110ms | verification | 13.361 | — | 8.851 |
| wan-110ms | finalization | 6.333 | — | 6.195 |
| wan-160ms | other | 13.523 | 13.439 | 15.549 |
| wan-160ms | preparation_backup | 25.604 | 23.045 | 20.868 |
| wan-160ms | staging_publish | 54.346 | 51.752 | 49.475 |
| wan-160ms | verification | 19.150 | 17.119 | 12.592 |
| wan-160ms | finalization | 9.072 | 9.052 | 8.850 |

Per-phase operation counts for the 160 ms nested scenario are shown as baseline → directory-only → final. The two samples in each variant have the same counts.

| Operation | Other | Preparation and backup | Staging and publication | Verification | Finalization |
| --- | ---: | ---: | ---: | ---: | ---: |
| `chmod` | 1 → 1 → 1 | 1 → 1 → 1 | 5 → 5 → 5 | 0 → 0 → 0 | 0 → 0 → 0 |
| `close` | 4 → 4 → 4 | 8 → 8 → 8 | 19 → 19 → 19 | 6 → 6 → 6 | 3 → 3 → 3 |
| `lstat` | 23 → 23 → 25 | 67 → 56 → 56 | 140 → 129 → 129 | 45 → 36 → 36 | 24 → 24 → 24 |
| `mkdir` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `normalize` | 17 → 17 → 21 | 47 → 43 → 43 | 95 → 91 → 91 | 33 → 30 → 30 | 14 → 14 → 14 |
| `open` | 4 → 4 → 4 | 8 → 8 → 8 | 19 → 19 → 19 | 6 → 6 → 6 | 3 → 3 → 3 |
| `posix_rename` | 0 → 0 → 0 | 0 → 0 → 0 | 3 → 3 → 3 | 0 → 0 → 0 | 0 → 0 → 0 |
| `read` | 3 → 3 → 3 | 7 → 7 → 7 | 14 → 14 → 14 | 6 → 6 → 6 | 3 → 3 → 3 |
| `remove` | 1 → 1 → 1 | 1 → 1 → 1 | 1 → 1 → 1 | 0 → 0 → 0 | 1 → 1 → 1 |
| `rename` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `rmdir` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `write` | 1 → 1 → 1 | 1 → 1 → 1 | 5 → 5 → 5 | 0 → 0 → 0 | 0 → 0 → 0 |

| Profile | Variant | SSH connections (count / median s) | SFTP session opens (count / median s) | Local artifact handoff, median s | Public HTTP union, median s |
| --- | --- | ---: | ---: | ---: | ---: |
| wan-110ms | baseline | 2 / 1.952 | 2 / 0.743 | 0.007 | 0.969 |
| wan-110ms | optimized | 2 / 1.986 | 4 / 1.442 | 0.006 | 0.958 |
| wan-160ms | baseline | 2 / 2.739 | 2 / 1.052 | 0.008 | 1.369 |
| wan-160ms | directory-only | 2 / 2.678 | 2 / 1.042 | 0.006 | 1.377 |
| wan-160ms | optimized | 2 / 2.715 | 4 / 2.081 | 0.009 | 1.367 |

Repeat, nested and root operation counts and transferred bytes in the WAN scenarios (15 materials). The per-variant observations agree across the two profiles and both repetitions.

| Variant | Path | Total | lstat | normalize | open/close | read/write | mkdir/rmdir | chmod | posix_rename/rename/remove | Content up/down (B) | Control up/down (B) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| baseline | repeat | 463 | 214 | 138 | 32/32 | 26/6 | 1/1 | 6 | 2/1/4 | 0 / 16,275 | 15,072 / 148,290 |
| baseline | single-file | 562 | 259 | 166 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 89 / 16,846 | 15,072 / 148,290 |
| baseline | single-nested-file | 642 | 299 | 206 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 4,216 / 43,803 | 15,072 / 148,290 |
| directory-only | single-nested-file | 600 | 268 | 195 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 4,216 / 43,803 | 15,072 / 148,290 |
| optimized | repeat | 464 | 211 | 142 | 32/32 | 26/6 | 1/1 | 6 | 2/1/4 | 0 / 16,275 | 15,072 / 148,290 |
| optimized | single-file | 563 | 256 | 170 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 89 / 16,846 | 15,072 / 148,290 |
| optimized | single-nested-file | 606 | 270 | 199 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 4,216 / 43,803 | 15,072 / 148,290 |

### Repeated matched scenario matrix and scaling

The entries list every individual measured active interval. The operation and content-transfer counts are invariant within each set of repetitions. Recovery integrity is verified separately in the interrupted scenario.

| Profile | Materials | Scenario | Baseline times (s) | Final times (s) | Median change | Baseline → final calls | Content up/down (B), baseline → final |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| loopback | 15 | repeat | 0.701, 0.653, 0.658 | 0.683, 0.660, 0.647 | +0.2% | 463 → 464 | 0 / 16,275 (both) |
| loopback | 15 | single-file | 0.673, 0.638, 0.700 | 0.687, 0.691, 0.671 | +2.1% | 562 → 563 | 89 / 16,846 (both) |
| loopback | 15 | single-nested-file | 0.774, 0.763, 0.753 | 0.688, 0.680, 0.681 | -10.7% | 642 → 606 | 4,216 / 43,803 (both) |
| loopback | 15 | guide-update | 5.537, 4.483, 4.465 | 4.340, 4.344, 4.349 | -3.1% | 1655 → 1456 | 1,321,423 / 9,265,340 (both) |
| loopback | 15 | interrupted | 3.258, 3.300, 3.224 | 3.116, 3.158, 3.128 | -4.0% | 1014 → 915 | 1,321,423 / 5,389,697 (both) |
| loopback | 15 | guide-update-large | 17.892, 17.850, 17.743 | 18.204, 17.459, 17.489 | -2.0% | 1655 → 1456 | 5,954,805 / 41,699,014 (both) |
| loopback | 15 | guide-add | 3.120, 3.116, 3.101 | 3.046, 3.078, 3.039 | -2.2% | 1646 → 1615 | 1,350,460 / 4,178,095 (both) |
| loopback | 16 | guide-delete | 2.383, 2.349, 2.384 | 2.241, 2.290, 2.414 | -3.9% | 1676 → 1495 | 27,610 / 5,500,945 (both) |
| loopback | 15 | css | 2.235, 2.239, 2.276 | 2.165, 2.129, 3.140 | -3.3% | 5936 → 4920 | 267,929 / 1,885,184 (both) |
| loopback | 100 | repeat | 1.978, 1.957, 2.124 | 2.032, 2.003, 2.002 | +1.3% | 463 → 464 | 0 / 16,275 (both) |
| loopback | 100 | single-file | 2.003, 1.986, 2.045 | 2.028, 2.018, 2.117 | +1.3% | 562 → 563 | 89 / 16,846 (both) |
| loopback | 100 | single-nested-file | 1.986, 1.951, 1.963 | 2.007, 2.097, 2.051 | +4.5% | 642 → 606 | 4,216 / 43,803 (both) |
| loopback | 100 | guide-update | 5.757, 5.915, 5.791 | 5.618, 6.764, 5.652 | -2.4% | 1655 → 1456 | 1,321,423 / 9,265,340 (both) |
| loopback | 100 | guide-update-large | 20.221, 19.016, 19.225 | 18.778, 19.804, 18.995 | -1.2% | 1655 → 1456 | 5,954,805 / 41,699,014 (both) |
| loopback | 1000 | repeat | 25.916, 18.499, 19.242 | 22.764, 16.967, 18.290 | -4.9% | 463 → 464 | 0 / 16,275 (both) |
| loopback | 1000 | single-file | 19.240, 19.601, 18.807 | 19.698, 19.393, 19.470 | +1.2% | 562 → 563 | 89 / 16,846 (both) |
| loopback | 1000 | single-nested-file | 18.825, 19.567, 20.677 | 19.410, 19.725, 20.743 | +0.8% | 642 → 606 | 4,216 / 43,803 (both) |
| loopback | 1000 | guide-update | 23.073, 24.672, 24.364 | 23.953, 23.894, 22.915 | -1.9% | 1655 → 1456 | 1,321,423 / 9,265,340 (both) |
| loopback | 1000 | guide-update-large | 40.071, 36.762, 37.072 | 35.714, 37.289, 35.804 | -3.4% | 1655 → 1456 | 5,954,805 / 41,699,014 (both) |
| wan-6ms | 15 | repeat | 5.970, 6.034 | 6.045, 6.095 | +1.1% | 463 → 464 | 0 / 16,275 (both) |
| wan-6ms | 15 | single-file | 7.109, 7.229 | 6.646, 6.665 | -7.2% | 562 → 563 | 89 / 16,846 (both) |
| wan-6ms | 15 | single-nested-file | 8.123, 8.015 | 7.467, 7.249 | -8.8% | 642 → 606 | 4,216 / 43,803 (both) |
| wan-6ms | 15 | guide-update | 36.468, 36.310 | 31.397, 31.353 | -13.8% | 1655 → 1456 | 1,321,423 / 9,265,340 (both) |
| wan-6ms | 15 | guide-update-large | 99.116, 99.491 | 89.996, 89.567 | -9.6% | 1655 → 1456 | 5,954,805 / 41,699,014 (both) |
| wan-6ms | 15 | guide-add | 27.709, 27.602 | 25.064, 24.924 | -9.6% | 1646 → 1615 | 1,350,460 / 4,178,095 (both) |
| wan-6ms | 15 | css | 66.959, 66.759 | 49.177, 48.974 | -26.6% | 5936 → 4920 | 267,929 / 1,885,184 (both) |
| wan-6ms-scale | 100 | single-file | 9.892 | 9.216 | -6.8% | 562 → 563 | 89 / 16,846 (both) |
| wan-6ms-scale | 100 | single-nested-file | 10.644 | 9.549 | -10.3% | 642 → 606 | 4,216 / 43,803 (both) |
| wan-6ms-scale | 1000 | single-file | 38.385 | 37.839 | -1.4% | 562 → 563 | 89 / 16,846 (both) |
| wan-6ms-scale | 1000 | single-nested-file | 40.948 | 42.406 | +3.6% | 642 → 606 | 4,216 / 43,803 (both) |
| wan-20ms | 15 | css | 172.575 | 123.560 | -28.4% | 5936 → 4920 | 267,929 / 1,885,184 (both) |

| Materials | Scenario | Baseline → final control upload (B) | Baseline → final control download (B) | Manifest before/after (B) |
| ---: | --- | ---: | ---: | ---: |
| 15 | repeat | 15,072 → 15,072 | 148,290 → 148,290 | 14,711/14,711 |
| 15 | single-file | 15,072 → 15,072 | 148,290 → 148,290 | 14,711/14,711 |
| 15 | single-nested-file | 15,072 → 15,072 | 148,290 → 148,290 | 14,711/14,711 |
| 100 | repeat | 91,402 → 91,402 | 911,590 → 911,590 | 91,041/91,041 |
| 100 | single-file | 91,402 → 91,402 | 911,590 → 911,590 | 91,041/91,041 |
| 100 | single-nested-file | 91,402 → 91,402 | 911,590 → 911,590 | 91,041/91,041 |
| 1000 | repeat | 899,602 → 899,602 | 8,993,590 → 8,993,590 | 899,241/899,241 |
| 1000 | single-file | 899,602 → 899,602 | 8,993,590 → 8,993,590 | 899,241/899,241 |
| 1000 | single-nested-file | 899,602 → 899,602 | 8,993,590 → 8,993,590 | 899,241/899,241 |

| Interrupted rollback (15 materials) | Baseline individual times (s) | Final individual times (s) | Baseline → final calls |
| --- | ---: | ---: | ---: |
| loopback | 3.808, 3.805, 3.782 | 3.769, 3.781, 3.710 | 1400 → 1240 |

### Interpretation of the repeated observations

At nominal 160 ms the nested-file baseline median was 121.704 s, the directory-only median was 114.412 s and the final optimized median was 107.342 s. The measured median saving was 7.291 s from baseline to consolidation and a further 7.071 s from consolidation to the optimized deployment (14.362 s combined, 11.8%). The three implementations again produced respectively 642, 600 and 606 SFTP operations, with identical payload vectors. Median SFTP elapsed unions were 115.857, 108.646 and 100.493 s, with a final summed duration of 137.106 s and 36.613 s of overlap. Median SSH setup including session opens was 3.790, 3.721 and 4.796 s respectively. The two observed staging `lstat` medians for baseline were 169.674/169.153 ms, for directory-only 169.763/169.097 ms and for final 169.373/169.684 ms; bracketing calibration medians were 172.131/171.616, 169.925/171.040 and 169.559/169.422 ms. The repeated measured counts, exact payload sizes, physical timing bounds and observed overlap support the reduction, while realized latency and scheduling variation still contribute to elapsed comparisons. The preceding review correction's final median was 107.336 s using exactly the same deployment code, with a baseline median of 121.719 s. This repetition is consistent with those controlled findings.

At nominal 110 ms the nested median decreased from 85.056 to 75.345 s (11.4%) and the root-file median decreased from 75.614 to 70.575 s (6.7%). Before/after calibration medians were 118.729/118.956 ms for the baseline and 118.555/118.768 ms for the optimized run. Repeat publication was slightly slower in both high-delay series (62.912 to 63.556 s at 110 ms, and 89.480 to 90.445 s at 160 ms) and at nominal 6 ms (6.002 to 6.070 s). All repeat observations nevertheless met the controlled target. The two extra channel opens, additional root/session checks and realized network/scheduling conditions contribute to the elapsed comparison.

At nominal 6 ms, nested publication improved from a median of 8.069 to 7.358 s, ordinary material update from 36.389 to 31.375 s, large update from 99.303 to 89.782 s, and CSS from 66.859 to 49.076 s. Nominal 20 ms CSS improved from 172.575 to 123.560 s. The one nested-file sample at 1,000 materials in the nominal 6 ms scaling profile increased from 40.948 to 42.406 s (3.6%). The unshaped series has seven slower medians: repeat and root at 15 materials, repeat, root and nested at 100 materials, and root and nested at 1,000 materials. Their absolute increases span roughly 0.002–0.230 s (0.2–4.5% in the individual rounded comparisons). All timing observations are retained in the tables above. The small-delta operation and content-transfer vectors still remain independent of collection size, and manifest metadata grows as documented. The measured update, addition, deletion, CSS and interrupted/rollback cases preserve their checked inventories and release evidence. The repeated timings describe the tested conditions and do not estimate tail percentiles or guarantee future latency.

| Current-size workload | Slowest optimized controlled observation (s) | Existing budget (s) |
| --- | ---: | ---: |
| Repeat | 90.499 | 120 |
| Single root file | 100.689 | 120 |
| Single nested file | 107.552 | 120 |
| Guide update | 31.397 | 300 |
| Large guide update | 89.996 | 300 |
| Guide addition | 25.064 | 300 |
| CSS | 123.560 | 600 |

These maxima are for the workloads and network profiles actually exercised at current size. The controlled active interval includes the two deployment commands, all channel opens and the local recovery-artifact handoff. A protected production job additionally includes runner/runtime overhead, the actual artifact service, GitHub API calls and public HTTPS and hosting conditions. The previous real nested-file deployment took 145 s. Its two-minute acceptance condition and the repeat comparison require separate approved production runs.

### Evidence and reproduction

The exact source snapshots, all completed JSON observations, authenticated input ZIP and metadata, console logs and executable local reproduction scripts are retained in `build/issue-153-review-payload-timing.u2xvzska/`.

| Result | Samples | Host verification | SHA-256 |
| --- | ---: | --- | --- |
| `baseline/loopback.json` | 57 | complete | `d8771828407ffbf98f9c4abf4a64ed33ad2c6936caf02ce02d4def17dd760529` |
| `baseline/wan-6ms.json` | 14 | complete | `8b53f4435be230ad5adcf69858e004de5861580902b02e7babcf201f916d8e12` |
| `baseline/wan-6ms-scale.json` | 4 | complete | `1e307d367c2bf192e03595873d8fc16c8b9f84b0dd8b5de78123a390b40bd728` |
| `baseline/wan-20ms.json` | 1 | complete | `8dac50885b02c9a5330a5a4482d03279f5dd3db95d7f00606f25112128d57f4f` |
| `baseline/wan-110ms.json` | 6 | complete | `a55aab16d47c98140c5a450803e7e54ed7760c077eb0adee2454bf31763e0662` |
| `baseline/wan-160ms.json` | 6 | complete | `24b8317908cff51253a35caf728277f096aa0fcf858656eba0641c363e9d324e` |
| `optimized/loopback.json` | 57 | complete | `6be1e4d3b9c4e7a0fc2306d68b856e8c149a357dc52c6541913f835aafe211c1` |
| `optimized/wan-6ms.json` | 14 | complete | `8f4f13f7e92330a5f633e8a000781c60847bad13082bf8e3106ac6386b7f8fda` |
| `optimized/wan-6ms-scale.json` | 4 | complete | `fbf43b7fda3198e089223c74e87fbfbda5fed3f59f648aee83354f945f691fc1` |
| `optimized/wan-20ms.json` | 1 | complete | `06edec4558a066ba834952eef7eb5e51d627ce7ea28cfa2dff5c66831c2b501e` |
| `optimized/wan-110ms.json` | 6 | complete | `ca931c50269edc2eb492fe8f3e65c3e6511802516ddbaaaa80188441a97c88c0` |
| `optimized/wan-160ms.json` | 6 | complete | `eca026c774ec555495cf65086552137ccd917f1790edc035efb24f5c2f3274d5` |
| `directory-only/wan-160ms.json` | 2 | complete | `b2d37be46670b36cb0a32275ab6224be3f0a051f52ba31c688388e225ddcd3bc` |
| `baseline/smoke.json` | 3 | complete | `a7a87420a4c8757f340bb53b59aa07b3bdd4b694ecad1b654b89300385eb43b4` |
| `optimized/smoke.json` | 7 | complete | `6c8ee82dd84b25e8235053de53cafe917719da142f529ac3af531632fcaae720` |

| Source variant | `deploy_site.py` SHA-256 | `benchmark_deployment.py` SHA-256 |
| --- | --- | --- |
| baseline | `d7de275ddd0ca71860bf7d19d42c88d0192a8ced5035fdf49ffc8acd6fc58e69` | `232ab4bc10a67f19016c4cef495a413982b6beb084a384523b8f56eca646988d` |
| directory-only | `d0226317ec4fed5ca172e28fd124c50a942b68c0cc0a935fb8171fae13adf620` | `232ab4bc10a67f19016c4cef495a413982b6beb084a384523b8f56eca646988d` |
| optimized | `36d683d908acab99191c7a10344f695d16cfcd8013f850dbc0f19b12a1cccc80` | `232ab4bc10a67f19016c4cef495a413982b6beb084a384523b8f56eca646988d` |

The shared launcher SHA-256 for all three variants is `779cd1fb1c0d0eaf166e5721f1f2dd5cf0c57526e93fce278020a0a3ac5a2ae8`. The remaining dependency identities are identical across variants, and the deployment source identities match the previous correction exactly. The retained `run-matrix.sh` records the full invocation order including smoke observations. `run-all.sh` records the sequence of the targeted runtime regressions, benchmark, read-back and local CI-equivalent verification. `verify-evidence.py` independently revalidates the completed reports and pairs the workloads. `verify-negative-evidence.py` exercises all fourteen review mutations on in-memory copies of the real report. `summarize.py` generates the comparison tables and `evidence-manifest.py` calculates the raw result and snapshot hashes. To rerun both complete variants using a fresh result directory and the retained inputs:

```bash
evidence_dir="$PWD/build/issue-153-review-payload-timing.u2xvzska"
result_dir=$(mktemp -d "$PWD/build/issue-153-review-payload-replay.XXXXXX")
benchmark() {
  local variant=$1 result=$2
  shift 2
  python3 -B "$evidence_dir/$variant-source/scripts/run_deployment_benchmark.py" \
    --artifact "$evidence_dir/inputs/source.zip" \
    --artifact-metadata "$evidence_dir/inputs/artifact.json" \
    --run-metadata "$evidence_dir/inputs/run.json" \
    --commit 7ce8f0b6039ed6f6ad48d084600f7d2736f28d95 \
    --output "$result_dir/$variant-$result.json" "$@"
}
run_matrix() {
  local variant=$1
  benchmark "$variant" wan-160ms --profile wan-160ms --repeats 2 --sizes 15 \
    --scenarios repeat single-file single-nested-file
  benchmark "$variant" wan-110ms --profile wan-110ms --repeats 2 --sizes 15 \
    --scenarios repeat single-file single-nested-file
  benchmark "$variant" loopback --repeats 3
  benchmark "$variant" wan-6ms --profile wan-6ms --repeats 2 --sizes 15 \
    --scenarios repeat single-file single-nested-file guide-update guide-update-large guide-add css
  benchmark "$variant" wan-6ms-scale --profile wan-6ms --repeats 1 --sizes 100 1000 \
    --scenarios single-file single-nested-file
  benchmark "$variant" wan-20ms --profile wan-20ms --repeats 1 --sizes 15 --scenarios css
}
run_matrix baseline
benchmark directory wan-160ms --profile wan-160ms --repeats 2 --sizes 15 \
  --scenarios single-nested-file
run_matrix optimized
```

### Regression and CI-equivalent verification after the third review

The full `just build check reproducibility` command passed in the locked `linux/amd64` build image with networking disabled. All 269 unit tests passed (63.354 s), and the site check validated 15 guides in both languages. The five independent reproducibility comparisons all passed over 128 paths:

| Reproducibility check | Expected differences | Removed | Added |
| --- | ---: | ---: | ---: |
| Independent clean build | 0 | 0 | 0 |
| CSS change | 33 | 1 | 1 |
| Single material change | 8 | 0 | 0 |
| Base path override | 33 | 0 | 0 |
| Independent preview build | 0 | 0 | 0 |

The full generated site inventory matches authenticated production [CI artifact 18125361455](https://github.com/zhunkoff/world-illustrated/actions/runs/52472959625) on all 128 paths and SHA-256 values. The artifact-digest command also passed using the current base commit as the local test source identity, producing digest `87e4b9ba2bdaf33e43cd28456ea865dbc054c8fd32df96c7128fb6260a724134`.

The separate deployment runtime job built image `sha256:7093ab897c392470c1a5da8d8db7fee5ac263700b9e026c65bfa9ac33c6101a8`, packaged the archive (SHA-256 `aeab346e2b16c00420a0f4e69a9fe48ea5d9b5234abe73090d0ba8d6491f2c03f155a6f`), authenticated and loaded it through the protected wrapper and passed the recovery-metrics smoke test. All 138 network-isolated read-only runtime tests passed (13.256 s). The targeted regression and both full CI test logs contain no Python traceback. Exact local CI commands and raw logs are retained in `run-ci.sh` and `ci/` within the final evidence directory.

The separate real OpenSSH regression again rejected both parent-substitution cases on all three channels and left the outside directory intact. The genuine production connection policy verified files through one, two and three channels with throwaway OpenSSH servers configured for `MaxSessions` 1, 2 and 10 respectively. The expected optional-channel refusals were handled through fallback. The regression log `optimized/openssh-race-regression.log` has SHA-256 `12f97e2304aa1d3cc7157130b5d83859e011808e910a827589fb02b26cf34a28`. These are local workflow-equivalent checks on the implementation working tree. A hosted CI run requires a later committed revision.

### Repeated private staging experiment

The optional private-stage comparison was repeated on the same disposable OpenSSH transport, at nominal 160 ms with a verified median `lstat` RTT of 169.211 ms. The two variants each staged the identical 4,216 B nested payload, 14,711 B commit-bound manifest and two empty probe files. The trial order alternated. Checks covered exclusive creation, read-back hashes, mode bits, the atomic probe rename and full private-directory cleanup. Common channel setup and private-directory creation/cleanup were outside each timed interval.

| Private staging variant | Individual times (s) | Median (s) | Median summed SFTP (s) | Median SFTP union (s) | Calls |
| --- | ---: | ---: | ---: | ---: | ---: |
| Serial | 13.235, 13.321, 13.338 | 13.321 | 13.298 | 13.298 | 77 |
| Two channels | 13.186, 13.167, 13.206 | 13.186 | 24.465 | 13.175 | 77 |

All six trials passed with identical operation and transfer vectors. The median wall difference was 0.134 s (1.01%) while summed client durations increased substantially during overlap. The repeated experiment supports retaining serial private staging for this workload and preserving the existing mutation and recovery boundaries. The script `staging-evaluation.py` and raw result `optimized/staging-evaluation.log` (SHA-256 `cd65b38e8d5b765528e532a9fa48784c20f711dfbff23e2db4186ff07aaf001b`) are retained with the final evidence.

The third-review corrections and regressions address both additional validation findings in [Issue #153](https://github.com/zhunkoff/world-illustrated/issues/153). The independently verified matrix and full local CI-equivalent checks passed with the deployment implementation unchanged and identical generated site output. The controlled measurements meet the applicable budgets, while the actual protected production active-job target still requires separately approved nested-file and repeat-publication observations. Other outstanding production criteria in [Issue #149](https://github.com/zhunkoff/world-illustrated/issues/149) and [Issue #120](https://github.com/zhunkoff/world-illustrated/issues/120) remain pending. No production deployment or issue-state change was performed in this session.

## Issue #153 fourth review corrections and repeated benchmark

### Independent protocol, timing, staging and recovery-archive evidence

The fourth review reproduced four remaining gaps in the host-side benchmark validation. With all relative and absolute intervals consistently adjusted, a nonempty manifest read could be reduced to one microsecond and the measured publication time shortened accordingly. The host also accepted entirely removed SFTP protocol-request counters, staged content reported at an unchanged live path, an operation lock reported outside the document root, nonempty atomic-overwrite probes, and a zero-size recovery ZIP with an invalid SHA-256. These findings concerned the validation harness. The production deployment implementation is unchanged from the first review correction.

Each native SFTP API call now retains its completed protocol requests and responses with the channel, phase, verification pass, request sequence, scope, actual packet path or file handle, request offset and length for data transfers, response status, observed payload size and monotonic interval. The worker and host reconcile these records against the independent native calls, verified file uploads and downloads, known file-handle modes, verification-pass evidence and the reported request vector. The pinned Paramiko client reads complete files in 8,192 B chunks followed by EOF and writes in chunks of at most 32,768 B. The host checks both chunk sequences, contiguous offsets, request sizes and actual returned bytes, so removing or collapsing individual protocol requests cannot preserve completion by changing the aggregate counters alone. The chronological packet intervals must fit their native calls and each serial channel must account for its consecutive request identifiers. Physical checks apply the shaped profile's round-trip and payload serialization lower bounds to each observed request/response pair as well as the existing independent call and command bounds. Successful HTTP bodies must also respect the configured transfer rate. A local buffered operation is not assigned a network request unless it actually performs one, which preserves the valid empty-file write case.

The shared staged-upload verifier now enforces the exact operation-lock path, the private staging directory name and numbered inventory, role-specific pending/probe/replacement paths, a separate retention staging directory where applicable, and the empty-payload SHA-256 for both atomic-overwrite probes. The worker continues validating the actual contents against the verified workload. The host independently reconstructs the expected roles, payloads and private layout from the same authenticated input fixture and observed synthetic lock/retention JSON. The observed paths, actual protocol file handles, verified read-backs and expected live paths must agree.

The exact local recovery ZIP used in each measured artifact handoff is retained outside the measured commands and archive interval, in a directory adjacent to the JSON result named `<result.json>.<benchmark-run-id>.archives/`. The host checks the complete archive inventory against the requested matrix, authenticates the actual retained ZIP size and SHA-256, and opens and verifies every regular compressed member through that same archive handle. Expected member paths, lengths and SHA-256 values are derived independently from the authenticated before/after fixture, canonical plan JSON, both release manifests and every changed/removed prior file. Both the actual worker-generated archive and its independently verified member identities are retained for subsequent read-back. Compression and ZIP metadata may vary between observations. Comparisons therefore require identical verified recovery contents and individual archive authentication, with the observed compressed bytes recorded for each sample. Existing recovery validation and transaction boundaries remain in force.

Seven new regression tests cover consistent selective command/packet compression, a physically impossible HTTP body transfer, removed request counters and missing native-call packets, collapsed read packets and inconsistent file-handle attribution, relocated staging and lock paths, nonempty probes with consistent hashes and totals, and both forged archive identities and a modified recovery member with a recomputed archive digest. The final targeted suite passed all 225 tests (33.599 s) in the network-isolated pinned runtime. Previously added regression cases remain covered.

### Completed measurement and independent evidence validation

The repeated matrix ran on 29 December 2026 UTC from 19:32:59 to 21:20:21, using the same sequential isolated OpenSSH harness and authenticated source fixture for all variants. The environment used pinned `linux/amd64` build image `ghcr.io/zhunkoff/world-illustrated-build-env@sha256:4232074a4a1c6cdd2b9373ed898981429e41d6e7072471c6a7dd10cf25b772a9`, benchmark image `sha256:69c8bb2a751d8b36d636c9ee444f4c2c14f051571f8dbe3b0120864611bb0bf4`, recipe SHA-256 `e439bc49348e96eb5e9b84ca32f6eef1002afa6ada147e7f0e18d0fd70ed7220`, Python 3.13.5, Paramiko 3.5.1, OpenSSH 10.0p2 Debian-7+deb13u4 and Linux 6.12.54-linuxkit on x86_64. The authenticated CI artifact `18119740514` from run `52458592465` at source SHA `7ce8f0b6039ed6f6ad48d084600f7d2736f28d95` is unchanged. Its ZIP SHA-256 is `15ee682b2df93ce29930a657482ad79777230e6265c08181a5c942ef17e24582`, the source manifest SHA-256 is `1001145c27f3efdaeef6d8b1f849bda32de473904d9261ffd6bcb89841b71635`, the artifact metadata SHA-256 is `81241b048a3c6239c27592a732b034f1a4316064690d90aa3c71b91fd7741e73`, and the workflow-run metadata SHA-256 is `fea0af9ee82034da9f32c5c35198e2dcd5778c77775b9adc3245ba75b450d2da`.

All 188 observations completed, including the three baseline and seven optimized functional smoke observations, the 88 matched baseline and 88 optimized observations and the two directory-only observations. All 15 JSON results have externally verified `complete: true`. The repeat/root/nested smoke counts reproduce 463/562/642 baseline and 464/563/606 optimized SFTP calls. The complete independent post-run read-back revalidated every result and matched all 88 pairs, including fixture deltas, affected and canonical hashes, final release audit, backup inventory, manifest identities and content/control transfer vectors. Recovery content/control traffic matched too. The host verified 242,034 native SFTP calls with 460,089 actual protocol request/response pairs including 232,903 read/write requests and 1,914,493,236 payload bytes across the complete matrix. All 114,650 shaped packet intervals met the configured physical bounds. The minimum measured excess above the nominal RTT was 0.842 ms and the minimum excess above the packet payload's configured serialization time was 6.842 ms. The 188 actual ZIPs total 172,530,196 bytes, and the independently reconstructed expected files match all retained archive members. The 383 deployment command and 188 local handoff windows remain chronological and reconciled with the active duration.

On in-memory copies of the final real 160 ms report, the host rejected all fourteen earlier review alterations and seven additional alterations reproducing the fourth-review findings. It rejected fully removed wire counters, relocation of staged content to `robots.txt` and of the lock outside the document root, both nonempty overwrite probes with reconciled counters, an empty archive with invalid SHA-256, and selective compression of a real 14,711 B manifest read from 0.506268 s to one microsecond with all packet, call, phase, absolute and aggregate intervals rewritten consistently. The latter would shorten the measured publication from 107.421025 to 106.914758 s. The packet-level RTT check rejected it. The negative-evidence driver was adjusted to transform the new packet intervals during the older compression scenarios and to read back the correct report path at the end. The final run rejected all 21 cases, and the original JSON SHA-256 remained `bed48ffdd46c52e883b044b890a366a705ccb9187cdd6b839530c84fb239c168`. The complete read-back log SHA-256 is `ef19b890e93fa707e2040729b3d4233e0748c5d83cf95f12d51363b16ca2ab08`, and the final negative-evidence log SHA-256 is `c4a2a686ed5b8b53e169958e4639d92603928d3e4e291f9caeafb41225ff169e`.

### Corrected high-delay repeat and single-file results

| Profile | Path | Baseline individual times (s) | Directory-only individual times (s) | Final individual times (s) | Baseline median (s) | Final median (s) | Change (%) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| wan-110ms | repeat | 62.568, 60.733 | — | 63.853, 63.975 | 61.650 | 63.914 | +3.7% |
| wan-110ms | single-file | 75.479, 75.834 | — | 70.612, 70.571 | 75.656 | 70.591 | -6.7% |
| wan-110ms | single-nested-file | 85.393, 85.553 | — | 75.364, 75.457 | 85.473 | 75.411 | -11.8% |
| wan-160ms | repeat | 89.514, 89.414 | — | 90.711, 90.638 | 89.464 | 90.675 | +1.4% |
| wan-160ms | single-file | 105.070, 104.606 | — | 100.789, 100.780 | 104.838 | 100.785 | -3.9% |
| wan-160ms | single-nested-file | 120.530, 121.088 | 114.651, 114.627 | 107.272, 107.421 | 120.809 | 107.347 | -11.1% |

### Calibration and setup

| Profile | Variant | Calibration | Median lstat (ms) | Min–max (ms) | 1 MiB upload (s / Mbit/s) | 1 MiB download (s / Mbit/s) |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| loopback | baseline | before | 0.162 | 0.150–0.182 | 0.895 / 9.368 | 0.246 / 34.134 |
| loopback | baseline | after | 0.181 | 0.107–0.511 | 0.928 / 9.041 | 0.265 / 31.693 |
| loopback | optimized | before | 0.177 | 0.163–0.245 | 0.946 / 8.871 | 0.262 / 32.030 |
| loopback | optimized | after | 0.191 | 0.170–0.308 | 0.894 / 9.381 | 0.250 / 33.586 |
| wan-6ms | baseline | before | 9.975 | 8.475–11.007 | 1.730 / 4.849 | 1.754 / 4.783 |
| wan-6ms | baseline | after | 9.805 | 8.208–10.327 | 1.730 / 4.849 | 1.781 / 4.710 |
| wan-6ms | optimized | before | 10.016 | 8.742–11.463 | 1.735 / 4.834 | 1.776 / 4.724 |
| wan-6ms | optimized | after | 9.236 | 7.126–10.561 | 1.736 / 4.832 | 1.748 / 4.800 |
| wan-6ms-scale | baseline | before | 9.724 | 8.813–11.003 | 1.737 / 4.829 | 1.794 / 4.676 |
| wan-6ms-scale | baseline | after | 9.973 | 8.121–11.433 | 1.749 / 4.795 | 1.769 / 4.743 |
| wan-6ms-scale | optimized | before | 10.027 | 8.400–10.586 | 1.752 / 4.787 | 1.856 / 4.519 |
| wan-6ms-scale | optimized | after | 10.041 | 8.232–11.164 | 1.750 / 4.795 | 1.751 / 4.791 |
| wan-20ms | baseline | before | 25.998 | 24.698–28.226 | 3.085 / 2.719 | 4.199 / 1.998 |
| wan-20ms | baseline | after | 26.130 | 23.868–28.960 | 3.078 / 2.725 | 4.187 / 2.003 |
| wan-20ms | optimized | before | 26.627 | 23.978–28.999 | 3.044 / 2.756 | 4.107 / 2.042 |
| wan-20ms | optimized | after | 26.812 | 24.392–29.436 | 3.056 / 2.745 | 4.286 / 1.957 |
| wan-110ms | baseline | before | 118.548 | 115.081–122.682 | 8.874 / 0.945 | 16.471 / 0.509 |
| wan-110ms | baseline | after | 119.608 | 114.408–122.917 | 8.842 / 0.949 | 16.427 / 0.511 |
| wan-110ms | optimized | before | 120.286 | 115.234–122.700 | 8.860 / 0.947 | 16.447 / 0.510 |
| wan-110ms | optimized | after | 120.561 | 114.502–123.235 | 8.865 / 0.946 | 16.423 / 0.511 |
| wan-160ms | baseline | before | 169.776 | 163.672–172.786 | 12.215 / 0.687 | 23.244 / 0.361 |
| wan-160ms | baseline | after | 169.125 | 166.079–174.219 | 12.170 / 0.689 | 23.308 / 0.360 |
| wan-160ms | directory-only | before | 168.663 | 164.502–172.276 | 12.174 / 0.689 | 23.192 / 0.362 |
| wan-160ms | directory-only | after | 169.929 | 164.984–174.440 | 12.191 / 0.688 | 23.294 / 0.360 |
| wan-160ms | optimized | before | 168.785 | 164.082–174.293 | 12.171 / 0.689 | 23.259 / 0.361 |
| wan-160ms | optimized | after | 169.944 | 166.335–174.744 | 12.198 / 0.688 | 23.429 / 0.358 |

The nested-file phase counts below include both commands. Each cell gives total client calls (lstat/normalize), median summed SFTP seconds and median elapsed SFTP seconds. Phase medians are calculated independently across individual samples.

| Profile | Phase | Baseline calls / sum / elapsed | Directory-only calls / sum / elapsed | Final calls / sum / elapsed |
| --- | --- | ---: | ---: | ---: |
| wan-110ms | other | 54 (23/17) / 6.766 / 6.766 | — | 60 (25/21) / 7.506 / 7.506 |
| wan-110ms | preparation_backup | 140 (67/47) / 17.766 / 17.766 | — | 125 (56/43) / 20.859 / 14.447 |
| wan-110ms | staging_publish | 304 (140/95) / 37.893 / 37.893 | — | 289 (129/91) / 40.862 / 34.430 |
| wan-110ms | verification | 96 (45/33) / 12.393 / 12.393 | — | 84 (36/30) / 20.326 / 7.725 |
| wan-110ms | finalization | 48 (24/14) / 6.347 / 6.347 | — | 48 (24/14) / 6.166 / 6.166 |
| wan-160ms | other | 54 (23/17) / 9.605 / 9.605 | 54 (23/17) / 9.703 / 9.703 | 60 (25/21) / 10.705 / 10.705 |
| wan-160ms | preparation_backup | 140 (67/47) / 25.071 / 25.071 | 125 (56/43) / 22.837 / 22.837 | 125 (56/43) / 29.771 / 20.482 |
| wan-160ms | staging_publish | 304 (140/95) / 53.960 / 53.960 | 289 (129/91) / 51.663 / 51.663 | 289 (129/91) / 58.479 / 49.343 |
| wan-160ms | verification | 96 (45/33) / 17.584 / 17.584 | 84 (36/30) / 15.600 / 15.600 | 84 (36/30) / 29.633 / 11.183 |
| wan-160ms | finalization | 48 (24/14) / 8.981 / 8.981 | 48 (24/14) / 9.020 / 9.020 | 48 (24/14) / 8.827 / 8.827 |

Median exclusive phase wall times for the nested-file workload (seconds). Other includes work outside the explicit phases of each command, including SSH setup; the separately timed local handoff is listed below.

| Profile | Phase | Baseline | Directory-only | Final |
| --- | --- | ---: | ---: | ---: |
| wan-110ms | other | 9.539 | — | 11.064 |
| wan-110ms | preparation_backup | 18.054 | — | 14.784 |
| wan-110ms | staging_publish | 38.034 | — | 34.565 |
| wan-110ms | verification | 13.445 | — | 8.774 |
| wan-110ms | finalization | 6.395 | — | 6.217 |
| wan-160ms | other | 13.302 | 13.534 | 15.541 |
| wan-160ms | preparation_backup | 25.347 | 23.144 | 20.822 |
| wan-160ms | staging_publish | 54.094 | 51.804 | 49.474 |
| wan-160ms | verification | 19.036 | 17.078 | 12.624 |
| wan-160ms | finalization | 9.026 | 9.071 | 8.880 |

Per-phase operation counts for the 160 ms nested scenario are shown as baseline → directory-only → final. The two samples in each variant have the same counts.

| Operation | Other | Preparation and backup | Staging and publication | Verification | Finalization |
| --- | ---: | ---: | ---: | ---: | ---: |
| `chmod` | 1 → 1 → 1 | 1 → 1 → 1 | 5 → 5 → 5 | 0 → 0 → 0 | 0 → 0 → 0 |
| `close` | 4 → 4 → 4 | 8 → 8 → 8 | 19 → 19 → 19 | 6 → 6 → 6 | 3 → 3 → 3 |
| `lstat` | 23 → 23 → 25 | 67 → 56 → 56 | 140 → 129 → 129 | 45 → 36 → 36 | 24 → 24 → 24 |
| `mkdir` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `normalize` | 17 → 17 → 21 | 47 → 43 → 43 | 95 → 91 → 91 | 33 → 30 → 30 | 14 → 14 → 14 |
| `open` | 4 → 4 → 4 | 8 → 8 → 8 | 19 → 19 → 19 | 6 → 6 → 6 | 3 → 3 → 3 |
| `posix_rename` | 0 → 0 → 0 | 0 → 0 → 0 | 3 → 3 → 3 | 0 → 0 → 0 | 0 → 0 → 0 |
| `read` | 3 → 3 → 3 | 7 → 7 → 7 | 14 → 14 → 14 | 6 → 6 → 6 | 3 → 3 → 3 |
| `remove` | 1 → 1 → 1 | 1 → 1 → 1 | 1 → 1 → 1 | 0 → 0 → 0 | 1 → 1 → 1 |
| `rename` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `rmdir` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `write` | 1 → 1 → 1 | 1 → 1 → 1 | 5 → 5 → 5 | 0 → 0 → 0 | 0 → 0 → 0 |

| Profile | Variant | SSH connections (count / median s) | SFTP session opens (count / median s) | Local artifact handoff, median s | Public HTTP union, median s |
| --- | --- | ---: | ---: | ---: | ---: |
| wan-110ms | baseline | 2 / 1.991 | 2 / 0.740 | 0.005 | 0.952 |
| wan-110ms | optimized | 2 / 2.041 | 4 / 1.473 | 0.006 | 0.966 |
| wan-160ms | baseline | 2 / 2.635 | 2 / 1.025 | 0.004 | 1.368 |
| wan-160ms | directory-only | 2 / 2.738 | 2 / 1.048 | 0.008 | 1.375 |
| wan-160ms | optimized | 2 / 2.706 | 4 / 2.081 | 0.006 | 1.363 |

Repeat, nested and root operation counts and transferred bytes in the WAN scenarios (15 materials). The per-variant observations agree across the two profiles and both repetitions.

| Variant | Path | Total | lstat | normalize | open/close | read/write | mkdir/rmdir | chmod | posix_rename/rename/remove | Content up/down (B) | Control up/down (B) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| baseline | repeat | 463 | 214 | 138 | 32/32 | 26/6 | 1/1 | 6 | 2/1/4 | 0 / 16,275 | 15,072 / 148,290 |
| baseline | single-file | 562 | 259 | 166 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 89 / 16,846 | 15,072 / 148,290 |
| baseline | single-nested-file | 642 | 299 | 206 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 4,216 / 43,803 | 15,072 / 148,290 |
| directory-only | single-nested-file | 600 | 268 | 195 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 4,216 / 43,803 | 15,072 / 148,290 |
| optimized | repeat | 464 | 211 | 142 | 32/32 | 26/6 | 1/1 | 6 | 2/1/4 | 0 / 16,275 | 15,072 / 148,290 |
| optimized | single-file | 563 | 256 | 170 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 89 / 16,846 | 15,072 / 148,290 |
| optimized | single-nested-file | 606 | 270 | 199 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 4,216 / 43,803 | 15,072 / 148,290 |

### Repeated matched scenario matrix and scaling

The entries list every individual measured active interval. The operation and content-transfer counts are invariant within each set of repetitions. Recovery integrity is verified separately in the interrupted scenario.

| Profile | Materials | Scenario | Baseline times (s) | Final times (s) | Median change | Baseline → final calls | Content up/down (B), baseline → final |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| loopback | 15 | repeat | 0.769, 0.698, 0.684 | 0.701, 0.650, 0.640 | -6.9% | 463 → 464 | 0 / 16,275 (both) |
| loopback | 15 | single-file | 0.732, 0.726, 0.691 | 0.697, 0.702, 0.734 | -3.2% | 562 → 563 | 89 / 16,846 (both) |
| loopback | 15 | single-nested-file | 0.770, 1.000, 0.787 | 0.687, 0.677, 0.691 | -12.7% | 642 → 606 | 4,216 / 43,803 (both) |
| loopback | 15 | guide-update | 4.554, 4.579, 4.463 | 4.417, 5.375, 4.426 | -2.8% | 1655 → 1456 | 1,321,423 / 9,265,340 (both) |
| loopback | 15 | interrupted | 3.282, 3.300, 3.280 | 3.218, 3.258, 3.210 | -1.9% | 1014 → 915 | 1,321,423 / 5,389,697 (both) |
| loopback | 15 | guide-update-large | 17.958, 17.941, 17.922 | 17.280, 18.595, 17.142 | -3.7% | 1655 → 1456 | 5,954,805 / 41,699,014 (both) |
| loopback | 15 | guide-add | 3.175, 3.129, 3.212 | 4.286, 3.189, 3.182 | +0.4% | 1646 → 1615 | 1,350,460 / 4,178,095 (both) |
| loopback | 16 | guide-delete | 2.423, 3.536, 2.478 | 2.336, 2.359, 2.334 | -5.7% | 1676 → 1495 | 27,610 / 5,500,945 (both) |
| loopback | 15 | css | 2.308, 2.500, 2.488 | 2.201, 2.188, 2.173 | -12.1% | 5936 → 4920 | 267,929 / 1,885,184 (both) |
| loopback | 100 | repeat | 2.124, 2.059, 2.062 | 2.114, 2.005, 1.989 | -2.8% | 463 → 464 | 0 / 16,275 (both) |
| loopback | 100 | single-file | 2.249, 2.294, 2.210 | 1.982, 2.004, 2.168 | -10.9% | 562 → 563 | 89 / 16,846 (both) |
| loopback | 100 | single-nested-file | 2.156, 2.239, 2.239 | 2.156, 2.057, 2.061 | -8.0% | 642 → 606 | 4,216 / 43,803 (both) |
| loopback | 100 | guide-update | 5.912, 5.942, 5.909 | 5.802, 5.881, 7.110 | -0.5% | 1655 → 1456 | 1,321,423 / 9,265,340 (both) |
| loopback | 100 | guide-update-large | 19.219, 19.272, 19.198 | 18.990, 19.566, 19.022 | -1.0% | 1655 → 1456 | 5,954,805 / 41,699,014 (both) |
| loopback | 1000 | repeat | 27.004, 17.922, 17.857 | 20.453, 16.802, 18.344 | +2.4% | 463 → 464 | 0 / 16,275 (both) |
| loopback | 1000 | single-file | 20.456, 20.536, 22.237 | 22.479, 23.818, 20.916 | +9.5% | 562 → 563 | 89 / 16,846 (both) |
| loopback | 1000 | single-nested-file | 23.080, 21.655, 21.465 | 20.930, 21.656, 21.442 | -1.0% | 642 → 606 | 4,216 / 43,803 (both) |
| loopback | 1000 | guide-update | 25.944, 25.991, 25.036 | 25.028, 26.476, 24.189 | -3.5% | 1655 → 1456 | 1,321,423 / 9,265,340 (both) |
| loopback | 1000 | guide-update-large | 38.076, 38.676, 37.470 | 36.528, 37.361, 41.021 | -1.9% | 1655 → 1456 | 5,954,805 / 41,699,014 (both) |
| wan-6ms | 15 | repeat | 6.143, 6.025 | 6.133, 6.068 | +0.3% | 463 → 464 | 0 / 16,275 (both) |
| wan-6ms | 15 | single-file | 7.193, 7.191 | 6.720, 6.687 | -6.8% | 562 → 563 | 89 / 16,846 (both) |
| wan-6ms | 15 | single-nested-file | 8.162, 8.266 | 7.183, 7.120 | -12.9% | 642 → 606 | 4,216 / 43,803 (both) |
| wan-6ms | 15 | guide-update | 36.176, 31.263 | 31.014, 31.209 | -7.7% | 1655 → 1456 | 1,321,423 / 9,265,340 (both) |
| wan-6ms | 15 | guide-update-large | 96.951, 101.172 | 90.020, 90.818 | -8.7% | 1655 → 1456 | 5,954,805 / 41,699,014 (both) |
| wan-6ms | 15 | guide-add | 27.832, 27.798 | 25.144, 25.159 | -9.6% | 1646 → 1615 | 1,350,460 / 4,178,095 (both) |
| wan-6ms | 15 | css | 67.552, 68.011 | 48.663, 48.772 | -28.1% | 5936 → 4920 | 267,929 / 1,885,184 (both) |
| wan-6ms-scale | 100 | single-file | 9.823 | 9.310 | -5.2% | 562 → 563 | 89 / 16,846 (both) |
| wan-6ms-scale | 100 | single-nested-file | 10.759 | 9.638 | -10.4% | 642 → 606 | 4,216 / 43,803 (both) |
| wan-6ms-scale | 1000 | single-file | 39.548 | 43.887 | +11.0% | 562 → 563 | 89 / 16,846 (both) |
| wan-6ms-scale | 1000 | single-nested-file | 41.193 | 42.093 | +2.2% | 642 → 606 | 4,216 / 43,803 (both) |
| wan-20ms | 15 | css | 173.223 | 125.373 | -27.6% | 5936 → 4920 | 267,929 / 1,885,184 (both) |

| Materials | Scenario | Baseline → final control upload (B) | Baseline → final control download (B) | Manifest before/after (B) |
| ---: | --- | ---: | ---: | ---: |
| 15 | repeat | 15,072 → 15,072 | 148,290 → 148,290 | 14,711/14,711 |
| 15 | single-file | 15,072 → 15,072 | 148,290 → 148,290 | 14,711/14,711 |
| 15 | single-nested-file | 15,072 → 15,072 | 148,290 → 148,290 | 14,711/14,711 |
| 100 | repeat | 91,402 → 91,402 | 911,590 → 911,590 | 91,041/91,041 |
| 100 | single-file | 91,402 → 91,402 | 911,590 → 911,590 | 91,041/91,041 |
| 100 | single-nested-file | 91,402 → 91,402 | 911,590 → 911,590 | 91,041/91,041 |
| 1000 | repeat | 899,602 → 899,602 | 8,993,590 → 8,993,590 | 899,241/899,241 |
| 1000 | single-file | 899,602 → 899,602 | 8,993,590 → 8,993,590 | 899,241/899,241 |
| 1000 | single-nested-file | 899,602 → 899,602 | 8,993,590 → 8,993,590 | 899,241/899,241 |

| Interrupted rollback (15 materials) | Baseline individual times (s) | Final individual times (s) | Baseline → final calls |
| --- | ---: | ---: | ---: |
| loopback | 3.847, 3.841, 3.810 | 3.785, 3.737, 3.796 | 1400 → 1240 |

### Interpretation of the repeated observations

At nominal RTT 160 ms, the nested-file median decreased from 120.809 s to 114.639 s with directory consolidation, then to 107.347 s with bounded parallel verification. The measured savings are 6.170 s and a further 7.292 s, or 13.462 s combined (11.1%). Client operation counts were 642, 600 and 606 respectively, with identical uploaded/downloaded content (4,216/43,803 B) and control bytes. The median SFTP elapsed unions were 115.200, 108.824 and 100.539 s. For the final variant the summed duration was 137.414 s, showing 36.875 s of overlapping call time. Median SSH setup including session opens was 3.660, 3.786 and 4.787 s. Realized staging `lstat` medians were 169.019/168.568 ms for baseline, 169.576/169.650 ms for directory-only and 170.092/170.059 ms for the final variant. This reproduces the substantial earlier measured savings on the same deployment code with the strengthened protocol evidence and exact recovery archives. The optimized 160 ms single-nested times were 107.272 and 107.421 s, both within the controlled budget. The root-file median improved from 104.838 to 100.785 s (3.9%).

At nominal 110 ms the nested median decreased from 85.473 to 75.411 s (11.8%), and the root-file median decreased from 75.656 to 70.591 s (6.7%). The repeat medians increased from 61.650 to 63.914 s at 110 ms (3.7%) and from 89.464 to 90.675 s at 160 ms (1.4%). The baseline 110 ms repeat observations themselves differed by 1.835 s. The additional session opens and realized network and scheduling variability contribute to the elapsed comparison. At nominal 6 ms the repeat median increased by 0.3%, the nested median decreased by 12.9%, and the CSS median decreased by 28.1%. The 20 ms CSS publication decreased from 173.223 to 125.373 s (27.6%). The 1000-material single observations at nominal 6 ms were slower for the root-file and nested-file workloads (11.0% and 2.2% respectively). The loopback median regressions were 0.4% for adding a guide at current size, 2.4% for repeat at 1000 materials and 9.5% for a root-file change at 1000 materials. All measured timing deviations are retained in the matrix above. The observed content transfers and client operation vectors remained independent of collection size for equivalent small deltas, with growing manifest metadata costs explicitly recorded. Interrupted publication and rollback preserved verified integrity and matching recovery payloads.

The slowest optimized current-size controlled observations were 90.711 s for repeat, 100.789 s for a root-file change, 107.421 s for a nested-file change, 31.209 s and 90.818 s for the representative and largest guide updates, 25.159 s for a bilingual addition and 125.373 s for CSS. All current-size controlled budgets applicable to the profiles and workloads exercised were met. The active interval includes the real isolated deployment commands, channel setup, local compressed recovery archive handoff and timing instrumentation. Evidence retention, host reconstruction and independent inventory audits are outside that measured interval. Production adds runner/runtime overhead, actual artifact-service and GitHub API calls, public HTTPS/TLS and hosting/network conditions. The prior approved nested-file production deployment took 145 s. Its 120 s production active-job criterion and repeat-publication reconfirmation remain pending separately approved real measurements, along with the remaining production criteria in Issues #149 and #120.

### Evidence and reproduction

The exact source snapshots, all completed JSON observations and corresponding retained recovery archives, authenticated input ZIP and API metadata, logs and executable local reproduction scripts are retained in `build/issue-153-review-wire-evidence.arqb0crg/`. The ZIP inventory digest in the table is the SHA-256 of compact JSON containing the sorted list by filename of each archive's relative name, observed byte size and SHA-256. Every entry was calculated directly from the retained ZIP and reconciled with the corresponding JSON observation. The JSON files preserve the matching run identifier used to locate their archive directories.

| Result | Samples | Host verification | SHA-256 | Recovery ZIP bytes | ZIP inventory SHA-256 |
| --- | ---: | --- | --- | ---: | --- |
| `baseline/loopback.json` | 57 | complete | `2e17dc65c687cab42e363a4c1b35b1b6e30c8c20161d823f03e0a7ddf989d7d4` | 71,827,308 | `b6e28a29ba1c94c0e88543b6332bfa130f4b36dbc224434aad4dc7801c3919db` |
| `baseline/wan-6ms.json` | 14 | complete | `604da7dc77ef100320e23bf288f5cdf3ae6128d0daca22f683ff413ddb6319da` | 10,193,416 | `e69f8eb8d3055803915526bfcae1341703f20641cfd94091d99fb46eefe11419` |
| `baseline/wan-6ms-scale.json` | 4 | complete | `e6b47b26de167a80dc9b5460628cdded93c88eb596f0ecdbfc4ce3f2b634a115` | 3,124,562 | `df0ff3f599a469dba442b8962bdf00e1fbd4b18a1b9cfb41e7ec64edd7a8936f` |
| `baseline/wan-20ms.json` | 1 | complete | `deca26a97630ad7b75d241996fc291085b73b93fe3c964d241e515457c311ff1` | 101,334 | `adfb2d01f1c152f14773ac6738cbb2a32723e0bd3b48ac3d6af40c81cbad4d3c` |
| `baseline/wan-110ms.json` | 6 | complete | `fd34b4bf049ec3d086adef0f648087911bd1ccdf7fa98ae1f1ea3b785f439817` | 114,742 | `d72db7211b6a4032c736eb0982de7ebc21130008bb5fc2df13f527ec9a1d2899` |
| `baseline/wan-160ms.json` | 6 | complete | `10e54de98637cc649f693504e5d5136b15488f4c44e09946129e6d66d39488fa` | 114,742 | `9ed30844948849b9a28ef9c3fb3cfe5399ca6df6de15a8dfada34d716c04896e` |
| `optimized/loopback.json` | 57 | complete | `12953faa60cc8b0ceab674a73946d10c5638a972d17e86d50844ce688a694a91` | 71,827,308 | `e685bf374070fee90dd1497493ecbb7557c9532a336cc7496cbbbedbf17b5f73` |
| `optimized/wan-6ms.json` | 14 | complete | `4e1134bed6a0f96381b3a71295eac88466abdea7393c13b1dc72d0f0f187a126` | 10,193,416 | `bbb0bb29e6637555eab7e5c84d4e19297077d5a5fed7fa65d17019e7d528419d` |
| `optimized/wan-6ms-scale.json` | 4 | complete | `2d7bd051db9d78fa355127d589efb73288d508608062c668bebbf220349ed169` | 3,124,562 | `75e2958236bcf7c82e7e3791def29824130fa6dbca1a2c7e602561934153aab8` |
| `optimized/wan-20ms.json` | 1 | complete | `9690c6e457c04e2592ca9dbc9ebcdc7deccb09b62e3571684210625f2d234fc2` | 101,334 | `f18bb9a2d8993ceaefb5192446d94879489b3309b48743dc0c0410051c354f94` |
| `optimized/wan-110ms.json` | 6 | complete | `23d350554506ecd44bf1a0a8f08c8fc5de939c16377eb31abd7664ca2168c57d` | 114,742 | `793af2ccf48a7a7a45d0d10c2a72060318cbca97a7d80e314bdc2ccb6dd1e56c` |
| `optimized/wan-160ms.json` | 6 | complete | `bed48ffdd46c52e883b044b890a366a705ccb9187cdd6b839530c84fb239c168` | 114,742 | `66b4d7ac9b69d46042970b19f583381376b69b51891e3ae5e5a688c85283b1e8` |
| `directory-only/wan-160ms.json` | 2 | complete | `9f2c49f641d2e4ffe1d992047e8eeaddc7ec935073fd6e35e6c72f04f81bc4fd` | 40,023 | `6d5507193f3f90994f50cb3cfaf4874f62fa1cf1eb75fb3cf927d65d662510b0` |
| `baseline/smoke.json` | 3 | complete | `0213049c63c47c4c6ca6a2a2e83622134d51212ee9d88d02b32cf587accc74cf` | 57,370 | `f0338453b3fc51b148b79504e686549652282e26955225e21b9d163c17c8a02f` |
| `optimized/smoke.json` | 7 | complete | `41fe78984e6678b382d22b1b386d2a7679dcf19f4ae53b19fbb17c6d12d2f0e0` | 1,480,595 | `4af78c728f2f35bb2f948263b3791d56853e7378ed4474b7bd8ab1981f1bd24f` |

| Source variant | `deploy_site.py` SHA-256 | `benchmark_deployment.py` SHA-256 |
| --- | --- | --- |
| baseline | `d7de275ddd0ca71860bf7d19d42c88d0192a8ced5035fdf49ffc8acd6fc58e69` | `1849abe131d4bc380246203d4ea76bb0e9989462a85900b989b93d1e8c9bedcb` |
| directory-only | `d0226317ec4fed5ca172e28fd124c50a942b68c0cc0a935fb8171fae13adf620` | `1849abe131d4bc380246203d4ea76bb0e9989462a85900b989b93d1e8c9bedcb` |
| optimized | `36d683d908acab99191c7a10344f695d16cfcd8013f850dbc0f19b12a1cccc80` | `1849abe131d4bc380246203d4ea76bb0e9989462a85900b989b93d1e8c9bedcb` |

The shared launcher SHA-256 for the measured source snapshots is `c4908812364afe6b03fa08fa709f0a3a38c70662aaf0a20b8be1c1dd10901378`. The deployment source SHA-256 hashes match the preceding review correction exactly. The retained `run-matrix.sh` records the full invocation order, including smoke observations. `run-all.sh` records the targeted regression, benchmark, read-back and local CI-equivalent sequence. `finish-verification.sh` records the resumed independent negative-evidence and CI checks after the auxiliary mutation driver correction. `verify-evidence.py` independently revalidates all reports and ZIPs and pairs workloads. `verify-negative-evidence.py` exercises all 21 mutations against in-memory copies of the real shaped report. `summarize.py` generates the comparison tables (SHA-256 `469971f94fe0e610c0e0da266b2d7206c5c841155f656c5e4009cee195de504a`), and `evidence-manifest.py` calculates the raw result, ZIP inventory and source snapshot hashes (manifest SHA-256 `9ba8a80c8b26e485cd26220fa1f0aaee443ae2f21b81b3924394a5c3a047d8b1`). Keep each JSON result with its adjacent run-specific archive directory for later verification.

To rerun the matrix using fresh result paths and the retained inputs:

```bash
evidence_dir="$PWD/build/issue-153-review-wire-evidence.arqb0crg"
result_dir=$(mktemp -d "$PWD/build/issue-153-review-wire-replay.XXXXXX")
benchmark() {
  local variant=$1 result=$2
  shift 2
  python3 -B "$evidence_dir/$variant-source/scripts/run_deployment_benchmark.py" \
    --artifact "$evidence_dir/inputs/source.zip" \
    --artifact-metadata "$evidence_dir/inputs/artifact.json" \
    --run-metadata "$evidence_dir/inputs/run.json" \
    --commit 7ce8f0b6039ed6f6ad48d084600f7d2736f28d95 \
    --output "$result_dir/$variant-$result.json" "$@"
}
run_matrix() {
  local variant=$1
  benchmark "$variant" wan-160ms --profile wan-160ms --repeats 2 --sizes 15 \
    --scenarios repeat single-file single-nested-file
  benchmark "$variant" wan-110ms --profile wan-110ms --repeats 2 --sizes 15 \
    --scenarios repeat single-file single-nested-file
  benchmark "$variant" loopback --repeats 3
  benchmark "$variant" wan-6ms --profile wan-6ms --repeats 2 --sizes 15 \
    --scenarios repeat single-file single-nested-file guide-update guide-update-large guide-add css
  benchmark "$variant" wan-6ms-scale --profile wan-6ms --repeats 1 --sizes 100 1000 \
    --scenarios single-file single-nested-file
  benchmark "$variant" wan-20ms --profile wan-20ms --repeats 1 --sizes 15 --scenarios css
}
benchmark baseline smoke --sizes 15 --repeats 1 --scenarios repeat single-file single-nested-file
benchmark optimized smoke --sizes 15 --repeats 1 --scenarios repeat single-file single-nested-file guide-add guide-delete css interrupted
run_matrix baseline
benchmark directory wan-160ms --profile wan-160ms --repeats 2 --sizes 15 --scenarios single-nested-file
run_matrix optimized
```

### Regression and CI-equivalent verification after the fourth review

The final targeted regression suite passed all 225 tests in 33.599 s (log SHA-256 `7aacc32bd343f9ba43ee62835f3d184f205d592d81b961cd2993bb321ad6b3ad`). The full `just build check reproducibility` command passed in the locked `linux/amd64` build environment with networking disabled. The local CI runner verified the same pinned build recipe, used an isolated tag and the immutable built site image `sha256:0d239e2397d5e43a0c4db667987f623aa885d8e66dccc16adaaf7cdf07ed29cc`, and passed all 276 unit tests (66.301 s) and validation of 15 guides in both languages. All five independent reproducibility comparisons passed over 128 paths:

| Reproducibility check | Expected differences | Removed | Added |
| --- | ---: | ---: | ---: |
| Independent clean build | 0 | 0 | 0 |
| CSS change | 33 | 1 | 1 |
| Single material change | 8 | 0 | 0 |
| Base path override | 33 | 0 | 0 |
| Independent preview build | 0 | 0 | 0 |

The complete site output again matches authenticated production [CI artifact 18125361455](https://github.com/zhunkoff/world-illustrated/actions/runs/52472959625) on all 128 paths and SHA-256 values. The `artifact-digest` command returned `87e4b9ba2bdaf33e43cd28456ea865dbc054c8fd32df96c7128fb6260a724134` using the current base commit as the local test source identity. The full site check log SHA-256 is `295a769901255399ed708ee4628b7343f74a012154703cc0ef74edb82131e76a`.

The separate deployment runtime job built image `sha256:7093ab897c392470c1a5da8d8db7fee5ac263700b9e026c65bfa9ac33c6101a8`, packaged the archive (SHA-256 `1192aa700150e2d9326a0a2031ec568f35ede4d7b4c98f1726412be1d1344177`), authenticated and loaded it through the protected wrapper and passed the recovery-metrics smoke test. All 138 network-isolated runtime tests passed (13.309 s, log SHA-256 `400104457e1fd21a2e94a346b7a0b8b4e8aa037cedecc94c6ce2e1c79b6c078d`). The final regression, full site and runtime logs contain no Python traceback. Exact local workflow-equivalent commands and logs are retained in `run-ci.sh` and `ci/`. A hosted GitHub CI run on a committed revision remains a delivery step.

The real OpenSSH regression again rejected both parent-substitution cases on all three channels and left the outside directory intact. The genuine production connection policy verified files through one, two and three channels with disposable servers configured for `MaxSessions` 1, 2 and 10 respectively. The expected optional-channel refusals were handled through fallback. The regression log `optimized/openssh-race-regression.log` has SHA-256 `12f97e2304aa1d3cc7157130b5d83859e011808e910a827589fb02b26cf34a28`.

### Repeated private staging experiment

The optional private-stage comparison was repeated using the same disposable OpenSSH transport at nominal 160 ms with a verified median `lstat` RTT of 171.637 ms. The variants staged the identical 4,216 B nested payload, 14,711 B commit-bound manifest and two empty probe files. The trial order alternated. Checks covered exclusive creation, read-back hashes, mode bits, the atomic probe rename and full private-directory cleanup. Common channel setup and private-directory creation/cleanup were outside each timed interval.

| Private staging variant | Individual times (s) | Median (s) | Median summed SFTP (s) | Median SFTP union (s) | Calls |
| --- | ---: | ---: | ---: | ---: | ---: |
| Serial | 13.722, 13.857, 13.784 | 13.784 | 13.760 | 13.760 | 77 |
| Two channels | 13.708, 13.662, 13.199 | 13.662 | 25.367 | 13.654 | 77 |

All six trials passed with identical operation and transfer vectors. The median wall difference was 0.122 s (0.89%) while summed client durations increased substantially during overlap. The repeated experiment supports retaining serial private staging for this workload and preserving the existing mutation and recovery boundaries. The script `staging-evaluation.py` and raw result `optimized/staging-evaluation.log` (SHA-256 `70dc261f5c6d01d740f35db44ea325b88609e922e2d027aaa34143564e81f868`) are retained with the final evidence.

The fourth-review corrections and regressions address all four findings in [Issue #153](https://github.com/zhunkoff/world-illustrated/issues/153). The independently verified matrix and full local CI-equivalent checks passed with the deployment implementation unchanged and identical generated site output. The controlled measurements meet the applicable budgets and the actual protected production active-job target still requires separately approved nested-file and repeat-publication observations. Other outstanding production criteria in [Issue #149](https://github.com/zhunkoff/world-illustrated/issues/149) and [Issue #120](https://github.com/zhunkoff/world-illustrated/issues/120) remain pending. No production deployment or issue-state change was performed in this session.

## Issue #153 fifth review corrections and integration with Issue #109

### Shared transfer-rate bounds and semantic SFTP evidence

The fifth review found two remaining gaps in the benchmark validator. Individual SFTP request/response and HTTP body intervals, and each command's full duration, satisfied their own transfer-rate bounds even when overlapping HTTP bodies collectively exceeded the configured shared loopback rate. On the preceding real 6 ms result, the eight large-guide response bodies totaling 5,954,805 B could be compressed from 1.105295 s to 0.442118 s with consistent timing and statistics. Their physical minimum at 50 Mbit/s was 0.952769 s. The validator also accepted a final file-absence check with a permission-denied status and an unsuccessful atomic-overwrite probe when the recorded native and measured failure flags agreed.

The validator now groups positive-payload SFTP packet and successful public HTTP response intervals by overlap. It checks every enclosing window within each group, accumulating all transfers entirely contained in that window. Their combined payload must fit the configured single-queue rate with a 1 ms timing tolerance. This covers shorter overloaded windows within a longer connected group as well as a simultaneous group of large bodies. The independently observed native and protocol intervals, individual packet/body limits and whole-command bounds continue to be reconciled with the other timing and payload evidence.

Each native metadata call records its actual path arguments, errno on failure, successful LSTAT mode or canonical REALPATH result. The protocol recorder separately decodes the paths and returned status, mode or canonical name from the Paramiko request and response. Directory handles are tracked from OPENDIR through READDIR and CLOSE. The host checks both representations against the authenticated workload, allowed staging/control paths, real directory and regular-file types, exact successful rename role and destination, and verification-pass interval. A failed absence observation requires native `ENOENT` and protocol `SSH_FX_NO_SUCH_FILE` at the matching path, channel, pass and time. Metadata mutations must succeed. A publish or restore requires exactly one successful POSIX atomic-overwrite probe between the two verified empty private probe files. The expected EOF and close statuses for directory and file reads remain explicit.

Five additional regression methods exercise overlapping HTTP bodies with coherent aggregate statistics, an overloaded subwindow within a longer overlap, final absence status and path substitution, failed or relocated atomic-overwrite probes, and conflicting canonical names or directory types. Both deployment guides describe the amended validation. The changes from the fifth review are confined to benchmark measurement, validation and tests. The production deployment implementation was subsequently updated by the independent Issue #109 integration described below.

### Intermediate verification before the section-page integration

The first repetition used base `e87ca7c436629be517adb2624a35543522c152f3` and the same authenticated historical artifact 18119740514 as the fourth review. It ran from 30 December 2026 05:11:50 to 07:00:07 UTC. All 230 targeted regression tests passed (33.586 s), followed by all 188 observations and independent read-back of all 15 JSON results, 188 retained recovery ZIPs and 88 pairs. All affected and canonical hashes, final release audits, backups and content/control transfer vectors matched. The independent enumeration checked 702,102 enclosing windows of overlapping transfers, with a minimum measured shared-rate margin of 15.157 ms. All 5,176 failed metadata statuses were `NO_SUCH_FILE`, including 112 timestamped absence observations. All 2,980 metadata mutations succeeded, including 195 atomic-overwrite probes.

All 25 negative-evidence cases were rejected. In particular, compressing eight real large-guide public HTTP bodies totaling 5,954,805 B from 1.069487 s to 0.656605 s would have reduced active publication from 87.624988 s to 87.212086 s while preserving each individual response floor. The shared rate check rejected the shorter enclosing window. The coherent final-absence status substitution, path substitution and failed probe were all rejected. The original source reports and their recovery archives remained unchanged.

| Profile | Scenario | Baseline median (s) | Optimized median (s) | Change |
| --- | --- | ---: | ---: | ---: |
| 110 ms | repeat | 60.745 | 63.410 | +4.4% |
| 110 ms | single-file | 73.702 | 70.783 | -4.0% |
| 110 ms | single-nested-file | 83.028 | 74.314 | -10.5% |
| 160 ms | repeat | 89.367 | 90.310 | +1.1% |
| 160 ms | single-file | 107.945 | 100.573 | -6.8% |
| 160 ms | single-nested-file | 121.662 | 107.169 | -11.9% |

The actual evidence is retained in `build/issue-153-review-shared-rate.z97u5g3y`, including `comparison.md` (SHA-256 `f73d13e92b031b0fed121f15e904416e99f320e9a22ef1334b859ae09fcfbb04`), `evidence-manifest.md` (SHA-256 `faabf28fdddb780b53c22ad4d91c2fd97b17c955e066aa7f11e38ebac948e19f`), `verify-evidence.log` (SHA-256 `6dc6ebb6ce2d291f853643e1f6901dafe5aa2c993a07b573fca6cd3ec3a41bc1`) and `verify-negative-evidence.log` (SHA-256 `e1bde86b9a4a1c26e2b349b66fd157ba7b0ffa474350aa6b68b59289219fba37`). The site build passed 285 Python tests and site validation. The independent clean-build comparison passed across all 128 paths. The remainder of that local CI run was intentionally stopped after the new main was detected, in order to repeat CI on the newly requested base.

### Integration with current main and section-aware benchmark fixture

During the first measurement series, [Issue #109](https://github.com/zhunkoff/world-illustrated/issues/109) was merged into main at `fb3761156889e4b3d78de76e13a0d17e9151596b`. The branch and local main were subsequently fast-forwarded to that commit, with the three-way integration preserving both the section-page changes and all existing Issue #153 work. The original pre-integration index and file copies, merge plan and resolved source are retained in `build/issue-153-review-shared-rate.z97u5g3y/integration-109`. The only textual conflict was the import of `ExitStack` and `dataclass` in the benchmark recorder. All 234 targeted tests on the integrated tree passed, including the additional section-path, publication-order and scenario-fixture regressions from Issue #109.

The repeated matrix uses the successful [main CI run 52696035288](https://github.com/zhunkoff/world-illustrated/actions/runs/52696035288) and authenticated site artifact 18219085515 at `fb3761156889e4b3d78de76e13a0d17e9151596b`. The source has 173 independently hashed regular files totaling 27,116,544 bytes, including 36 localized section-page files. Its ZIP SHA-256 is `b99963f079430be073be5394564c3164ee17f2c63e14d6d0d48b23952c4ec2b7`, source release-manifest SHA-256 is `353094fff273a21716dcdbbbe7d513ffe85b48a2c0754f9e681a1f5c9b2d416c`, artifact metadata SHA-256 is `25b23108942f3c49b4a7511ba48436f2ea965aa547ab77b903065a1244f0a6b1`, and run metadata SHA-256 is `3c5496f8a18119cc1105abb04f7d1accd40b1c3ebf3b082e3336bd73076b8139`.

The baseline uses the deployment implementation from the new main. The intermediate directory-only and optimized variants both include the same Issue #109 file allowlist and asset/guide/section/catalog/root publication order. All three execute the same new benchmark and use the same section-aware fixture. The 15-material guide addition and reversed deletion now update the two localized physics-measurement section listings in addition to the bilingual catalog pages and sitemap. The CSS scenario includes references on the new section pages. The 100- and 1,000-material collections update the generated localized section counts, card order and inventory. The previously measured artifact remains available for reproducibility of the preceding iterations. Because the fixture has changed, compare variants within the same measurement matrix.

### Final measurement and independent evidence read-back

The complete section-aware matrix ran on 30 December 2026 UTC from 07:10:37 to 09:03:56. It used the locked build image `ghcr.io/zhunkoff/world-illustrated-build-env@sha256:4232074a4a1c6cdd2b9373ed898981429e41d6e7072471c6a7dd10cf25b772a9`, benchmark image `sha256:69c8bb2a751d8b36d636c9ee444f4c2c14f051571f8dbe3b0120864611bb0bf4`, recipe SHA-256 `e439bc49348e96eb5e9b84ca32f6eef1002afa6ada147e7f0e18d0fd70ed7220`, Python 3.13.5, Paramiko 3.5.1, OpenSSH 10.0p2 Debian-7+deb13u4 and Linux 6.12.54-linuxkit on x86_64. The measurements used disposable local network-isolated containers with sequential calibrated profiles and separate source snapshots.

All 188 observations completed (88 matched observations per main variant, two directory-only observations, three baseline and seven optimized smoke observations). All 15 JSON results were independently revalidated against the authenticated fixture, including the 383 command and 188 local recovery handoff intervals. All 88 baseline/optimized workload pairs matched their affected and canonical checksums, verified release audit, manifest identities, recovery backup inventories, and publication and recovery content/control transfer vectors. The 188 verified ZIP archives total 174,680,939 B.

The retained evidence contains 285,034 native SFTP calls with 507,182 protocol request/response pairs including 239,156 read/write requests and 1,941,745,796 payload bytes. All 134,844 shaped packet intervals passed the configured per-packet RTT and rate checks. The minimum excess above nominal RTT was 0.518 ms and the minimum excess above payload serialization time was 6.518 ms. The independent enumeration checked 378,559 enclosing windows of overlapping positive-payload SFTP/HTTP transfers, with a minimum shared-rate margin of 12.461 ms. All 5,446 failed metadata statuses were `NO_SUCH_FILE`; all 112 timestamped absence checks matched their corresponding native and protocol evidence. All 3,250 metadata mutation responses succeeded, including 195 exact atomic-overwrite probes.

The independent negative-evidence driver rejected all 25 alterations on in-memory copies of fresh actual reports. The fifth-review reproductions changed the final absence status to `PERMISSION_DENIED` with matching native `EACCES`, substituted another affected absence path in both native and protocol evidence, and made the real atomic-overwrite probe fail with consistent native, measured and packet failure flags. All were rejected. The eight public HTTP response bodies of a real 6 ms large-guide publication total 5,956,575 B. They occupied a 1.072793 s interval, compared with a physical minimum of 0.953052 s at 50 Mbit/s. Coherently compressing the response group to 0.638179 s preserved each individual body floor and would reduce publication from 91.015969 to 90.581328 s. The shared-queue check rejected a shorter containing window of 4,586,757 B in 0.539193 s. Original JSON bytes stayed unchanged. The read-back log SHA-256 is `43df8215ae994ff91a4ac0fc40f4611d77a5ad6083e91d0fe6f6b7a0334918d1`; the negative-evidence log SHA-256 is `df61e284e40ae88768b1531eb475e99728bf87cfbfae2252bcedc627a9a61929`.

### Corrected high-delay repeat and single-file results

| Profile | Path | Baseline individual times (s) | Directory-only individual times (s) | Final individual times (s) | Baseline median (s) | Final median (s) | Change (%) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| wan-110ms | repeat | 63.847, 64.261 | — | 64.993, 64.468 | 64.054 | 64.731 | +1.1% |
| wan-110ms | single-file | 77.059, 76.279 | — | 71.735, 71.741 | 76.669 | 71.738 | -6.4% |
| wan-110ms | single-nested-file | 86.040, 85.402 | — | 76.056, 76.132 | 85.721 | 76.094 | -11.2% |
| wan-160ms | repeat | 91.408, 91.379 | — | 90.249, 90.501 | 91.394 | 90.375 | -1.1% |
| wan-160ms | single-file | 109.454, 108.832 | — | 99.481, 99.481 | 109.143 | 99.481 | -8.9% |
| wan-160ms | single-nested-file | 122.258, 122.707 | 116.350, 116.203 | 107.639, 107.639 | 122.482 | 107.639 | -12.1% |

### Calibration and setup

| Profile | Variant | Calibration | Median lstat (ms) | Min–max (ms) | 1 MiB upload (s / Mbit/s) | 1 MiB download (s / Mbit/s) |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| loopback | baseline | before | 0.191 | 0.149–0.692 | 0.927 / 9.050 | 0.252 / 33.309 |
| loopback | baseline | after | 0.198 | 0.178–0.253 | 0.933 / 8.987 | 0.240 / 34.915 |
| loopback | optimized | before | 0.166 | 0.108–0.324 | 0.939 / 8.936 | 0.265 / 31.713 |
| loopback | optimized | after | 0.097 | 0.085–0.233 | 0.945 / 8.878 | 0.251 / 33.441 |
| wan-6ms | baseline | before | 8.085 | 7.756–11.971 | 1.594 / 5.262 | 1.493 / 5.618 |
| wan-6ms | baseline | after | 8.876 | 7.737–14.024 | 1.610 / 5.211 | 1.497 / 5.602 |
| wan-6ms | optimized | before | 9.997 | 8.091–11.224 | 1.736 / 4.831 | 1.754 / 4.783 |
| wan-6ms | optimized | after | 10.168 | 8.416–11.254 | 1.749 / 4.797 | 1.811 / 4.631 |
| wan-6ms-scale | baseline | before | 9.089 | 7.844–10.192 | 1.613 / 5.200 | 1.549 / 5.414 |
| wan-6ms-scale | baseline | after | 10.133 | 8.879–10.909 | 1.707 / 4.914 | 1.689 / 4.967 |
| wan-6ms-scale | optimized | before | 10.128 | 8.392–11.009 | 1.781 / 4.711 | 1.770 / 4.740 |
| wan-6ms-scale | optimized | after | 10.045 | 8.287–11.265 | 1.737 / 4.830 | 1.785 / 4.698 |
| wan-20ms | baseline | before | 25.503 | 23.953–28.245 | 3.027 / 2.771 | 4.137 / 2.028 |
| wan-20ms | baseline | after | 26.800 | 23.993–29.608 | 3.054 / 2.747 | 4.225 / 1.986 |
| wan-20ms | optimized | before | 26.249 | 23.307–29.108 | 3.091 / 2.714 | 4.195 / 1.999 |
| wan-20ms | optimized | after | 25.563 | 23.008–29.019 | 3.057 / 2.744 | 4.168 / 2.013 |
| wan-110ms | baseline | before | 118.905 | 114.631–123.020 | 8.848 / 0.948 | 16.210 / 0.517 |
| wan-110ms | baseline | after | 118.875 | 113.801–123.105 | 8.820 / 0.951 | 16.351 / 0.513 |
| wan-110ms | optimized | before | 119.385 | 114.931–122.197 | 8.743 / 0.959 | 16.298 / 0.515 |
| wan-110ms | optimized | after | 118.732 | 115.330–122.031 | 8.904 / 0.942 | 16.429 / 0.511 |
| wan-160ms | baseline | before | 169.754 | 165.414–174.319 | 12.166 / 0.689 | 23.217 / 0.361 |
| wan-160ms | baseline | after | 169.492 | 164.722–173.268 | 12.183 / 0.689 | 23.212 / 0.361 |
| wan-160ms | directory-only | before | 171.337 | 166.890–175.101 | 12.166 / 0.690 | 23.351 / 0.359 |
| wan-160ms | directory-only | after | 169.050 | 164.349–173.840 | 12.142 / 0.691 | 23.262 / 0.361 |
| wan-160ms | optimized | before | 166.511 | 162.057–170.988 | 11.965 / 0.701 | 22.776 / 0.368 |
| wan-160ms | optimized | after | 169.400 | 165.425–173.837 | 12.184 / 0.689 | 23.204 / 0.362 |

The nested-file phase counts below include both commands. Each cell gives total client calls (lstat/normalize), median summed SFTP seconds and median elapsed SFTP seconds. Phase medians are calculated independently across individual samples.

| Profile | Phase | Baseline calls / sum / elapsed | Directory-only calls / sum / elapsed | Final calls / sum / elapsed |
| --- | --- | ---: | ---: | ---: |
| wan-110ms | other | 54 (23/17) / 6.744 / 6.744 | — | 60 (25/21) / 7.506 / 7.506 |
| wan-110ms | preparation_backup | 140 (67/47) / 17.776 / 17.776 | — | 125 (56/43) / 21.147 / 14.503 |
| wan-110ms | staging_publish | 304 (140/95) / 38.119 / 38.119 | — | 289 (129/91) / 41.541 / 34.916 |
| wan-110ms | verification | 96 (45/33) / 12.541 / 12.541 | — | 84 (36/30) / 20.897 / 7.763 |
| wan-110ms | finalization | 48 (24/14) / 6.252 / 6.252 | — | 48 (24/14) / 6.263 / 6.263 |
| wan-160ms | other | 54 (23/17) / 9.651 / 9.651 | 54 (23/17) / 9.660 / 9.660 | 60 (25/21) / 10.610 / 10.610 |
| wan-160ms | preparation_backup | 140 (67/47) / 25.478 / 25.478 | 125 (56/43) / 23.139 / 23.139 | 125 (56/43) / 29.922 / 20.424 |
| wan-160ms | staging_publish | 304 (140/95) / 54.404 / 54.404 | 289 (129/91) / 52.489 / 52.489 | 289 (129/91) / 59.216 / 49.763 |
| wan-160ms | verification | 96 (45/33) / 18.164 / 18.164 | 84 (36/30) / 16.130 / 16.130 | 84 (36/30) / 30.356 / 11.169 |
| wan-160ms | finalization | 48 (24/14) / 8.979 / 8.979 | 48 (24/14) / 8.965 / 8.965 | 48 (24/14) / 8.987 / 8.987 |

Median exclusive phase wall times for the nested-file workload (seconds). Other includes work outside the explicit phases of each command, including SSH setup; the separately timed local handoff is listed below.

| Profile | Phase | Baseline | Directory-only | Final |
| --- | --- | ---: | ---: | ---: |
| wan-110ms | other | 9.471 | — | 11.040 |
| wan-110ms | preparation_backup | 18.106 | — | 14.842 |
| wan-110ms | staging_publish | 38.264 | — | 35.055 |
| wan-110ms | verification | 13.570 | — | 8.832 |
| wan-110ms | finalization | 6.307 | — | 6.320 |
| wan-160ms | other | 13.434 | 13.486 | 15.343 |
| wan-160ms | preparation_backup | 25.823 | 23.487 | 20.721 |
| wan-160ms | staging_publish | 54.545 | 52.636 | 49.899 |
| wan-160ms | verification | 19.641 | 17.636 | 12.628 |
| wan-160ms | finalization | 9.034 | 9.024 | 9.043 |

Per-phase operation counts for the 160 ms nested scenario are shown as baseline → directory-only → final. The two samples in each variant have the same counts.

| Operation | Other | Preparation and backup | Staging and publication | Verification | Finalization |
| --- | ---: | ---: | ---: | ---: | ---: |
| `chmod` | 1 → 1 → 1 | 1 → 1 → 1 | 5 → 5 → 5 | 0 → 0 → 0 | 0 → 0 → 0 |
| `close` | 4 → 4 → 4 | 8 → 8 → 8 | 19 → 19 → 19 | 6 → 6 → 6 | 3 → 3 → 3 |
| `lstat` | 23 → 23 → 25 | 67 → 56 → 56 | 140 → 129 → 129 | 45 → 36 → 36 | 24 → 24 → 24 |
| `mkdir` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `normalize` | 17 → 17 → 21 | 47 → 43 → 43 | 95 → 91 → 91 | 33 → 30 → 30 | 14 → 14 → 14 |
| `open` | 4 → 4 → 4 | 8 → 8 → 8 | 19 → 19 → 19 | 6 → 6 → 6 | 3 → 3 → 3 |
| `posix_rename` | 0 → 0 → 0 | 0 → 0 → 0 | 3 → 3 → 3 | 0 → 0 → 0 | 0 → 0 → 0 |
| `read` | 3 → 3 → 3 | 7 → 7 → 7 | 14 → 14 → 14 | 6 → 6 → 6 | 3 → 3 → 3 |
| `remove` | 1 → 1 → 1 | 1 → 1 → 1 | 1 → 1 → 1 | 0 → 0 → 0 | 1 → 1 → 1 |
| `rename` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `rmdir` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `write` | 1 → 1 → 1 | 1 → 1 → 1 | 5 → 5 → 5 | 0 → 0 → 0 | 0 → 0 → 0 |

| Profile | Variant | SSH connections (count / median s) | SFTP session opens (count / median s) | Local artifact handoff, median s | Public HTTP union, median s |
| --- | --- | ---: | ---: | ---: | ---: |
| wan-110ms | baseline | 2 / 1.951 | 2 / 0.739 | 0.005 | 0.941 |
| wan-110ms | optimized | 2 / 2.022 | 4 / 1.465 | 0.004 | 0.968 |
| wan-160ms | baseline | 2 / 2.701 | 2 / 1.040 | 0.005 | 1.371 |
| wan-160ms | directory-only | 2 / 2.735 | 2 / 1.046 | 0.007 | 1.389 |
| wan-160ms | optimized | 2 / 2.665 | 4 / 2.026 | 0.005 | 1.363 |

Repeat, nested and root operation counts and transferred bytes in the WAN scenarios (15 materials). The per-variant observations agree across the two profiles and both repetitions.

| Variant | Path | Total | lstat | normalize | open/close | read/write | mkdir/rmdir | chmod | posix_rename/rename/remove | Content up/down (B) | Control up/down (B) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| baseline | repeat | 463 | 214 | 138 | 32/32 | 26/6 | 1/1 | 6 | 2/1/4 | 0 / 24,400 | 20,133 / 198,900 |
| baseline | single-file | 562 | 259 | 166 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 89 / 24,971 | 20,133 / 198,900 |
| baseline | single-nested-file | 642 | 299 | 206 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 5,605 / 61,651 | 20,133 / 198,900 |
| directory-only | single-nested-file | 600 | 268 | 195 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 5,605 / 61,651 | 20,133 / 198,900 |
| optimized | repeat | 464 | 211 | 142 | 32/32 | 26/6 | 1/1 | 6 | 2/1/4 | 0 / 24,400 | 20,133 / 198,900 |
| optimized | single-file | 563 | 256 | 170 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 89 / 24,971 | 20,133 / 198,900 |
| optimized | single-nested-file | 606 | 270 | 199 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 5,605 / 61,651 | 20,133 / 198,900 |

### Repeated matched scenario matrix and scaling

The entries list every individual measured active interval. The operation and content-transfer counts are invariant within each set of repetitions. Recovery integrity is verified separately in the interrupted scenario.

| Profile | Materials | Scenario | Baseline times (s) | Final times (s) | Median change | Baseline → final calls | Content up/down (B), baseline → final |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| loopback | 15 | repeat | 0.838, 0.833, 0.815 | 0.832, 0.817, 0.771 | -1.9% | 463 → 464 | 0 / 24,400 (both) |
| loopback | 15 | single-file | 0.815, 0.810, 0.832 | 0.798, 0.803, 0.822 | -1.5% | 562 → 563 | 89 / 24,971 (both) |
| loopback | 15 | single-nested-file | 0.880, 0.872, 0.863 | 0.826, 0.871, 0.786 | -5.2% | 642 → 606 | 5,605 / 61,651 (both) |
| loopback | 15 | guide-update | 4.493, 4.537, 4.543 | 5.485, 5.635, 5.468 | +20.9% | 1655 → 1456 | 1,323,225 / 9,286,079 (both) |
| loopback | 15 | interrupted | 3.276, 3.387, 3.503 | 3.206, 3.349, 3.226 | -4.7% | 1014 → 915 | 1,323,225 / 5,401,780 (both) |
| loopback | 15 | guide-update-large | 17.592, 17.641, 17.746 | 17.727, 17.409, 17.641 | +0.0% | 1655 → 1456 | 5,956,575 / 41,719,529 (both) |
| loopback | 15 | guide-add | 3.342, 3.427, 4.465 | 3.236, 3.231, 4.285 | -5.6% | 2064 → 1899 | 1,365,557 / 4,280,747 (both) |
| loopback | 16 | guide-delete | 3.732, 3.641, 2.588 | 2.489, 2.331, 3.470 | -31.6% | 2094 → 1779 | 39,919 / 5,606,385 (both) |
| loopback | 15 | css | 3.573, 3.642, 3.759 | 2.918, 2.855, 2.868 | -21.2% | 9314 → 7284 | 381,809 / 2,687,219 (both) |
| loopback | 100 | repeat | 2.168, 2.101, 2.205 | 1.979, 2.020, 2.056 | -6.8% | 463 → 464 | 0 / 24,400 (both) |
| loopback | 100 | single-file | 2.105, 2.324, 2.228 | 2.020, 2.037, 2.085 | -8.6% | 562 → 563 | 89 / 24,971 (both) |
| loopback | 100 | single-nested-file | 2.076, 2.116, 2.109 | 2.165, 2.163, 2.143 | +2.5% | 642 → 606 | 5,605 / 61,651 (both) |
| loopback | 100 | guide-update | 6.074, 5.982, 5.953 | 5.817, 5.653, 6.751 | -2.8% | 1655 → 1456 | 1,323,225 / 9,286,079 (both) |
| loopback | 100 | guide-update-large | 19.157, 19.234, 20.368 | 18.758, 19.026, 18.746 | -2.5% | 1655 → 1456 | 5,956,575 / 41,719,529 (both) |
| loopback | 1000 | repeat | 20.284, 17.346, 18.979 | 20.372, 17.764, 17.433 | -6.4% | 463 → 464 | 0 / 24,400 (both) |
| loopback | 1000 | single-file | 21.214, 20.758, 19.787 | 21.654, 20.340, 20.542 | -1.0% | 562 → 563 | 89 / 24,971 (both) |
| loopback | 1000 | single-nested-file | 19.456, 20.570, 20.867 | 19.444, 18.932, 19.329 | -6.0% | 642 → 606 | 5,605 / 61,651 (both) |
| loopback | 1000 | guide-update | 23.310, 23.964, 25.538 | 25.094, 24.295, 23.636 | +1.4% | 1655 → 1456 | 1,323,225 / 9,286,079 (both) |
| loopback | 1000 | guide-update-large | 37.981, 38.458, 37.249 | 39.608, 37.498, 37.211 | -1.3% | 1655 → 1456 | 5,956,575 / 41,719,529 (both) |
| wan-6ms | 15 | repeat | 6.159, 6.157 | 6.294, 6.264 | +2.0% | 463 → 464 | 0 / 24,400 (both) |
| wan-6ms | 15 | single-file | 7.376, 7.781 | 6.827, 6.879 | -9.6% | 562 → 563 | 89 / 24,971 (both) |
| wan-6ms | 15 | single-nested-file | 8.523, 8.379 | 7.206, 7.220 | -14.6% | 642 → 606 | 5,605 / 61,651 (both) |
| wan-6ms | 15 | guide-update | 37.267, 35.734 | 30.879, 31.010 | -15.2% | 1655 → 1456 | 1,323,225 / 9,286,079 (both) |
| wan-6ms | 15 | guide-update-large | 100.528, 100.899 | 91.016, 90.163 | -10.1% | 1655 → 1456 | 5,956,575 / 41,719,529 (both) |
| wan-6ms | 15 | guide-add | 32.653, 32.489 | 28.107, 28.033 | -13.8% | 2064 → 1899 | 1,365,557 / 4,280,747 (both) |
| wan-6ms | 15 | css | 98.450, 92.153 | 71.165, 71.957 | -24.9% | 9314 → 7284 | 381,809 / 2,687,219 (both) |
| wan-6ms-scale | 100 | single-file | 8.983 | 9.790 | +9.0% | 562 → 563 | 89 / 24,971 (both) |
| wan-6ms-scale | 100 | single-nested-file | 9.801 | 9.723 | -0.8% | 642 → 606 | 5,605 / 61,651 (both) |
| wan-6ms-scale | 1000 | single-file | 37.764 | 41.999 | +11.2% | 562 → 563 | 89 / 24,971 (both) |
| wan-6ms-scale | 1000 | single-nested-file | 41.550 | 41.876 | +0.8% | 642 → 606 | 5,605 / 61,651 (both) |
| wan-20ms | 15 | css | 260.011 | 181.802 | -30.1% | 9314 → 7284 | 381,809 / 2,687,219 (both) |

| Materials | Scenario | Baseline → final control upload (B) | Baseline → final control download (B) | Manifest before/after (B) |
| ---: | --- | ---: | ---: | ---: |
| 15 | repeat | 20,133 → 20,133 | 198,900 → 198,900 | 19,772/19,772 |
| 15 | single-file | 20,133 → 20,133 | 198,900 → 198,900 | 19,772/19,772 |
| 15 | single-nested-file | 20,133 → 20,133 | 198,900 → 198,900 | 19,772/19,772 |
| 100 | repeat | 96,463 → 96,463 | 962,200 → 962,200 | 96,102/96,102 |
| 100 | single-file | 96,463 → 96,463 | 962,200 → 962,200 | 96,102/96,102 |
| 100 | single-nested-file | 96,463 → 96,463 | 962,200 → 962,200 | 96,102/96,102 |
| 1000 | repeat | 904,663 → 904,663 | 9,044,200 → 9,044,200 | 904,302/904,302 |
| 1000 | single-file | 904,663 → 904,663 | 9,044,200 → 9,044,200 | 904,302/904,302 |
| 1000 | single-nested-file | 904,663 → 904,663 | 9,044,200 → 9,044,200 | 904,302/904,302 |

| Interrupted rollback (15 materials) | Baseline individual times (s) | Final individual times (s) | Baseline → final calls |
| --- | ---: | ---: | ---: |
| loopback | 3.730, 3.817, 3.814 | 3.876, 4.859, 3.803 | 1400 → 1240 |

### Interpretation and controlled budget results

For the current 15-material collection with section pages, the slowest optimized repeat, root-file and nested-file publications were 90.501, 99.481 and 107.639 s at 160 ms, all within the 120 s controlled budget. The maximum guide-update, large-guide and guide-add times were 31.010, 91.016 and 28.107 s respectively at 6 ms, all within 300 s. The 20 ms CSS publication changed 51 HTML files plus the immutable stylesheet transition and took 181.802 s, within 600 s. It reduced calls from 9,314 to 7,284 and elapsed time by 30.1% against the matched section-aware baseline. The measured byte vectors are identical across each baseline/optimized pair, including the additional localized section pages and the larger release manifest.

At 160 ms, the directory-only change reduced the nested-file median from 122.482 s to 116.276 s, with the full optimization reducing it to 107.639 s (12.1%). The median nested-file improvement at 110 ms was 11.2%. The single-file median improved by 8.9% at 160 ms and 6.4% at 110 ms. Repeat publication improved by 1.1% at 160 ms and increased by 1.1% at 110 ms. The 100- and 1,000-material shaped scaling cases are individual observations; for example, the 1,000-material root-file case increased by 11.2% and the nested-file case by 0.8%. These results and the small changes in several loopback scenarios show variation or overhead on low-latency workloads; they do not establish a uniform speedup. The paired counts remain independent of collection size for repeat and single-file cases. Historical results on the 128-file fixture and current results on the 173-file fixture are distinct controlled experiments.

### Retained final evidence and reproducibility

All measurement files, logs, source and recipe snapshots and recovery archives are retained in `build/issue-153-review-109-integration.6vG8jC`. The following table records the exact final result and archive inventory identities.

| Result | Samples | Host verification | SHA-256 | Recovery ZIP bytes | ZIP inventory SHA-256 |
| --- | ---: | --- | --- | ---: | --- |
| `baseline/loopback.json` | 57 | complete | `8047616e65511e11a1e7b6ce54b9eb9149d7d506061c6ee99ea76d633e047b2a` | 72,467,474 | `5723fb3daac3e272471e21479fd0d4b3e7d07713beece5cf1464374255c6742f` |
| `baseline/wan-6ms.json` | 14 | complete | `c1536a1d2f3220066c07e6ad0865846be09fa94d21234bb49510866c2f709ed0` | 10,390,519 | `548c09e480823c4dfc3166b6182317fc600bcc5a6231753897b3dac336d8c09c` |
| `baseline/wan-6ms-scale.json` | 4 | complete | `704fb30d9305863dafc1eb6b543b3991a131ae141b1dd80b2f28429012d5d833` | 3,162,282 | `e64eedb054fbaf481d60e7b0d6bbd81ac65031cb98b35aa309e6e0ae3b9b0a4a` |
| `baseline/wan-20ms.json` | 1 | complete | `e2f076f7f17b58b7367f69b534a33fb75761c36b0d061ac43355ee4b89516d2e` | 155,134 | `b2f328499de5dc61bc137b4dc537aaf2f24a6e97a1f740fb393505709750ffa3` |
| `baseline/wan-110ms.json` | 6 | complete | `6836881a1e9a450c4666b9aa8817e8f456077f96bfe0854b66874b5ccf39f0bf` | 153,923 | `d7a7777fa7fce4329cd05e309b8334051bb9d9cf9ebe69e9cf9bae4db8296724` |
| `baseline/wan-160ms.json` | 6 | complete | `e7aa89b6bb270a595f7702cb66f2e78c8d85ba8b51986404745cf14190ce51d2` | 153,923 | `a0e7cb3e8374e07f0d71a888df658534a287e9e0c7a127731586631734107d08` |
| `optimized/loopback.json` | 57 | complete | `5d2db614f172555eb29da28ebc2724a7709a2e306fcb713b3e035558acc373e5` | 72,467,474 | `f9d7f02fd31f5b7fb0327070cf1392bca1a61bbf89429187f0fa7a4235e04cfe` |
| `optimized/wan-6ms.json` | 14 | complete | `ad2f10b6d1531415239233d960c2f7691926df021e1c4285a0ed217761d9658a` | 10,390,519 | `0f2b0e1b3dcc1472f67d0397ea14e20b1fdaf69de973cf46b7564bb546c22029` |
| `optimized/wan-6ms-scale.json` | 4 | complete | `95c613ed417d5d0d54c6df6abd701862ac83687289ee51141521eb23487c433b` | 3,162,282 | `1c8466cf2826ca471075589ecf13164ed9b5526c93f7fe0bb089d5945252b794` |
| `optimized/wan-20ms.json` | 1 | complete | `671806f0dfaf5d1fd718f4461ecaa59a91539a6f9275329136c165a9b72cdf60` | 155,134 | `104dd6a3be43489ff9cb02c763a50393c96f1dc4ee3e26b56142d3c4d50726d2` |
| `optimized/wan-110ms.json` | 6 | complete | `810fa88f871dd7f516e21cee8295130cc77139dddd6e2ce2300077995596c5fa` | 153,923 | `4e623b43a7cd94568f8ac4a86e6a6f19cad427d3801c758fba236708e00e52ab` |
| `optimized/wan-160ms.json` | 6 | complete | `b0ea7723272ce194b3554e0e0da6872f8ceef1c4df4279f9edc749371a41a964` | 153,923 | `e52f37f060a87278212d2ab71c75dda5f96a7f7e2f1cc4fc419718ced59068cd` |
| `directory-only/wan-160ms.json` | 2 | complete | `6a8c9bbffb03256bf9edef90ddf9d968851918777d72d269eac98cb4fe4bf81b` | 53,733 | `686c96a53d51e72cf7e260de15e0a7933cfd189429f01d4f710144bd6f9dc797` |
| `baseline/smoke.json` | 3 | complete | `84f42ea653716ee44a41c23c69bdf92f8a99b0ced758d577475d8f5196a346b9` | 76,962 | `21c384d82a66a33b665be183de44aa53369f822987bb0ab5f118e39d6eadb8f3` |
| `optimized/smoke.json` | 7 | complete | `38ab54f46de85ba81c3ca4e05549b853afa8033ddba666b5ec5f801b2507ce52` | 1,583,734 | `1c0d7d5500c0f91b08d05f111784a673019829aaac1d4b21f954d3c747655a35` |

| Source variant | `deploy_site.py` SHA-256 | `benchmark_deployment.py` SHA-256 |
| --- | --- | --- |
| baseline | `c7f71ac13f03ecf9f32719b03e582a4d2afaaf2ac53b4f724f1cbd26d7c6f31f` | `7de88e720a4593848839b744aba7715967738fc225538f8ab0438c83239fd373` |
| directory-only | `a84dd88bdb19f63cba461b93c42a03d69de157a852e57356607b086bb46d8748` | `7de88e720a4593848839b744aba7715967738fc225538f8ab0438c83239fd373` |
| optimized | `9e7ed93e3b47d0be3fbd2b70504f3702635bb72f85c95a4fa420e98204cbb587` | `7de88e720a4593848839b744aba7715967738fc225538f8ab0438c83239fd373` |

The common launcher SHA-256 is `29f25f06c0af51322ebf8b8fa1e9c78172703a8af4e840ca2893877e0b9bfd53`, and the common section-catalog module SHA-256 is `e9e5ddcde655c22560c19c9f576f0a3fe862a477747ff7f78376bff6caeb992d`. The comparison table was generated by `summarize.py` (output SHA-256 `dd235511d8f87db02b66955098cced1a8fa8ae07fc11be999b3ecada983af38e`), and the raw result and ZIP identities by `evidence-manifest.py` (output SHA-256 `d09cee08c98a69e44ad20ecb2125192a7088d82e085886304051f1e70853ab3e`). The post-run `verify-evidence.py` authenticates each result in its own variant snapshot and checks the matched workload, archive and protocol evidence. `verify-negative-evidence.py` exercises the 25 mutations against the real reports. Results, logs and their adjacent run-specific archive directories must be kept together for independent verification.

To repeat the complete matrix on this fixture, use the same commands as the fourth-review reproduction above, replacing `evidence_dir` with `$PWD/build/issue-153-review-109-integration.6vG8jC`, `result_dir` with a fresh directory, and `--commit` with `fb3761156889e4b3d78de76e13a0d17e9151596b`. The retained `run-matrix.sh` records the actual invocation order. The `baseline-source`, `directory-source` and `optimized-source` snapshots each contain the full benchmark source inventory, including `section_catalog.py`, and identical locked build recipes. `finish-verification.sh` contains the exact independent verification, CI-equivalent and additional isolated experiment sequence.

### Regression and CI-equivalent verification on the integrated branch

The targeted runtime regression suite passed all 234 tests in 34.449 s (log SHA-256 `403efd7ecef5021bade29704a54c858b7281420fe81fad182864daaeb1ca3baf`). The full site CI-equivalent job verified the pinned build recipe, built the isolated `linux/amd64` site image `sha256:a122962de1bbeb29e831e3294356852fca1d82fd19c08bdba2b000b18d8878ee`, and executed `just build check reproducibility` with networking disabled. All 296 Python tests passed (82.420 s), all 15 guides in both languages and the generated site passed validation, and all five independent reproducibility comparisons passed across the complete 173-path inventory.

| Reproducibility check | Expected differences | Removed | Added |
| --- | ---: | ---: | ---: |
| Independent clean build | 0 | 0 | 0 |
| CSS change | 51 | 1 | 1 |
| Single material change | 10 | 0 | 0 |
| Base path override | 51 | 0 | 0 |
| Independent preview build | 0 | 0 | 0 |

Both generated analytics and root-redirect JavaScript tests passed under Node.js `v25.9.0` using the output copied from the tested image. The complete generated site matches the authenticated [CI artifact 18219085515](https://github.com/zhunkoff/world-illustrated/actions/runs/52696035288) on all 173 paths and SHA-256 values. The `artifact-digest` command returned `353094fff273a21716dcdbbbe7d513ffe85b48a2c0754f9e681a1f5c9b2d416c` with the integrated base commit as source identity, exactly matching the authenticated fixture's source manifest. The complete site check log SHA-256 is `f2ad875ba81161eb70a8fdc797290d5ed6cf10ef1adba8edf13c08d04b78c2f9`, the JavaScript test log SHA-256 is `f40c22d2adeedd78f11249394d55e7fa501243cde5460124ad98381a1da3429a`, and the verified output inventory SHA-256 is `718964478d69eb6a7d91adf34a9f5d5346eeb2889c29f888ffebb9b430dbe540`.

The separate deployment runtime job built image `sha256:7093ab897c392470c1a5da8d8db7fee5ac263700b9e026c65bfa9ac33c6101a8`, packaged the archive (SHA-256 `62beebe6864f1d468a48127f07a478ade164337c70e10d291c9dc8f8319861e2`), verified and loaded it through the protected wrapper and passed the recovery-metrics smoke test. All 140 network-isolated runtime tests passed (14.241 s, log SHA-256 `d0a71efc0112604b734fa8b26413ce7ced2de8afc85edf4dd4bec571a75c0030`). The targeted, full site and runtime logs contained no Python traceback. Exact CI-equivalent commands and logs are retained in `run-ci.sh` and `ci/`. A hosted GitHub CI run on the committed integrated revision remains a delivery step.

The real OpenSSH race regression rejected both parent-substitution cases on all three channels and left the outside directory intact. The genuine production connection policy verified files through one, two and three channels with disposable servers configured for `MaxSessions` 1, 2 and 10 respectively, including the expected optional-channel refusals and serial fallback. Its log `optimized/openssh-race-regression.log` has SHA-256 `12f97e2304aa1d3cc7157130b5d83859e011808e910a827589fb02b26cf34a28`.

### Repeated private staging experiment on the section-aware fixture

The optional private-stage comparison used the same disposable OpenSSH transport at nominal 160 ms with a verified median `lstat` RTT of 168.596 ms. Both variants staged the identical 5,605 B nested HTML payload, 19,772 B commit-bound manifest and two empty probe files. Trial order alternated. Checks covered exclusive creation, read-back hashes, mode bits, the atomic probe rename and full private-directory cleanup. Common channel setup and private-directory creation/cleanup were outside each timed interval.

| Private staging variant | Individual times (s) | Median (s) | Median summed SFTP (s) | Median SFTP union (s) | Calls |
| --- | ---: | ---: | ---: | ---: | ---: |
| Serial | 13.457, 13.516, 13.517 | 13.516 | 13.492 | 13.492 | 77 |
| Two channels | 13.303, 13.312, 13.285 | 13.303 | 24.543 | 13.289 | 77 |

All six trials passed with identical operation and transfer vectors. The median wall difference was 0.213 s (1.57%), while summed client durations increased substantially during overlap. The result supports retaining serial private staging for this workload with the existing mutation and recovery boundaries. The script `staging-evaluation.py` and raw log `optimized/staging-evaluation.log` (SHA-256 `f2b2a49188481f181e28c84c10e5b98d9e6bcf315976984741598553c2664572`) are retained with the final evidence.

Both fifth-review findings in [Issue #153](https://github.com/zhunkoff/world-illustrated/issues/153) now have passing regression coverage and have been independently reproduced as rejected alterations to real benchmark results before and after the integration with Issue #109. The complete section-aware matrix, recovery and release integrity checks and full local CI-equivalent verification passed. Controlled current-size observations meet their timing budgets. Actual protected production active-job repeat and nested-file targets, and the remaining production criteria of Issues [#149](https://github.com/zhunkoff/world-illustrated/issues/149) and [#120](https://github.com/zhunkoff/world-illustrated/issues/120), require separately approved live observations on the integrated deployment implementation. No production deployment was initiated as part of this work, and the three optimization issues remain open.

## Issue #153 sixth review corrections and integration with Issue #110

### Chronological mutation and path-confinement evidence

The sixth review reproduced three gaps in the host validator on in-memory copies of actual results from the preceding section-aware matrix. Exchanging the native and protocol paths of the atomic-overwrite probe and release-manifest rename allowed the claimed manifest publication at 29.012989 s before the probe at 60.668316 s. Exchanging a guide and section rename allowed the section listing at 14.350058 s before the new guide at 14.884888 s. Substituting removal of the active immutable stylesheet for removal of the pending transaction marker still produced a claimed successful final release. Finally, all 73 metadata arguments and matching canonical results for `ru/right-triangle` could be substituted with the document root while the nested-file reads and writes were retained.

The host and worker now independently derive the ordered live mutation set from the authenticated before/after workload, accounting for the difference between publication, the deliberate interrupted-publication prefix and the exact recovery of that prefix. File installation uses the asset, guide, section, catalog, root and manifest order; withdrawal uses the reverse dependency order. A successful atomic-overwrite probe between the two read-back private files and the durable pending marker must precede every live mutation. Actual completed private staged-file read-backs must precede consumption by rename, and the same staged source cannot be consumed twice. The validator checks the exact set of staged cleanup removals, deliberate live deletions, marker removal during finalization and final operation-lock removal. It checks the original directory inventory reconstructed from the authenticated fixture, creation of required new live directories, and the private staging directory lifecycle. The interrupted release retains its pending marker; its recovery reconciles only the installed prefix before completion. Immutable CSS is retained, and the synthetic retention registry's rename is confined to finalization.

The protocol evidence now binds fresh same-channel LSTAT/REALPATH pairs to the immediate parent before every file open and file LSTAT, and after each read close with a subsequent regular-file LSTAT. The parent of each rename source and destination, file removal, directory creation/removal and directory listing is checked at its actual chronological boundary. Directory creation and listing also require the subsequent canonical-directory check. Guards must belong to the same phase and verification pass as the protected operation, precluding a reused root check or unrelated allowed directory from witnessing a nested-file operation.

Five additional regression methods exercise the reordered atomic-overwrite probe and manifest/content renames, the localized section-before-guide ordering, removal of an active stylesheet or consumed staging file, relocation of fresh parent checks before and after the nested-file read, and expected mutation sequences for interruption, recovery and immutable stylesheet retention. The synthetic host fixtures now produce explicit guarded opens, ordered staged mutations, marker and lock lifecycles and final checks. The new validator also independently accepted all 383 correctly recorded command steps from the preceding matrix; these steps are historical evidence used to verify compatibility with the same production operations, not a substitute for remeasurement. The production deployment implementation is unchanged since the Issue #109 integration.

### Updated base and authenticated navigation-aware fixture

The branch and local `main` were fast-forwarded from `fb3761156889e4b3d78de76e13a0d17e9151596b` to `1008538fc85f0a7e70206cf0ded6e26de6536554`, incorporating [Issue #110](https://github.com/zhunkoff/world-illustrated/issues/110). The existing staged and unstaged changes were preserved byte-for-byte. The updated CI includes the offline navigation JavaScript tests in addition to the analytics and redirect tests.

The new full matrix uses the authenticated site artifact 18226890365 from the successful [main CI run 52715062326](https://github.com/zhunkoff/world-illustrated/actions/runs/52715062326) at the new base SHA. It contains 173 distinct regular output files totaling 27,217,567 B. The ZIP SHA-256 is `91a9939420aa8dc2f47ac92cd615136d05ae2618680e0dbe183f7b3d7f6b5714`, release-manifest SHA-256 is `966eb1ed31831a8686c79ec8b76369f5d2ec938a2ea649c26ef105cc955554cf`, artifact metadata SHA-256 is `365ca6ec90abacc422a67139d13218ab7f51c9051c75a09f99c6d1b2843af526`, and workflow-run metadata SHA-256 is `ad5de9ce5b7e6e766c6449dde92f42a070f3838671aa2d4cdb677d8f1b53bdc7`. The nested-file payload is now 7,651 B after the deterministic 496-byte addition. Compare baseline and optimized variants within this matrix with their matched fixture, including the localized section listings and sitewide navigation.

### Final measurement and independent evidence read-back

The full navigation-aware matrix ran on 30 December 2026 UTC from 09:51:22 to 11:45:12 using sequential disposable, network-isolated OpenSSH containers. It used the locked build image `ghcr.io/zhunkoff/world-illustrated-build-env@sha256:4232074a4a1c6cdd2b9373ed898981429e41d6e7072471c6a7dd10cf25b772a9`, benchmark image `sha256:69c8bb2a751d8b36d636c9ee444f4c2c14f051571f8dbe3b0120864611bb0bf4`, recipe SHA-256 `e439bc49348e96eb5e9b84ca32f6eef1002afa6ada147e7f0e18d0fd70ed7220`, Python 3.13.5, Paramiko 3.5.1, OpenSSH 10.0p2 Debian-7+deb13u4 and Linux 6.12.54-linuxkit on x86_64. All variant snapshots use the same updated validator, identical fixture and locked recipe.

All 188 observations completed (88 matched observations per main variant, two directory-only observations, three baseline and seven optimized smoke observations). Independent read-back revalidated all 15 JSON results, 383 command steps, 188 handoff windows and 188 recovery ZIPs totaling 175,169,456 B. All 88 baseline/optimized workload pairs matched their affected and canonical checksums, verified release audit, manifest identities, backup inventory and publication and recovery content/control transfer vectors.

The retained evidence contains 285,034 native SFTP calls with 508,400 protocol request/response pairs including 240,374 read/write requests and 1,958,653,730 payload bytes. All 135,376 shaped packet intervals passed the per-packet RTT and rate checks. The minimum excess above nominal RTT was 0.660 ms and the minimum excess above payload serialization time was 6.695 ms. All 359,683 enclosing windows of overlapping positive-payload transfers passed the shared-rate check, with a minimum margin of 13.909 ms. All 5,446 failed metadata statuses were `NO_SUCH_FILE`, including 112 precise timestamped absence checks. All 3,250 metadata mutation responses succeeded, including 195 exact atomic-overwrite probes. The separate read-back enumeration confirmed fresh canonical immediate-parent guards before 17,008 file opens and after 14,440 read closes across the 383 commands. It checked the actual live mutation chronology, including 56 expected live deletions and 31 commands with localized section mutations.

The independent negative-evidence driver rejected all 31 alterations, including the 25 earlier cases and six sixth-review cases on fresh actual results. In the 160 ms nested-file sample, substituting the manifest rename at 28.933293 s for the probe, previously at 59.786937 s for the manifest, was rejected by the exact live mutation order. Substituting the nested-file rename at 28.933293 s instead of 55.398420 s was rejected because it preceded the probe. In the 6 ms guide-add scenario, relocating the section rename from 15.043361 s to 14.496862 s before the guide installation was rejected. Relocated successful removals to the active immutable stylesheet and a previously consumed staged source were rejected. Coherently replacing all 73 nested-directory arguments and matching canonical results with the document root was rejected by the fresh-directory guard check. The original 160 ms and 6 ms reports remained byte-identical (SHA-256 `f5da99b4ef16b1d2f707cb30c360b2afb0056ad7bad9842cacf44ba5e69cdfa7` and `a40409346e8e92735d19205ff66c6d13d445688c8b4e48a7e7f69e72e87f32c4`). The complete read-back and negative-evidence logs have SHA-256 `b1d37d4b1f2fcc6e134d50c3dd3d49afc767bd4986a67ff506510240a0557c87` and `ab080ff6deaa3318c2536a86f430a4a03592316c5e0fcc49e849173dfe821d30` respectively.

### Corrected high-delay repeat and single-file results

| Profile | Path | Baseline individual times (s) | Directory-only individual times (s) | Final individual times (s) | Baseline median (s) | Final median (s) | Change (%) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| wan-110ms | repeat | 64.595, 64.220 | — | 62.949, 62.522 | 64.408 | 62.735 | -2.6% |
| wan-110ms | single-file | 76.975, 77.253 | — | 70.149, 69.505 | 77.114 | 69.827 | -9.4% |
| wan-110ms | single-nested-file | 86.935, 86.450 | — | 75.553, 76.040 | 86.692 | 75.797 | -12.6% |
| wan-160ms | repeat | 91.478, 91.568 | — | 92.603, 92.540 | 91.523 | 92.572 | +1.1% |
| wan-160ms | single-file | 109.772, 109.951 | — | 102.579, 102.621 | 109.861 | 102.600 | -6.6% |
| wan-160ms | single-nested-file | 123.473, 123.169 | 116.412, 116.317 | 106.847, 105.620 | 123.321 | 106.234 | -13.9% |

### Calibration and setup

| Profile | Variant | Calibration | Median lstat (ms) | Min–max (ms) | 1 MiB upload (s / Mbit/s) | 1 MiB download (s / Mbit/s) |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| loopback | baseline | before | 0.187 | 0.172–0.685 | 0.938 / 8.947 | 0.261 / 32.081 |
| loopback | baseline | after | 0.173 | 0.155–0.203 | 0.894 / 9.385 | 0.256 / 32.808 |
| loopback | optimized | before | 0.169 | 0.149–0.227 | 0.907 / 9.251 | 0.255 / 32.906 |
| loopback | optimized | after | 0.163 | 0.153–0.244 | 0.903 / 9.293 | 0.224 / 37.478 |
| wan-6ms | baseline | before | 9.983 | 8.395–10.889 | 1.722 / 4.871 | 1.737 / 4.828 |
| wan-6ms | baseline | after | 10.015 | 8.787–11.351 | 1.723 / 4.868 | 1.765 / 4.752 |
| wan-6ms | optimized | before | 9.326 | 8.292–10.553 | 1.726 / 4.860 | 1.743 / 4.813 |
| wan-6ms | optimized | after | 10.099 | 8.428–11.057 | 1.702 / 4.928 | 1.800 / 4.662 |
| wan-6ms-scale | baseline | before | 9.920 | 8.110–10.925 | 1.737 / 4.829 | 1.777 / 4.721 |
| wan-6ms-scale | baseline | after | 9.978 | 7.125–10.803 | 1.724 / 4.867 | 1.794 / 4.675 |
| wan-6ms-scale | optimized | before | 9.711 | 8.010–10.811 | 1.729 / 4.851 | 1.720 / 4.878 |
| wan-6ms-scale | optimized | after | 11.262 | 8.471–12.839 | 1.835 / 4.572 | 2.010 / 4.173 |
| wan-20ms | baseline | before | 27.668 | 25.452–32.175 | 3.069 / 2.733 | 4.218 / 1.989 |
| wan-20ms | baseline | after | 27.824 | 23.826–29.177 | 3.059 / 2.742 | 4.247 / 1.975 |
| wan-20ms | optimized | before | 28.863 | 23.966–33.784 | 3.263 / 2.571 | 4.642 / 1.807 |
| wan-20ms | optimized | after | 28.149 | 23.108–32.902 | 3.313 / 2.532 | 4.700 / 1.785 |
| wan-110ms | baseline | before | 119.316 | 114.005–123.446 | 8.897 / 0.943 | 16.333 / 0.514 |
| wan-110ms | baseline | after | 119.320 | 115.558–122.475 | 8.912 / 0.941 | 16.437 / 0.510 |
| wan-110ms | optimized | before | 124.727 | 112.428–132.204 | 9.075 / 0.924 | 16.229 / 0.517 |
| wan-110ms | optimized | after | 118.538 | 114.688–123.265 | 8.872 / 0.945 | 16.406 / 0.511 |
| wan-160ms | baseline | before | 170.809 | 167.213–175.114 | 12.190 / 0.688 | 23.289 / 0.360 |
| wan-160ms | baseline | after | 170.254 | 165.366–173.740 | 12.170 / 0.689 | 23.340 / 0.359 |
| wan-160ms | directory-only | before | 171.518 | 167.121–174.293 | 12.210 / 0.687 | 23.285 / 0.360 |
| wan-160ms | directory-only | after | 170.966 | 166.950–174.401 | 12.168 / 0.689 | 23.321 / 0.360 |
| wan-160ms | optimized | before | 170.144 | 166.634–175.054 | 12.139 / 0.691 | 23.264 / 0.361 |
| wan-160ms | optimized | after | 171.512 | 162.986–175.036 | 12.146 / 0.691 | 22.704 / 0.369 |

The nested-file phase counts below include both commands. Each cell gives total client calls (lstat/normalize), median summed SFTP seconds and median elapsed SFTP seconds. Phase medians are calculated independently across individual samples.

| Profile | Phase | Baseline calls / sum / elapsed | Directory-only calls / sum / elapsed | Final calls / sum / elapsed |
| --- | --- | ---: | ---: | ---: |
| wan-110ms | other | 54 (23/17) / 6.782 / 6.782 | — | 60 (25/21) / 7.489 / 7.489 |
| wan-110ms | preparation_backup | 140 (67/47) / 17.966 / 17.966 | — | 125 (56/43) / 21.073 / 14.375 |
| wan-110ms | staging_publish | 304 (140/95) / 38.445 / 38.445 | — | 289 (129/91) / 41.339 / 34.762 |
| wan-110ms | verification | 96 (45/33) / 12.783 / 12.783 | — | 84 (36/30) / 21.026 / 7.763 |
| wan-110ms | finalization | 48 (24/14) / 6.313 / 6.313 | — | 48 (24/14) / 6.434 / 6.434 |
| wan-160ms | other | 54 (23/17) / 9.671 / 9.671 | 54 (23/17) / 9.693 / 9.693 | 60 (25/21) / 10.566 / 10.566 |
| wan-160ms | preparation_backup | 140 (67/47) / 25.634 / 25.634 | 125 (56/43) / 23.101 / 23.101 | 125 (56/43) / 30.241 / 20.626 |
| wan-160ms | staging_publish | 304 (140/95) / 54.976 / 54.976 | 289 (129/91) / 52.443 / 52.443 | 289 (129/91) / 58.018 / 48.778 |
| wan-160ms | verification | 96 (45/33) / 18.184 / 18.184 | 84 (36/30) / 16.178 / 16.178 | 84 (36/30) / 29.812 / 10.990 |
| wan-160ms | finalization | 48 (24/14) / 9.013 / 9.013 | 48 (24/14) / 9.000 / 9.000 | 48 (24/14) / 8.798 / 8.798 |

Median exclusive phase wall times for the nested-file workload (seconds). Other includes work outside the explicit phases of each command, including SSH setup; the separately timed local handoff is listed below.

| Profile | Phase | Baseline | Directory-only | Final |
| --- | --- | ---: | ---: | ---: |
| wan-110ms | other | 9.525 | — | 10.954 |
| wan-110ms | preparation_backup | 18.319 | — | 14.636 |
| wan-110ms | staging_publish | 38.599 | — | 34.888 |
| wan-110ms | verification | 13.873 | — | 8.827 |
| wan-110ms | finalization | 6.371 | — | 6.488 |
| wan-160ms | other | 13.506 | 13.523 | 15.307 |
| wan-160ms | preparation_backup | 25.977 | 23.468 | 20.899 |
| wan-160ms | staging_publish | 55.122 | 52.602 | 48.844 |
| wan-160ms | verification | 19.639 | 17.696 | 12.361 |
| wan-160ms | finalization | 9.071 | 9.068 | 8.818 |

Per-phase operation counts for the 160 ms nested scenario are shown as baseline → directory-only → final. The two samples in each variant have the same counts.

| Operation | Other | Preparation and backup | Staging and publication | Verification | Finalization |
| --- | ---: | ---: | ---: | ---: | ---: |
| `chmod` | 1 → 1 → 1 | 1 → 1 → 1 | 5 → 5 → 5 | 0 → 0 → 0 | 0 → 0 → 0 |
| `close` | 4 → 4 → 4 | 8 → 8 → 8 | 19 → 19 → 19 | 6 → 6 → 6 | 3 → 3 → 3 |
| `lstat` | 23 → 23 → 25 | 67 → 56 → 56 | 140 → 129 → 129 | 45 → 36 → 36 | 24 → 24 → 24 |
| `mkdir` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `normalize` | 17 → 17 → 21 | 47 → 43 → 43 | 95 → 91 → 91 | 33 → 30 → 30 | 14 → 14 → 14 |
| `open` | 4 → 4 → 4 | 8 → 8 → 8 | 19 → 19 → 19 | 6 → 6 → 6 | 3 → 3 → 3 |
| `posix_rename` | 0 → 0 → 0 | 0 → 0 → 0 | 3 → 3 → 3 | 0 → 0 → 0 | 0 → 0 → 0 |
| `read` | 3 → 3 → 3 | 7 → 7 → 7 | 14 → 14 → 14 | 6 → 6 → 6 | 3 → 3 → 3 |
| `remove` | 1 → 1 → 1 | 1 → 1 → 1 | 1 → 1 → 1 | 0 → 0 → 0 | 1 → 1 → 1 |
| `rename` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `rmdir` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `write` | 1 → 1 → 1 | 1 → 1 → 1 | 5 → 5 → 5 | 0 → 0 → 0 | 0 → 0 → 0 |

| Profile | Variant | SSH connections (count / median s) | SFTP session opens (count / median s) | Local artifact handoff, median s | Public HTTP union, median s |
| --- | --- | ---: | ---: | ---: | ---: |
| wan-110ms | baseline | 2 / 1.962 | 2 / 0.738 | 0.005 | 0.967 |
| wan-110ms | optimized | 2 / 1.974 | 4 / 1.452 | 0.004 | 0.972 |
| wan-160ms | baseline | 2 / 2.753 | 2 / 1.039 | 0.006 | 1.353 |
| wan-160ms | directory-only | 2 / 2.738 | 2 / 1.046 | 0.008 | 1.398 |
| wan-160ms | optimized | 2 / 2.662 | 4 / 2.048 | 0.005 | 1.322 |

Repeat, nested and root operation counts and transferred bytes in the WAN scenarios (15 materials). The per-variant observations agree across the two profiles and both repetitions.

| Variant | Path | Total | lstat | normalize | open/close | read/write | mkdir/rmdir | chmod | posix_rename/rename/remove | Content up/down (B) | Control up/down (B) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| baseline | repeat | 463 | 214 | 138 | 32/32 | 26/6 | 1/1 | 6 | 2/1/4 | 0 / 39,110 | 20,133 / 198,900 |
| baseline | single-file | 562 | 259 | 166 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 89 / 39,681 | 20,133 / 198,900 |
| baseline | single-nested-file | 642 | 299 | 206 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 7,651 / 90,683 | 20,133 / 198,900 |
| directory-only | single-nested-file | 600 | 268 | 195 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 7,651 / 90,683 | 20,133 / 198,900 |
| optimized | repeat | 464 | 211 | 142 | 32/32 | 26/6 | 1/1 | 6 | 2/1/4 | 0 / 39,110 | 20,133 / 198,900 |
| optimized | single-file | 563 | 256 | 170 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 89 / 39,681 | 20,133 / 198,900 |
| optimized | single-nested-file | 606 | 270 | 199 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 7,651 / 90,683 | 20,133 / 198,900 |

### Repeated matched scenario matrix and scaling

The entries list every individual measured active interval. The operation and content-transfer counts are invariant within each set of repetitions. Recovery integrity is verified separately in the interrupted scenario.

| Profile | Materials | Scenario | Baseline times (s) | Final times (s) | Median change | Baseline → final calls | Content up/down (B), baseline → final |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| loopback | 15 | repeat | 0.776, 0.758, 0.752 | 0.832, 0.772, 0.791 | +4.4% | 463 → 464 | 0 / 39,110 (both) |
| loopback | 15 | single-file | 0.779, 0.802, 0.791 | 0.754, 0.783, 0.757 | -4.3% | 562 → 563 | 89 / 39,681 (both) |
| loopback | 15 | single-nested-file | 0.784, 0.783, 0.796 | 0.810, 0.800, 0.829 | +3.3% | 642 → 606 | 7,651 / 90,683 (both) |
| loopback | 15 | guide-update | 4.609, 4.568, 4.578 | 4.424, 4.402, 4.454 | -3.4% | 1655 → 1456 | 1,327,168 / 9,328,390 (both) |
| loopback | 15 | interrupted | 3.347, 3.356, 3.359 | 3.239, 3.020, 3.029 | -9.7% | 1014 → 915 | 1,327,168 / 5,426,378 (both) |
| loopback | 15 | guide-update-large | 17.919, 17.976, 17.863 | 15.438, 15.567, 15.423 | -13.8% | 1655 → 1456 | 5,960,492 / 41,761,658 (both) |
| loopback | 15 | guide-add | 3.456, 3.442, 3.518 | 3.176, 3.142, 3.412 | -8.1% | 2064 → 1899 | 1,376,655 / 4,357,371 (both) |
| loopback | 16 | guide-delete | 3.669, 3.677, 2.573 | 2.661, 2.709, 2.619 | -27.5% | 2094 → 1779 | 47,074 / 5,686,952 (both) |
| loopback | 15 | css | 3.631, 3.665, 3.666 | 3.159, 4.192, 3.330 | -9.1% | 9314 → 7284 | 482,832 / 3,403,206 (both) |
| loopback | 100 | repeat | 2.019, 2.041, 2.061 | 2.059, 2.083, 2.066 | +1.2% | 463 → 464 | 0 / 39,110 (both) |
| loopback | 100 | single-file | 2.077, 2.092, 2.076 | 2.056, 2.015, 2.038 | -1.9% | 562 → 563 | 89 / 39,681 (both) |
| loopback | 100 | single-nested-file | 2.072, 2.103, 2.091 | 2.164, 2.074, 2.101 | +0.5% | 642 → 606 | 7,651 / 90,683 (both) |
| loopback | 100 | guide-update | 5.918, 5.951, 5.897 | 5.809, 6.028, 6.876 | +1.9% | 1655 → 1456 | 1,327,168 / 9,328,390 (both) |
| loopback | 100 | guide-update-large | 19.164, 19.264, 19.060 | 19.314, 19.341, 20.492 | +0.9% | 1655 → 1456 | 5,960,492 / 41,761,658 (both) |
| loopback | 1000 | repeat | 27.504, 17.977, 17.890 | 19.717, 18.021, 18.640 | +3.7% | 463 → 464 | 0 / 39,110 (both) |
| loopback | 1000 | single-file | 20.251, 20.782, 20.501 | 19.551, 19.841, 19.504 | -4.6% | 562 → 563 | 89 / 39,681 (both) |
| loopback | 1000 | single-nested-file | 21.123, 21.449, 20.600 | 24.000, 21.698, 20.388 | +2.7% | 642 → 606 | 7,651 / 90,683 (both) |
| loopback | 1000 | guide-update | 27.484, 28.402, 25.751 | 24.713, 25.742, 23.635 | -10.1% | 1655 → 1456 | 1,327,168 / 9,328,390 (both) |
| loopback | 1000 | guide-update-large | 37.614, 37.604, 38.568 | 38.062, 36.109, 35.876 | -4.0% | 1655 → 1456 | 5,960,492 / 41,761,658 (both) |
| wan-6ms | 15 | repeat | 6.243, 6.295 | 6.324, 6.164 | -0.4% | 463 → 464 | 0 / 39,110 (both) |
| wan-6ms | 15 | single-file | 7.381, 7.350 | 7.052, 6.958 | -4.9% | 562 → 563 | 89 / 39,681 (both) |
| wan-6ms | 15 | single-nested-file | 8.347, 8.144 | 7.315, 7.437 | -10.5% | 642 → 606 | 7,651 / 90,683 (both) |
| wan-6ms | 15 | guide-update | 36.961, 37.408 | 31.611, 31.311 | -15.4% | 1655 → 1456 | 1,327,168 / 9,328,390 (both) |
| wan-6ms | 15 | guide-update-large | 101.067, 101.780 | 90.250, 91.578 | -10.4% | 1655 → 1456 | 5,960,492 / 41,761,658 (both) |
| wan-6ms | 15 | guide-add | 33.870, 34.126 | 28.100, 27.707 | -17.9% | 2064 → 1899 | 1,376,655 / 4,357,371 (both) |
| wan-6ms | 15 | css | 108.717, 108.734 | 70.574, 65.132 | -37.6% | 9314 → 7284 | 482,832 / 3,403,206 (both) |
| wan-6ms-scale | 100 | single-file | 10.205 | 9.206 | -9.8% | 562 → 563 | 89 / 39,681 (both) |
| wan-6ms-scale | 100 | single-nested-file | 10.730 | 9.501 | -11.5% | 642 → 606 | 7,651 / 90,683 (both) |
| wan-6ms-scale | 1000 | single-file | 38.238 | 40.145 | +5.0% | 562 → 563 | 89 / 39,681 (both) |
| wan-6ms-scale | 1000 | single-nested-file | 43.133 | 45.157 | +4.7% | 642 → 606 | 7,651 / 90,683 (both) |
| wan-20ms | 15 | css | 271.820 | 200.693 | -26.2% | 9314 → 7284 | 482,832 / 3,403,206 (both) |

| Materials | Scenario | Baseline → final control upload (B) | Baseline → final control download (B) | Manifest before/after (B) |
| ---: | --- | ---: | ---: | ---: |
| 15 | repeat | 20,133 → 20,133 | 198,900 → 198,900 | 19,772/19,772 |
| 15 | single-file | 20,133 → 20,133 | 198,900 → 198,900 | 19,772/19,772 |
| 15 | single-nested-file | 20,133 → 20,133 | 198,900 → 198,900 | 19,772/19,772 |
| 100 | repeat | 96,463 → 96,463 | 962,200 → 962,200 | 96,102/96,102 |
| 100 | single-file | 96,463 → 96,463 | 962,200 → 962,200 | 96,102/96,102 |
| 100 | single-nested-file | 96,463 → 96,463 | 962,200 → 962,200 | 96,102/96,102 |
| 1000 | repeat | 904,663 → 904,663 | 9,044,200 → 9,044,200 | 904,302/904,302 |
| 1000 | single-file | 904,663 → 904,663 | 9,044,200 → 9,044,200 | 904,302/904,302 |
| 1000 | single-nested-file | 904,663 → 904,663 | 9,044,200 → 9,044,200 | 904,302/904,302 |

| Interrupted rollback (15 materials) | Baseline individual times (s) | Final individual times (s) | Baseline → final calls |
| --- | ---: | ---: | ---: |
| loopback | 3.924, 3.904, 3.891 | 3.599, 3.472, 4.017 | 1400 → 1240 |

### Interpretation and controlled budget results

For the current 15-material collection with section pages and sitewide navigation, the slowest optimized repeat, root-file and nested-file publications were 92.603, 102.621 and 106.847 s at 160 ms, all within the 120 s controlled budget. The maximum guide-update, large-guide and guide-add times were 31.611, 91.578 and 28.100 s respectively at 6 ms, all within 300 s. The maximum CSS publication time was 200.693 s at 20 ms, within 600 s. This scenario updates 51 HTML files plus the immutable stylesheet transition; content upload/download increased to 482,832/3,403,206 B with the navigation markup. Both variants transferred identical payloads, and optimization reduced the call count from 9,314 to 7,284 and elapsed time by 26.2%.

At 160 ms the directory-only change reduced the nested-file median from 123.321 to 116.365 s; the full optimization reduced it to 106.234 s (13.9%). The nested-file improvement at 110 ms was 12.6%. The single-file median improved by 6.6% at 160 ms and 9.4% at 110 ms. Repeat publication increased by 1.1% at 160 ms and improved by 2.6% at 110 ms. The 100- and 1,000-material shaped scaling cases remain individual observations; at 1,000 materials the root-file case increased by 5.0% and the nested-file case by 4.7%. The 1,000-material loopback nested-file median increased by 2.7%, with overlapping ranges and collection-independent SFTP operation and content-transfer counts. The low-latency variation and measured overheads remain visible in the matched matrix. The controlled measurements include observed setup, local artifact handoff and deployment verification work; protected workflow overhead and actual hosting latency still require separately authorized production observations.

### Retained final evidence and reproducibility

All measurement files, logs, source and recipe snapshots and recovery archives are retained in `build/issue-153-review-lifecycle.BBDuNf`. The exact final result and ZIP inventory identities follow.

| Result | Samples | Host verification | SHA-256 | Recovery ZIP bytes | ZIP inventory SHA-256 |
| --- | ---: | --- | --- | ---: | --- |
| `baseline/loopback.json` | 57 | complete | `e95cd0c6cbc7c603ac8111366717d0c5338e615154b20f9d7499ad3e7373f1e0` | 72,594,061 | `2bce9b7412188e97e9ae5be5efaa9206d3fc15ec10ade29bc6458fb688702e5f` |
| `baseline/wan-6ms.json` | 14 | complete | `887e3bbc0fb6d000b318f7285cdf67c92880e57bc0829d6be044e253cf94a73d` | 10,457,381 | `fdc56d245a65a938d879c51e6b91b9de05325edd4e79e18795bd15906a8279c1` |
| `baseline/wan-6ms-scale.json` | 4 | complete | `e04b34a7704aa8ecef280811ec64a5b2c47c3f92a0ce3af12a76ca7c8499a5dc` | 3,163,133 | `299f92d94b00f35508adb4c68703b5a890596a111a50009f59e30666eeb9a91d` |
| `baseline/wan-20ms.json` | 1 | complete | `4f2772e8a235352752994d4562d8d16a125d828a1b4c0eb785df8ee49e9d0073` | 183,872 | `3295f6fbe51e594740a8f789533b60ebd72cfc3134a77e781fe2aaf08876e83e` |
| `baseline/wan-110ms.json` | 6 | complete | `2b6704631c64094ed8874b0e750b6f5bc7f8504340f5aca4b8108cd29e9318d4` | 155,242 | `2aa7cd5373d7c7ebe1fcc072a83efe5c5c7f468a1e0bf86df1335e7337c36189` |
| `baseline/wan-160ms.json` | 6 | complete | `bea6a8cc50c0a627848d0172b13e9c2dfe16fbd480578c7fc0e813832c324c5b` | 155,242 | `491eafffd4ac0a3e5864bf070051cf2ce50e2e5a2f9fb066346a5dafe2c57ae1` |
| `optimized/loopback.json` | 57 | complete | `68b9405fa1ad9c2f7817ba6f324cad4fbbc8c3fe37e07a28eea7bf750718982e` | 72,594,061 | `a25d21803ffd5794a9067fd82db715121abc814a47bdac5e6a5958dcf94d0b1d` |
| `optimized/wan-6ms.json` | 14 | complete | `a40409346e8e92735d19205ff66c6d13d445688c8b4e48a7e7f69e72e87f32c4` | 10,457,381 | `807bb6c5e703448e44b1668fa36d45d3a91a8f10ab42f19142a427af832e9e8c` |
| `optimized/wan-6ms-scale.json` | 4 | complete | `d9146f35f47ca041d8c7f7de084adb97be512538e690ee669d22726bf559ed25` | 3,163,133 | `7fe75f90acada87331d8659c6b06985f1f6339b98948aa5c1961b7b0ae4f05e7` |
| `optimized/wan-20ms.json` | 1 | complete | `27d4bfba05d61a1d8d3999847631e5741b27d2833d44d7531905dcbb64c487bd` | 183,872 | `45725c71c6844d16a759a0b16594ae4b09b942b2e1387ca711738293ddd33612` |
| `optimized/wan-110ms.json` | 6 | complete | `b8771b8ece76fef0a6e662d36afd7f135ae87175e157fdc6eb1cde5682c08816` | 155,242 | `ba403ed10cfeb5559d8cbe2ef0845715855669c1d6100e324aac586eb239a71d` |
| `optimized/wan-160ms.json` | 6 | complete | `f5da99b4ef16b1d2f707cb30c360b2afb0056ad7bad9842cacf44ba5e69cdfa7` | 155,242 | `566981066da4a9b2a7119b708da4a3681f02a4b8aebaad8fedef1e5b47ba34df` |
| `directory-only/wan-160ms.json` | 2 | complete | `1d263ec7dac71a64eac2420c9977aee0c0d718422ad6945835a623dbc90116c2` | 55,038 | `9b3488b3464803f37501e3aba5150ca97a742f4d458a7a5622c3c21099a0b866` |
| `baseline/smoke.json` | 3 | complete | `72ae41d2084c03027914345fd274f86ad77c2c68120ee4d1b287b467bf3a9181` | 77,618 | `1b24b171515d3a099aae5b479a6d413597cb9426bd2bf5d6aa312c7e3f707ef4` |
| `optimized/smoke.json` | 7 | complete | `c6f816f19b95c86106a7c3d2fc6b9fe17c1a280b1862c2c399fc3770da63fcd4` | 1,618,938 | `faeef7974318c0b0fad66abacd3d7828df6a67ca17bf998f318c62b44aa399bd` |

| Source variant | `deploy_site.py` SHA-256 | `benchmark_deployment.py` SHA-256 |
| --- | --- | --- |
| baseline | `c7f71ac13f03ecf9f32719b03e582a4d2afaaf2ac53b4f724f1cbd26d7c6f31f` | `e50a7090578ec497fbb59128be83789bc93006270f1c73aa050ce5fcb61e1dac` |
| directory-only | `a84dd88bdb19f63cba461b93c42a03d69de157a852e57356607b086bb46d8748` | `e50a7090578ec497fbb59128be83789bc93006270f1c73aa050ce5fcb61e1dac` |
| optimized | `9e7ed93e3b47d0be3fbd2b70504f3702635bb72f85c95a4fa420e98204cbb587` | `e50a7090578ec497fbb59128be83789bc93006270f1c73aa050ce5fcb61e1dac` |

The common launcher SHA-256 is `7e50435f4aac62b4a01f3abe4b75e17a091020d1253f851b35e823aa53712807` and the section-catalog module SHA-256 is `e9e5ddcde655c22560c19c9f576f0a3fe862a477747ff7f78376bff6caeb992d`. All three deployment source hashes match those in the section-aware matrix exactly. The comparison tables were generated by `summarize.py` (output SHA-256 `e634cb75d49f505a211dd5604f05c52c6c997c537106c5bf28636a4df49d15b3`) and the raw result and ZIP identities by `evidence-manifest.py` (output SHA-256 `9bde54a64d571a04a64dbf14cc937837506908c435c5453eb54d4df5012012f6`). The retained `run-all.sh` records the targeted regressions, benchmark, independent verification, CI-equivalent sequence and extra isolated OpenSSH experiments. `verify-evidence.py` authenticates every report and archive and independently checks the matched traffic, guards and chronology. `verify-negative-evidence.py` exercises all 31 coherent alterations against the fresh actual reports.

To repeat the full matrix on this fixture, use the commands in the fourth-review reproduction above with `evidence_dir="$PWD/build/issue-153-review-lifecycle.BBDuNf"`, a fresh `result_dir` and `--commit 1008538fc85f0a7e70206cf0ded6e26de6536554`. The retained `run-matrix.sh` records the actual invocation order. Keep the 15 JSON reports with their adjacent run-specific recovery ZIP directories for independent read-back.

### Regression and CI-equivalent verification on the navigation-aware branch

The targeted runtime regression suite passed all 239 tests in 34.428 s (log SHA-256 `c052825d9e6117d41f411a6aac2e2bf4aa393bdb015a5c68f37e734ea6b77216`). The full site CI-equivalent job verified the pinned build recipe, built the isolated `linux/amd64` site image `sha256:95e9d81ab038358dd8896c07312160164edeab8ef82e0b0e828f5ddf8ced3144`, and executed `just build check reproducibility` with networking disabled. All 304 Python tests passed (85.897 s), including the added lifecycle and navigation regressions. Site validation passed for all 15 guides in both languages and all five independent reproducibility comparisons passed across the complete 173-path inventory.

| Reproducibility check | Expected differences | Removed | Added |
| --- | ---: | ---: | ---: |
| Independent clean build | 0 | 0 | 0 |
| CSS change | 51 | 1 | 1 |
| Single material change | 10 | 0 | 0 |
| Base path override | 51 | 0 | 0 |
| Independent preview build | 0 | 0 | 0 |

All five generated navigation, analytics and redirect JavaScript tests passed under Node.js `v25.9.0` using the output copied from the tested image. The complete generated site matches the authenticated [CI artifact 18226890365](https://github.com/zhunkoff/world-illustrated/actions/runs/52715062326) on all 173 paths and SHA-256 values. The `artifact-digest` command returned `966eb1ed31831a8686c79ec8b76369f5d2ec938a2ea649c26ef105cc955554cf` with the updated base commit as source identity, exactly matching the authenticated fixture's source manifest. Complete site check log SHA-256 is `36fac7a0ac1cc44b28abc43bff63356708d45fee73c67b16cb17f1ffe23e1d9e`; JavaScript test log SHA-256 is `f765f55b9bbadd81e8081e18e23fe8046859bdabdaa1bfc6a06ade3af6b741de`; verified output inventory SHA-256 is `0875dd0893bfa3ec8137c4784907a751d3f588731d26768c6a9c9b2169a7881c`.

The separate deployment runtime job built image `sha256:7093ab897c392470c1a5da8d8db7fee5ac263700b9e026c65bfa9ac33c6101a8`, packaged the archive (SHA-256 `e8c46b7506db557ab21af0880c67f027d82f1f54ac61cddc4c11c9d156415aeb`), verified and loaded it through the protected wrapper and passed the recovery-metrics smoke test. All 140 network-isolated runtime tests passed (13.403 s, log SHA-256 `d3c145e9a1e0ba3a9afeab7939f4c3fb85b8f2346bc646f9db558aa8afbbd021`). The targeted, full site and runtime logs contained no Python traceback. Exact CI-equivalent commands and logs are retained in `run-ci.sh` and `ci/`. A hosted GitHub CI run on the committed integrated revision remains a delivery step.

The real OpenSSH race regression rejected both parent-substitution cases on all three channels and left the outside directory intact. The genuine production connection policy verified files through one, two and three channels with disposable servers configured for `MaxSessions` 1, 2 and 10 respectively, including the expected optional-channel refusals. The log `optimized/openssh-race-regression.log` has SHA-256 `12f97e2304aa1d3cc7157130b5d83859e011808e910a827589fb02b26cf34a28`.

### Repeated private staging experiment

The additional staging comparison used the same disposable OpenSSH transport at nominal 160 ms with a verified median `lstat` RTT of 175.072 ms. Both variants staged the identical 7,651 B nested HTML payload, 19,772 B commit-bound manifest and two empty probe files. Trial order alternated. Checks covered exclusive creation, read-back hashes, mode bits, atomic probe rename and full private-directory cleanup. Common channel setup and private directory creation/cleanup were outside each timed interval.

| Private staging variant | Individual times (s) | Median (s) | Median summed SFTP (s) | Median SFTP union (s) | Calls |
| --- | ---: | ---: | ---: | ---: | ---: |
| Serial | 13.874, 13.909, 13.985 | 13.909 | 13.887 | 13.887 | 77 |
| Two channels | 13.769, 13.818, 13.802 | 13.802 | 25.480 | 13.795 | 77 |

All six trials passed with identical operation and transfer vectors. The median wall difference was 0.108 s (0.78%) while summed client durations increased substantially during overlap. The result supports retaining serial private staging for this workload with its existing mutation and recovery boundaries. The script `staging-evaluation.py` and raw log `optimized/staging-evaluation.log` (SHA-256 `9c9d1fa96e610455faaeb606c683d91d892765c478267714a98c5b55a23ab9ed`) are retained with the final evidence.

All three sixth-review findings in [Issue #153](https://github.com/zhunkoff/world-illustrated/issues/153) now have passing regression coverage and were independently reproduced as rejected alterations to the fresh navigation-aware benchmark results. The complete matrix, recovery and release integrity checks and full local CI-equivalent verification passed. Controlled current-size observations meet their timing budgets. Actual protected production active-job repeat and nested-file targets, and the remaining production criteria of Issues [#149](https://github.com/zhunkoff/world-illustrated/issues/149) and [#120](https://github.com/zhunkoff/world-illustrated/issues/120), require separately approved live observations on the integrated deployment implementation. No production deployment was initiated as part of this work.

## Issue #153 seventh review corrections and repeated benchmark

### Native read checksums and chronological file state

The seventh review reproduced two gaps on the real sixth-review results. In the 160 ms nested-file sample, all five native pre-publication manifest downloads could claim the target manifest checksum while preserving the original 19,772 B lengths. The host accepted those claims even though publication had yet to rename the staging manifest. A second alteration changed the staged manifest's successful pre-read `lstat` to `NO_SUCH_FILE`, including the corresponding wire status, observed and instrumented interval flags and recalculated timing summaries; the subsequent successful read-back was still accepted.

The native observer now retains the bytes returned by each successful SFTP read, including empty reads and reads outside a numbered verification pass. It calculates SHA-256 from those bytes after stopping the measurement timer. The serialized native records contain digests and transfer evidence rather than the payloads. The verifier reconciles the native read evidence with the independently observed file downloads by path, scope, verification pass, byte count and checksum. Numbered verification reads must also agree with the recorded native interval and checksum. Each read-only file handle must perform exactly one native read, and each exclusive-create handle exactly one write and mode change. Immediately before a read-only open, the evidence must show a successful file `lstat` with fresh, matching directory guards in the same phase and pass.

The host and worker also replay the completed SFTP operations across all channels and commands in each sample. The initial file state comes from the authenticated before-manifest digest, affected-file inventory and existing directories. Exclusive creation installs an empty file, writes establish the verified staged checksum, renames move that checksum to the destination, and removals consume it. Successful opens and metadata responses must agree with the replayed state, including absence before creation and after stage consumption. Every native read must carry the checksum of the file that exists at that instant. The replay covers preparation, publication, the deliberately interrupted prefix and recovery. Each completed command must agree with its expected manifest, affected files, transaction-marker and operation-lock state, including the retained immutable stylesheet and cleanup of private staging. The existing protocol, chronological mutation, path-confinement and release-integrity checks continue to run.

Four additional regression methods cover inconsistent and coherently substituted before-manifest checksums, a coherently changed missing staged-file `lstat` followed by a successful read-back, contradictory file existence after a rename outside a numbered verification pass, and retention of both empty and nonempty native read results. All 383 commands from the previous complete matrix also passed the new chronological check on an in-memory association of their separate, ordered native read and verified download records before collection was rerun. The historical JSON files were preserved. The production deployment implementation is identical to the sixth-review benchmark, with SHA-256 `9e7ed93e3b47d0be3fbd2b70504f3702635bb72f85c95a4fa420e98204cbb587`.

### Authenticated fixture and repeatability

The base was verified against the current GitHub `main` at the start of this work, `1008538fc85f0a7e70206cf0ded6e26de6536554`. The same authenticated [CI run 52715062326](https://github.com/zhunkoff/world-illustrated/actions/runs/52715062326) and artifact 18226890365 supply all 173 regular output files (27,217,567 B). The source ZIP SHA-256 is `91a9939420aa8dc2f47ac92cd615136d05ae2618680e0dbe183f7b3d7f6b5714`; the source release-manifest SHA-256 is `966eb1ed31831a8686c79ec8b76369f5d2ec938a2ea649c26ef105cc955554cf`; the artifact and run metadata SHA-256 values are `365ca6ec90abacc422a67139d13218ab7f51c9051c75a09f99c6d1b2843af526` and `ad5de9ce5b7e6e766c6449dde92f42a070f3838671aa2d4cdb677d8f1b53bdc7`. The nested-file replacement is 7,651 B, and the localized section paths and navigation-aware outputs match the sixth-review fixture.

The complete matrix ran sequentially on 30 December 2026 UTC from 12:24:06 to 14:21:58 using disposable OpenSSH containers and network shaping. It used the locked build image `ghcr.io/zhunkoff/world-illustrated-build-env@sha256:4232074a4a1c6cdd2b9373ed898981429e41d6e7072471c6a7dd10cf25b772a9`, benchmark image `sha256:69c8bb2a751d8b36d636c9ee444f4c2c14f051571f8dbe3b0120864611bb0bf4`, benchmark Dockerfile SHA-256 `e439bc49348e96eb5e9b84ca32f6eef1002afa6ada147e7f0e18d0fd70ed7220`, Python 3.13.5, Paramiko 3.5.1, OpenSSH 10.0p2 Debian-7+deb13u4 and Linux 6.12.54-linuxkit on x86_64 (12 logical CPUs visible to the container). All three deployment variants use the new common validator and the same authenticated input fixture.

### Independent verification of the full new matrix

All 188 observations completed (88 matched observations per primary variant, two directory-only observations, three baseline smoke observations and seven optimized smoke observations). Independent read-back verified all 15 result files, 383 commands, 188 handoff windows and 188 recovery ZIPs totaling 175,169,456 B. All 88 workload pairs matched their affected and canonical file checksums, final release audit, manifest identities, backup inventory and publication and recovery content/control transfer vectors.

The new evidence includes 285,034 native client calls, 508,400 SFTP packet request/response pairs including 240,374 read/write requests, and 1,958,653,730 payload bytes. All 135,376 shaped packet intervals passed the per-packet RTT and rate checks, with minimum margins of 0.665 ms and 6.603 ms respectively. All 429,147 enclosing windows of overlapping SFTP/HTTP transfers passed the shared-rate check with a minimum margin of 14.868 ms. All 5,446 unsuccessful metadata responses were `NO_SUCH_FILE`, including 112 precise timestamped absence checks. All 3,250 metadata mutation responses succeeded, including 195 exact atomic-overwrite probes. The separate enumeration confirmed fresh canonical parent guards before 17,008 opens and after 14,440 read closes; it checked 56 expected live deletions and 31 commands with localized section mutations. An independent chronological replay checked all 14,440 native read checksums, 38,129 file `lstat` responses and 14,440 successful pre-read `lstat` checks across the 383 commands.

The negative-evidence driver rejected all 37 alterations, including the 31 earlier cases and six new cases on copies of the fresh real reports. The five 19,772 B before-manifest download events were substituted with the target checksum before the measured release rename at 63.353579 s. Changing the download evidence alone failed the exact native transfer reconciliation; changing both the download and native digests failed chronological file-state reconciliation. The converse mutation of one post-publication read and the substitution of seven manifest reads during interrupted-publication recovery also failed chronological reconciliation. The staged manifest `lstat` at 18.024092 s was coherently changed to `NO_SUCH_FILE` while the read open at 18.554474 s remained successful; the required pre-read file check rejected it. Claiming a successful `lstat` of the same consumed staging file after its rename failed chronological reconciliation. The original 160 ms and smoke reports remained byte-identical (SHA-256 `835e009266e91a66dbbb1f219bf1b7ec9aeb78225ca16818bb4670fb5ccd2d9b` and `97d22f6cd82b43d975e23002901c7f227d4f7063b6b8ab3ab4c403010b8d2bb7`). The complete read-back and negative-evidence logs have SHA-256 `5af501149d3bbb3e6fd0a808cbc3326b0671ed5e278ee77e742442a177848a91` and `b66883904245e83a713fd24e164f2bc68b4dc3bd11f77d8edfb78e158998831c` respectively.

### Corrected high-delay repeat and single-file results

| Profile | Path | Baseline individual times (s) | Directory-only individual times (s) | Final individual times (s) | Baseline median (s) | Final median (s) | Change (%) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| wan-110ms | repeat | 64.242, 64.299 | — | 66.972, 66.670 | 64.270 | 66.821 | +4.0% |
| wan-110ms | single-file | 76.803, 76.779 | — | 73.900, 73.918 | 76.791 | 73.909 | -3.8% |
| wan-110ms | single-nested-file | 86.416, 86.403 | — | 78.831, 78.865 | 86.410 | 78.848 | -8.8% |
| wan-160ms | repeat | 91.568, 91.420 | — | 92.640, 92.591 | 91.494 | 92.615 | +1.2% |
| wan-160ms | single-file | 113.043, 113.223 | — | 102.635, 104.253 | 113.133 | 103.444 | -8.6% |
| wan-160ms | single-nested-file | 122.668, 122.287 | 115.881, 115.922 | 111.548, 112.061 | 122.478 | 111.805 | -8.7% |

### Calibration and setup

| Profile | Variant | Calibration | Median lstat (ms) | Min–max (ms) | 1 MiB upload (s / Mbit/s) | 1 MiB download (s / Mbit/s) |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| loopback | baseline | before | 0.168 | 0.147–0.619 | 0.935 / 8.974 | 0.247 / 33.987 |
| loopback | baseline | after | 0.180 | 0.157–0.224 | 0.939 / 8.938 | 0.241 / 34.736 |
| loopback | optimized | before | 0.161 | 0.145–0.205 | 0.946 / 8.865 | 0.270 / 31.014 |
| loopback | optimized | after | 0.162 | 0.130–0.209 | 0.882 / 9.514 | 0.244 / 34.445 |
| wan-6ms | baseline | before | 9.797 | 7.998–11.251 | 1.745 / 4.807 | 1.772 / 4.735 |
| wan-6ms | baseline | after | 10.071 | 8.586–10.687 | 1.730 / 4.849 | 1.814 / 4.623 |
| wan-6ms | optimized | before | 8.478 | 7.820–10.141 | 1.614 / 5.197 | 1.582 / 5.302 |
| wan-6ms | optimized | after | 10.433 | 8.484–12.749 | 1.827 / 4.592 | 1.981 / 4.235 |
| wan-6ms-scale | baseline | before | 10.129 | 8.694–11.109 | 1.752 / 4.789 | 1.784 / 4.703 |
| wan-6ms-scale | baseline | after | 10.128 | 8.925–11.116 | 1.738 / 4.828 | 1.809 / 4.638 |
| wan-6ms-scale | optimized | before | 10.883 | 9.219–12.812 | 1.835 / 4.572 | 1.958 / 4.283 |
| wan-6ms-scale | optimized | after | 10.722 | 9.026–13.205 | 1.809 / 4.638 | 1.944 / 4.315 |
| wan-20ms | baseline | before | 26.631 | 23.252–29.437 | 3.042 / 2.758 | 4.166 / 2.013 |
| wan-20ms | baseline | after | 26.571 | 24.484–28.904 | 3.052 / 2.749 | 4.253 / 1.972 |
| wan-20ms | optimized | before | 29.818 | 23.572–33.903 | 3.269 / 2.566 | 4.584 / 1.830 |
| wan-20ms | optimized | after | 27.291 | 24.112–32.980 | 3.242 / 2.587 | 4.449 / 1.885 |
| wan-110ms | baseline | before | 118.772 | 115.087–123.291 | 8.840 / 0.949 | 16.316 / 0.514 |
| wan-110ms | baseline | after | 118.321 | 115.097–122.733 | 8.808 / 0.952 | 16.412 / 0.511 |
| wan-110ms | optimized | before | 121.043 | 114.946–129.651 | 9.180 / 0.914 | 16.625 / 0.505 |
| wan-110ms | optimized | after | 120.643 | 113.911–129.444 | 9.222 / 0.910 | 16.840 / 0.498 |
| wan-160ms | baseline | before | 163.175 | 161.620–165.837 | 11.797 / 0.711 | 23.217 / 0.361 |
| wan-160ms | baseline | after | 169.918 | 166.053–173.150 | 12.185 / 0.688 | 23.290 / 0.360 |
| wan-160ms | directory-only | before | 167.347 | 163.473–173.865 | 12.183 / 0.689 | 23.224 / 0.361 |
| wan-160ms | directory-only | after | 169.468 | 164.652–173.152 | 12.163 / 0.690 | 23.246 / 0.361 |
| wan-160ms | optimized | before | 169.597 | 165.466–175.730 | 12.176 / 0.689 | 23.323 / 0.360 |
| wan-160ms | optimized | after | 174.218 | 166.030–183.318 | 12.498 / 0.671 | 24.144 / 0.347 |

The nested-file phase counts below include both commands. Each cell gives total client calls (lstat/normalize), median summed SFTP seconds and median elapsed SFTP seconds. Phase medians are calculated independently across individual samples.

| Profile | Phase | Baseline calls / sum / elapsed | Directory-only calls / sum / elapsed | Final calls / sum / elapsed |
| --- | --- | ---: | ---: | ---: |
| wan-110ms | other | 54 (23/17) / 6.740 / 6.740 | — | 60 (25/21) / 7.728 / 7.728 |
| wan-110ms | preparation_backup | 140 (67/47) / 17.886 / 17.886 | — | 125 (56/43) / 21.965 / 14.974 |
| wan-110ms | staging_publish | 304 (140/95) / 38.440 / 38.440 | — | 289 (129/91) / 43.259 / 36.192 |
| wan-110ms | verification | 96 (45/33) / 12.701 / 12.701 | — | 84 (36/30) / 22.090 / 8.171 |
| wan-110ms | finalization | 48 (24/14) / 6.294 / 6.294 | — | 48 (24/14) / 6.600 / 6.600 |
| wan-160ms | other | 54 (23/17) / 9.560 / 9.560 | 54 (23/17) / 9.675 / 9.675 | 60 (25/21) / 11.029 / 11.029 |
| wan-160ms | preparation_backup | 140 (67/47) / 25.307 / 25.307 | 125 (56/43) / 23.029 / 23.029 | 125 (56/43) / 31.068 / 21.296 |
| wan-160ms | staging_publish | 304 (140/95) / 54.954 / 54.954 | 289 (129/91) / 52.235 / 52.235 | 289 (129/91) / 61.370 / 51.561 |
| wan-160ms | verification | 96 (45/33) / 18.101 / 18.101 | 84 (36/30) / 16.126 / 16.126 | 84 (36/30) / 31.170 / 11.509 |
| wan-160ms | finalization | 48 (24/14) / 8.833 / 8.833 | 48 (24/14) / 8.953 / 8.953 | 48 (24/14) / 9.441 / 9.441 |

Median exclusive phase wall times for the nested-file workload (seconds). Other includes work outside the explicit phases of each command, including SSH setup; the separately timed local handoff is listed below.

| Profile | Phase | Baseline | Directory-only | Final |
| --- | --- | ---: | ---: | ---: |
| wan-110ms | other | 9.490 | — | 11.334 |
| wan-110ms | preparation_backup | 18.187 | — | 15.269 |
| wan-110ms | staging_publish | 38.594 | — | 36.327 |
| wan-110ms | verification | 13.783 | — | 9.259 |
| wan-110ms | finalization | 6.351 | — | 6.654 |
| wan-160ms | other | 13.240 | 13.487 | 15.982 |
| wan-160ms | preparation_backup | 25.643 | 23.398 | 21.639 |
| wan-160ms | staging_publish | 55.111 | 52.372 | 51.700 |
| wan-160ms | verification | 19.598 | 17.632 | 12.985 |
| wan-160ms | finalization | 8.881 | 9.005 | 9.492 |

Per-phase operation counts for the 160 ms nested scenario are shown as baseline → directory-only → final. The two samples in each variant have the same counts.

| Operation | Other | Preparation and backup | Staging and publication | Verification | Finalization |
| --- | ---: | ---: | ---: | ---: | ---: |
| `chmod` | 1 → 1 → 1 | 1 → 1 → 1 | 5 → 5 → 5 | 0 → 0 → 0 | 0 → 0 → 0 |
| `close` | 4 → 4 → 4 | 8 → 8 → 8 | 19 → 19 → 19 | 6 → 6 → 6 | 3 → 3 → 3 |
| `lstat` | 23 → 23 → 25 | 67 → 56 → 56 | 140 → 129 → 129 | 45 → 36 → 36 | 24 → 24 → 24 |
| `mkdir` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `normalize` | 17 → 17 → 21 | 47 → 43 → 43 | 95 → 91 → 91 | 33 → 30 → 30 | 14 → 14 → 14 |
| `open` | 4 → 4 → 4 | 8 → 8 → 8 | 19 → 19 → 19 | 6 → 6 → 6 | 3 → 3 → 3 |
| `posix_rename` | 0 → 0 → 0 | 0 → 0 → 0 | 3 → 3 → 3 | 0 → 0 → 0 | 0 → 0 → 0 |
| `read` | 3 → 3 → 3 | 7 → 7 → 7 | 14 → 14 → 14 | 6 → 6 → 6 | 3 → 3 → 3 |
| `remove` | 1 → 1 → 1 | 1 → 1 → 1 | 1 → 1 → 1 | 0 → 0 → 0 | 1 → 1 → 1 |
| `rename` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `rmdir` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `write` | 1 → 1 → 1 | 1 → 1 → 1 | 5 → 5 → 5 | 0 → 0 → 0 | 0 → 0 → 0 |

| Profile | Variant | SSH connections (count / median s) | SFTP session opens (count / median s) | Local artifact handoff, median s | Public HTTP union, median s |
| --- | --- | ---: | ---: | ---: | ---: |
| wan-110ms | baseline | 2 / 1.968 | 2 / 0.740 | 0.005 | 0.967 |
| wan-110ms | optimized | 2 / 2.065 | 4 / 1.499 | 0.005 | 0.994 |
| wan-160ms | baseline | 2 / 2.621 | 2 / 1.018 | 0.004 | 1.367 |
| wan-160ms | directory-only | 2 / 2.727 | 2 / 1.042 | 0.007 | 1.389 |
| wan-160ms | optimized | 2 / 2.788 | 4 / 2.120 | 0.006 | 1.386 |

Repeat, nested and root operation counts and transferred bytes in the WAN scenarios (15 materials). The per-variant observations agree across the two profiles and both repetitions.

| Variant | Path | Total | lstat | normalize | open/close | read/write | mkdir/rmdir | chmod | posix_rename/rename/remove | Content up/down (B) | Control up/down (B) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| baseline | repeat | 463 | 214 | 138 | 32/32 | 26/6 | 1/1 | 6 | 2/1/4 | 0 / 39,110 | 20,133 / 198,900 |
| baseline | single-file | 562 | 259 | 166 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 89 / 39,681 | 20,133 / 198,900 |
| baseline | single-nested-file | 642 | 299 | 206 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 7,651 / 90,683 | 20,133 / 198,900 |
| directory-only | single-nested-file | 600 | 268 | 195 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 7,651 / 90,683 | 20,133 / 198,900 |
| optimized | repeat | 464 | 211 | 142 | 32/32 | 26/6 | 1/1 | 6 | 2/1/4 | 0 / 39,110 | 20,133 / 198,900 |
| optimized | single-file | 563 | 256 | 170 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 89 / 39,681 | 20,133 / 198,900 |
| optimized | single-nested-file | 606 | 270 | 199 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 7,651 / 90,683 | 20,133 / 198,900 |

### Repeated matched scenario matrix and scaling

The entries list every individual measured active interval. The operation and content-transfer counts are invariant within each set of repetitions. Recovery integrity is verified separately in the interrupted scenario.

| Profile | Materials | Scenario | Baseline times (s) | Final times (s) | Median change | Baseline → final calls | Content up/down (B), baseline → final |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| loopback | 15 | repeat | 0.809, 0.775, 0.816 | 0.775, 0.759, 0.748 | -6.2% | 463 → 464 | 0 / 39,110 (both) |
| loopback | 15 | single-file | 1.432, 1.127, 0.808 | 0.743, 0.739, 0.725 | -34.5% | 562 → 563 | 89 / 39,681 (both) |
| loopback | 15 | single-nested-file | 0.868, 0.897, 1.013 | 0.775, 0.772, 0.786 | -13.6% | 642 → 606 | 7,651 / 90,683 (both) |
| loopback | 15 | guide-update | 4.322, 4.400, 4.432 | 5.567, 4.458, 4.554 | +3.5% | 1655 → 1456 | 1,327,168 / 9,328,390 (both) |
| loopback | 15 | interrupted | 3.136, 3.392, 3.317 | 3.309, 3.318, 3.379 | +0.0% | 1014 → 915 | 1,327,168 / 5,426,378 (both) |
| loopback | 15 | guide-update-large | 17.683, 17.914, 17.730 | 17.832, 18.033, 18.161 | +1.7% | 1655 → 1456 | 5,960,492 / 41,761,658 (both) |
| loopback | 15 | guide-add | 3.602, 3.627, 3.600 | 3.354, 3.449, 3.360 | -6.7% | 2064 → 1899 | 1,376,655 / 4,357,371 (both) |
| loopback | 16 | guide-delete | 2.610, 2.556, 2.941 | 2.494, 2.535, 3.632 | -2.9% | 2094 → 1779 | 47,074 / 5,686,952 (both) |
| loopback | 15 | css | 5.157, 4.379, 4.628 | 4.032, 2.980, 2.968 | -35.6% | 9314 → 7284 | 482,832 / 3,403,206 (both) |
| loopback | 100 | repeat | 2.299, 3.073, 2.116 | 2.024, 2.007, 1.989 | -12.7% | 463 → 464 | 0 / 39,110 (both) |
| loopback | 100 | single-file | 2.154, 2.676, 2.504 | 2.054, 1.935, 1.971 | -21.3% | 562 → 563 | 89 / 39,681 (both) |
| loopback | 100 | single-nested-file | 2.269, 2.431, 2.250 | 2.000, 2.009, 2.024 | -11.4% | 642 → 606 | 7,651 / 90,683 (both) |
| loopback | 100 | guide-update | 6.010, 6.106, 7.146 | 5.986, 5.716, 5.855 | -4.1% | 1655 → 1456 | 1,327,168 / 9,328,390 (both) |
| loopback | 100 | guide-update-large | 19.090, 20.474, 19.507 | 18.876, 19.009, 19.324 | -2.6% | 1655 → 1456 | 5,960,492 / 41,761,658 (both) |
| loopback | 1000 | repeat | 27.071, 18.624, 21.261 | 24.426, 23.067, 43.505 | +14.9% | 463 → 464 | 0 / 39,110 (both) |
| loopback | 1000 | single-file | 21.202, 21.994, 20.580 | 34.917, 27.503, 20.625 | +29.7% | 562 → 563 | 89 / 39,681 (both) |
| loopback | 1000 | single-nested-file | 21.602, 25.296, 24.243 | 22.093, 20.820, 21.172 | -12.7% | 642 → 606 | 7,651 / 90,683 (both) |
| loopback | 1000 | guide-update | 27.294, 24.681, 26.532 | 25.632, 23.983, 25.133 | -5.3% | 1655 → 1456 | 1,327,168 / 9,328,390 (both) |
| loopback | 1000 | guide-update-large | 39.473, 38.157, 38.859 | 37.180, 36.344, 36.328 | -6.5% | 1655 → 1456 | 5,960,492 / 41,761,658 (both) |
| wan-6ms | 15 | repeat | 6.414, 6.274 | 5.496, 5.549 | -12.9% | 463 → 464 | 0 / 39,110 (both) |
| wan-6ms | 15 | single-file | 7.425, 7.468 | 5.973, 5.974 | -19.8% | 562 → 563 | 89 / 39,681 (both) |
| wan-6ms | 15 | single-nested-file | 8.308, 8.318 | 6.317, 6.353 | -23.8% | 642 → 606 | 7,651 / 90,683 (both) |
| wan-6ms | 15 | guide-update | 37.619, 37.613 | 27.699, 28.680 | -25.1% | 1655 → 1456 | 1,327,168 / 9,328,390 (both) |
| wan-6ms | 15 | guide-update-large | 102.030, 102.052 | 87.749, 89.991 | -12.9% | 1655 → 1456 | 5,960,492 / 41,761,658 (both) |
| wan-6ms | 15 | guide-add | 33.218, 33.630 | 27.328, 27.316 | -18.3% | 2064 → 1899 | 1,376,655 / 4,357,371 (both) |
| wan-6ms | 15 | css | 109.292, 109.067 | 69.240, 71.994 | -35.3% | 9314 → 7284 | 482,832 / 3,403,206 (both) |
| wan-6ms-scale | 100 | single-file | 10.246 | 10.282 | +0.3% | 562 → 563 | 89 / 39,681 (both) |
| wan-6ms-scale | 100 | single-nested-file | 10.995 | 10.454 | -4.9% | 642 → 606 | 7,651 / 90,683 (both) |
| wan-6ms-scale | 1000 | single-file | 41.309 | 39.697 | -3.9% | 562 → 563 | 89 / 39,681 (both) |
| wan-6ms-scale | 1000 | single-nested-file | 46.061 | 42.824 | -7.0% | 642 → 606 | 7,651 / 90,683 (both) |
| wan-20ms | 15 | css | 271.088 | 199.430 | -26.4% | 9314 → 7284 | 482,832 / 3,403,206 (both) |

| Materials | Scenario | Baseline → final control upload (B) | Baseline → final control download (B) | Manifest before/after (B) |
| ---: | --- | ---: | ---: | ---: |
| 15 | repeat | 20,133 → 20,133 | 198,900 → 198,900 | 19,772/19,772 |
| 15 | single-file | 20,133 → 20,133 | 198,900 → 198,900 | 19,772/19,772 |
| 15 | single-nested-file | 20,133 → 20,133 | 198,900 → 198,900 | 19,772/19,772 |
| 100 | repeat | 96,463 → 96,463 | 962,200 → 962,200 | 96,102/96,102 |
| 100 | single-file | 96,463 → 96,463 | 962,200 → 962,200 | 96,102/96,102 |
| 100 | single-nested-file | 96,463 → 96,463 | 962,200 → 962,200 | 96,102/96,102 |
| 1000 | repeat | 904,663 → 904,663 | 9,044,200 → 9,044,200 | 904,302/904,302 |
| 1000 | single-file | 904,663 → 904,663 | 9,044,200 → 9,044,200 | 904,302/904,302 |
| 1000 | single-nested-file | 904,663 → 904,663 | 9,044,200 → 9,044,200 | 904,302/904,302 |

| Interrupted rollback (15 materials) | Baseline individual times (s) | Final individual times (s) | Baseline → final calls |
| --- | ---: | ---: | ---: |
| loopback | 4.565, 3.908, 3.961 | 3.923, 3.944, 3.929 | 1400 → 1240 |

### Interpretation of the repeated observations

All current-size optimized observations with explicit budgets met their targets. The slowest observed repeat, single root file, nested file, guide update, large guide update, guide addition and CSS publication were 92.640, 104.253, 112.061, 28.680, 89.991, 27.328 and 199.430 s respectively. The 160 ms nested-file median decreased from 122.478 s to 115.902 s with directory guards alone and to 111.805 s with the full optimization (-8.7%). The eight-second margin of the slowest optimized nested-file observation against the 120 s budget is smaller than the previous matrix's margin. At 110 ms the nested-file median improved by 8.8%. Root-file medians improved by 8.6% and 3.8% at 160 and 110 ms, while repeat medians increased by 1.2% and 4.0%. The nested-file call count remained 642 → 606, with the same transferred payloads in both variants.

At 20 ms, CSS publication decreased from 271.088 to 199.430 s (-26.4%) with 9,314 → 7,284 client calls and identical content and control transfer vectors. At 6 ms the 1,000-material root and nested-file cases improved by 3.9% and 7.0%; the 100-material root case increased by 0.3%. These shaped scaling observations each have one repetition. The 1,000-material loopback repeat and root-file medians increased by 14.9% and 29.7%, with substantial variation between individual runs, whereas the nested-file median improved by 12.7%. All collection sizes preserve the per-scenario SFTP operation and content-transfer counts, with larger manifest/control transfers as the inventory grows. The real elapsed measurements reflect local work and overlapping channel overhead as well as controlled network work. The repeated matrix retains the variation in individual times, and the sample counts limit the precision of the timing comparisons. These observations measure isolated deployment work, including setup, artifact handoff and deployment verification. Protected production workflow overhead and actual hosting latency require separately authorized observations to assess the real active-job targets of Issues #153, #149 and #120.

### Retained evidence and reproduction

The measured source snapshots, commands, results, logs and recovery archives are retained under `build/issue-153-review-file-state.Bt484d`. The exact final result and ZIP inventory identities follow.

| Result | Samples | Host verification | SHA-256 | Recovery ZIP bytes | ZIP inventory SHA-256 |
| --- | ---: | --- | --- | ---: | --- |
| `baseline/loopback.json` | 57 | complete | `d08623c797688311b231cdf8805ef921bc977a830a1ed2f869d728be57778202` | 72,594,061 | `36a09eeeb7cf346b4546225f4d272a97476f732a606810e704824c9fc520dfa2` |
| `baseline/wan-6ms.json` | 14 | complete | `391535052dc9d90b0dba9c08cb6e6ffa2b3f16d0963790bfbc6effa7d4a57219` | 10,457,381 | `78cb20556865b0264595cc8c262ddc5e1a6bfc01cc42b6184a133aa1ac2947ef` |
| `baseline/wan-6ms-scale.json` | 4 | complete | `4cdd2367ea853d6c7e33757e50e120a27f0750298a7f4ede4c431dde1f27d4b4` | 3,163,133 | `2be7750fa1a19ceb3e6166aa1cdb82068fe939a6f39b4d07c3a9819f09e9d1f4` |
| `baseline/wan-20ms.json` | 1 | complete | `f3371aa53ecc737cd9974a286d8847c369fb91d1155e88467dff81e588245ec1` | 183,872 | `b69143a94f985a6949597e6a50da3a33edd18f1fa2323655939f6629c4fe824c` |
| `baseline/wan-110ms.json` | 6 | complete | `d936d83329749461ac836d1330d6dada723a6c61c640046d48124350401f68f5` | 155,242 | `f70431cda7e08ee33fb47f75d875bb47a49c4abebb048e227aac6fe33dbae829` |
| `baseline/wan-160ms.json` | 6 | complete | `2c82a1d86bb4f7f584d6538b411a3e97dc6bef704e312b81629fa583370cb1af` | 155,242 | `d00e79ed6cfb807c827b5d1462c556ccacd9eadb406ea54409544b8bffd8cb9a` |
| `optimized/loopback.json` | 57 | complete | `cc7e8d8eea20ad2dde0ceb711d6a23ffa2bb70ccf9e67cf70f73c4a60df9f1a0` | 72,594,061 | `93a4d6571386f3ead2ce751296794c5386fbbd8e74cdd59b6d068a48407ecbe2` |
| `optimized/wan-6ms.json` | 14 | complete | `3a6a173aebb694ad41e84e297a1f9d183fffc7f714be01ef7901d4a38588a63c` | 10,457,381 | `023dcbd18605a5fbcdc8ed91c24d0c9e6bb42da6207dfbffedef692bef47506a` |
| `optimized/wan-6ms-scale.json` | 4 | complete | `68c9b570c9f7e2ba51cabd77a479f8fbe31f03ab08c6a1897d46d96bec4550b2` | 3,163,133 | `3085d829802fe3cbee7e36a9f0cecbf0d65ce22be0ebf729cbbba75c4f43971d` |
| `optimized/wan-20ms.json` | 1 | complete | `a21bd728fcc5181acab7811b73e6ec27d7013ce0c572e51b8781420c0d44d358` | 183,872 | `b9c7a0e2b0085b3464b0572d8ccab2cef36420d916d19fa9934c248644f158ea` |
| `optimized/wan-110ms.json` | 6 | complete | `8f65507268f27fa86d78408d9d39e931e7f983187011d5ddea8812ea3151f929` | 155,242 | `2724aebda4c5cf4f24fa738a074be158155e7ebeb29e0d46dc9c00b0e36b1a3e` |
| `optimized/wan-160ms.json` | 6 | complete | `835e009266e91a66dbbb1f219bf1b7ec9aeb78225ca16818bb4670fb5ccd2d9b` | 155,242 | `6ef3ca590a4b7f949e567009366bfe9f413c7f2d93571daf6af5975baa5cfe7e` |
| `directory-only/wan-160ms.json` | 2 | complete | `32ec3a498e5f5593452ff5634a3c3052d81f9a24a21ae1aaec470e3f12572ee9` | 55,038 | `9bd6bb2e1dfa24375e1653d223663d19160e34e05823e9f06c49efcc9d7804fa` |
| `baseline/smoke.json` | 3 | complete | `2477cc3bb9f08b0710f5adbed6f744d5589649af513f74612d5a8398f65510e4` | 77,618 | `2d2b8e45be3b2e50d0cd31dff961e21a8e14c6341a10f7c6bcaa7f9360e7cc0e` |
| `optimized/smoke.json` | 7 | complete | `97d22f6cd82b43d975e23002901c7f227d4f7063b6b8ab3ab4c403010b8d2bb7` | 1,618,938 | `bea1df7bfd8abec1f44e28dadc8136f94d51a83d1ac5fabc4d38965abd33354e` |

| Source variant | `deploy_site.py` SHA-256 | `benchmark_deployment.py` SHA-256 |
| --- | --- | --- |
| baseline | `c7f71ac13f03ecf9f32719b03e582a4d2afaaf2ac53b4f724f1cbd26d7c6f31f` | `838ffdc653e9893d9a4f7a2031fc796c7a724f79d91d63b5ed168e1fb8add43a` |
| directory-only | `a84dd88bdb19f63cba461b93c42a03d69de157a852e57356607b086bb46d8748` | `838ffdc653e9893d9a4f7a2031fc796c7a724f79d91d63b5ed168e1fb8add43a` |
| optimized | `9e7ed93e3b47d0be3fbd2b70504f3702635bb72f85c95a4fa420e98204cbb587` | `838ffdc653e9893d9a4f7a2031fc796c7a724f79d91d63b5ed168e1fb8add43a` |

The common launcher SHA-256 is `bad646621391c5029d427c3a6100df6f924ed1269faa3bc99be33e1df959231c`. Common module SHA-256 values are `2a52e039d43e036c0d8903edcf535ab7eebc067570da5bf93cb4a10564c91d95` for `github_api_transport.py`, `605d1ca1a867cc05e87afdd281429c173bddedac7322566e596763f59a156954` for `production_integrity.py`, `e9e5ddcde655c22560c19c9f576f0a3fe862a477747ff7f78376bff6caeb992d` for `section_catalog.py`, and `2c6c6f84aa38d50692bbbdeaaac47e9dccf44159709f2e97eb3906a3eea8a9d8` for `stylesheet.py`. The three deployment source hashes match those in the previous matrix exactly. The comparison tables were generated by `summarize.py` (output SHA-256 `81c8548603085e86431b7752c7f7a21fea1fa493e179e0177d27265107ca1f44`), and the raw result and ZIP identities by `evidence-manifest.py` (output SHA-256 `aa419501a47dc0ff25df1c2461dabda90e74d648e1c2f03138556e7ca8216608`). The retained `run-all.sh` records the targeted regressions, benchmark, independent verification, CI-equivalent sequence and extra isolated OpenSSH experiments. `verify-evidence.py` authenticates every report and archive and separately replays native read and file-existence evidence. `verify-negative-evidence.py` exercises all 37 coherent and inconsistent alterations against the fresh real reports.

To repeat the full matrix on this fixture, use the commands in the fourth-review reproduction above with `evidence_dir="$PWD/build/issue-153-review-file-state.Bt484d"`, a fresh `result_dir` and `--commit 1008538fc85f0a7e70206cf0ded6e26de6536554`. The retained `run-matrix.sh` records the actual invocation order. Keep the 15 JSON reports with their adjacent run-specific recovery ZIP directories for independent read-back.

### Regression and CI-equivalent verification

The targeted runtime regression suite passed all 243 tests in 35.933 s (log SHA-256 `15053ed6c3da3229e1d16056a6a1730f4ca8f334950785c2c86d735ce563ce7c`). The complete local CI-equivalent site job verified the pinned build recipe, built the isolated `linux/amd64` image `sha256:231e8875e93682d092794617652c4f4f45d1f9b908cc3aba319cee3332af1ed1`, and ran `just build check reproducibility` with networking disabled. All 308 Python tests passed (92.504 s), including the four additional regression methods. Site validation passed for all 15 guides in both languages and all five reproducibility comparisons passed across the complete 173-path inventory.

| Reproducibility check | Expected differences | Removed | Added |
| --- | ---: | ---: | ---: |
| Independent clean build | 0 | 0 | 0 |
| CSS change | 51 | 1 | 1 |
| Single material change | 10 | 0 | 0 |
| Base path override | 51 | 0 | 0 |
| Independent preview build | 0 | 0 | 0 |

All five generated navigation, analytics and redirect JavaScript tests passed under Node.js `v25.9.0` using the output of the tested site image. The complete generated site matches the authenticated [CI artifact 18226890365](https://github.com/zhunkoff/world-illustrated/actions/runs/52715062326) across all 173 relative paths and SHA-256 values. The `artifact-digest` command returned `966eb1ed31831a8686c79ec8b76369f5d2ec938a2ea649c26ef105cc955554cf` for the base commit, exactly matching the authenticated fixture's source manifest. Complete build/check/reproducibility log SHA-256 is `c50d2e7c348e2b1d570c0e635e7d591496814cb3c2f46ad1c6a8ff43682deefa`, JavaScript test log SHA-256 is `ee40c3b015eb33b69ccdb61b2a9007807582be70d2dd43d9f36b89d9af6030a8`, and verified output inventory SHA-256 is `0875dd0893bfa3ec8137c4784907a751d3f588731d26768c6a9c9b2169a7881c`.

The separate deployment runtime job built image `sha256:7093ab897c392470c1a5da8d8db7fee5ac263700b9e026c65bfa9ac33c6101a8`, packaged the archive (SHA-256 `2bbd5d59e4b284abe70604dcc438eaf6e9f82976ef0e12cd30cbd4910adad554`), verified and loaded it through the protected wrapper and passed the recovery-metrics smoke test. All 140 network-isolated runtime tests passed (13.878 s, log SHA-256 `464fe11a81b40a5e7f01c68031ca0db9f5cb1832b93b02f07589d73e5119e05b`). The targeted, full site and runtime logs contained no Python traceback. Exact local CI-equivalent commands and logs are retained in `run-ci.sh` and `ci/`; the hosted GitHub CI run on the committed integrated revision remains a delivery step.

The real OpenSSH race regression rejected both parent-substitution cases across all three channels and left the outside directory intact. The genuine production connection policy verified files through one, two and three channels using disposable servers configured for `MaxSessions` 1, 2 and 10 respectively, including the expected optional-channel refusals. The log `optimized/openssh-race-regression.log` has SHA-256 `12f97e2304aa1d3cc7157130b5d83859e011808e910a827589fb02b26cf34a28`.

### Repeated private staging experiment

The additional staging comparison used the same disposable OpenSSH transport at nominal 160 ms with a verified median `lstat` RTT of 170.156 ms. Both variants staged the identical 7,651 B nested HTML payload, 19,772 B commit-bound manifest and two empty probe files. Trial order alternated. Checks covered exclusive creation, read-back hashes, mode bits, atomic probe rename and full private-directory cleanup. Common channel setup and private directory creation/cleanup were outside each timed interval.

| Private staging variant | Individual times (s) | Median (s) | Median summed SFTP (s) | Median SFTP union (s) | Calls |
| --- | --- | ---: | ---: | ---: | ---: |
| Serial | 13.272, 13.514, 13.488 | 13.488 | 13.463 | 13.463 | 77 |
| Two channels | 13.356, 13.310, 13.326 | 13.326 | 24.586 | 13.317 | 77 |

All six trials passed with identical operation and transfer vectors. The median wall difference was 0.162 s (1.20%) while summed client durations increased substantially during overlap. The result supports retaining serial private staging for this workload with its existing mutation and recovery boundaries. The script `staging-evaluation.py` and its raw log `optimized/staging-evaluation.log` (SHA-256 `3cee927fb95ce806d03184c471f342de56b00acf5ae7b06ae9cc4204c97f4dd5`) are retained with the final evidence.

Both seventh-review findings in [Issue #153](https://github.com/zhunkoff/world-illustrated/issues/153) now have passing regression coverage, and the fresh real benchmark results reject each reproduced evidence alteration. The full controlled matrix, recovery and release-integrity checks, and local CI-equivalent verification passed. Controlled current-size observations meet their timing budgets. Protected production active-job repeat and nested-file targets, and the remaining production criteria of Issues [#149](https://github.com/zhunkoff/world-illustrated/issues/149) and [#120](https://github.com/zhunkoff/world-illustrated/issues/120), require separately approved live observations on the integrated deployment implementation. No production deployment was initiated as part of this work.

At final verification, GitHub `main` had advanced to `720e836bbd061243b2fe0a9563500cf9c57b76f2` with [Issue #111](https://github.com/zhunkoff/world-illustrated/issues/111). That commit changes site generation, CSS, the benchmark and its tests. The measurements and CI-equivalent verification in this section are for the fixed, authenticated `1008538fc85f0a7e70206cf0ded6e26de6536554` base and its working-tree implementation. Integration with the new base and corresponding measurement fixture remains a subsequent step.

## Issue #153 integration with Issues #111 and #112

### Integrated source and representative fixture

The branch was fast-forwarded from `1008538fc85f0a7e70206cf0ded6e26de6536554` to the verified GitHub `main` commit `e821b7dfe16f608bc700211cba6e68de33dd235c`, including the homepage section catalog from [Issue #111](https://github.com/zhunkoff/world-illustrated/issues/111) and the recent-publication block and publication-date metadata from [Issue #112](https://github.com/zhunkoff/world-illustrated/issues/112). All nine previously staged and all six previously unstaged file changes were separately integrated without textual conflicts. The original index, patches, file copies and verified three-way integration plan are retained in `build/issue-153-main-112-integration`. No deployment implementation changed during this integration; the optimized `deploy_site.py` SHA-256 remains `9e7ed93e3b47d0be3fbd2b70504f3702635bb72f85c95a4fa420e98204cbb587`.

The matched variants use the successful [main CI run 52798177728](https://github.com/zhunkoff/world-illustrated/actions/runs/52798177728) and artifact 18260678701. The verified source has 173 independently hashed regular files totaling 27,221,540 B. The source ZIP SHA-256 is `3f25263c2d3143b734475df79a7eba8d208b34772aaa2920e6deaf453e54f0c2`, release-manifest SHA-256 is `e7340ed8272391be086854457e671d176766253e1941728a17f2b3af3a9fa384`, artifact metadata SHA-256 is `ae7105ce5a18bd5e64bce0ffa71f6a2e580dcc6321deca7e27b56d3d9f8b1c25` and run metadata SHA-256 is `0f05fa0ef2e97648a03020387f347c2e3674b337446357b614762077fda94388`. The nested-file scenario retains the same `ru/right-triangle/index.html` path, 7,155 B source, 496 B deterministic addition and 7,651 B target as the previous matrix.

The fixture incorporates the main-branch section-card count updates and independently reconstructs the localized recent-publication cards from the authenticated section cards and original homepage order. Synthetic additions model a common first-publication day later than the existing collection; identifier order resolves ties and at most four cards are retained. The source artifact's actual publication dates and original material bytes are preserved, and the synthetic recency model is used only for the isolated fixture. A single added guide now appears first in both recent lists, with the three leading existing cards preserved. The guide addition changes the two homepages, the two affected localized section pages and sitemap while adding eight guide files; reverse deletion restores the exact source inventory. Scaled collections update the recent list and section counts, and guide corrections preserve recent-card order. The independent verification reconstructs exact localized homepage bytes without using the generator's replacement functions. Tests reject stale recent blocks, displaced order, incorrect SVG paths and different bilingual source order; previous-format artifacts are still supported. The four new regression methods and the two Issue #111 methods are included in the targeted suite. A direct add/delete test against the authenticated current artifact confirmed the same new selection in both languages and the exact 8-added/5-changed delta.

### Production observations motivating the new profile

The approved production deployments below ran the earlier deployment implementation. Their deltas and full deploy-job durations differ from the controlled small-file workloads, so the timings are recorded as observations of current hosting behavior. The full job duration includes runner and runtime setup and artifact handoff.

| Production run | Source | Added / changed / removed / unchanged | Deploy job (s) | Reported active script + handoff (s) | SFTP operations | Median staging lstat (ms) | Content upload / download (B) | Control upload / download (B) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [52753863053](https://github.com/zhunkoff/world-illustrated/actions/runs/52753863053) | `720e836` | 1 / 53 / 1 / 119 | 1,552 | 1,538.127 | 9,604 | 140.78 | 837,082 / 5,911,488 | 20,526 / 201,314 |
| [52800910571](https://github.com/zhunkoff/world-illustrated/actions/runs/52800910571) | `e821b7d` | 1 / 81 / 1 / 91 | 3,262 | 3,241.530 | 13,524 | 171.78 | 4,936,744 / 34,538,826 | 20,648 / 202,290 |

Both jobs succeeded. For the latter, the production release record is 8965863793, recovery artifact 18263816048 and the independent post-deployment audit returned `VERIFIED` for all 173 managed files, with no mismatches. The measured preparation `lstat` median was 181.90 ms; staging and verification medians were approximately 172 ms. The two production runs also have different file deltas and traffic. They establish continued latency variability without isolating the runner-location or hosting-service effects. The controlled matrix adds the nominal 180 ms sensitivity profile (90 ms one-way, 50 Mbit/s shared queue) alongside the existing 110 ms and 160 ms profiles, with two repetitions for each of repeat, root-file and nested-file publication in both primary variants. The actual metadata calibration is listed separately below; the 160 ms and 180 ms cases bracket the observed high staging metadata latencies.

### Matrix verification

The sequential benchmark ran from 30 December 2026 18:41:43 to 21:02:24 UTC with the pinned build image `ghcr.io/zhunkoff/world-illustrated-build-env@sha256:4232074a4a1c6cdd2b9373ed898981429e41d6e7072471c6a7dd10cf25b772a9`, benchmark image `sha256:69c8bb2a751d8b36d636c9ee444f4c2c14f051571f8dbe3b0120864611bb0bf4`, Python 3.13.5, Paramiko 3.5.1, OpenSSH 10.0p2 Debian-7+deb13u4 and Linux 6.12.54-linuxkit on x86_64 (12 logical CPUs visible to the container). All three deployment variants used the same updated validator and source artifact.

All 200 observations completed: 94 matched observations per primary variant, two directory-only observations and ten smoke observations. The independent host read-back checked 17 result files, 407 commands, 200 recovery ZIPs totaling 175,397,486 B and all 94 pairs. Their affected and canonical file checksums, final release audits, manifest identities, backup inventory and publication and recovery content/control transfer vectors matched. The evidence comprises 291,634 native SFTP calls, 516,429 request/response pairs including 242,251 read/write requests, and 1,960,832,329 payload bytes. All 142,876 shaped packet intervals passed RTT and rate checks (minimum margins 0.921 ms and 6.921 ms); all 358,951 overlapping transfer windows passed the shared-rate check (minimum margin 13.375 ms). All 5,658 unsuccessful metadata responses were `NO_SUCH_FILE`; all 3,366 mutations succeeded, including 207 atomic-overwrite probes. The separate replay checked 17,456 fresh parent guards before opens, 14,808 read closes and checksums, 39,201 file LSTAT responses, and 56 expected live deletions. The independent negative-evidence driver rejected all 37 previously reproduced alterations against the fresh reports. The source report and recovery archives remained unchanged.

### Corrected high-delay repeat and single-file results

| Profile | Path | Baseline individual times (s) | Directory-only individual times (s) | Final individual times (s) | Baseline median (s) | Final median (s) | Change (%) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| wan-110ms | repeat | 66.790, 66.176 | — | 65.589, 65.658 | 66.483 | 65.624 | -1.3% |
| wan-110ms | single-file | 80.177, 80.273 | — | 72.773, 72.588 | 80.225 | 72.681 | -9.4% |
| wan-110ms | single-nested-file | 88.824, 87.367 | — | 76.992, 76.909 | 88.096 | 76.950 | -12.7% |
| wan-160ms | repeat | 92.756, 95.070 | — | 93.416, 93.472 | 93.913 | 93.444 | -0.5% |
| wan-160ms | single-file | 113.546, 113.738 | — | 106.084, 106.316 | 113.642 | 106.200 | -6.5% |
| wan-160ms | single-nested-file | 127.895, 126.584 | 117.168, 117.258 | 109.418, 109.272 | 127.240 | 109.345 | -14.1% |
| wan-180ms | repeat | 105.734, 106.038 | — | 104.540, 104.291 | 105.886 | 104.415 | -1.4% |
| wan-180ms | single-file | 127.115, 126.802 | — | 115.659, 115.284 | 126.958 | 115.471 | -9.0% |
| wan-180ms | single-nested-file | 141.760, 138.965 | — | 121.760, 122.215 | 140.362 | 121.988 | -13.1% |

### Calibration and setup

| Profile | Variant | Calibration | Median lstat (ms) | Min–max (ms) | 1 MiB upload (s / Mbit/s) | 1 MiB download (s / Mbit/s) |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| loopback | baseline | before | 0.167 | 0.152–0.514 | 0.977 / 8.590 | 0.254 / 33.018 |
| loopback | baseline | after | 0.159 | 0.151–0.195 | 0.963 / 8.708 | 0.253 / 33.210 |
| loopback | optimized | before | 0.196 | 0.158–0.325 | 0.939 / 8.935 | 0.253 / 33.216 |
| loopback | optimized | after | 0.178 | 0.158–0.235 | 0.920 / 9.115 | 0.252 / 33.306 |
| wan-6ms | baseline | before | 11.261 | 8.029–12.359 | 1.820 / 4.608 | 1.952 / 4.296 |
| wan-6ms | baseline | after | 10.026 | 8.726–12.336 | 1.839 / 4.562 | 1.913 / 4.385 |
| wan-6ms | optimized | before | 9.978 | 8.784–11.008 | 1.761 / 4.763 | 1.772 / 4.733 |
| wan-6ms | optimized | after | 10.634 | 9.980–12.359 | 1.829 / 4.587 | 1.949 / 4.304 |
| wan-6ms-scale | baseline | before | 11.892 | 8.636–12.864 | 1.831 / 4.581 | 1.946 / 4.311 |
| wan-6ms-scale | baseline | after | 10.395 | 8.828–12.804 | 1.851 / 4.532 | 1.916 / 4.378 |
| wan-6ms-scale | optimized | before | 11.027 | 9.093–12.788 | 1.832 / 4.579 | 1.953 / 4.295 |
| wan-6ms-scale | optimized | after | 10.501 | 8.688–12.767 | 1.816 / 4.620 | 1.958 / 4.283 |
| wan-20ms | baseline | before | 29.587 | 23.202–33.863 | 3.249 / 2.582 | 4.428 / 1.894 |
| wan-20ms | baseline | after | 25.576 | 23.186–29.677 | 3.079 / 2.724 | 4.246 / 1.976 |
| wan-20ms | optimized | before | 28.746 | 23.904–32.565 | 3.301 / 2.542 | 4.608 / 1.821 |
| wan-20ms | optimized | after | 28.458 | 23.939–33.032 | 3.214 / 2.610 | 4.500 / 1.864 |
| wan-110ms | baseline | before | 121.642 | 115.011–132.263 | 9.197 / 0.912 | 16.980 / 0.494 |
| wan-110ms | baseline | after | 119.603 | 115.353–122.657 | 9.043 / 0.928 | 16.874 / 0.497 |
| wan-110ms | optimized | before | 119.093 | 115.844–122.337 | 8.902 / 0.942 | 16.441 / 0.510 |
| wan-110ms | optimized | after | 119.397 | 115.493–122.678 | 8.839 / 0.949 | 16.461 / 0.510 |
| wan-160ms | baseline | before | 169.057 | 165.315–174.771 | 12.204 / 0.687 | 23.360 / 0.359 |
| wan-160ms | baseline | after | 169.802 | 165.467–173.722 | 12.177 / 0.689 | 23.433 / 0.358 |
| wan-160ms | directory-only | before | 171.419 | 166.855–174.291 | 12.175 / 0.689 | 23.239 / 0.361 |
| wan-160ms | directory-only | after | 170.242 | 165.799–172.677 | 12.195 / 0.688 | 23.361 / 0.359 |
| wan-160ms | optimized | before | 170.921 | 165.717–173.976 | 12.166 / 0.690 | 23.295 / 0.360 |
| wan-160ms | optimized | after | 170.634 | 166.974–173.763 | 12.204 / 0.687 | 23.322 / 0.360 |
| wan-180ms | baseline | before | 191.245 | 185.069–192.542 | 13.536 / 0.620 | 26.125 / 0.321 |
| wan-180ms | baseline | after | 197.621 | 190.848–203.685 | 14.029 / 0.598 | 26.864 / 0.312 |
| wan-180ms | optimized | before | 190.082 | 185.177–194.100 | 13.546 / 0.619 | 26.087 / 0.322 |
| wan-180ms | optimized | after | 191.755 | 186.021–193.428 | 13.519 / 0.620 | 26.320 / 0.319 |

The nested-file phase counts below include both commands. Each cell gives total client calls (lstat/normalize), median summed SFTP seconds and median elapsed SFTP seconds. Phase medians are calculated independently across individual samples.

| Profile | Phase | Baseline calls / sum / elapsed | Directory-only calls / sum / elapsed | Final calls / sum / elapsed |
| --- | --- | ---: | ---: | ---: |
| wan-110ms | other | 54 (23/17) / 6.828 / 6.828 | — | 60 (25/21) / 7.531 / 7.531 |
| wan-110ms | preparation_backup | 140 (67/47) / 18.429 / 18.429 | — | 125 (56/43) / 21.472 / 14.638 |
| wan-110ms | staging_publish | 304 (140/95) / 39.173 / 39.173 | — | 289 (129/91) / 42.072 / 35.323 |
| wan-110ms | verification | 96 (45/33) / 12.999 / 12.999 | — | 84 (36/30) / 21.444 / 8.085 |
| wan-110ms | finalization | 48 (24/14) / 6.297 / 6.297 | — | 48 (24/14) / 6.304 / 6.304 |
| wan-160ms | other | 54 (23/17) / 9.856 / 9.856 | 54 (23/17) / 9.710 / 9.710 | 60 (25/21) / 10.718 / 10.718 |
| wan-160ms | preparation_backup | 140 (67/47) / 26.542 / 26.542 | 125 (56/43) / 23.277 / 23.277 | 125 (56/43) / 30.462 / 20.888 |
| wan-160ms | staging_publish | 304 (140/95) / 56.917 / 56.917 | 289 (129/91) / 52.840 / 52.840 | 289 (129/91) / 60.017 / 50.492 |
| wan-160ms | verification | 96 (45/33) / 18.868 / 18.868 | 84 (36/30) / 16.548 / 16.548 | 84 (36/30) / 30.369 / 11.425 |
| wan-160ms | finalization | 48 (24/14) / 9.157 / 9.157 | 48 (24/14) / 9.016 / 9.016 | 48 (24/14) / 9.003 / 9.003 |
| wan-180ms | other | 54 (23/17) / 10.992 / 10.992 | — | 60 (25/21) / 11.972 / 11.972 |
| wan-180ms | preparation_backup | 140 (67/47) / 29.252 / 29.252 | — | 125 (56/43) / 34.130 / 23.295 |
| wan-180ms | staging_publish | 304 (140/95) / 62.707 / 62.707 | — | 289 (129/91) / 67.020 / 56.336 |
| wan-180ms | verification | 96 (45/33) / 20.918 / 20.918 | — | 84 (36/30) / 34.221 / 12.827 |
| wan-180ms | finalization | 48 (24/14) / 10.108 / 10.108 | — | 48 (24/14) / 10.037 / 10.037 |

Median exclusive phase wall times for the nested-file workload (seconds). Other includes work outside the explicit phases of each command, including SSH setup; the separately timed local handoff is listed below.

| Profile | Phase | Baseline | Directory-only | Final |
| --- | --- | ---: | ---: | ---: |
| wan-110ms | other | 9.617 | — | 11.022 |
| wan-110ms | preparation_backup | 18.737 | — | 14.947 |
| wan-110ms | staging_publish | 39.312 | — | 35.469 |
| wan-110ms | verification | 14.072 | — | 9.146 |
| wan-110ms | finalization | 6.353 | — | 6.361 |
| wan-160ms | other | 13.779 | 13.523 | 15.538 |
| wan-160ms | preparation_backup | 26.835 | 23.595 | 21.230 |
| wan-160ms | staging_publish | 57.055 | 52.990 | 50.634 |
| wan-160ms | verification | 20.349 | 18.026 | 12.880 |
| wan-160ms | finalization | 9.218 | 9.073 | 9.058 |
| wan-180ms | other | 15.213 | — | 17.353 |
| wan-180ms | preparation_backup | 29.566 | — | 23.621 |
| wan-180ms | staging_publish | 62.850 | — | 56.474 |
| wan-180ms | verification | 22.559 | — | 14.442 |
| wan-180ms | finalization | 10.171 | — | 10.092 |

Per-phase operation counts for the 160 ms nested scenario are shown as baseline → directory-only → final. The two samples in each variant have the same counts.

| Operation | Other | Preparation and backup | Staging and publication | Verification | Finalization |
| --- | ---: | ---: | ---: | ---: | ---: |
| `chmod` | 1 → 1 → 1 | 1 → 1 → 1 | 5 → 5 → 5 | 0 → 0 → 0 | 0 → 0 → 0 |
| `close` | 4 → 4 → 4 | 8 → 8 → 8 | 19 → 19 → 19 | 6 → 6 → 6 | 3 → 3 → 3 |
| `lstat` | 23 → 23 → 25 | 67 → 56 → 56 | 140 → 129 → 129 | 45 → 36 → 36 | 24 → 24 → 24 |
| `mkdir` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `normalize` | 17 → 17 → 21 | 47 → 43 → 43 | 95 → 91 → 91 | 33 → 30 → 30 | 14 → 14 → 14 |
| `open` | 4 → 4 → 4 | 8 → 8 → 8 | 19 → 19 → 19 | 6 → 6 → 6 | 3 → 3 → 3 |
| `posix_rename` | 0 → 0 → 0 | 0 → 0 → 0 | 3 → 3 → 3 | 0 → 0 → 0 | 0 → 0 → 0 |
| `read` | 3 → 3 → 3 | 7 → 7 → 7 | 14 → 14 → 14 | 6 → 6 → 6 | 3 → 3 → 3 |
| `remove` | 1 → 1 → 1 | 1 → 1 → 1 | 1 → 1 → 1 | 0 → 0 → 0 | 1 → 1 → 1 |
| `rename` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `rmdir` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `write` | 1 → 1 → 1 | 1 → 1 → 1 | 5 → 5 → 5 | 0 → 0 → 0 | 0 → 0 → 0 |

| Profile | Variant | SSH connections (count / median s) | SFTP session opens (count / median s) | Local artifact handoff, median s | Public HTTP union, median s |
| --- | --- | ---: | ---: | ---: | ---: |
| wan-110ms | baseline | 2 / 1.990 | 2 / 0.756 | 0.004 | 0.953 |
| wan-110ms | optimized | 2 / 1.993 | 4 / 1.453 | 0.005 | 0.962 |
| wan-160ms | baseline | 2 / 2.796 | 2 / 1.085 | 0.004 | 1.373 |
| wan-160ms | directory-only | 2 / 2.734 | 2 / 1.036 | 0.006 | 1.362 |
| wan-160ms | optimized | 2 / 2.705 | 4 / 2.070 | 0.004 | 1.358 |
| wan-180ms | baseline | 2 / 2.996 | 2 / 1.179 | 0.004 | 1.524 |
| wan-180ms | optimized | 2 / 3.031 | 4 / 2.306 | 0.006 | 1.519 |

Repeat, nested and root operation counts and transferred bytes in the WAN scenarios (15 materials). The per-variant observations agree across the two profiles and both repetitions.

| Variant | Path | Total | lstat | normalize | open/close | read/write | mkdir/rmdir | chmod | posix_rename/rename/remove | Content up/down (B) | Control up/down (B) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| baseline | repeat | 463 | 214 | 138 | 32/32 | 26/6 | 1/1 | 6 | 2/1/4 | 0 / 42,690 | 20,133 / 198,900 |
| baseline | single-file | 562 | 259 | 166 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 89 / 43,261 | 20,133 / 198,900 |
| baseline | single-nested-file | 642 | 299 | 206 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 7,651 / 94,263 | 20,133 / 198,900 |
| directory-only | single-nested-file | 600 | 268 | 195 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 7,651 / 94,263 | 20,133 / 198,900 |
| optimized | repeat | 464 | 211 | 142 | 32/32 | 26/6 | 1/1 | 6 | 2/1/4 | 0 / 42,690 | 20,133 / 198,900 |
| optimized | single-file | 563 | 256 | 170 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 89 / 43,261 | 20,133 / 198,900 |
| optimized | single-nested-file | 606 | 270 | 199 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 7,651 / 94,263 | 20,133 / 198,900 |

### Repeated matched scenario matrix and scaling

The entries list every individual measured active interval. The operation and content-transfer counts are invariant within each set of repetitions. Recovery integrity is verified separately in the interrupted scenario.

| Profile | Materials | Scenario | Baseline times (s) | Final times (s) | Median change | Baseline → final calls | Content up/down (B), baseline → final |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| loopback | 15 | repeat | 0.755, 0.734, 0.746 | 0.806, 0.756, 0.784 | +5.0% | 463 → 464 | 0 / 42,690 (both) |
| loopback | 15 | single-file | 0.756, 0.759, 0.745 | 0.783, 0.775, 0.752 | +2.6% | 562 → 563 | 89 / 43,261 (both) |
| loopback | 15 | single-nested-file | 0.778, 0.771, 0.769 | 0.788, 0.793, 0.749 | +2.1% | 642 → 606 | 7,651 / 94,263 (both) |
| loopback | 15 | guide-update | 4.700, 4.667, 4.709 | 4.412, 4.520, 4.450 | -5.3% | 1655 → 1456 | 1,327,490 / 9,334,224 (both) |
| loopback | 15 | interrupted | 3.370, 3.369, 3.371 | 3.229, 3.245, 3.266 | -3.7% | 1014 → 915 | 1,327,490 / 5,429,975 (both) |
| loopback | 15 | guide-update-large | 18.474, 18.362, 18.491 | 18.805, 17.553, 17.765 | -3.8% | 1655 → 1456 | 5,960,817 / 41,767,513 (both) |
| loopback | 15 | guide-add | 4.379, 3.366, 3.405 | 3.102, 3.191, 3.256 | -6.3% | 2064 → 1899 | 1,367,258 / 4,299,016 (both) |
| loopback | 16 | guide-delete | 3.638, 2.594, 2.575 | 2.531, 2.515, 2.419 | -3.0% | 2094 → 1779 | 38,638 / 5,627,636 (both) |
| loopback | 15 | css | 3.565, 4.592, 3.615 | 2.988, 2.977, 2.956 | -17.7% | 9314 → 7284 | 475,821 / 3,356,277 (both) |
| loopback | 100 | repeat | 1.932, 1.986, 1.991 | 2.015, 2.023, 2.112 | +1.9% | 463 → 464 | 0 / 42,690 (both) |
| loopback | 100 | single-file | 1.980, 1.977, 1.956 | 2.064, 2.023, 2.018 | +2.3% | 562 → 563 | 89 / 43,261 (both) |
| loopback | 100 | single-nested-file | 1.940, 2.001, 1.988 | 2.043, 2.048, 2.013 | +2.8% | 642 → 606 | 7,651 / 94,263 (both) |
| loopback | 100 | guide-update | 6.043, 5.918, 5.908 | 6.862, 5.720, 5.806 | -1.9% | 1655 → 1456 | 1,327,490 / 9,334,224 (both) |
| loopback | 100 | guide-update-large | 19.617, 19.191, 19.274 | 18.949, 18.641, 18.814 | -2.4% | 1655 → 1456 | 5,960,817 / 41,767,513 (both) |
| loopback | 1000 | repeat | 18.657, 19.290, 17.336 | 17.655, 16.797, 16.646 | -10.0% | 463 → 464 | 0 / 42,690 (both) |
| loopback | 1000 | single-file | 19.994, 19.739, 20.118 | 19.690, 19.604, 19.153 | -2.0% | 562 → 563 | 89 / 43,261 (both) |
| loopback | 1000 | single-nested-file | 19.654, 18.578, 18.943 | 18.808, 18.958, 19.814 | +0.1% | 642 → 606 | 7,651 / 94,263 (both) |
| loopback | 1000 | guide-update | 25.096, 23.306, 23.748 | 23.490, 22.847, 23.467 | -1.2% | 1655 → 1456 | 1,327,490 / 9,334,224 (both) |
| loopback | 1000 | guide-update-large | 35.398, 35.544, 36.378 | 35.704, 36.200, 36.983 | +1.8% | 1655 → 1456 | 5,960,817 / 41,767,513 (both) |
| wan-6ms | 15 | repeat | 7.027, 6.909 | 6.383, 6.374 | -8.5% | 463 → 464 | 0 / 42,690 (both) |
| wan-6ms | 15 | single-file | 8.562, 8.439 | 6.985, 6.982 | -17.8% | 562 → 563 | 89 / 43,261 (both) |
| wan-6ms | 15 | single-nested-file | 9.364, 9.323 | 7.295, 7.406 | -21.3% | 642 → 606 | 7,651 / 94,263 (both) |
| wan-6ms | 15 | guide-update | 41.488, 40.687 | 31.255, 31.055 | -24.2% | 1655 → 1456 | 1,327,490 / 9,334,224 (both) |
| wan-6ms | 15 | guide-update-large | 109.723, 109.938 | 89.398, 89.172 | -18.7% | 1655 → 1456 | 5,960,817 / 41,767,513 (both) |
| wan-6ms | 15 | guide-add | 36.096, 36.032 | 27.414, 27.477 | -23.9% | 2064 → 1899 | 1,367,258 / 4,299,016 (both) |
| wan-6ms | 15 | css | 118.260, 118.143 | 78.320, 79.011 | -33.4% | 9314 → 7284 | 475,821 / 3,356,277 (both) |
| wan-6ms-scale | 100 | single-file | 10.688 | 10.114 | -5.4% | 562 → 563 | 89 / 43,261 (both) |
| wan-6ms-scale | 100 | single-nested-file | 11.626 | 10.328 | -11.2% | 642 → 606 | 7,651 / 94,263 (both) |
| wan-6ms-scale | 1000 | single-file | 38.836 | 37.872 | -2.5% | 562 → 563 | 89 / 43,261 (both) |
| wan-6ms-scale | 1000 | single-nested-file | 43.070 | 40.634 | -5.7% | 642 → 606 | 7,651 / 94,263 (both) |
| wan-20ms | 15 | css | 278.654 | 197.332 | -29.2% | 9314 → 7284 | 475,821 / 3,356,277 (both) |

| Materials | Scenario | Baseline → final control upload (B) | Baseline → final control download (B) | Manifest before/after (B) |
| ---: | --- | ---: | ---: | ---: |
| 15 | repeat | 20,133 → 20,133 | 198,900 → 198,900 | 19,772/19,772 |
| 15 | single-file | 20,133 → 20,133 | 198,900 → 198,900 | 19,772/19,772 |
| 15 | single-nested-file | 20,133 → 20,133 | 198,900 → 198,900 | 19,772/19,772 |
| 100 | repeat | 96,463 → 96,463 | 962,200 → 962,200 | 96,102/96,102 |
| 100 | single-file | 96,463 → 96,463 | 962,200 → 962,200 | 96,102/96,102 |
| 100 | single-nested-file | 96,463 → 96,463 | 962,200 → 962,200 | 96,102/96,102 |
| 1000 | repeat | 904,663 → 904,663 | 9,044,200 → 9,044,200 | 904,302/904,302 |
| 1000 | single-file | 904,663 → 904,663 | 9,044,200 → 9,044,200 | 904,302/904,302 |
| 1000 | single-nested-file | 904,663 → 904,663 | 9,044,200 → 9,044,200 | 904,302/904,302 |

| Interrupted rollback (15 materials) | Baseline individual times (s) | Final individual times (s) | Baseline → final calls |
| --- | ---: | ---: | ---: |
| loopback | 3.973, 3.968, 3.920 | 3.849, 3.856, 3.887 | 1400 → 1240 |

### Interpretation and remaining production evidence

The controlled nested-file median improved by 12.7% at nominal 110 ms, 14.1% at 160 ms and 13.1% at 180 ms. At 160 ms, directory guards alone reduced the median from 127.240 to 117.213 s; parallel verification and directory consolidation together reduced it to 109.345 s. The matched baseline retains 562 root-file and 642 nested-file operations, with 563 and 606 in the optimized implementation; the directory-only nested-file case uses 600 operations. The 15-, 100- and 1,000-material scenarios preserve the same per-workload operation counts and content transfer vectors. The homepage content has grown due to #111 and #112: the current canonical-page content download for repeat is 42,690 B versus the previous matrix's 39,110 B, and the nested-file content download is 94,263 B versus 90,683 B. These are fixture differences shared by all variants. The manifest/control metadata increases with collection size as shown above.

Every optimized current-size timing observation met its existing target except the two nominal 180 ms nested-file measurements (121.760 s and 122.215 s, respectively 1.760 s and 2.215 s above the 120 s target). That profile's measured median `lstat` RTT was 190.082–191.755 ms for the optimized runs; the baseline calibration increased from 191.245 to 197.621 ms. The two samples per profile and realized latency differences limit precision. The 160 ms nominal profile had measured medians near 169–171 ms and both optimized nested observations met the budget. The maximum measured optimized times were 104.540 s for repeat, 115.659 s for root single-file, 31.255 s for guide update, 89.398 s for large-guide update, 27.477 s for guide addition and 197.332 s for CSS. At nominal 20 ms, CSS improved from 278.654 to 197.332 s (29.2%), with 9,314 → 7,284 client calls. The loopback repeat and root-file medians at 15 and 100 materials increased slightly, and the nested-file loopback medians increased by 0.1–2.8% across collection sizes. All individual timings and traffic are retained above; measured benefits are sensitive to network, channel and local work.

The 180 ms observations identify a remaining margin problem at higher metadata latency. They do not prove the actual protected production active-job result, which includes real GitHub runner, artifact, API and hosting overhead. Representative separately approved real nested-file and repeat publications are still required for the production criteria of Issues [#153](https://github.com/zhunkoff/world-illustrated/issues/153), [#149](https://github.com/zhunkoff/world-illustrated/issues/149) and [#120](https://github.com/zhunkoff/world-illustrated/issues/120). The existing targets and timing boundaries remain unchanged; no production publication was initiated by this integration.

### Retained evidence and reproduction

The independently verified result files, source snapshots, individual calibration and operation records, recovery ZIPs, full comparison and exact commands are retained in `build/issue-153-main-112-benchmark`. The common launcher SHA-256 is `bfc6e488346e28b0039b98878393ba0deb08f7f9f07563722f4216af5169a127`; the deployment variants and common benchmark source identities follow. The locked benchmark Dockerfile SHA-256 is `e439bc49348e96eb5e9b84ca32f6eef1002afa6ada147e7f0e18d0fd70ed7220`. The complete comparison SHA-256 is `3393b8df96a388f61f40b5f24900047d74ba74fdee87a73185429bd7cb18add2`, the evidence manifest SHA-256 is `5f84965209466d13e133951dc463ed3fd43c956917d999fb714f1922c3402ce1`, independent validation log SHA-256 is `fb69cab3f0d2669643bb03ef97441e9ca70eec090b4d390ea275afed002e918b`, and negative-evidence log SHA-256 is `26951eaff2af075a87faeb376e4fff91f37194f961856555eaa9e5e32d9967fe`. To reproduce, run the retained `run-matrix.sh` against the authenticated `inputs/` archive with a fresh result directory using the source commit `e821b7dfe16f608bc700211cba6e68de33dd235c`; retain all result JSON files and their adjacent run-specific recovery ZIP directories for the host verifier. The additional nominal 180 ms profile uses `--profile wan-180ms --sizes 15 --repeats 2 --scenarios repeat single-file single-nested-file`.

| Result | Samples | Host verification | SHA-256 | Recovery ZIP bytes | ZIP inventory SHA-256 |
| --- | ---: | --- | --- | ---: | --- |
| `baseline/loopback.json` | 57 | complete | `37f62fc5fac0b1cc2ea07bbf6b61d82afda47697d1cd996120faaadc133e649e` | 72,571,733 | `5819db6f26ff813c70aaefa50a81021156be3b894ae073c54d14453162747e37` |
| `baseline/wan-6ms.json` | 14 | complete | `d61b0c36bb2a8e323facbe049658f5441310df609ff619244de618b897c5ad2b` | 10,445,452 | `20f65fb680cafa55682a186ff20516f19b1094b7c36b88de40fdbd036365d0c1` |
| `baseline/wan-6ms-scale.json` | 4 | complete | `2bbd383ed6ec79e9f75a251bd019316234e12b367498ffc20ff4266ff0ab777c` | 3,163,668 | `a8e17200d3417bdb0f7ba31a32f31768c1a9df5bf15225efde727810e9a9f052` |
| `baseline/wan-20ms.json` | 1 | complete | `fa86f753c29fdfa972f5369bf5ca2cd60ee3fd227a39ca04f79a234b05b565a5` | 180,848 | `8f0c555eec6737cf40fce09adb6ff8a14bdb0cc2e483729fa0abcf3b4b2d0685` |
| `baseline/wan-110ms.json` | 6 | complete | `01838b9907ecfcccaff6397b0c2d8b2c5f9029b21cab69789ce1b1058f23b8f7` | 155,320 | `cd3eb33c56a690df9f0ac72faf83562ee9f75d246ed991bf23e998788ba044f9` |
| `baseline/wan-160ms.json` | 6 | complete | `9a038cf781bccdb89bc1df0b71e1bfeea6d7ef035fbec6a9485ad16e17908e0a` | 155,320 | `1e70267e6ce6de26ee41256484300f78756a383f12df948670499ba52aa47397` |
| `baseline/wan-180ms.json` | 6 | complete | `8871e0bbfc86e69ad43751c6b118322ca2d63668126fabdaa5bf27b4f9866650` | 155,320 | `9f424ab25ced4c89e99b4afcc6d888713e962e8de3422f81b6c8fe4ada247948` |
| `optimized/loopback.json` | 57 | complete | `79d4c9efb9e3aa0058d5f737c0f8254ef5fca766e1f2f4a3698f5469af0c00f6` | 72,571,733 | `353d80d7ac39e1e2e0ab7acdd23018fa52646a8fd31bdc23fa72ff75a18712c6` |
| `optimized/wan-6ms.json` | 14 | complete | `fbd9bf7b90c5896d1f3a23a6e2c3b858c1006f4b4f0d0a65da6574f2c73ea70a` | 10,445,452 | `629eb4c5c08880dfd688c97ce59708316f9aa66fb28bc5a6c9017b12500337cf` |
| `optimized/wan-6ms-scale.json` | 4 | complete | `9195eb345624ea27cec3210a691e52e89c79f75d5aaf8ae91f5637745cef7d57` | 3,163,668 | `5f5ed521cab077f1fb3d71542a25471e5482cb0c8741b6597e36cf67f47dfaec` |
| `optimized/wan-20ms.json` | 1 | complete | `e40f62cfe6371cd0c3d33129a1487e1d140a1e6804d99500604091fc1254772b` | 180,848 | `cadae4dcfc05a654c3d0d7c1330909295c08ffde6cb3bdbf45d84806eef86fc0` |
| `optimized/wan-110ms.json` | 6 | complete | `8d856b6d9aa336fa4d23e5b66673c90f8aa1c718a0de009364401532204e8c6d` | 155,320 | `427873db97f7b142634dbe437456ee98c691dfd2ffe0fde809e84ddc7b7d7daf` |
| `optimized/wan-160ms.json` | 6 | complete | `99c1386d14bae1a1750852c01ad55c4bcd28d500cf38510284f457134f5445de` | 155,320 | `295ac705405e86a91ac31bcf6f34adfe83fdea6b34ad1f86be8f7bf5dbafa0f7` |
| `optimized/wan-180ms.json` | 6 | complete | `31751f491e1e593b0e52a6cc6bfd96613254f5989b917ca3d5d3e449af065773` | 155,320 | `19ee207b43b93c45e01a4e498fed95cc6143706588c0ead4775e66f320069505` |
| `directory-only/wan-160ms.json` | 2 | complete | `d0caa0d5c17b2c70572c649708f7055dfb4f9c53dd9b27b77368540da6c9f131` | 55,060 | `bb8ff7367ac417dda785f8a3354ceb9ee559dfaa0e718e7ae9dea49b066e728b` |
| `baseline/smoke.json` | 3 | complete | `2e41940445dc979f49d5e7cc32b4dc9a8836686e0c41c144e65d04c2725bcb8c` | 77,660 | `ee4228c3274e4d3105cad74ca13beecf20e1fe72eeefb07ef726bae9592c8b05` |
| `optimized/smoke.json` | 7 | complete | `b90e849a6ecfcc3522991bd9ed243f8cb7f21900338a99e5e5d5a6c566da2651` | 1,609,444 | `ca74158cf28c3838206be8162077d85a966d8266b5574f05635c55858ba36b2a` |

| Source variant | `deploy_site.py` SHA-256 | `benchmark_deployment.py` SHA-256 |
| --- | --- | --- |
| baseline | `c7f71ac13f03ecf9f32719b03e582a4d2afaaf2ac53b4f724f1cbd26d7c6f31f` | `db9b5901af46430c1ad8af1bb4d03be4b35e891ef6140e3e37e2099566225b96` |
| directory-only | `a84dd88bdb19f63cba461b93c42a03d69de157a852e57356607b086bb46d8748` | `db9b5901af46430c1ad8af1bb4d03be4b35e891ef6140e3e37e2099566225b96` |
| optimized | `9e7ed93e3b47d0be3fbd2b70504f3702635bb72f85c95a4fa420e98204cbb587` | `db9b5901af46430c1ad8af1bb4d03be4b35e891ef6140e3e37e2099566225b96` |

### Regression and CI-equivalent verification on the integrated branch

The targeted runtime regression suite passed all 249 tests in 34.887 s (log SHA-256 `dd54c94a144acb654338fb6e292a0c41c8c1ff08e44ddb756f379a227f0afedb`). The full site CI-equivalent job verified the pinned build recipe, built the isolated `linux/amd64` image `sha256:762ef55b13a4887ee07bbf972972b1b958a1343874ebf22f8bab257320136903`, and ran `just build check reproducibility` with networking disabled. All 322 Python tests passed (93.460 s), site validation passed for both languages, and all five reproducibility comparisons passed on the full 173-path inventory.

| Reproducibility check | Expected differences | Removed | Added |
| --- | ---: | ---: | ---: |
| Independent clean build | 0 | 0 | 0 |
| CSS change | 51 | 1 | 1 |
| Single material change | 10 | 0 | 0 |
| Base path override | 51 | 0 | 0 |
| Independent preview build | 0 | 0 | 0 |

All five generated navigation, analytics and redirect JavaScript tests passed under Node.js `v25.9.0`. The entire generated site matches the authenticated [CI artifact 18260678701](https://github.com/zhunkoff/world-illustrated/actions/runs/52798177728) across all 173 relative paths and SHA-256 values, and `artifact-digest` returned `e7340ed8272391be086854457e671d176766253e1941728a17f2b3af3a9fa384`, matching the authenticated manifest. The build/check/reproducibility log SHA-256 is `9ba8910f268b493b933876f1dfa1c5921d7a916137ec0f514d8c208335b44827`, JavaScript log SHA-256 is `29f18409a5a8d654ea6d1001572f1b481ed41b01193d8333a04f5ece1f5d6cc1`, and verified output inventory SHA-256 is `17ab7ae7f59bee7dbf80705c1206717008bbdd9ed4d6d5324d4fabbf9299e7d0`.

The separate deployment runtime job built image `sha256:7093ab897c392470c1a5da8d8db7fee5ac263700b9e026c65bfa9ac33c6101a8`, packaged the archive (SHA-256 `7d7fff37316dcfe5d8bd19bcad4711a9f7df0e1226c9ddf84042a06f79b86542`), verified and loaded it through the deployment wrapper and passed the recovery-metrics smoke test. All 140 network-isolated runtime tests passed (13.785 s, log SHA-256 `73131ed2f0ee594d5d512e9b0b3bd293fc689fa0e7a63117668236c5bc0181c8`). The real OpenSSH race regression rejected both directory-substitution cases and left the outside directory intact; the genuine connection policy verified files using one, two and three channels with disposable servers configured for `MaxSessions` 1, 2 and 10 (log SHA-256 `12f97e2304aa1d3cc7157130b5d83859e011808e910a827589fb02b26cf34a28`). Reproducible commands and logs are retained in `run-all.sh`, `run-ci.sh` and `ci/`. Hosted GitHub CI on a committed integrated revision remains a delivery step.

### Repeated private staging experiment

The additional staging comparison used the same disposable OpenSSH transport at nominal 160 ms with a verified median `lstat` RTT of 168.698 ms. Both variants staged the identical 7,651 B nested HTML payload, 19,772 B commit-bound manifest and two empty probe files. Trial order alternated. Checks covered exclusive file creation, read-back hashes, mode bits, atomic probe rename and private-directory cleanup. Common channel setup and private directory creation/cleanup were outside each timed interval.

| Private staging variant | Individual times (s) | Median (s) | Median summed SFTP (s) | Median SFTP union (s) | Calls |
| --- | --- | ---: | ---: | ---: | ---: |
| Serial | 13.496, 13.505, 13.497 | 13.497 | 13.475 | 13.475 | 77 |
| Two channels | 13.346, 13.332, 13.371 | 13.346 | 24.631 | 13.332 | 77 |

All six trials passed with identical operation and transfer vectors. The median wall difference was 0.151 s (1.12%) while summed SFTP durations increased substantially during overlap. The result supports retaining serial private staging with the existing mutation and recovery boundaries. The script `staging-evaluation.py` and its raw log `optimized/staging-evaluation.log` (SHA-256 `55cedbde98678be7284e83d21f26b618941efebc5854e7c85ee4ceb8da25c0e9`) are retained with the final evidence.

## Issue #153 eighth review corrections and repeated benchmark

### Independent section-card and transaction-boundary validation

The review after integration with Issues #111 and #112 identified two gaps in independent benchmark verification. The section listing generator and verifier both called the same card-cloning helper. On the authenticated current source, corrupting the Russian description of `benchmark-0004` in a 20-material synthetic collection was accepted because the addition was outside the first four recently published cards. `verify_section_additions` now derives each cloned card's expected markup directly from the authenticated section card and the exact localized link and preview substitutions, independent of generator helpers. The new regression injects the same wrong description into the generator and requires rejection of the scaled collection.

The review also demonstrated acceptance of real disposable OpenSSH single-nested-file measurements with required SFTP checks removed from the deployment variant. Omitting the post-staging pre-mutation verification reduced the reported optimized operation count from 606 to 561; omitting the first post-apply verification reduced it to 567, and both incomplete variants were incorrectly accepted. The deployment implementation retains both checks.

The validator now identifies the post-staging boundary from the completed private pending-marker read-back, ending at installation of the durable marker or the first live recovery mutation. For each expected file, including the manifest and active stylesheet, it requires the complete protected native read with the authenticated digest (or a verified NO_SUCH_FILE observation on the path or an absent ancestor) within the boundary. All affected-path checks must complete before the separate recovery-plan directory verification. The host independently derives that directory inventory from the actual delta; a reused unchanged stylesheet requires its checksum but does not expand the plan. Recovery expects the authenticated state resulting from the deliberately interrupted prefix. The first post-apply SFTP, public HTTPS and final SFTP verification spans must be present in order on completed commands, with the full verified checksum/absence set established during the first and final SFTP passes. Existing per-channel guards, protocol reconciliation and chronological state replay continue to validate the evidence.

Two additional regression methods cover the scaled-card error and five coherent shortened synthetic reports (missing pre-mutation checks, directory checks, first post-apply checks, added-file absence and deleted-file absence). The positive synthetic reports include all three verification spans and the separate post-staging section of the trace. All 200 previously completed integration observations passed the strengthened wire and boundary rules in a read-only preflight. In two fresh isolated OpenSSH experiments, the variant omitting the post-staging check was rejected with `Missing post-staging pre-mutation SFTP checksum or absence verification`, and the variant omitting the first post-apply check was rejected with `Missing first post-apply SFTP checksum or absence verification`. Both reports have `complete: false`. The deliberately modified variants, exact commands and logs are retained in `build/issue-153-review-verification-boundaries/review-regressions/`, separately from the measured variants. The shared `deploy_site.py` hashes remain identical to the preceding integration matrix.

### Authenticated fixture, retry history and independent results

The base remains the verified `main` commit `e821b7dfe16f608bc700211cba6e68de33dd235c`, using [CI run 52798177728](https://github.com/zhunkoff/world-illustrated/actions/runs/52798177728) and artifact 18260678701. The 173-file authenticated source, source ZIP SHA-256 `3f25263c2d3143b734475df79a7eba8d208b34772aaa2920e6deaf453e54f0c2`, release-manifest SHA-256 `e7340ed8272391be086854457e671d176766253e1941728a17f2b3af3a9fa384`, source sizes and all fixture payload rules are unchanged from the previous section. The artifact digest was rechecked against the current GitHub artifact metadata before collecting the new matrix. All variants use the common updated benchmark source and the same locked Docker image `sha256:69c8bb2a751d8b36d636c9ee444f4c2c14f051571f8dbe3b0120864611bb0bf4`, Python 3.13.5, Paramiko 3.5.1, OpenSSH 10.0p2 Debian-7+deb13u4 and Linux 6.12.54-linuxkit on x86_64 with 12 logical CPUs visible to the container.

The successful smoke observations started 31 December 2026 at 08:08:56 UTC. Two initial baseline 160 ms attempts terminated with an SFTP `TimeoutError` during documented host sleep/wake intervals. The first incomplete attempt ran from 08:09:38 to 08:31:32 UTC and retained three partial observations, repeat 95.098 and 94.770 s and single-file 114.049 s. The second started at 10:22:15 and failed at 10:37:38 UTC before completing any observation. The incomplete results and console logs are preserved separately in `failed-attempts/baseline-wan-160ms-attempt-1` (JSON SHA-256 `d6ec6f9f726b5b08a66181ec901f881d886d621ef0578d2c301bf03dd19c7856`) and `failed-attempts/baseline-wan-160ms-attempt-2` (JSON SHA-256 `80177e93375927f8cf9071930e600cde15cfe84b2e5a58aafa6d47c636f71a16`). They do not have complete host verification and retained recovery-archive sets. The entire affected profile was rerun from 10:38:09 to 10:50:38 UTC after waking the host; the sequential complete matrix, retaining the already verified smoke results, finished at 12:57:16 UTC. No successful complete profile was selectively remeasured.

All 200 completed observations (94 matched observations per primary variant, two directory-only observations and ten smoke observations) passed the improved independent validation. All 94 pairs have identical affected/canonical file checksums, final release audits, manifest identities, recovery inventories and publication/rollback content and control transfer vectors. The 407 commands include 207 publish/restore pre-mutation checks and 200 completed publish/restore first and final SFTP checksum/absence passes. The host independently checked 17 result files and 200 recovery ZIPs totaling 175,397,486 B. Evidence includes 291,634 client calls and 516,429 protocol request/response pairs including 242,251 read/write requests, and 1,960,832,329 payload bytes. All 142,876 shaped packet intervals passed RTT and rate checks (minimum margins 0.866 ms and 6.866 ms); all 653,242 overlapping transfer windows passed the shared-rate check (minimum margin 11.944 ms). All 5,658 unsuccessful metadata responses were NO_SUCH_FILE, including 112 precise absence observations; all 3,366 mutations succeeded, including 207 successful exact atomic-overwrite probes. The separate replay checked 17,456 fresh canonical guards before opens, 14,808 read closes and read checksums, 39,201 file LSTAT responses, and 56 expected live deletions. The independent negative-evidence driver rejected all 37 previously reproduced alterations against the fresh reports. Both new real OpenSSH omitted-verification variants were rejected as described above; they are outside the 200 successful observations.

### Corrected high-delay repeat and single-file results

| Profile | Path | Baseline individual times (s) | Directory-only individual times (s) | Final individual times (s) | Baseline median (s) | Final median (s) | Change (%) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| wan-110ms | repeat | 66.970, 66.845 | — | 67.628, 67.049 | 66.908 | 67.339 | +0.6% |
| wan-110ms | single-file | 79.527, 78.603 | — | 73.954, 74.644 | 79.065 | 74.299 | -6.0% |
| wan-110ms | single-nested-file | 87.358, 87.448 | — | 78.741, 79.085 | 87.403 | 78.913 | -9.7% |
| wan-160ms | repeat | 92.415, 92.223 | — | 96.235, 95.951 | 92.319 | 96.093 | +4.1% |
| wan-160ms | single-file | 111.962, 113.842 | — | 106.309, 105.855 | 112.902 | 106.082 | -6.0% |
| wan-160ms | single-nested-file | 124.280, 124.300 | 120.349, 120.278 | 112.312, 112.437 | 124.290 | 112.375 | -9.6% |
| wan-180ms | repeat | 106.299, 106.004 | — | 106.922, 107.336 | 106.151 | 107.129 | +0.9% |
| wan-180ms | single-file | 127.480, 124.006 | — | 118.675, 118.680 | 125.743 | 118.677 | -5.6% |
| wan-180ms | single-nested-file | 138.876, 140.879 | — | 125.693, 125.759 | 139.877 | 125.726 | -10.1% |

### Calibration and setup

| Profile | Variant | Calibration | Median lstat (ms) | Min–max (ms) | 1 MiB upload (s / Mbit/s) | 1 MiB download (s / Mbit/s) |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| loopback | baseline | before | 0.169 | 0.151–0.505 | 0.942 / 8.902 | 0.242 / 34.689 |
| loopback | baseline | after | 0.143 | 0.093–0.208 | 0.937 / 8.952 | 0.256 / 32.768 |
| loopback | optimized | before | 0.141 | 0.135–0.198 | 0.961 / 8.733 | 0.265 / 31.611 |
| loopback | optimized | after | 0.165 | 0.156–0.220 | 0.923 / 9.089 | 0.250 / 33.581 |
| wan-6ms | baseline | before | 12.131 | 10.019–13.108 | 1.811 / 4.632 | 1.924 / 4.360 |
| wan-6ms | baseline | after | 9.988 | 8.140–10.684 | 1.719 / 4.879 | 1.756 / 4.776 |
| wan-6ms | optimized | before | 10.026 | 8.820–10.806 | 1.729 / 4.852 | 1.784 / 4.703 |
| wan-6ms | optimized | after | 10.685 | 8.913–14.158 | 1.829 / 4.585 | 1.915 / 4.381 |
| wan-6ms-scale | baseline | before | 9.959 | 8.171–10.898 | 1.732 / 4.844 | 1.725 / 4.864 |
| wan-6ms-scale | baseline | after | 10.057 | 8.341–11.092 | 1.723 / 4.867 | 1.732 / 4.843 |
| wan-6ms-scale | optimized | before | 10.669 | 8.867–12.776 | 1.811 / 4.633 | 2.217 / 3.784 |
| wan-6ms-scale | optimized | after | 10.054 | 8.317–12.711 | 1.844 / 4.550 | 1.921 / 4.367 |
| wan-20ms | baseline | before | 26.427 | 24.271–29.498 | 3.059 / 2.743 | 4.190 / 2.002 |
| wan-20ms | baseline | after | 28.118 | 23.793–32.195 | 3.255 / 2.577 | 4.560 / 1.840 |
| wan-20ms | optimized | before | 28.780 | 23.099–32.903 | 3.301 / 2.541 | 4.590 / 1.828 |
| wan-20ms | optimized | after | 28.255 | 24.400–32.607 | 3.337 / 2.514 | 4.488 / 1.869 |
| wan-110ms | baseline | before | 123.064 | 115.202–128.315 | 9.203 / 0.912 | 16.923 / 0.496 |
| wan-110ms | baseline | after | 119.666 | 114.980–123.216 | 8.873 / 0.945 | 16.386 / 0.512 |
| wan-110ms | optimized | before | 123.156 | 116.378–128.310 | 9.048 / 0.927 | 16.834 / 0.498 |
| wan-110ms | optimized | after | 120.319 | 113.819–130.841 | 9.210 / 0.911 | 16.767 / 0.500 |
| wan-160ms | baseline | before | 170.317 | 165.597–175.109 | 12.206 / 0.687 | 23.288 / 0.360 |
| wan-160ms | baseline | after | 169.535 | 165.256–172.846 | 12.181 / 0.689 | 23.280 / 0.360 |
| wan-160ms | directory-only | before | 175.736 | 164.260–183.987 | 12.670 / 0.662 | 24.110 / 0.348 |
| wan-160ms | directory-only | after | 175.529 | 167.422–183.013 | 12.590 / 0.666 | 24.015 / 0.349 |
| wan-160ms | optimized | before | 176.285 | 169.905–182.767 | 12.546 / 0.669 | 24.078 / 0.348 |
| wan-160ms | optimized | after | 178.051 | 168.146–182.816 | 12.612 / 0.665 | 24.052 / 0.349 |
| wan-180ms | baseline | before | 190.792 | 184.730–196.274 | 13.716 / 0.612 | 26.886 / 0.312 |
| wan-180ms | baseline | after | 197.059 | 188.262–203.775 | 13.975 / 0.600 | 26.788 / 0.313 |
| wan-180ms | optimized | before | 195.816 | 187.116–204.373 | 14.014 / 0.599 | 26.880 / 0.312 |
| wan-180ms | optimized | after | 196.722 | 184.653–203.207 | 13.809 / 0.607 | 26.851 / 0.312 |

The nested-file phase counts below include both commands. Each cell gives total client calls (lstat/normalize), median summed SFTP seconds and median elapsed SFTP seconds. Phase medians are calculated independently across individual samples.

| Profile | Phase | Baseline calls / sum / elapsed | Directory-only calls / sum / elapsed | Final calls / sum / elapsed |
| --- | --- | ---: | ---: | ---: |
| wan-110ms | other | 54 (23/17) / 6.813 / 6.813 | — | 60 (25/21) / 7.689 / 7.689 |
| wan-110ms | preparation_backup | 140 (67/47) / 18.065 / 18.065 | — | 125 (56/43) / 21.966 / 15.016 |
| wan-110ms | staging_publish | 304 (140/95) / 38.839 / 38.839 | — | 289 (129/91) / 43.228 / 36.221 |
| wan-110ms | verification | 96 (45/33) / 13.019 / 13.019 | — | 84 (36/30) / 22.132 / 8.270 |
| wan-110ms | finalization | 48 (24/14) / 6.304 / 6.304 | — | 48 (24/14) / 6.588 / 6.588 |
| wan-160ms | other | 54 (23/17) / 9.727 / 9.727 | 54 (23/17) / 9.953 / 9.953 | 60 (25/21) / 11.002 / 11.002 |
| wan-160ms | preparation_backup | 140 (67/47) / 25.809 / 25.809 | 125 (56/43) / 23.961 / 23.961 | 125 (56/43) / 31.623 / 21.470 |
| wan-160ms | staging_publish | 304 (140/95) / 55.347 / 55.347 | 289 (129/91) / 54.269 / 54.269 | 289 (129/91) / 61.753 / 51.858 |
| wan-160ms | verification | 96 (45/33) / 18.540 / 18.540 | 84 (36/30) / 16.997 / 16.997 | 84 (36/30) / 31.779 / 11.861 |
| wan-160ms | finalization | 48 (24/14) / 9.002 / 9.002 | 48 (24/14) / 9.269 / 9.269 | 48 (24/14) / 9.278 / 9.278 |
| wan-180ms | other | 54 (23/17) / 10.911 / 10.911 | — | 60 (25/21) / 12.323 / 12.323 |
| wan-180ms | preparation_backup | 140 (67/47) / 28.909 / 28.909 | — | 125 (56/43) / 34.953 / 24.036 |
| wan-180ms | staging_publish | 304 (140/95) / 62.553 / 62.553 | — | 289 (129/91) / 68.916 / 57.886 |
| wan-180ms | verification | 96 (45/33) / 20.977 / 20.977 | — | 84 (36/30) / 35.354 / 13.253 |
| wan-180ms | finalization | 48 (24/14) / 10.181 / 10.181 | — | 48 (24/14) / 10.585 / 10.585 |

Median exclusive phase wall times for the nested-file workload (seconds). Other includes work outside the explicit phases of each command, including SSH setup; the separately timed local handoff is listed below.

| Profile | Phase | Baseline | Directory-only | Final |
| --- | --- | ---: | ---: | ---: |
| wan-110ms | other | 9.574 | — | 11.291 |
| wan-110ms | preparation_backup | 18.381 | — | 15.299 |
| wan-110ms | staging_publish | 38.988 | — | 36.350 |
| wan-110ms | verification | 14.095 | — | 9.329 |
| wan-110ms | finalization | 6.361 | — | 6.639 |
| wan-160ms | other | 13.588 | 13.814 | 15.963 |
| wan-160ms | preparation_backup | 26.121 | 24.267 | 21.760 |
| wan-160ms | staging_publish | 55.499 | 54.407 | 51.991 |
| wan-160ms | verification | 20.016 | 18.497 | 13.325 |
| wan-160ms | finalization | 9.061 | 9.323 | 9.333 |
| wan-180ms | other | 15.085 | — | 17.849 |
| wan-180ms | preparation_backup | 29.218 | — | 24.326 |
| wan-180ms | staging_publish | 62.706 | — | 58.016 |
| wan-180ms | verification | 22.628 | — | 14.896 |
| wan-180ms | finalization | 10.237 | — | 10.635 |

Per-phase operation counts for the 160 ms nested scenario are shown as baseline → directory-only → final. The two samples in each variant have the same counts.

| Operation | Other | Preparation and backup | Staging and publication | Verification | Finalization |
| --- | ---: | ---: | ---: | ---: | ---: |
| `chmod` | 1 → 1 → 1 | 1 → 1 → 1 | 5 → 5 → 5 | 0 → 0 → 0 | 0 → 0 → 0 |
| `close` | 4 → 4 → 4 | 8 → 8 → 8 | 19 → 19 → 19 | 6 → 6 → 6 | 3 → 3 → 3 |
| `lstat` | 23 → 23 → 25 | 67 → 56 → 56 | 140 → 129 → 129 | 45 → 36 → 36 | 24 → 24 → 24 |
| `mkdir` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `normalize` | 17 → 17 → 21 | 47 → 43 → 43 | 95 → 91 → 91 | 33 → 30 → 30 | 14 → 14 → 14 |
| `open` | 4 → 4 → 4 | 8 → 8 → 8 | 19 → 19 → 19 | 6 → 6 → 6 | 3 → 3 → 3 |
| `posix_rename` | 0 → 0 → 0 | 0 → 0 → 0 | 3 → 3 → 3 | 0 → 0 → 0 | 0 → 0 → 0 |
| `read` | 3 → 3 → 3 | 7 → 7 → 7 | 14 → 14 → 14 | 6 → 6 → 6 | 3 → 3 → 3 |
| `remove` | 1 → 1 → 1 | 1 → 1 → 1 | 1 → 1 → 1 | 0 → 0 → 0 | 1 → 1 → 1 |
| `rename` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `rmdir` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `write` | 1 → 1 → 1 | 1 → 1 → 1 | 5 → 5 → 5 | 0 → 0 → 0 | 0 → 0 → 0 |

| Profile | Variant | SSH connections (count / median s) | SFTP session opens (count / median s) | Local artifact handoff, median s | Public HTTP union, median s |
| --- | --- | ---: | ---: | ---: | ---: |
| wan-110ms | baseline | 2 / 1.985 | 2 / 0.737 | 0.004 | 0.956 |
| wan-110ms | optimized | 2 / 2.068 | 4 / 1.494 | 0.003 | 0.970 |
| wan-160ms | baseline | 2 / 2.768 | 2 / 1.050 | 0.004 | 1.359 |
| wan-160ms | directory-only | 2 / 2.749 | 2 / 1.071 | 0.005 | 1.388 |
| wan-160ms | optimized | 2 / 2.780 | 4 / 2.140 | 0.003 | 1.373 |
| wan-180ms | baseline | 2 / 2.966 | 2 / 1.167 | 0.004 | 1.532 |
| wan-180ms | optimized | 2 / 3.089 | 4 / 2.395 | 0.003 | 1.555 |

Repeat, nested and root operation counts and transferred bytes in the WAN scenarios (15 materials). The per-variant observations agree across the two profiles and both repetitions.

| Variant | Path | Total | lstat | normalize | open/close | read/write | mkdir/rmdir | chmod | posix_rename/rename/remove | Content up/down (B) | Control up/down (B) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| baseline | repeat | 463 | 214 | 138 | 32/32 | 26/6 | 1/1 | 6 | 2/1/4 | 0 / 42,690 | 20,133 / 198,900 |
| baseline | single-file | 562 | 259 | 166 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 89 / 43,261 | 20,133 / 198,900 |
| baseline | single-nested-file | 642 | 299 | 206 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 7,651 / 94,263 | 20,133 / 198,900 |
| directory-only | single-nested-file | 600 | 268 | 195 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 7,651 / 94,263 | 20,133 / 198,900 |
| optimized | repeat | 464 | 211 | 142 | 32/32 | 26/6 | 1/1 | 6 | 2/1/4 | 0 / 42,690 | 20,133 / 198,900 |
| optimized | single-file | 563 | 256 | 170 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 89 / 43,261 | 20,133 / 198,900 |
| optimized | single-nested-file | 606 | 270 | 199 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 7,651 / 94,263 | 20,133 / 198,900 |

### Repeated matched scenario matrix and scaling

The entries list every individual measured active interval. The operation and content-transfer counts are invariant within each set of repetitions. Recovery integrity is verified separately in the interrupted scenario.

| Profile | Materials | Scenario | Baseline times (s) | Final times (s) | Median change | Baseline → final calls | Content up/down (B), baseline → final |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| loopback | 15 | repeat | 0.713, 0.696, 0.705 | 0.738, 0.701, 0.755 | +4.7% | 463 → 464 | 0 / 42,690 (both) |
| loopback | 15 | single-file | 0.750, 0.734, 0.722 | 0.719, 0.714, 0.743 | -2.0% | 562 → 563 | 89 / 43,261 (both) |
| loopback | 15 | single-nested-file | 0.731, 0.734, 0.734 | 0.728, 0.749, 0.770 | +2.1% | 642 → 606 | 7,651 / 94,263 (both) |
| loopback | 15 | guide-update | 4.614, 4.550, 5.646 | 5.437, 4.440, 4.399 | -3.8% | 1655 → 1456 | 1,327,490 / 9,334,224 (both) |
| loopback | 15 | interrupted | 3.332, 3.283, 3.318 | 3.274, 3.268, 3.195 | -1.5% | 1014 → 915 | 1,327,490 / 5,429,975 (both) |
| loopback | 15 | guide-update-large | 18.445, 18.456, 18.395 | 17.342, 17.415, 17.228 | -6.0% | 1655 → 1456 | 5,960,817 / 41,767,513 (both) |
| loopback | 15 | guide-add | 3.306, 3.357, 3.412 | 3.141, 4.175, 3.188 | -5.0% | 2064 → 1899 | 1,367,258 / 4,299,016 (both) |
| loopback | 16 | guide-delete | 2.557, 2.620, 2.550 | 2.457, 2.338, 2.431 | -4.9% | 2094 → 1779 | 38,638 / 5,627,636 (both) |
| loopback | 15 | css | 3.538, 3.559, 3.607 | 2.994, 2.919, 3.948 | -15.9% | 9314 → 7284 | 475,821 / 3,356,277 (both) |
| loopback | 100 | repeat | 1.948, 1.969, 1.984 | 1.967, 1.974, 1.936 | -0.1% | 463 → 464 | 0 / 42,690 (both) |
| loopback | 100 | single-file | 2.016, 1.977, 2.014 | 1.957, 2.002, 1.980 | -1.7% | 562 → 563 | 89 / 43,261 (both) |
| loopback | 100 | single-nested-file | 2.043, 2.031, 2.027 | 1.949, 2.001, 2.006 | -1.5% | 642 → 606 | 7,651 / 94,263 (both) |
| loopback | 100 | guide-update | 6.032, 6.012, 6.034 | 5.486, 6.645, 5.705 | -5.4% | 1655 → 1456 | 1,327,490 / 9,334,224 (both) |
| loopback | 100 | guide-update-large | 19.762, 19.892, 20.013 | 19.033, 18.686, 18.779 | -5.6% | 1655 → 1456 | 5,960,817 / 41,767,513 (both) |
| loopback | 1000 | repeat | 17.897, 16.897, 17.460 | 16.884, 16.470, 16.707 | -4.3% | 463 → 464 | 0 / 42,690 (both) |
| loopback | 1000 | single-file | 18.684, 18.770, 18.291 | 19.097, 19.132, 19.098 | +2.2% | 562 → 563 | 89 / 43,261 (both) |
| loopback | 1000 | single-nested-file | 18.857, 18.307, 19.640 | 19.771, 18.935, 19.243 | +2.0% | 642 → 606 | 7,651 / 94,263 (both) |
| loopback | 1000 | guide-update | 23.435, 22.717, 22.491 | 22.225, 22.627, 23.026 | -0.4% | 1655 → 1456 | 1,327,490 / 9,334,224 (both) |
| loopback | 1000 | guide-update-large | 36.053, 36.479, 36.486 | 35.571, 35.676, 35.515 | -2.5% | 1655 → 1456 | 5,960,817 / 41,767,513 (both) |
| wan-6ms | 15 | repeat | 7.115, 7.037 | 6.260, 6.291 | -11.3% | 463 → 464 | 0 / 42,690 (both) |
| wan-6ms | 15 | single-file | 8.267, 8.155 | 6.904, 6.873 | -16.1% | 562 → 563 | 89 / 43,261 (both) |
| wan-6ms | 15 | single-nested-file | 9.079, 9.091 | 7.192, 7.210 | -20.7% | 642 → 606 | 7,651 / 94,263 (both) |
| wan-6ms | 15 | guide-update | 40.389, 37.862 | 31.147, 31.144 | -20.4% | 1655 → 1456 | 1,327,490 / 9,334,224 (both) |
| wan-6ms | 15 | guide-update-large | 101.113, 101.101 | 87.420, 94.108 | -10.2% | 1655 → 1456 | 5,960,817 / 41,767,513 (both) |
| wan-6ms | 15 | guide-add | 32.742, 32.886 | 30.282, 30.398 | -7.5% | 2064 → 1899 | 1,367,258 / 4,299,016 (both) |
| wan-6ms | 15 | css | 106.011, 107.436 | 78.996, 79.075 | -25.9% | 9314 → 7284 | 475,821 / 3,356,277 (both) |
| wan-6ms-scale | 100 | single-file | 9.940 | 10.007 | +0.7% | 562 → 563 | 89 / 43,261 (both) |
| wan-6ms-scale | 100 | single-nested-file | 10.689 | 10.490 | -1.9% | 642 → 606 | 7,651 / 94,263 (both) |
| wan-6ms-scale | 1000 | single-file | 37.935 | 37.992 | +0.2% | 562 → 563 | 89 / 43,261 (both) |
| wan-6ms-scale | 1000 | single-nested-file | 41.451 | 40.237 | -2.9% | 642 → 606 | 7,651 / 94,263 (both) |
| wan-20ms | 15 | css | 279.627 | 197.050 | -29.5% | 9314 → 7284 | 475,821 / 3,356,277 (both) |

| Materials | Scenario | Baseline → final control upload (B) | Baseline → final control download (B) | Manifest before/after (B) |
| ---: | --- | ---: | ---: | ---: |
| 15 | repeat | 20,133 → 20,133 | 198,900 → 198,900 | 19,772/19,772 |
| 15 | single-file | 20,133 → 20,133 | 198,900 → 198,900 | 19,772/19,772 |
| 15 | single-nested-file | 20,133 → 20,133 | 198,900 → 198,900 | 19,772/19,772 |
| 100 | repeat | 96,463 → 96,463 | 962,200 → 962,200 | 96,102/96,102 |
| 100 | single-file | 96,463 → 96,463 | 962,200 → 962,200 | 96,102/96,102 |
| 100 | single-nested-file | 96,463 → 96,463 | 962,200 → 962,200 | 96,102/96,102 |
| 1000 | repeat | 904,663 → 904,663 | 9,044,200 → 9,044,200 | 904,302/904,302 |
| 1000 | single-file | 904,663 → 904,663 | 9,044,200 → 9,044,200 | 904,302/904,302 |
| 1000 | single-nested-file | 904,663 → 904,663 | 9,044,200 → 9,044,200 | 904,302/904,302 |

| Interrupted rollback (15 materials) | Baseline individual times (s) | Final individual times (s) | Baseline → final calls |
| --- | ---: | ---: | ---: |
| loopback | 3.873, 3.873, 3.879 | 3.995, 3.865, 3.833 | 1400 → 1240 |

### Interpretation and production limitations

The matched baseline still requires 642 SFTP operations for one nested HTML file and 562 for a root file. The optimized counts remain 606 and 563 respectively; the directory-only count is 600 in the nested scenario. Both variants use identical content and control vectors across the matched workloads. The 15-, 100- and 1,000-material small-delta observations retain collection-independent content traffic and operation counts, with larger manifest/control metadata at greater collection sizes. The validation corrections operate outside the measured commands and leave the deployment variants and verified fixture payloads unchanged.

Nested-file medians improved from 87.403 to 78.913 s at nominal 110 ms (9.7%), from 124.290 to 112.375 s at 160 ms (9.6%), and from 139.877 to 125.726 s at 180 ms (10.1%). The directory-only 160 ms median was 120.313 s. Repeat publication medians increased by 0.6%, 4.1% and 0.9% in these profiles, respectively, and root-file medians improved by 6.0%, 6.0% and 5.6%. At nominal 180 ms, the two optimized nested-file observations took 125.693 and 125.759 s, exceeding the 120 s target by 5.693 and 5.759 s. That profile's optimized median LSTAT calibration was 195.816–196.722 ms. The nominal 160 ms observations met the budget. The maximum measured optimized times were 107.336 s for repeat, 118.680 s for root single-file, 31.147 s for guide update, 94.108 s for large-guide update, 30.398 s for guide addition and 197.050 s for CSS. At nominal 20 ms CSS improved from 279.627 to 197.050 s (29.5%) and 9,314 → 7,284 operations. The 100- and 1,000-material single-root 6 ms observations increased slightly; loopback shows mixed changes such as a 4.7% repeat increase at 15 materials and a 2.2% root-file increase at 1,000 materials. Individual times, counts and control transfers are retained above; sampling variability and actual calibration differences limit precision.

Both newly found benchmark verification defects are corrected and the complete revised validation suite passes. The remaining production target at high latency requires separate representative protected production measurements, including a real nested-file change and a repeat publication with exact active-job timing, artifact identities and independent public integrity audit. Existing production observations from the preceding section remain applicable as context. Issues #153, #149 and #120 remain open for their outstanding criteria. No production deployment was initiated for these corrections.

### Retained evidence and reproduction

The source snapshots, full result files, commands, interrupted-attempt reports, ordinary and negative verification logs, and exact recovery archives are retained in `build/issue-153-review-verification-boundaries`. The common launcher SHA-256 remains `bfc6e488346e28b0039b98878393ba0deb08f7f9f07563722f4216af5169a127`; the new common benchmark hash is shown with the unchanged deployment variant hashes below. The report table SHA-256 is `dccf28611544bc6b3a2c63927282e5e72b90f0edfbf0061d550cf5c81278e0fe`, result manifest SHA-256 is `07c9164d858ba7f7302a6b103ea5a20b23e837f42ce88b4eeab5ef0407c197bf`, independent read-back log SHA-256 is `3c32f063eac910d3c3c34c35bc4358fb0363235eade35fffd16dbe8a85e9dc27`, previous negative-evidence regression log SHA-256 is `a8804624149412606b20d2ac5e0e95980fa9f67746b6725d21425ec3a32065b6` and the real omitted-verification regression log SHA-256 is `a0298003e2e610419038c7a3e8c25026b996db1217ef1b1f8f59e81cfc1d8b81`. To reproduce the complete measurement sequence, retain a fresh result directory, the authenticated inputs and matching source snapshots and use `run-all.sh` and `run-matrix.sh`; `resume.sh` records the recovery path used after the two interrupted attempts. The source commit and run/variant matrix are unchanged from the preceding section. Keep each complete JSON report and all its adjacent run-specific recovery ZIPs.

| Result | Samples | Host verification | SHA-256 | Recovery ZIP bytes | ZIP inventory SHA-256 |
| --- | ---: | --- | --- | ---: | --- |
| `baseline/loopback.json` | 57 | complete | `0cfeed886519633dd7678aeaf28c34a8c85ef784e87d8f10e36c179320c0d92e` | 72,571,733 | `22580879cb0912f5acda438159e1ed03eeb5db230f319f52dc30d0142deb272e` |
| `baseline/wan-6ms.json` | 14 | complete | `525cc56725a5ce9c70edbeb17fd9d61b5e6e473078effee11ebc569a6536df91` | 10,445,452 | `74e0c863c59e0af5cef980dfc9e9eb966894667d1d4502a23b0eacff8462ad50` |
| `baseline/wan-6ms-scale.json` | 4 | complete | `1e8d87a52d3fcbb3dcaad81531e9361191d9dab0fee7f5e02c42dd9386b2c77f` | 3,163,668 | `1d370ea0775795c45bcab92a94a6ca87708d02a7b733bbbef0950622f3cbfb08` |
| `baseline/wan-20ms.json` | 1 | complete | `8b22681cdd1390c4320f644540c531be90e97ed9ed4e0d61aa9f9abab7cf00be` | 180,848 | `85dd3ae7229fa9cc1de41b05211f516410fab6e428a2698517438ffae4e25e7b` |
| `baseline/wan-110ms.json` | 6 | complete | `ee7ce854db4fa07baa086fe740f801d876090b4f376eda6f7e0f900ad2cd60f1` | 155,320 | `39ac15679c7e91920a3c88ab9291184d2ebf6be82fd1a83789f3565372016db0` |
| `baseline/wan-160ms.json` | 6 | complete | `f93b24757ebc47a40f2eb5136070e6b872c802cee0fb9aef9c3a2c82730257ec` | 155,320 | `3f0dd9cdb905719f48544af5cc9a22b5eaf0e51f6302d942ed78b4b372696fd5` |
| `baseline/wan-180ms.json` | 6 | complete | `9fe6df033feccffc1e0222001d8e6cf27eabdcbf622c3f9f617e5180baf7ff8b` | 155,320 | `9b5d085dfffeee7aebe9472dcde95d5cdad09ce8a576b142f900ee69b9bc9c52` |
| `optimized/loopback.json` | 57 | complete | `cd0c073c51ba207438061d99f809b4811cf3da3e4051394a83bad1dda7754b91` | 72,571,733 | `e9b0bb195369df823faf9eae996dd1970e283c7250d644cab9b92995226f69cb` |
| `optimized/wan-6ms.json` | 14 | complete | `8cfeb0c276ddcd1cb3306f829c6caf78e48aae092a6c24cf4acaa6c9b634cb18` | 10,445,452 | `34e1030d6ea3cf88200a04ab76a7922f685530134452510ad73bba6fbd5c8ddc` |
| `optimized/wan-6ms-scale.json` | 4 | complete | `9a4416481d9368091ae5ce73e19da0101ff9fb9aaa938d577a3b5f58c2ca57ad` | 3,163,668 | `baf263fe2e84d7a180357f0eb603cc33cafe3d47ad56eaf8bda4f6dda784509a` |
| `optimized/wan-20ms.json` | 1 | complete | `f2dd3527d18b7c362fdc9931b60cba2b347395704c8806a5f8f8c61fd3f425b5` | 180,848 | `1a1bcbc59902c3fffa89f43cc6ab422ef77e633c03009ad550916bdf735c01d3` |
| `optimized/wan-110ms.json` | 6 | complete | `752982a8846e03fbc27084fd2a613d9c691e2bafdd30dbfee2b3ee199d951050` | 155,320 | `2d8c001e8865bcbaac2ea85e6ef9deeff5449a2792517b41669600d2f37cfce1` |
| `optimized/wan-160ms.json` | 6 | complete | `577b03fdb12a3643114c206c26579a3c09fd30188b9cf5ed2e1de28a2de6adff` | 155,320 | `a524db9981041afb3d92bf40e2d818e5907dbf41f709947169717de09aaf3b93` |
| `optimized/wan-180ms.json` | 6 | complete | `8e13d7fef87760df8c564f184d1b5f45913873767b02c144a36d05259bc994dc` | 155,320 | `5d9dd24c37a1367510d11cfc59a074dca5ba7b6ce9c0c4670c33619c64209e55` |
| `directory-only/wan-160ms.json` | 2 | complete | `d7b39a488be909bc389b054f841bb47b9d76b13436b03bbdea9eea9edf0ea67c` | 55,060 | `0f60de01ff5471e229eedb8a8339331fe1a2228bb2b4140f93cff2bf9f7f69a5` |
| `baseline/smoke.json` | 3 | complete | `6adb983eefc265511330d6b5afd83784b307b64f30740baee3eb3969d8e7816c` | 77,660 | `e82d2c92ed357568f1c3e9efaf6c03298e80a711c3857dbf3f3b0a6db75aa968` |
| `optimized/smoke.json` | 7 | complete | `5b32ef0768a584ff701d34d9370e3be41b4f41378e93d9a76122e4ece9be8e27` | 1,609,444 | `8d233703d0574345d87eeba70e9ca99265116c59e6675a1063b332e6deccfa48` |

| Source variant | `deploy_site.py` SHA-256 | `benchmark_deployment.py` SHA-256 |
| --- | --- | --- |
| baseline | `c7f71ac13f03ecf9f32719b03e582a4d2afaaf2ac53b4f724f1cbd26d7c6f31f` | `b582bb6303f1117b2779c138bab5912ac4a5c2c1828bd546a6caf6665da37e56` |
| directory-only | `a84dd88bdb19f63cba461b93c42a03d69de157a852e57356607b086bb46d8748` | `b582bb6303f1117b2779c138bab5912ac4a5c2c1828bd546a6caf6665da37e56` |
| optimized | `9e7ed93e3b47d0be3fbd2b70504f3702635bb72f85c95a4fa420e98204cbb587` | `b582bb6303f1117b2779c138bab5912ac4a5c2c1828bd546a6caf6665da37e56` |

### Regression and CI-equivalent verification after the eighth review

The targeted runtime regression suite passed all 251 tests in 35.155 s (log SHA-256 `60dee26d7e5c0805e57a40b39a1b865f482bbe29c4e7aeab4fe37fe8ed390566`). The complete local CI-equivalent site job verified the pinned build recipe, built the isolated `linux/amd64` image `sha256:0abb51d87110c4e11b400fb2117f596e20e435a8af73130b2636ddebedff38f8`, and ran `just build check reproducibility` with networking disabled. All 324 Python tests passed (91.794 s), site validation passed for both languages, and all five reproducibility comparisons passed across the complete 173-path inventory.

| Reproducibility check | Expected differences | Removed | Added |
| --- | ---: | ---: | ---: |
| Independent clean build | 0 | 0 | 0 |
| CSS change | 51 | 1 | 1 |
| Single material change | 10 | 0 | 0 |
| Base path override | 51 | 0 | 0 |
| Independent preview build | 0 | 0 | 0 |

All five generated navigation, analytics and redirect JavaScript tests passed under Node.js `v25.9.0`. The complete generated site matches the authenticated [CI artifact 18260678701](https://github.com/zhunkoff/world-illustrated/actions/runs/52798177728) across all 173 relative paths and SHA-256 values. The `artifact-digest` command returned `e7340ed8272391be086854457e671d176766253e1941728a17f2b3af3a9fa384`, exactly matching the authenticated source manifest. Complete build/check/reproducibility log SHA-256 is `aa95f417586cc69dc64172003e9692826550be332791b2bb4c3d68b311513cda`, JavaScript log SHA-256 is `7e93c71b0e1f203c3f28e61ae1405add81fcee02b3093293ec1c298fccc364fe`, and verified output inventory SHA-256 is `17ab7ae7f59bee7dbf80705c1206717008bbdd9ed4d6d5324d4fabbf9299e7d0`.

The separate deployment runtime job built image `sha256:7093ab897c392470c1a5da8d8db7fee5ac263700b9e026c65bfa9ac33c6101a8`, packaged the archive (SHA-256 `d565b73fe59f9a742923dd25887615e1f0507e38cd561abbf5f7bd05a049e9f1`), verified and loaded it through the deployment wrapper and passed the recovery-metrics smoke test. All 140 network-isolated runtime tests passed (13.478 s, log SHA-256 `8143c3b24884a1ff4a9a5ff39894f01a1c6edff3a1a1415c4c85856c918d7842`). The real OpenSSH race regression rejected both directory-substitution cases and left the outside directory intact. The genuine production connection policy verified files using one, two and three channels with disposable servers configured for `MaxSessions` 1, 2 and 10 (log SHA-256 `12f97e2304aa1d3cc7157130b5d83859e011808e910a827589fb02b26cf34a28`). Reproducible commands and logs are retained in `run-all.sh`, `resume.sh`, `run-ci.sh` and `ci/`. Hosted GitHub CI on a committed integrated revision remains a delivery step.

### Repeated private staging experiment

The additional staging comparison used the same disposable OpenSSH transport at nominal 160 ms with a verified median `lstat` RTT of 171.488 ms. Both variants staged the identical 7,651 B nested HTML payload, 19,772 B commit-bound manifest and two empty probe files. Trial order alternated. Checks covered exclusive creation, read-back hashes, mode bits, atomic probe rename and full private-directory cleanup. Common channel setup and private directory creation/cleanup were outside each timed interval.

| Private staging variant | Individual times (s) | Median (s) | Median summed SFTP (s) | Median SFTP union (s) | Calls |
| --- | --- | ---: | ---: | ---: | ---: |
| Serial | 13.469, 13.482, 13.530 | 13.482 | 13.456 | 13.456 | 77 |
| Two channels | 13.379, 13.366, 13.290 | 13.366 | 24.637 | 13.358 | 77 |

All six trials passed with identical operation and traffic vectors. The median wall difference was 0.116 s (0.86%) while summed SFTP durations increased substantially during overlap. The result supports retaining serial private staging with the existing mutation and recovery boundaries. The script `staging-evaluation.py` and its raw log `optimized/staging-evaluation.log` (SHA-256 `5ff9c84739bac28f66c0854f059199d7f57d1b492d93e1211332c30f02b086c0`) are retained with the final evidence.

## Issue #153 ninth review corrections and repeated benchmark

### Independent verification at individual live-mutation boundaries

The ninth review found two remaining gaps in the host-side benchmark validation. In an isolated OpenSSH experiment, removing the fresh pre-mutation file checks reduced the measured optimized nested-file operation count from 606 to 581. A separate experiment omitted the reused active stylesheet check (606 → 592 operations), and another omitted read-back of a newly installed active stylesheet (7,284 → 7,270 operations). The previous host accepted all three shortened traces with consistent aggregate counters. The production deployment implementation performs these checks and is unchanged.

The host now verifies a complete protected transaction-marker checksum on the mutation coordinator's primary SFTP channel after durable marker installation or completed recovery authorization. A fresh protected checksum or NO_SUCH_FILE observation for each affected live path must complete after the preceding live mutation and before its own rename or removal. The expected current state is derived from the authenticated delta and the interrupted publication prefix when restoring. A reused active stylesheet requires its authenticated digest after the marker check and before the first live mutation. A newly installed active stylesheet requires the full protected read-back immediately after its rename and before the next dependent live mutation. These boundaries supplement the existing chronological state, file handle, directory guard, protocol packet, transaction lifecycle and post-apply checks.

Two added regression methods check missing file checksum, addition absence and deletion checks, missing reused stylesheet verification, and missing or delayed verification of a new stylesheet. Positive synthetic reports now include the corresponding SFTP events and protected read timing. All 200 previously completed observations passed the strengthened validator in read-only preflight. The three actual shortened reports from review also failed under the new validator. Five fresh isolated OpenSSH deliberately shortened variants were rejected: two earlier transaction-boundary omissions and the three new omissions above. The new errors were `Missing fresh live pre-mutation SFTP checksum or absence verification`, `Missing reused active stylesheet SFTP checksum or absence verification` and `Missing new active stylesheet SFTP checksum or absence verification`. Their incomplete reports, exact variants and commands are retained separately in `build/issue-153-review-live-mutation-checks/review-regressions/` and are excluded from the measurement matrix.

### Authenticated fixture and independent results

The verified base is `e821b7dfe16f608bc700211cba6e68de33dd235c`, including Issues #111 and #112, using the authenticated [CI run 52798177728](https://github.com/zhunkoff/world-illustrated/actions/runs/52798177728) and artifact 18260678701. The source inputs comprise 173 files and 27,221,540 B. The source ZIP SHA-256 is `3f25263c2d3143b734475df79a7eba8d208b34772aaa2920e6deaf453e54f0c2` and the manifest SHA-256 is `e7340ed8272391be086854457e671d176766253e1941728a17f2b3af3a9fa384`. All three deployment variant hashes and all fixture payload rules are unchanged. The updated host verifier uses the common benchmark source, and the same locked Docker image `sha256:69c8bb2a751d8b36d636c9ee444f4c2c14f051571f8dbe3b0120864611bb0bf4`, Python 3.13.5, Paramiko 3.5.1, OpenSSH 10.0p2 Debian-7+deb13u4 and Linux 6.12.54-linuxkit on x86_64 with 12 logical CPUs visible to the container.

The sequential measurement run began at 13:59:21 UTC on 31 December 2026 and finished at 16:20:14 UTC. All profiles finished on the first attempt. All 200 observations passed strengthened host verification, comprising 94 matched baseline/optimized pairs, two directory-only observations and ten smoke observations. The independent revalidation checked 17 result files and 200 recovery ZIPs totaling 175,397,486 B. Each matched pair has identical affected and canonical file checksums, final release audits, manifest identities, recovery inventories and publication/rollback content and control transfers.

The 407 commands contain 207 publish/restore transaction-marker read-backs, 1,551 fresh live path checks (1,450 checksum checks and 101 absence checks), 194 reused active stylesheet checks and 13 new active stylesheet read-backs. The separately retained `verify-live-boundaries.py` independently enumerated these events from the completed raw call intervals on the primary channel. The existing independent replay verified 17,456 fresh directory guards before opens, 14,808 read closes and read checksums, 39,201 file LSTAT responses, 56 expected live deletions and 31 commands mutating section listings. All 3,366 metadata mutations succeeded, including 207 exact atomic-overwrite probes. All 5,658 failed metadata responses were NO_SUCH_FILE, including 112 precise timestamped absence observations. The 291,634 client calls and 516,429 native protocol request/response pairs contain 242,251 read/write requests and 1,960,832,329 payload bytes. All 142,876 shaped packet intervals passed RTT and rate checks (minimum margins 0.818 ms and 6.818 ms), and all 672,002 overlapping transfer windows passed shared-rate checks (minimum margin 12.284 ms). All 37 earlier negative-evidence experiments and all five fresh OpenSSH omitted-verification regressions were rejected.

### Corrected high-delay repeat and single-file results

| Profile | Path | Baseline individual times (s) | Directory-only individual times (s) | Final individual times (s) | Baseline median (s) | Final median (s) | Change (%) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| wan-110ms | repeat | 66.685, 66.937 | — | 68.058, 67.318 | 66.811 | 67.688 | +1.3% |
| wan-110ms | single-file | 80.104, 79.575 | — | 75.189, 74.552 | 79.840 | 74.871 | -6.2% |
| wan-110ms | single-nested-file | 89.999, 89.508 | — | 79.013, 78.909 | 89.753 | 78.961 | -12.0% |
| wan-160ms | repeat | 95.157, 95.218 | — | 96.027, 96.037 | 95.187 | 96.032 | +0.9% |
| wan-160ms | single-file | 114.029, 113.953 | — | 106.539, 106.143 | 113.991 | 106.341 | -6.7% |
| wan-160ms | single-nested-file | 128.266, 128.013 | 120.384, 120.607 | 112.775, 112.502 | 128.140 | 112.639 | -12.1% |
| wan-180ms | repeat | 105.714, 105.837 | — | 107.239, 106.787 | 105.775 | 107.013 | +1.2% |
| wan-180ms | single-file | 127.126, 125.159 | — | 115.738, 115.685 | 126.143 | 115.711 | -8.3% |
| wan-180ms | single-nested-file | 138.867, 140.079 | — | 124.278, 125.800 | 139.473 | 125.039 | -10.3% |

### Calibration and setup

| Profile | Variant | Calibration | Median lstat (ms) | Min–max (ms) | 1 MiB upload (s / Mbit/s) | 1 MiB download (s / Mbit/s) |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| loopback | baseline | before | 0.163 | 0.148–0.506 | 0.987 / 8.495 | 0.265 / 31.695 |
| loopback | baseline | after | 0.175 | 0.147–0.219 | 0.954 / 8.797 | 0.245 / 34.197 |
| loopback | optimized | before | 0.155 | 0.148–0.188 | 0.964 / 8.702 | 0.254 / 33.020 |
| loopback | optimized | after | 0.110 | 0.098–0.139 | 0.935 / 8.974 | 0.240 / 34.967 |
| wan-6ms | baseline | before | 10.937 | 8.665–12.957 | 1.826 / 4.595 | 1.933 / 4.340 |
| wan-6ms | baseline | after | 9.900 | 8.131–10.313 | 1.721 / 4.874 | 1.741 / 4.817 |
| wan-6ms | optimized | before | 9.997 | 8.805–10.927 | 1.736 / 4.832 | 1.725 / 4.863 |
| wan-6ms | optimized | after | 10.537 | 8.532–12.794 | 1.813 / 4.628 | 1.878 / 4.467 |
| wan-6ms-scale | baseline | before | 10.007 | 8.391–11.022 | 1.738 / 4.828 | 1.747 / 4.800 |
| wan-6ms-scale | baseline | after | 10.127 | 8.769–11.348 | 1.739 / 4.825 | 1.736 / 4.832 |
| wan-6ms-scale | optimized | before | 10.079 | 8.544–12.285 | 1.830 / 4.585 | 1.937 / 4.331 |
| wan-6ms-scale | optimized | after | 10.388 | 9.040–12.543 | 1.839 / 4.561 | 1.943 / 4.318 |
| wan-20ms | baseline | before | 27.369 | 25.098–29.622 | 3.046 / 2.754 | 4.165 / 2.014 |
| wan-20ms | baseline | after | 29.446 | 24.208–32.958 | 3.238 / 2.591 | 4.564 / 1.838 |
| wan-20ms | optimized | before | 28.154 | 23.381–33.131 | 3.312 / 2.533 | 4.460 / 1.881 |
| wan-20ms | optimized | after | 27.213 | 23.589–30.994 | 3.274 / 2.562 | 4.454 / 1.883 |
| wan-110ms | baseline | before | 120.337 | 115.470–130.700 | 9.154 / 0.916 | 16.593 / 0.506 |
| wan-110ms | baseline | after | 124.710 | 117.607–131.147 | 9.209 / 0.911 | 16.915 / 0.496 |
| wan-110ms | optimized | before | 123.297 | 116.374–129.485 | 9.131 / 0.919 | 16.935 / 0.495 |
| wan-110ms | optimized | after | 121.994 | 114.729–128.103 | 9.177 / 0.914 | 16.754 / 0.501 |
| wan-160ms | baseline | before | 175.244 | 165.541–183.163 | 12.545 / 0.669 | 24.154 / 0.347 |
| wan-160ms | baseline | after | 175.003 | 164.838–183.077 | 12.594 / 0.666 | 24.175 / 0.347 |
| wan-160ms | directory-only | before | 175.078 | 167.260–182.294 | 12.541 / 0.669 | 24.110 / 0.348 |
| wan-160ms | directory-only | after | 174.839 | 166.142–182.465 | 12.603 / 0.666 | 24.223 / 0.346 |
| wan-160ms | optimized | before | 175.789 | 165.590–184.890 | 12.541 / 0.669 | 24.077 / 0.348 |
| wan-160ms | optimized | after | 174.013 | 166.014–183.058 | 12.630 / 0.664 | 23.983 / 0.350 |
| wan-180ms | baseline | before | 195.582 | 186.855–203.171 | 14.032 / 0.598 | 26.917 / 0.312 |
| wan-180ms | baseline | after | 195.699 | 186.870–202.682 | 13.945 / 0.602 | 26.779 / 0.313 |
| wan-180ms | optimized | before | 198.094 | 187.179–203.023 | 13.853 / 0.606 | 26.885 / 0.312 |
| wan-180ms | optimized | after | 198.017 | 185.403–202.205 | 13.912 / 0.603 | 26.700 / 0.314 |

The nested-file phase counts below include both commands. Each cell gives total client calls (lstat/normalize), median summed SFTP seconds and median elapsed SFTP seconds. Phase medians are calculated independently across individual samples.

| Profile | Phase | Baseline calls / sum / elapsed | Directory-only calls / sum / elapsed | Final calls / sum / elapsed |
| --- | --- | ---: | ---: | ---: |
| wan-110ms | other | 54 (23/17) / 6.991 / 6.991 | — | 60 (25/21) / 7.717 / 7.717 |
| wan-110ms | preparation_backup | 140 (67/47) / 18.663 / 18.663 | — | 125 (56/43) / 22.144 / 15.024 |
| wan-110ms | staging_publish | 304 (140/95) / 39.861 / 39.861 | — | 289 (129/91) / 43.269 / 36.239 |
| wan-110ms | verification | 96 (45/33) / 13.335 / 13.335 | — | 84 (36/30) / 22.223 / 8.351 |
| wan-110ms | finalization | 48 (24/14) / 6.462 / 6.462 | — | 48 (24/14) / 6.493 / 6.493 |
| wan-160ms | other | 54 (23/17) / 9.988 / 9.988 | 54 (23/17) / 10.006 / 10.006 | 60 (25/21) / 11.085 / 11.085 |
| wan-160ms | preparation_backup | 140 (67/47) / 26.578 / 26.578 | 125 (56/43) / 24.052 / 24.052 | 125 (56/43) / 31.470 / 21.547 |
| wan-160ms | staging_publish | 304 (140/95) / 57.209 / 57.209 | 289 (129/91) / 54.302 / 54.302 | 289 (129/91) / 61.552 / 51.754 |
| wan-160ms | verification | 96 (45/33) / 19.168 / 19.168 | 84 (36/30) / 16.996 / 16.996 | 84 (36/30) / 31.927 / 11.838 |
| wan-160ms | finalization | 48 (24/14) / 9.307 / 9.307 | 48 (24/14) / 9.249 / 9.249 | 48 (24/14) / 9.552 / 9.552 |
| wan-180ms | other | 54 (23/17) / 10.898 / 10.898 | — | 60 (25/21) / 12.256 / 12.256 |
| wan-180ms | preparation_backup | 140 (67/47) / 28.920 / 28.920 | — | 125 (56/43) / 34.745 / 23.647 |
| wan-180ms | staging_publish | 304 (140/95) / 62.029 / 62.029 | — | 289 (129/91) / 68.583 / 57.694 |
| wan-180ms | verification | 96 (45/33) / 20.990 / 20.990 | — | 84 (36/30) / 35.379 / 13.269 |
| wan-180ms | finalization | 48 (24/14) / 10.206 / 10.206 | — | 48 (24/14) / 10.604 / 10.604 |

Median exclusive phase wall times for the nested-file workload (seconds). Other includes work outside the explicit phases of each command, including SSH setup; the separately timed local handoff is listed below.

| Profile | Phase | Baseline | Directory-only | Final |
| --- | --- | ---: | ---: | ---: |
| wan-110ms | other | 9.867 | — | 11.323 |
| wan-110ms | preparation_backup | 18.964 | — | 15.308 |
| wan-110ms | staging_publish | 39.989 | — | 36.365 |
| wan-110ms | verification | 14.417 | — | 9.417 |
| wan-110ms | finalization | 6.512 | — | 6.546 |
| wan-160ms | other | 13.863 | 13.926 | 16.003 |
| wan-160ms | preparation_backup | 26.870 | 24.346 | 21.841 |
| wan-160ms | staging_publish | 57.360 | 54.437 | 51.882 |
| wan-160ms | verification | 20.678 | 18.479 | 13.309 |
| wan-160ms | finalization | 9.366 | 9.303 | 9.600 |
| wan-180ms | other | 15.141 | — | 17.694 |
| wan-180ms | preparation_backup | 29.238 | — | 23.955 |
| wan-180ms | staging_publish | 62.180 | — | 57.827 |
| wan-180ms | verification | 22.648 | — | 14.900 |
| wan-180ms | finalization | 10.262 | — | 10.659 |

Per-phase operation counts for the 160 ms nested scenario are shown as baseline → directory-only → final. The two samples in each variant have the same counts.

| Operation | Other | Preparation and backup | Staging and publication | Verification | Finalization |
| --- | ---: | ---: | ---: | ---: | ---: |
| `chmod` | 1 → 1 → 1 | 1 → 1 → 1 | 5 → 5 → 5 | 0 → 0 → 0 | 0 → 0 → 0 |
| `close` | 4 → 4 → 4 | 8 → 8 → 8 | 19 → 19 → 19 | 6 → 6 → 6 | 3 → 3 → 3 |
| `lstat` | 23 → 23 → 25 | 67 → 56 → 56 | 140 → 129 → 129 | 45 → 36 → 36 | 24 → 24 → 24 |
| `mkdir` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `normalize` | 17 → 17 → 21 | 47 → 43 → 43 | 95 → 91 → 91 | 33 → 30 → 30 | 14 → 14 → 14 |
| `open` | 4 → 4 → 4 | 8 → 8 → 8 | 19 → 19 → 19 | 6 → 6 → 6 | 3 → 3 → 3 |
| `posix_rename` | 0 → 0 → 0 | 0 → 0 → 0 | 3 → 3 → 3 | 0 → 0 → 0 | 0 → 0 → 0 |
| `read` | 3 → 3 → 3 | 7 → 7 → 7 | 14 → 14 → 14 | 6 → 6 → 6 | 3 → 3 → 3 |
| `remove` | 1 → 1 → 1 | 1 → 1 → 1 | 1 → 1 → 1 | 0 → 0 → 0 | 1 → 1 → 1 |
| `rename` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `rmdir` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `write` | 1 → 1 → 1 | 1 → 1 → 1 | 5 → 5 → 5 | 0 → 0 → 0 | 0 → 0 → 0 |

| Profile | Variant | SSH connections (count / median s) | SFTP session opens (count / median s) | Local artifact handoff, median s | Public HTTP union, median s |
| --- | --- | ---: | ---: | ---: | ---: |
| wan-110ms | baseline | 2 / 2.067 | 2 / 0.769 | 0.003 | 0.978 |
| wan-110ms | optimized | 2 / 2.089 | 4 / 1.475 | 0.003 | 0.975 |
| wan-160ms | baseline | 2 / 2.764 | 2 / 1.069 | 0.003 | 1.390 |
| wan-160ms | directory-only | 2 / 2.802 | 2 / 1.077 | 0.004 | 1.375 |
| wan-160ms | optimized | 2 / 2.736 | 4 / 2.140 | 0.003 | 1.382 |
| wan-180ms | baseline | 2 / 3.044 | 2 / 1.158 | 0.004 | 1.541 |
| wan-180ms | optimized | 2 / 3.075 | 4 / 2.321 | 0.004 | 1.539 |

Repeat, nested and root operation counts and transferred bytes in the WAN scenarios (15 materials). The per-variant observations agree across the two profiles and both repetitions.

| Variant | Path | Total | lstat | normalize | open/close | read/write | mkdir/rmdir | chmod | posix_rename/rename/remove | Content up/down (B) | Control up/down (B) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| baseline | repeat | 463 | 214 | 138 | 32/32 | 26/6 | 1/1 | 6 | 2/1/4 | 0 / 42,690 | 20,133 / 198,900 |
| baseline | single-file | 562 | 259 | 166 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 89 / 43,261 | 20,133 / 198,900 |
| baseline | single-nested-file | 642 | 299 | 206 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 7,651 / 94,263 | 20,133 / 198,900 |
| directory-only | single-nested-file | 600 | 268 | 195 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 7,651 / 94,263 | 20,133 / 198,900 |
| optimized | repeat | 464 | 211 | 142 | 32/32 | 26/6 | 1/1 | 6 | 2/1/4 | 0 / 42,690 | 20,133 / 198,900 |
| optimized | single-file | 563 | 256 | 170 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 89 / 43,261 | 20,133 / 198,900 |
| optimized | single-nested-file | 606 | 270 | 199 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 7,651 / 94,263 | 20,133 / 198,900 |

### Repeated matched scenario matrix and scaling

The entries list every individual measured active interval. The operation and content-transfer counts are invariant within each set of repetitions. Recovery integrity is verified separately in the interrupted scenario.

| Profile | Materials | Scenario | Baseline times (s) | Final times (s) | Median change | Baseline → final calls | Content up/down (B), baseline → final |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| loopback | 15 | repeat | 0.737, 0.719, 0.723 | 0.742, 0.746, 0.752 | +3.3% | 463 → 464 | 0 / 42,690 (both) |
| loopback | 15 | single-file | 0.756, 0.744, 0.749 | 0.759, 0.764, 0.771 | +2.1% | 562 → 563 | 89 / 43,261 (both) |
| loopback | 15 | single-nested-file | 0.761, 0.754, 0.766 | 0.762, 0.764, 0.776 | +0.4% | 642 → 606 | 7,651 / 94,263 (both) |
| loopback | 15 | guide-update | 4.660, 4.623, 4.680 | 4.445, 4.502, 5.625 | -3.4% | 1655 → 1456 | 1,327,490 / 9,334,224 (both) |
| loopback | 15 | interrupted | 3.409, 3.387, 3.375 | 3.240, 3.267, 3.200 | -4.4% | 1014 → 915 | 1,327,490 / 5,429,975 (both) |
| loopback | 15 | guide-update-large | 18.627, 18.470, 19.465 | 17.595, 17.921, 17.700 | -5.0% | 1655 → 1456 | 5,960,817 / 41,767,513 (both) |
| loopback | 15 | guide-add | 3.323, 3.342, 3.408 | 3.223, 4.258, 3.305 | -1.1% | 2064 → 1899 | 1,367,258 / 4,299,016 (both) |
| loopback | 16 | guide-delete | 2.596, 2.539, 2.620 | 2.502, 2.416, 2.435 | -6.2% | 2094 → 1779 | 38,638 / 5,627,636 (both) |
| loopback | 15 | css | 3.558, 3.547, 3.608 | 2.959, 2.994, 2.940 | -16.8% | 9314 → 7284 | 475,821 / 3,356,277 (both) |
| loopback | 100 | repeat | 1.985, 1.978, 2.014 | 1.954, 1.968, 2.081 | -0.9% | 463 → 464 | 0 / 42,690 (both) |
| loopback | 100 | single-file | 1.999, 1.984, 2.020 | 2.053, 2.018, 1.969 | +0.9% | 562 → 563 | 89 / 43,261 (both) |
| loopback | 100 | single-nested-file | 1.969, 2.030, 1.990 | 2.003, 1.978, 1.995 | +0.3% | 642 → 606 | 7,651 / 94,263 (both) |
| loopback | 100 | guide-update | 5.961, 5.983, 6.054 | 5.676, 5.706, 5.686 | -5.0% | 1655 → 1456 | 1,327,490 / 9,334,224 (both) |
| loopback | 100 | guide-update-large | 19.711, 19.653, 20.962 | 19.480, 19.213, 19.392 | -1.6% | 1655 → 1456 | 5,960,817 / 41,767,513 (both) |
| loopback | 1000 | repeat | 16.037, 16.097, 16.321 | 16.139, 16.770, 15.894 | +0.3% | 463 → 464 | 0 / 42,690 (both) |
| loopback | 1000 | single-file | 19.253, 18.357, 17.799 | 20.974, 18.453, 18.926 | +3.1% | 562 → 563 | 89 / 43,261 (both) |
| loopback | 1000 | single-nested-file | 18.250, 19.072, 18.408 | 18.334, 20.416, 19.205 | +4.3% | 642 → 606 | 7,651 / 94,263 (both) |
| loopback | 1000 | guide-update | 21.446, 22.490, 22.988 | 22.763, 23.904, 23.705 | +5.4% | 1655 → 1456 | 1,327,490 / 9,334,224 (both) |
| loopback | 1000 | guide-update-large | 36.919, 35.844, 36.510 | 37.492, 36.952, 35.671 | +1.2% | 1655 → 1456 | 5,960,817 / 41,767,513 (both) |
| wan-6ms | 15 | repeat | 6.984, 6.858 | 6.413, 6.229 | -8.7% | 463 → 464 | 0 / 42,690 (both) |
| wan-6ms | 15 | single-file | 8.128, 8.133 | 6.943, 6.961 | -14.5% | 562 → 563 | 89 / 43,261 (both) |
| wan-6ms | 15 | single-nested-file | 9.130, 8.996 | 7.310, 7.170 | -20.1% | 642 → 606 | 7,651 / 94,263 (both) |
| wan-6ms | 15 | guide-update | 40.483, 40.660 | 33.471, 33.673 | -17.3% | 1655 → 1456 | 1,327,490 / 9,334,224 (both) |
| wan-6ms | 15 | guide-update-large | 109.611, 109.970 | 96.333, 96.021 | -12.4% | 1655 → 1456 | 5,960,817 / 41,767,513 (both) |
| wan-6ms | 15 | guide-add | 35.997, 36.013 | 30.440, 30.466 | -15.4% | 2064 → 1899 | 1,367,258 / 4,299,016 (both) |
| wan-6ms | 15 | css | 117.946, 111.467 | 78.057, 78.736 | -31.7% | 9314 → 7284 | 475,821 / 3,356,277 (both) |
| wan-6ms-scale | 100 | single-file | 9.774 | 10.030 | +2.6% | 562 → 563 | 89 / 43,261 (both) |
| wan-6ms-scale | 100 | single-nested-file | 10.633 | 10.297 | -3.2% | 642 → 606 | 7,651 / 94,263 (both) |
| wan-6ms-scale | 1000 | single-file | 36.687 | 37.544 | +2.3% | 562 → 563 | 89 / 43,261 (both) |
| wan-6ms-scale | 1000 | single-nested-file | 39.392 | 40.487 | +2.8% | 642 → 606 | 7,651 / 94,263 (both) |
| wan-20ms | 15 | css | 290.745 | 196.395 | -32.5% | 9314 → 7284 | 475,821 / 3,356,277 (both) |

| Materials | Scenario | Baseline → final control upload (B) | Baseline → final control download (B) | Manifest before/after (B) |
| ---: | --- | ---: | ---: | ---: |
| 15 | repeat | 20,133 → 20,133 | 198,900 → 198,900 | 19,772/19,772 |
| 15 | single-file | 20,133 → 20,133 | 198,900 → 198,900 | 19,772/19,772 |
| 15 | single-nested-file | 20,133 → 20,133 | 198,900 → 198,900 | 19,772/19,772 |
| 100 | repeat | 96,463 → 96,463 | 962,200 → 962,200 | 96,102/96,102 |
| 100 | single-file | 96,463 → 96,463 | 962,200 → 962,200 | 96,102/96,102 |
| 100 | single-nested-file | 96,463 → 96,463 | 962,200 → 962,200 | 96,102/96,102 |
| 1000 | repeat | 904,663 → 904,663 | 9,044,200 → 9,044,200 | 904,302/904,302 |
| 1000 | single-file | 904,663 → 904,663 | 9,044,200 → 9,044,200 | 904,302/904,302 |
| 1000 | single-nested-file | 904,663 → 904,663 | 9,044,200 → 9,044,200 | 904,302/904,302 |

| Interrupted rollback (15 materials) | Baseline individual times (s) | Final individual times (s) | Baseline → final calls |
| --- | ---: | ---: | ---: |
| loopback | 3.961, 3.961, 3.967 | 3.948, 3.914, 3.853 | 1400 → 1240 |

### Interpretation and production limitations

The 15-material nested-file baseline requires 642 SFTP operations, the directory-only variant requires 600 and the optimized implementation requires 606. The corresponding baseline and optimized root-file counts are 562 and 563, and repeat counts are 463 and 464. Both variants retain identical content and control transfer vectors in all matched workloads. The 15-, 100- and 1,000-material small-delta observations retain collection-independent content transfers and client operation counts, with larger manifest/control metadata at greater collection sizes. The new validation is a host-side step outside the measured commands and leaves the measured deployment implementation and authenticated fixture bytes unchanged.

Nested-file medians improved from 89.753 to 78.961 s at nominal 110 ms (12.0%), from 128.140 to 112.639 s at 160 ms (12.1%), and from 139.473 to 125.039 s at 180 ms (10.3%). The directory-only 160 ms median was 120.495 s. Repeat publication medians increased by 1.3%, 0.9% and 1.2% respectively, while root-file medians improved by 6.2%, 6.7% and 8.3%. The 160 ms optimized nested observations meet the 120 s budget, with actual median LSTAT calibration of 174.013–175.789 ms. Both nominal 180 ms optimized nested-file observations (124.278 and 125.800 s) exceed the budget by 4.278 and 5.800 s, with actual median LSTAT calibration of 198.017–198.094 ms. The maximum measured optimized times at the current collection size were 107.239 s for repeat, 115.738 s for root single-file, 33.673 s for guide update, 96.333 s for large-guide update, 30.466 s for guide addition and 196.395 s for CSS. Nominal 20 ms CSS improved from 290.745 to 196.395 s (32.5%) and 9,314 → 7,284 operations. The 100- and 1,000-material nominal 6 ms root-file observations increased by 2.6% and 2.3%, and the 1,000-material nested-file observation increased by 2.8%. Loopback results include increases in the 15-material repeat (+3.3%), 1,000-material root (+3.1%) and 1,000-material nested (+4.3%) medians. Sampling variability and actual calibration differences limit the precision of small changes. Individual times, operation counts, traffic and calibration are retained above.

The two new validation defects are corrected and the complete revised validation suite passes. Representative protected production measurements, including a real nested-file change and a repeat publication with exact active-job timing, artifact identities and independent public integrity audit, are still required for the outstanding production criteria. Previously observed production timing remains applicable as context. Issues #153, #149 and #120 remain open. No production deployment was initiated for these corrections.

### Retained evidence and reproduction

The source snapshots, full result files, commands, ordinary and negative verification logs, and exact recovery archives are retained in `build/issue-153-review-live-mutation-checks`. The common launcher SHA-256 is `bfc6e488346e28b0039b98878393ba0deb08f7f9f07563722f4216af5169a127`; the new common benchmark hash and unchanged deployment variant hashes are recorded below. Report table SHA-256 is `2d856376d55a2accf7b60ace2dd658ca70a9ff0cf8bb1b777b4cbde8aa10af3f`, result manifest SHA-256 is `ebb6313f692e2a9668da0937c6719cc2e4a677bc9f71229fc60e014284d515b2`, independent revalidation log SHA-256 is `563dd016123b7693fde466d9eaf4b9e418e4a7016cdf89ae19c1c2d4a789bcaf`, negative-evidence log SHA-256 is `43efbe00970eb9a82457afbd1f17771987539840f34f55d50f4d793739d0cb44`, live-boundary enumeration log SHA-256 is `d9cd673c0e6272763fe95269447bd396296c0b2eecb8df9eab765873975e746a` and the real omitted-verification regression log SHA-256 is `5c7f91f80e1bd7a3d69d3201c5ec19f369b388ad319b58d18c2d46a4e9347165`. To reproduce the complete measurement sequence, retain a fresh result directory, the authenticated inputs and matching source snapshots and use `run-all.sh` and `run-matrix.sh`. The separate boundary enumeration uses `verify-live-boundaries.py`. Keep each complete JSON report and all its adjacent run-specific recovery ZIPs.

| Result | Samples | Host verification | SHA-256 | Recovery ZIP bytes | ZIP inventory SHA-256 |
| --- | ---: | --- | --- | ---: | --- |
| `baseline/loopback.json` | 57 | complete | `631a5a6041cbc7377c8d6205d704585082375ca99ae2cfb064a94a3b0181d51f` | 72,571,733 | `cd59552b38ddb846482e643d5d8e30a9678893a5a4e7dbb68c2ac510a1cdf255` |
| `baseline/wan-6ms.json` | 14 | complete | `c94330f3c3102c66c23a4c0746b9749707dfaa396091172620bb24b94d4a5b52` | 10,445,452 | `33dfef7e8085a46b20658de81a781ee0238e80c5c63f787ed667ab559f5e60a1` |
| `baseline/wan-6ms-scale.json` | 4 | complete | `8c32a45d01347c5b409e2e010e223be9feb6827ae01f1c9e57aebc17a8f06c15` | 3,163,668 | `cbc0beb685a04e400e505414adbf13042b916f04c3f5fe9329ed7197fb954811` |
| `baseline/wan-20ms.json` | 1 | complete | `d3dfb1ba715af2feea086c24b6ab8e6b372d3bf87552e0a72bc7e9d414c08a38` | 180,848 | `3f3b1e6bb21a274946dd6f0b767ae26e7515b71cd1b6663f0af864bdc598de4a` |
| `baseline/wan-110ms.json` | 6 | complete | `053b1ac64c180b3cdf286b38cce3c2efcd57851e695147312e759d3bc9db70b7` | 155,320 | `a375d163b81ec0081c1197426d1366b1d732bf606b6d667d62b99a7a3f8e9c13` |
| `baseline/wan-160ms.json` | 6 | complete | `4e51d96e44a4bb8878a305b0e56942dd12efe0b21cd3d3b6b030869dfd4345e0` | 155,320 | `ed934d5da2d59540f2ed16b55070ec7a2a5afafc57831f6a80a704109207df78` |
| `baseline/wan-180ms.json` | 6 | complete | `0b7814dc22849a478606e0ee5d15816e41279cdb224b51677055b66df9a68a33` | 155,320 | `a52229d6f4c6f6f6d67f6e04596ec1c539ed73e191b01f805389adaed818e61d` |
| `optimized/loopback.json` | 57 | complete | `839700f98d8790af6e9ada9bc51ddbc7aa4d68ddc02d281769e8f05453a80abe` | 72,571,733 | `6151de56d2f0f0e4168a0f2d7adc8bcbcd438198deff5f9881b7d6c8cb015fd5` |
| `optimized/wan-6ms.json` | 14 | complete | `ffc64f76b8f17aaef04a127754e3df75be9cf212254040c877e6d0d5ebdc8307` | 10,445,452 | `07abb2dd76e0f88bc39f956adc73904ba78716424bc871180961dd2796c2d3ff` |
| `optimized/wan-6ms-scale.json` | 4 | complete | `0441cfe18f847734ce98728bf77aabae5752678ea3fea094e26cc46267122245` | 3,163,668 | `1235f9f06ab2d28fe59ce7afe80f46fcfed35d2cfd179fd16c64973a21c75782` |
| `optimized/wan-20ms.json` | 1 | complete | `27190caa0632e5dd1d56d9d3c49881ba933990da3789de47ce6d03bbae095f76` | 180,848 | `3efbbbc7bc979a6c6a7efbc88672f4bfed51b1f5ca9201b631a8641a38b480c8` |
| `optimized/wan-110ms.json` | 6 | complete | `e090cf5929d502bb0bb9bdf78ce0674e3c0ae7e1a73dc6a478c555ee2115192c` | 155,320 | `bb68d44feb2f94ebd8b8ebb04a24f579085de314063fac8ea1f1642e5e8e107c` |
| `optimized/wan-160ms.json` | 6 | complete | `d2607bbcf405f6553e83b9f41e055232df0c934421dec44a9341fee03a3039e2` | 155,320 | `2584f50974e18586e1b9829340ffebf08649663bbc4182ead98b2d4e95409e0b` |
| `optimized/wan-180ms.json` | 6 | complete | `7d53fce396762c9634b4289dca8c33efd6e341e492fc4d72f75d3bf3502935b6` | 155,320 | `5266c95c1b0a3d9845f761145cf4a8b67991903cd75938f2ae07e405fbc29de4` |
| `directory-only/wan-160ms.json` | 2 | complete | `055439a2f007965b1b80054bc0792fd4161884ad540afd72cb2b39d64c99be80` | 55,060 | `65d529dc7c14cc32cc4de7bec2955dcc3bc685c7c036dddb196ce43778bf8098` |
| `baseline/smoke.json` | 3 | complete | `3b91449c86a7ab64a05f922b94ee31013bd44783d9d0bae2d9d0a2d53bea9f6a` | 77,660 | `a0ebc64740b57cbd97f74ff1fc23f75eb7275d4630beeb8cc65cb7dc699e4c1f` |
| `optimized/smoke.json` | 7 | complete | `fefbbaea8d5a80fa3404e962d72213ddc325039c1aef60de0465f1dc40504a2a` | 1,609,444 | `18766f61376a8fc86bdbd51a4d62766f6972c3e6c7dde2b4f6b8269f4b3931a4` |

| Source variant | `deploy_site.py` SHA-256 | `benchmark_deployment.py` SHA-256 |
| --- | --- | --- |
| baseline | `c7f71ac13f03ecf9f32719b03e582a4d2afaaf2ac53b4f724f1cbd26d7c6f31f` | `66c05cc7d786bb67d0a4c9e9bd6055a14698659217c6fbecefdbd2626942e2b1` |
| directory-only | `a84dd88bdb19f63cba461b93c42a03d69de157a852e57356607b086bb46d8748` | `66c05cc7d786bb67d0a4c9e9bd6055a14698659217c6fbecefdbd2626942e2b1` |
| optimized | `9e7ed93e3b47d0be3fbd2b70504f3702635bb72f85c95a4fa420e98204cbb587` | `66c05cc7d786bb67d0a4c9e9bd6055a14698659217c6fbecefdbd2626942e2b1` |

### Regression and CI-equivalent verification after the ninth review

The targeted runtime regression suite passed all 253 tests in 35.784 s (log SHA-256 `3884bc2b437c6f9e199cd8f7186fc54a36d4affeebaa23fbbed5663e769bb482`). The complete local CI-equivalent site job verified the pinned build recipe, built the isolated `linux/amd64` image `sha256:17ca21636ab7e86eae29e9c5dfe0067edab3695efc431a0ab8e310e8f29e97cf`, and ran `just build check reproducibility` with networking disabled. All 326 Python tests passed (91.374 s), site validation passed for all 15 materials in both languages, and all five reproducibility comparisons passed across the complete 173-path inventory.

| Reproducibility check | Expected differences | Removed | Added |
| --- | ---: | ---: | ---: |
| Independent clean build | 0 | 0 | 0 |
| CSS change | 51 | 1 | 1 |
| Single material change | 10 | 0 | 0 |
| Base path override | 51 | 0 | 0 |
| Independent preview build | 0 | 0 | 0 |

All five generated navigation, analytics and redirect JavaScript tests passed under Node.js `v25.9.0`. The complete generated site matches the authenticated [CI artifact 18260678701](https://github.com/zhunkoff/world-illustrated/actions/runs/52798177728) across all 173 relative paths and SHA-256 values. The `artifact-digest` command returned `e7340ed8272391be086854457e671d176766253e1941728a17f2b3af3a9fa384`, exactly matching the authenticated source manifest. Complete build/check/reproducibility log SHA-256 is `491a4b87aa1cb95f3cb901be61a1ef09128debbd938b46ee4f9d83252cfdb2be`, JavaScript log SHA-256 is `af8d1b1ff5df6ff4e157d845c985a584d7b30dd60b68785b204f04573ce7636f` and verified output inventory SHA-256 is `17ab7ae7f59bee7dbf80705c1206717008bbdd9ed4d6d5324d4fabbf9299e7d0`.

The separate deployment runtime job built image `sha256:7093ab897c392470c1a5da8d8db7fee5ac263700b9e026c65bfa9ac33c6101a8`, packaged the archive (SHA-256 `c69f1f2a25c61b49d8a6d9bde39bd1b5450f09fe5f81affe676a2a08f4f0e3a6`), verified and loaded it through the deployment wrapper and passed the recovery-metrics smoke test. All 140 network-isolated runtime tests passed (13.544 s, log SHA-256 `ffc433c8dad0ec5b825c89b77e50a502bbfb6d999c67cc868e5eeac25e649952`). Both real OpenSSH directory-substitution regressions passed on all three channels and the outside directory remained intact. The genuine production connection policy verified files using one, two and three channels on disposable servers configured for `MaxSessions` 1, 2 and 10 (log SHA-256 `12f97e2304aa1d3cc7157130b5d83859e011808e910a827589fb02b26cf34a28`). Reproducible commands and logs are retained in `run-all.sh`, `run-ci.sh` and `ci/`. Hosted GitHub CI on a committed integrated revision remains a delivery step.

### Repeated private staging experiment

The additional staging comparison used the same disposable OpenSSH transport at nominal 160 ms with a verified median `lstat` RTT of 172.132 ms. Both variants staged the identical 7,651 B nested HTML payload, 19,772 B commit-bound manifest and two empty probe files. Trial order alternated. Checks covered exclusive creation, read-back hashes, mode bits, atomic probe rename and full private-directory cleanup. Common channel setup and private directory creation/cleanup were outside each timed interval.

| Private staging variant | Individual times (s) | Median (s) | Median summed SFTP (s) | Median SFTP union (s) | Calls |
| --- | --- | ---: | ---: | ---: | ---: |
| Serial | 13.455, 13.494, 13.481 | 13.481 | 13.459 | 13.459 | 77 |
| Two channels | 13.330, 13.381, 13.331 | 13.331 | 24.591 | 13.324 | 77 |

All six trials passed with identical operation and traffic vectors. The median wall difference was 0.150 s (1.11%), while summed SFTP durations increased substantially during overlap. The result supports retaining serial private staging with the existing mutation and recovery boundaries. The script `staging-evaluation.py` and its raw log `optimized/staging-evaluation.log` (SHA-256 `04de0e580ddd8d02b4bd58996ef4f69e3692efcc684de9492f3ab55891294b31`) are retained with the final evidence.

## Issue #153 tenth review corrections and repeated benchmark

### Operation-lock ownership, nested absence and final directory verification

The tenth review identified three remaining gaps in benchmark validation through separate disposable OpenSSH experiments. Removing the ownership check immediately before operation-lock removal reduced the optimized nested-file operation count from 606 to 584. Omitting the fresh parent validation after a missing nested file was observed reduced the guide-delete operation count from 1,779 to 1,747. Removing the final directory inventory verification reduced the nested-file operation count from 606 to 600. The previous validator accepted these genuinely shortened measurements with their internally reconciled native and protocol counters. All three protections are performed by the unchanged production implementation.

The host now binds operation-lock removal to a completed protected read of the exact acquired owner payload, with the authenticated digest on the mutation coordinator's primary channel immediately before the guarded leaf and parent removal sequence. Earlier staged read-back and release-record checks cannot substitute for this check. For existing nested parents the verifier binds a missing-file read to the preceding exact canonical parent lookup and separate immediate-parent check, the precise NO_SUCH_FILE response, and the fresh parent LSTAT and REALPATH after the response. The absence check completes at the end of this latter guard on the same channel, within the required verification or mutation boundary. A standalone destination LSTAT is insufficient. Genuine missing ancestors still establish absence through the directory walk. The only historical exception is the exact pre-optimization `deploy_site.py` SHA-256 `c7f71ac13f03ecf9f32719b03e582a4d2afaaf2ac53b4f724f1cbd26d7c6f31f`, verified to equal the main source at the authenticated base. That version predates the new post-absence guard and is retained for an equivalent baseline comparison. All other source variants use the stricter rule independently of the reported operation counts.

The verifier also requires a complete protected file checksum/absence set in the final SFTP pass after public HTTPS verification. It separately checks the recovery plan's directory inventory on the primary channel after every affected file, manifest and active stylesheet check has completed, including peer reads. Directory lookups made before or during these file reads cannot substitute for the final directory verification. Expected directory state is derived from the verified original inventory and the completed publication or isolated rollback. Earlier lifecycle, chronological state, packet reconciliation and file guard checks remain in force.

Three new regression methods exercise missing ownership checks in prepare and publish, missing post-absence parent guards during guide addition and deletion, and omitted or prematurely placed final directory verification. Synthetic positive reports now contain the actual protected lock read, nested missing-file parent guards and final directory checks. All 200 previously completed observations passed the strengthened wire validation in read-only preflight. The three real shortened measurements from the tenth review were rejected by the revised validator. Eight fresh isolated OpenSSH omitted-verification variants were rejected, covering the five previous omissions and the three new omissions above. The new messages were `Missing fresh SFTP operation-lock ownership verification before removal`, `Missing fresh SFTP parent guard after nested file absence` and `Missing final post-apply SFTP directory verification`. The deliberately modified variants, exact commands and incomplete result records are retained separately in `build/issue-153-review-closure-boundaries/review-regressions/` and are excluded from the measurement matrix.

### Authenticated fixture and independent results

The verified base is `e821b7dfe16f608bc700211cba6e68de33dd235c`, including Issues #111 and #112, using authenticated [CI run 52798177728](https://github.com/zhunkoff/world-illustrated/actions/runs/52798177728) and artifact 18260678701. The 173-file authenticated source contains 27,221,540 B. Its ZIP SHA-256 is `3f25263c2d3143b734475df79a7eba8d208b34772aaa2920e6deaf453e54f0c2` and its release-manifest SHA-256 is `e7340ed8272391be086854457e671d176766253e1941728a17f2b3af3a9fa384`. Current artifact and workflow metadata returned the same identities before the run. The three deployment variant source hashes and fixture payloads are unchanged. The updated validator and the pinned Docker image are common to all variants.

The locked benchmarking image is `sha256:69c8bb2a751d8b36d636c9ee444f4c2c14f051571f8dbe3b0120864611bb0bf4`, with Python 3.13.5, Paramiko 3.5.1, OpenSSH 10.0p2 Debian-7+deb13u4 and Linux 6.12.54-linuxkit on x86_64 with 12 logical CPUs visible to the container. The sequential measurement run began at 17:11:35 UTC on 31 December 2026 and finished at 19:32:14 UTC. All profiles finished on the first attempt.

All 200 completed observations passed strengthened host verification, comprising 94 matched baseline/optimized pairs, two directory-only observations and ten smoke observations. The independent revalidation checked 17 result files and 200 recovery ZIPs totaling 175,397,486 B. Each matched pair has identical affected and canonical file checksums, final release audits, manifest identities, recovery inventories and publication/rollback content and control transfers.

The independent `verify-closure-boundaries.py` pass enumerated 407 fresh ownership checks immediately before operation-lock removal, 64 post-absence parent guards in the first/final verification passes of the optimized sources, and 1,121 separate directory checks in the 200 completed final verification spans. The prior `verify-live-boundaries.py` enumeration confirmed 207 publish/restore transaction-marker checks, 1,551 fresh live path checks (1,450 checksum checks and 101 absence checks), 194 reused active stylesheet checks and 13 new active stylesheet read-backs. The existing independent replay confirmed 17,456 fresh directory guards before opens, 14,808 read closes and read checksums, 39,201 file LSTAT responses, 56 expected live deletions and 31 commands mutating section listings. All 3,366 metadata mutations succeeded, including 207 exact atomic-overwrite probes. All 5,658 failed metadata responses were NO_SUCH_FILE, including 112 precise timestamped absence observations. The 291,634 client calls and 516,429 native protocol request/response pairs contain 242,251 read/write requests and 1,960,832,329 payload bytes. All 142,876 shaped packet intervals passed RTT and rate checks (minimum margins 0.906 ms and 6.906 ms), and all 675,667 overlapping transfer windows passed shared-rate checks (minimum margin 16.956 ms). All 37 earlier negative-evidence experiments and eight fresh OpenSSH omitted-verification regressions were rejected.

### Corrected high-delay repeat and single-file results

| Profile | Path | Baseline individual times (s) | Directory-only individual times (s) | Final individual times (s) | Baseline median (s) | Final median (s) | Change (%) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| wan-110ms | repeat | 66.370, 66.881 | — | 67.281, 67.535 | 66.626 | 67.408 | +1.2% |
| wan-110ms | single-file | 80.046, 79.984 | — | 74.704, 75.190 | 80.015 | 74.947 | -6.3% |
| wan-110ms | single-nested-file | 90.037, 89.962 | — | 79.245, 79.639 | 90.000 | 79.442 | -11.7% |
| wan-160ms | repeat | 95.261, 95.419 | — | 95.814, 96.094 | 95.340 | 95.954 | +0.6% |
| wan-160ms | single-file | 113.842, 113.756 | — | 106.197, 106.407 | 113.799 | 106.302 | -6.6% |
| wan-160ms | single-nested-file | 124.938, 124.176 | 120.342, 120.400 | 112.343, 112.677 | 124.557 | 112.510 | -9.7% |
| wan-180ms | repeat | 106.183, 105.958 | — | 107.175, 106.893 | 106.070 | 107.034 | +0.9% |
| wan-180ms | single-file | 127.227, 127.313 | — | 118.736, 118.872 | 127.270 | 118.804 | -6.7% |
| wan-180ms | single-nested-file | 142.497, 142.738 | — | 125.464, 125.304 | 142.618 | 125.384 | -12.1% |

### Calibration and setup

| Profile | Variant | Calibration | Median lstat (ms) | Min–max (ms) | 1 MiB upload (s / Mbit/s) | 1 MiB download (s / Mbit/s) |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| loopback | baseline | before | 0.179 | 0.157–0.503 | 0.974 / 8.609 | 0.270 / 31.063 |
| loopback | baseline | after | 0.314 | 0.229–0.437 | 0.976 / 8.598 | 0.258 / 32.509 |
| loopback | optimized | before | 0.190 | 0.170–0.213 | 0.979 / 8.572 | 0.270 / 31.056 |
| loopback | optimized | after | 0.180 | 0.158–0.216 | 0.963 / 8.713 | 0.259 / 32.356 |
| wan-6ms | baseline | before | 10.396 | 8.473–12.400 | 1.831 / 4.582 | 1.854 / 4.525 |
| wan-6ms | baseline | after | 10.029 | 8.457–10.959 | 1.736 / 4.833 | 1.733 / 4.841 |
| wan-6ms | optimized | before | 11.040 | 9.000–12.955 | 1.861 / 4.508 | 1.936 / 4.334 |
| wan-6ms | optimized | after | 10.744 | 9.962–12.580 | 1.836 / 4.568 | 1.913 / 4.384 |
| wan-6ms-scale | baseline | before | 9.928 | 7.941–11.185 | 1.725 / 4.864 | 1.758 / 4.772 |
| wan-6ms-scale | baseline | after | 11.011 | 9.307–13.055 | 1.830 / 4.585 | 1.946 / 4.311 |
| wan-6ms-scale | optimized | before | 10.460 | 8.738–12.590 | 1.852 / 4.529 | 1.928 / 4.351 |
| wan-6ms-scale | optimized | after | 10.313 | 8.509–12.274 | 1.838 / 4.563 | 1.933 / 4.340 |
| wan-20ms | baseline | before | 29.154 | 23.962–35.519 | 3.274 / 2.562 | 4.615 / 1.818 |
| wan-20ms | baseline | after | 28.080 | 23.319–30.626 | 3.220 / 2.605 | 4.463 / 1.879 |
| wan-20ms | optimized | before | 27.205 | 24.102–31.537 | 3.259 / 2.574 | 4.574 / 1.834 |
| wan-20ms | optimized | after | 27.503 | 23.779–32.959 | 3.275 / 2.562 | 4.511 / 1.860 |
| wan-110ms | baseline | before | 123.515 | 116.395–127.663 | 9.186 / 0.913 | 16.552 / 0.507 |
| wan-110ms | baseline | after | 125.099 | 115.436–131.426 | 9.225 / 0.909 | 17.016 / 0.493 |
| wan-110ms | optimized | before | 123.902 | 116.391–130.598 | 9.186 / 0.913 | 16.967 / 0.494 |
| wan-110ms | optimized | after | 123.558 | 120.422–132.223 | 9.254 / 0.907 | 16.945 / 0.495 |
| wan-160ms | baseline | before | 174.554 | 166.707–179.281 | 12.506 / 0.671 | 24.125 / 0.348 |
| wan-160ms | baseline | after | 170.304 | 166.005–174.010 | 12.175 / 0.689 | 23.303 / 0.360 |
| wan-160ms | directory-only | before | 173.797 | 166.118–182.980 | 12.546 / 0.669 | 23.961 / 0.350 |
| wan-160ms | directory-only | after | 175.943 | 172.541–182.436 | 12.536 / 0.669 | 24.082 / 0.348 |
| wan-160ms | optimized | before | 178.743 | 167.710–183.473 | 12.556 / 0.668 | 23.991 / 0.350 |
| wan-160ms | optimized | after | 178.095 | 173.477–182.743 | 12.575 / 0.667 | 23.945 / 0.350 |
| wan-180ms | baseline | before | 190.687 | 186.829–193.919 | 13.526 / 0.620 | 26.437 / 0.317 |
| wan-180ms | baseline | after | 198.101 | 188.886–202.573 | 13.981 / 0.600 | 26.952 / 0.311 |
| wan-180ms | optimized | before | 194.630 | 188.555–202.275 | 14.108 / 0.595 | 26.792 / 0.313 |
| wan-180ms | optimized | after | 198.327 | 183.961–201.589 | 13.944 / 0.602 | 26.665 / 0.315 |

The nested-file phase counts below include both commands. Each cell gives total client calls (lstat/normalize), median summed SFTP seconds and median elapsed SFTP seconds. Phase medians are calculated independently across individual samples.

| Profile | Phase | Baseline calls / sum / elapsed | Directory-only calls / sum / elapsed | Final calls / sum / elapsed |
| --- | --- | ---: | ---: | ---: |
| wan-110ms | other | 54 (23/17) / 6.963 / 6.963 | — | 60 (25/21) / 7.661 / 7.661 |
| wan-110ms | preparation_backup | 140 (67/47) / 18.551 / 18.551 | — | 125 (56/43) / 22.138 / 15.101 |
| wan-110ms | staging_publish | 304 (140/95) / 40.211 / 40.211 | — | 289 (129/91) / 43.465 / 36.537 |
| wan-110ms | verification | 96 (45/33) / 13.471 / 13.471 | — | 84 (36/30) / 22.543 / 8.453 |
| wan-110ms | finalization | 48 (24/14) / 6.416 / 6.416 | — | 48 (24/14) / 6.517 / 6.517 |
| wan-160ms | other | 54 (23/17) / 9.715 / 9.715 | 54 (23/17) / 9.986 / 9.986 | 60 (25/21) / 11.029 / 11.029 |
| wan-160ms | preparation_backup | 140 (67/47) / 26.044 / 26.044 | 125 (56/43) / 24.004 / 24.004 | 125 (56/43) / 31.466 / 21.405 |
| wan-160ms | staging_publish | 304 (140/95) / 55.410 / 55.410 | 289 (129/91) / 54.253 / 54.253 | 289 (129/91) / 61.960 / 52.014 |
| wan-160ms | verification | 96 (45/33) / 18.535 / 18.535 | 84 (36/30) / 16.941 / 16.941 | 84 (36/30) / 31.622 / 11.898 |
| wan-160ms | finalization | 48 (24/14) / 8.988 / 8.988 | 48 (24/14) / 9.300 / 9.300 | 48 (24/14) / 9.279 / 9.279 |
| wan-180ms | other | 54 (23/17) / 11.130 / 11.130 | — | 60 (25/21) / 12.288 / 12.288 |
| wan-180ms | preparation_backup | 140 (67/47) / 29.725 / 29.725 | — | 125 (56/43) / 35.105 / 23.970 |
| wan-180ms | staging_publish | 304 (140/95) / 63.624 / 63.624 | — | 289 (129/91) / 68.810 / 57.915 |
| wan-180ms | verification | 96 (45/33) / 21.346 / 21.346 | — | 84 (36/30) / 35.236 / 13.282 |
| wan-180ms | finalization | 48 (24/14) / 10.364 / 10.364 | — | 48 (24/14) / 10.308 / 10.308 |

Median exclusive phase wall times for the nested-file workload (seconds). Other includes work outside the explicit phases of each command, including SSH setup; the separately timed local handoff is listed below.

| Profile | Phase | Baseline | Directory-only | Final |
| --- | --- | ---: | ---: | ---: |
| wan-110ms | other | 9.785 | — | 11.276 |
| wan-110ms | preparation_backup | 18.845 | — | 15.391 |
| wan-110ms | staging_publish | 40.342 | — | 36.663 |
| wan-110ms | verification | 14.558 | — | 9.538 |
| wan-110ms | finalization | 6.467 | — | 6.572 |
| wan-160ms | other | 13.565 | 13.906 | 15.982 |
| wan-160ms | preparation_backup | 26.366 | 24.299 | 21.688 |
| wan-160ms | staging_publish | 55.559 | 54.389 | 52.145 |
| wan-160ms | verification | 20.016 | 18.420 | 13.360 |
| wan-160ms | finalization | 9.046 | 9.352 | 9.333 |
| wan-180ms | other | 15.410 | — | 17.804 |
| wan-180ms | preparation_backup | 30.024 | — | 24.258 |
| wan-180ms | staging_publish | 63.757 | — | 58.044 |
| wan-180ms | verification | 23.007 | — | 14.911 |
| wan-180ms | finalization | 10.417 | — | 10.364 |

Per-phase operation counts for the 160 ms nested scenario are shown as baseline → directory-only → final. The two samples in each variant have the same counts.

| Operation | Other | Preparation and backup | Staging and publication | Verification | Finalization |
| --- | ---: | ---: | ---: | ---: | ---: |
| `chmod` | 1 → 1 → 1 | 1 → 1 → 1 | 5 → 5 → 5 | 0 → 0 → 0 | 0 → 0 → 0 |
| `close` | 4 → 4 → 4 | 8 → 8 → 8 | 19 → 19 → 19 | 6 → 6 → 6 | 3 → 3 → 3 |
| `lstat` | 23 → 23 → 25 | 67 → 56 → 56 | 140 → 129 → 129 | 45 → 36 → 36 | 24 → 24 → 24 |
| `mkdir` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `normalize` | 17 → 17 → 21 | 47 → 43 → 43 | 95 → 91 → 91 | 33 → 30 → 30 | 14 → 14 → 14 |
| `open` | 4 → 4 → 4 | 8 → 8 → 8 | 19 → 19 → 19 | 6 → 6 → 6 | 3 → 3 → 3 |
| `posix_rename` | 0 → 0 → 0 | 0 → 0 → 0 | 3 → 3 → 3 | 0 → 0 → 0 | 0 → 0 → 0 |
| `read` | 3 → 3 → 3 | 7 → 7 → 7 | 14 → 14 → 14 | 6 → 6 → 6 | 3 → 3 → 3 |
| `remove` | 1 → 1 → 1 | 1 → 1 → 1 | 1 → 1 → 1 | 0 → 0 → 0 | 1 → 1 → 1 |
| `rename` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `rmdir` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `write` | 1 → 1 → 1 | 1 → 1 → 1 | 5 → 5 → 5 | 0 → 0 → 0 | 0 → 0 → 0 |

| Profile | Variant | SSH connections (count / median s) | SFTP session opens (count / median s) | Local artifact handoff, median s | Public HTTP union, median s |
| --- | --- | ---: | ---: | ---: | ---: |
| wan-110ms | baseline | 2 / 2.017 | 2 / 0.764 | 0.003 | 0.981 |
| wan-110ms | optimized | 2 / 2.065 | 4 / 1.509 | 0.003 | 0.992 |
| wan-160ms | baseline | 2 / 2.750 | 2 / 1.056 | 0.004 | 1.356 |
| wan-160ms | directory-only | 2 / 2.790 | 2 / 1.086 | 0.005 | 1.375 |
| wan-160ms | optimized | 2 / 2.770 | 4 / 2.139 | 0.003 | 1.371 |
| wan-180ms | baseline | 2 / 3.030 | 2 / 1.208 | 0.004 | 1.547 |
| wan-180ms | optimized | 2 / 3.104 | 4 / 2.369 | 0.003 | 1.538 |

Repeat, nested and root operation counts and transferred bytes in the WAN scenarios (15 materials). The per-variant observations agree across the two profiles and both repetitions.

| Variant | Path | Total | lstat | normalize | open/close | read/write | mkdir/rmdir | chmod | posix_rename/rename/remove | Content up/down (B) | Control up/down (B) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| baseline | repeat | 463 | 214 | 138 | 32/32 | 26/6 | 1/1 | 6 | 2/1/4 | 0 / 42,690 | 20,133 / 198,900 |
| baseline | single-file | 562 | 259 | 166 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 89 / 43,261 | 20,133 / 198,900 |
| baseline | single-nested-file | 642 | 299 | 206 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 7,651 / 94,263 | 20,133 / 198,900 |
| directory-only | single-nested-file | 600 | 268 | 195 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 7,651 / 94,263 | 20,133 / 198,900 |
| optimized | repeat | 464 | 211 | 142 | 32/32 | 26/6 | 1/1 | 6 | 2/1/4 | 0 / 42,690 | 20,133 / 198,900 |
| optimized | single-file | 563 | 256 | 170 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 89 / 43,261 | 20,133 / 198,900 |
| optimized | single-nested-file | 606 | 270 | 199 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 7,651 / 94,263 | 20,133 / 198,900 |

### Repeated matched scenario matrix and scaling

The entries list every individual measured active interval. The operation and content-transfer counts are invariant within each set of repetitions. Recovery integrity is verified separately in the interrupted scenario.

| Profile | Materials | Scenario | Baseline times (s) | Final times (s) | Median change | Baseline → final calls | Content up/down (B), baseline → final |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| loopback | 15 | repeat | 0.727, 0.708, 0.708 | 0.723, 0.705, 0.722 | +2.0% | 463 → 464 | 0 / 42,690 (both) |
| loopback | 15 | single-file | 0.736, 0.748, 0.730 | 0.690, 0.684, 0.687 | -6.7% | 562 → 563 | 89 / 43,261 (both) |
| loopback | 15 | single-nested-file | 0.747, 0.736, 0.749 | 0.750, 0.748, 0.755 | +0.4% | 642 → 606 | 7,651 / 94,263 (both) |
| loopback | 15 | guide-update | 4.664, 4.639, 4.636 | 4.429, 4.459, 4.424 | -4.5% | 1655 → 1456 | 1,327,490 / 9,334,224 (both) |
| loopback | 15 | interrupted | 3.411, 3.407, 3.357 | 3.208, 3.209, 3.246 | -5.8% | 1014 → 915 | 1,327,490 / 5,429,975 (both) |
| loopback | 15 | guide-update-large | 18.487, 18.554, 19.596 | 17.662, 17.896, 17.577 | -4.8% | 1655 → 1456 | 5,960,817 / 41,767,513 (both) |
| loopback | 15 | guide-add | 3.354, 3.324, 3.413 | 3.213, 3.259, 3.254 | -3.0% | 2064 → 1899 | 1,367,258 / 4,299,016 (both) |
| loopback | 16 | guide-delete | 2.567, 2.592, 2.566 | 2.588, 3.543, 3.562 | +38.0% | 2094 → 1779 | 38,638 / 5,627,636 (both) |
| loopback | 15 | css | 3.517, 3.539, 4.584 | 2.898, 2.957, 3.946 | -16.4% | 9314 → 7284 | 475,821 / 3,356,277 (both) |
| loopback | 100 | repeat | 1.914, 1.973, 1.971 | 1.948, 1.950, 2.034 | -1.1% | 463 → 464 | 0 / 42,690 (both) |
| loopback | 100 | single-file | 1.961, 1.934, 1.960 | 1.939, 1.940, 1.907 | -1.1% | 562 → 563 | 89 / 43,261 (both) |
| loopback | 100 | single-nested-file | 1.975, 1.983, 1.977 | 1.963, 1.958, 1.979 | -0.7% | 642 → 606 | 7,651 / 94,263 (both) |
| loopback | 100 | guide-update | 6.075, 5.905, 5.975 | 5.847, 5.720, 5.823 | -2.5% | 1655 → 1456 | 1,327,490 / 9,334,224 (both) |
| loopback | 100 | guide-update-large | 19.714, 19.739, 19.854 | 19.194, 19.347, 19.165 | -2.8% | 1655 → 1456 | 5,960,817 / 41,767,513 (both) |
| loopback | 1000 | repeat | 16.445, 16.238, 16.077 | 16.212, 16.076, 16.187 | -0.3% | 463 → 464 | 0 / 42,690 (both) |
| loopback | 1000 | single-file | 18.178, 18.136, 18.178 | 20.065, 18.975, 18.317 | +4.4% | 562 → 563 | 89 / 43,261 (both) |
| loopback | 1000 | single-nested-file | 17.887, 18.685, 18.766 | 18.814, 18.801, 20.169 | +0.7% | 642 → 606 | 7,651 / 94,263 (both) |
| loopback | 1000 | guide-update | 22.419, 22.212, 22.889 | 22.694, 22.339, 22.516 | +0.4% | 1655 → 1456 | 1,327,490 / 9,334,224 (both) |
| loopback | 1000 | guide-update-large | 37.160, 36.616, 36.274 | 34.616, 36.718, 35.160 | -4.0% | 1655 → 1456 | 5,960,817 / 41,767,513 (both) |
| wan-6ms | 15 | repeat | 6.907, 6.845 | 6.928, 6.966 | +1.0% | 463 → 464 | 0 / 42,690 (both) |
| wan-6ms | 15 | single-file | 8.118, 8.296 | 7.656, 7.301 | -8.9% | 562 → 563 | 89 / 43,261 (both) |
| wan-6ms | 15 | single-nested-file | 9.113, 9.195 | 8.145, 7.846 | -12.7% | 642 → 606 | 7,651 / 94,263 (both) |
| wan-6ms | 15 | guide-update | 40.595, 40.666 | 33.097, 32.795 | -18.9% | 1655 → 1456 | 1,327,490 / 9,334,224 (both) |
| wan-6ms | 15 | guide-update-large | 109.682, 109.488 | 95.155, 96.580 | -12.5% | 1655 → 1456 | 5,960,817 / 41,767,513 (both) |
| wan-6ms | 15 | guide-add | 35.865, 36.118 | 30.670, 30.388 | -15.2% | 2064 → 1899 | 1,367,258 / 4,299,016 (both) |
| wan-6ms | 15 | css | 110.015, 105.941 | 79.471, 79.081 | -26.6% | 9314 → 7284 | 475,821 / 3,356,277 (both) |
| wan-6ms-scale | 100 | single-file | 9.910 | 9.980 | +0.7% | 562 → 563 | 89 / 43,261 (both) |
| wan-6ms-scale | 100 | single-nested-file | 10.631 | 10.371 | -2.5% | 642 → 606 | 7,651 / 94,263 (both) |
| wan-6ms-scale | 1000 | single-file | 36.872 | 37.624 | +2.0% | 562 → 563 | 89 / 43,261 (both) |
| wan-6ms-scale | 1000 | single-nested-file | 43.664 | 39.786 | -8.9% | 642 → 606 | 7,651 / 94,263 (both) |
| wan-20ms | 15 | css | 291.410 | 197.051 | -32.4% | 9314 → 7284 | 475,821 / 3,356,277 (both) |

| Materials | Scenario | Baseline → final control upload (B) | Baseline → final control download (B) | Manifest before/after (B) |
| ---: | --- | ---: | ---: | ---: |
| 15 | repeat | 20,133 → 20,133 | 198,900 → 198,900 | 19,772/19,772 |
| 15 | single-file | 20,133 → 20,133 | 198,900 → 198,900 | 19,772/19,772 |
| 15 | single-nested-file | 20,133 → 20,133 | 198,900 → 198,900 | 19,772/19,772 |
| 100 | repeat | 96,463 → 96,463 | 962,200 → 962,200 | 96,102/96,102 |
| 100 | single-file | 96,463 → 96,463 | 962,200 → 962,200 | 96,102/96,102 |
| 100 | single-nested-file | 96,463 → 96,463 | 962,200 → 962,200 | 96,102/96,102 |
| 1000 | repeat | 904,663 → 904,663 | 9,044,200 → 9,044,200 | 904,302/904,302 |
| 1000 | single-file | 904,663 → 904,663 | 9,044,200 → 9,044,200 | 904,302/904,302 |
| 1000 | single-nested-file | 904,663 → 904,663 | 9,044,200 → 9,044,200 | 904,302/904,302 |

| Interrupted rollback (15 materials) | Baseline individual times (s) | Final individual times (s) | Baseline → final calls |
| --- | ---: | ---: | ---: |
| loopback | 3.921, 3.952, 3.957 | 3.976, 3.945, 3.926 | 1400 → 1240 |

### Interpretation and production limitations

The 15-material nested-file baseline requires 642 SFTP operations, the directory-only variant requires 600 and the optimized implementation requires 606. The corresponding baseline and optimized root-file counts are 562 and 563, and repeat counts are 463 and 464. Both variants retain identical content and control transfer vectors in all matched workloads. The 15-, 100- and 1,000-material small-delta observations retain collection-independent content transfers and client operation counts, with larger manifest/control metadata at greater collection sizes. The strengthened validation runs outside the measured commands and leaves the measured deployment implementation and authenticated fixture bytes unchanged.

Nested-file medians improved from 90.000 to 79.442 s at nominal 110 ms (11.7%), from 124.557 to 112.510 s at 160 ms (9.7%), and from 142.618 to 125.384 s at 180 ms (12.1%). The directory-only 160 ms median was 120.371 s. Repeat publication medians increased by 1.2%, 0.6% and 0.9% respectively, while root-file medians improved by 6.3%, 6.6% and 6.7%. The 160 ms optimized nested observations meet the 120 s budget, with actual median LSTAT calibration of 178.095–178.743 ms. Both nominal 180 ms optimized nested-file observations (125.464 and 125.304 s) exceed the budget by 5.464 and 5.304 s, with actual median LSTAT calibration of 194.630–198.327 ms. The maximum measured optimized times at the current collection size were 107.175 s for repeat, 118.872 s for root single-file, 33.097 s for guide update, 96.580 s for large-guide update, 30.670 s for guide addition and 197.051 s for CSS. Nominal 20 ms CSS improved from 291.410 to 197.051 s (32.4%) and 9,314 → 7,284 operations. The 100- and 1,000-material nominal 6 ms root-file observations increased by 0.7% and 2.0%, while the nested-file observations improved by 2.5% and 8.9%. Loopback results include increases in the 15-material repeat (+2.0%), 1,000-material root (+4.4%) and 1,000-material nested (+0.7%) medians. Sampling variability and actual calibration differences limit the precision of small changes. Individual times, operation counts, traffic and calibration are retained above.

The three new validation defects are corrected and the complete revised validation suite passes. Representative protected production measurements, including a real nested-file change and a repeat publication with exact active-job timing, artifact identities and independent public integrity audit, are still required for the outstanding production criteria. Previously observed production timing remains applicable as context. Issues #153, #149 and #120 remain open. No production deployment was initiated for these corrections.

### Retained evidence and reproduction

The source snapshots, full result files, commands, ordinary and negative verification logs, and exact recovery archives are retained in `build/issue-153-review-closure-boundaries`. The common launcher SHA-256 is `bfc6e488346e28b0039b98878393ba0deb08f7f9f07563722f4216af5169a127`; the new common benchmark hash and unchanged deployment variant hashes are recorded below. Report table SHA-256 is `750e764c79bcf6a9a9c6e1a17fbcb107733a8e306df41fe429eb9c14d4a1e08a`, result manifest SHA-256 is `4fdaf1c04e838226b1f0aeafd1e7320eed0e55458498ae54473ba35e4e315dbd`, independent revalidation log SHA-256 is `8ebede44f66f70a98a087529e59add33fb6146cadfe9c16c27cd6ead0b639705`, negative-evidence log SHA-256 is `2403d9d18817a2125c1350453deb3bf71120e7f90bf412d46882896ac4908f0c`, live-boundary enumeration log SHA-256 is `d9cd673c0e6272763fe95269447bd396296c0b2eecb8df9eab765873975e746a`, closure-boundary enumeration log SHA-256 is `84d7c2f71996576f8ff4a4fd81ae464d76178cf16ba76640723a13d36608f306`, previous-matrix read-only preflight log SHA-256 is `9e43c48ba6113c9d0c1434a318adad87fd0a55d376cdfba293e68beec71855c5` and the real omitted-verification regression log SHA-256 is `86341e8989e4da2878a3de925ddf43cd183366f52693501792f454c35d52b4a4`. To reproduce the complete measurement sequence, retain a fresh result directory, the authenticated inputs and matching source snapshots and use `run-all.sh` and `run-matrix.sh`. The separate boundary enumerations use `verify-live-boundaries.py` and `verify-closure-boundaries.py`. Keep each complete JSON report and all its adjacent run-specific recovery ZIPs.

| Result | Samples | Host verification | SHA-256 | Recovery ZIP bytes | ZIP inventory SHA-256 |
| --- | ---: | --- | --- | ---: | --- |
| `baseline/loopback.json` | 57 | complete | `3a9d502c0e8ea814ae251cdaba20e74667128bc95de9005f65effd80a43d9409` | 72,571,733 | `53df9642410ce6ec03ef794ccc57d6734bf57563cca5004b3837ca3ea19ee2ac` |
| `baseline/wan-6ms.json` | 14 | complete | `095ebff2bd710dc5fb154d0ee4167d825c558800a7403be01502e0c14d3077d6` | 10,445,452 | `3169078aaceff6afa4c0170fa531a64c2acadfdfc96e397ffb837eff14eae11b` |
| `baseline/wan-6ms-scale.json` | 4 | complete | `d92cf0841fa40fc5d24cf54a9b2e7cc3702cbb8d99383b7d2c67fe1233d26683` | 3,163,668 | `dd90f5c1534e9531b6383feefff57f2556c6da8fa78911025330716bc09a3621` |
| `baseline/wan-20ms.json` | 1 | complete | `a6309868e1cb3235edafb8ee66de9a8132a19e54127fcd39c3b62ef2a06368ed` | 180,848 | `715896efe31957d7e86e7b8d7641361dbefcb0ae8e83ea844fc1333186d4d86d` |
| `baseline/wan-110ms.json` | 6 | complete | `4c7398c898c853f37813b91be823d94503eeab8983a51fa47523cdd667c95276` | 155,320 | `f4b812e94285b7c4fe0210b9b1f4665be5fbc8fcda54f198a19c6c30bc251a2d` |
| `baseline/wan-160ms.json` | 6 | complete | `6873bc2fe4964fcfecb1deb653d62eaea33f1afe13b77e7a502acbac96c7c6ae` | 155,320 | `271533e30eb4a511c074194b716e441a231ad7967f937e3d8e25ca82763f837d` |
| `baseline/wan-180ms.json` | 6 | complete | `d259e9b1f7bb70da25d36993a1935eebab9a451e12b49e37d84bef05ada1b71a` | 155,320 | `25c1048b8bc19d157dcc86dd26390ab3517b12d627b8f34341932b26165d3bbc` |
| `optimized/loopback.json` | 57 | complete | `32c4d4d49a9046e22ffa299c83661e223f0daab9e9348aa147922ec2e5ace925` | 72,571,733 | `1f1dc5e5ecff9de34051ccdfec2336beb3396bc5cb3bda8f426b36c3f9f51943` |
| `optimized/wan-6ms.json` | 14 | complete | `c88d579a32626a95f202a49179bc797bcfb99ae821294d93c26b1877ab132a05` | 10,445,452 | `4e75a9e99e7dd5a83ad237a2f5258d0d13d7d70495413456affe9f4bf5dd85ab` |
| `optimized/wan-6ms-scale.json` | 4 | complete | `dadb7eb7daff7bc9ca8882873ac8a48edddf566719593d1fc29b80bf9e1ece94` | 3,163,668 | `035da796cc75581c0daf7cf49badd818dd300f84b9e054b01a012455c250af8b` |
| `optimized/wan-20ms.json` | 1 | complete | `f7b875f6460e584a20e43ad4cc20cfae1811a719739014a4b71cd4214811be18` | 180,848 | `6a25b4aa70cb997ba6490199f7d1f581570ef62d04c8b360934c4ae196e5f797` |
| `optimized/wan-110ms.json` | 6 | complete | `6a32b2675ec5374c3570129f59971920d3ec6e1d3a441b7e19e57e9069a24e99` | 155,320 | `4ea53bd47f8697cd6c7e5866c9545279e9d1328a58df97ab846597e0375193fa` |
| `optimized/wan-160ms.json` | 6 | complete | `a9ce529e1345cd9e5474759d2b9b43ab798bf17859a184036c95617e58d351c0` | 155,320 | `374cdeb190d1ad04d515dff80cb7cf6658c8f25171d93ea3aa73147b987b1829` |
| `optimized/wan-180ms.json` | 6 | complete | `6b77939e4cc8bdefc54b65973cababf785c91a5747a91d98b0c79ccdaf55abac` | 155,320 | `ff1fc68597543f69d450763bea98eb13b73f72be266a16325878047a2ff8a5d6` |
| `directory-only/wan-160ms.json` | 2 | complete | `0c7b63feac93187c89a481737db5226628986ef202e90e8f0a4af44ab85cd0d3` | 55,060 | `0e85a6fc37d7074eaefd1e4f4e3ed7ad2ec35186b501b3e8e2f401120922f2ef` |
| `baseline/smoke.json` | 3 | complete | `b41199e3d5966bf55eac3736391198b5335072389d7318469bb002e233e60793` | 77,660 | `b7ecc5b28248e944be6f94559dc88e98779556aa67f18dff1b323da0eeef614f` |
| `optimized/smoke.json` | 7 | complete | `3879dc45d7fe9582c336e7c9fb060708a8f56c89064f18f61e725dc61f16947c` | 1,609,444 | `f92b6f1c44b96faf02d042182edfa9214c05f68a7b467674ece8011d43e28bce` |

| Source variant | `deploy_site.py` SHA-256 | `benchmark_deployment.py` SHA-256 |
| --- | --- | --- |
| baseline | `c7f71ac13f03ecf9f32719b03e582a4d2afaaf2ac53b4f724f1cbd26d7c6f31f` | `23182cdfcc697551ebd6ff1b720359ed9607d28e66cf053c2bbab0e0210dc539` |
| directory-only | `a84dd88bdb19f63cba461b93c42a03d69de157a852e57356607b086bb46d8748` | `23182cdfcc697551ebd6ff1b720359ed9607d28e66cf053c2bbab0e0210dc539` |
| optimized | `9e7ed93e3b47d0be3fbd2b70504f3702635bb72f85c95a4fa420e98204cbb587` | `23182cdfcc697551ebd6ff1b720359ed9607d28e66cf053c2bbab0e0210dc539` |

### Regression and CI-equivalent verification after the tenth review

The targeted runtime regression suite passed all 256 tests in 37.372 s (log SHA-256 `3bbff881df8d9767aef804bc96a2b0f76349f61df1153d9a37f298748f287263`). The complete local CI-equivalent site job verified the pinned build recipe, built the isolated `linux/amd64` image `sha256:9cc2d17dac0b167ffae12b5a17e06602c70fa295c373fc2aeebc61049df4507e`, and ran `just build check reproducibility` with networking disabled. All 329 Python tests passed (93.223 s), site validation passed for all 15 materials in both languages, and all five reproducibility comparisons passed across the complete 173-path inventory.

| Reproducibility check | Expected differences | Removed | Added |
| --- | ---: | ---: | ---: |
| Independent clean build | 0 | 0 | 0 |
| CSS change | 51 | 1 | 1 |
| Single material change | 10 | 0 | 0 |
| Base path override | 51 | 0 | 0 |
| Independent preview build | 0 | 0 | 0 |

All five generated navigation, analytics and redirect JavaScript tests passed under Node.js `v25.9.0`. The complete generated site matches the authenticated [CI artifact 18260678701](https://github.com/zhunkoff/world-illustrated/actions/runs/52798177728) across all 173 relative paths and SHA-256 values. The `artifact-digest` command returned `e7340ed8272391be086854457e671d176766253e1941728a17f2b3af3a9fa384`, exactly matching the authenticated source manifest. Complete build/check/reproducibility log SHA-256 is `5e92756b19c53e23e9230cdc0ac38c79f93b29042e982dd434bd874658d862b3`, JavaScript log SHA-256 is `d51549e39c29bcce3f36f520bab154002676f3e798922ba778e92f6cc0051b30` and verified output inventory SHA-256 is `17ab7ae7f59bee7dbf80705c1206717008bbdd9ed4d6d5324d4fabbf9299e7d0`.

The separate deployment runtime job built image `sha256:7093ab897c392470c1a5da8d8db7fee5ac263700b9e026c65bfa9ac33c6101a8`, packaged the archive (SHA-256 `3307793688b56c093701f400e5544b39f351991f15c12717e3fde6e2c6a07abd`), verified and loaded it through the deployment wrapper and passed the recovery-metrics smoke test. All 140 network-isolated runtime tests passed (13.370 s, log SHA-256 `ff913addd62fe1ca7aabf49b4beb7c5d9c06cfb7724591fcb942d5dc54bce0bd`). Both real OpenSSH directory-substitution regressions passed on all three channels and the outside directory remained intact. The genuine production connection policy verified files using one, two and three channels on disposable servers configured for `MaxSessions` 1, 2 and 10 (log SHA-256 `12f97e2304aa1d3cc7157130b5d83859e011808e910a827589fb02b26cf34a28`). Reproducible commands and logs are retained in `run-all.sh`, `run-ci.sh` and `ci/`. Hosted GitHub CI on a committed integrated revision remains a delivery step.

### Repeated private staging experiment

The additional staging comparison used the same disposable OpenSSH transport at nominal 160 ms with a verified median `lstat` RTT of 176.657 ms. Both variants staged the identical 7,651 B nested HTML payload, 19,772 B commit-bound manifest and two empty probe files. Trial order alternated. Checks covered exclusive creation, read-back hashes, mode bits, atomic probe rename and full private-directory cleanup. Common channel setup and private directory creation/cleanup were outside each timed interval.

| Private staging variant | Individual times (s) | Median (s) | Median summed SFTP (s) | Median SFTP union (s) | Calls |
| --- | --- | ---: | ---: | ---: | ---: |
| Serial | 13.884, 14.021, 13.970 | 13.970 | 13.950 | 13.950 | 77 |
| Two channels | 13.769, 13.905, 13.826 | 13.826 | 25.513 | 13.819 | 77 |

All six trials passed with identical operation and traffic vectors. The median wall difference was 0.144 s (1.03%), while summed SFTP durations increased substantially during overlap. The result supports retaining serial private staging with the existing mutation and recovery boundaries. The script `staging-evaluation.py` and its raw log `optimized/staging-evaluation.log` (SHA-256 `6cc4e688f73383cc8149ba2e77284a4f24977e74a04847729e4a1d0b760220c4`) are retained with the final evidence.

## Issue #153 eleventh review corrections and repeated benchmark

### Directory lookup, mutation leaf, pending-marker and stylesheet registry verification

The eleventh review identified four gaps in benchmark validation through separate disposable OpenSSH experiments. Removing the initial canonical-path check from the existing-directory fast path reduced the optimized nested-file operation count from 606 to 586. Removing the guarded source and destination LSTAT checks before rename reduced it to 582; removing the final pending-marker checksum check reduced it to 595. Omitting both independent registry checks around stylesheet retention registry installation reduced the CSS scenario from 7,284 to 7,270 operations. The previous validator accepted these genuinely shortened measurements with their internally reconciled native and protocol counters. All four protections are performed by the unchanged production implementation.

The host now binds nested-file reads to the full existing-directory lookup (initial exact REALPATH, real directory LSTAT, repeated REALPATH) and the separate leaf and parent guards. Live nested renames and removals require the corresponding directory lookup or a newly created and verified parent. The independent pre-mutation and final directory inventories also require the full fast-path lookup for existing directories, while genuine missing directories use absence verification. The exact historical pre-optimization source SHA-256 `c7f71ac13f03ecf9f32719b03e582a4d2afaaf2ac53b4f724f1cbd26d7c6f31f` remains the only historical exception to the fast-path and post-absence checks. Rename requires two distinct guarded leaf observations immediately before the final parent checks: a successful regular-file LSTAT for its staged source and a regular-file LSTAT or NO_SUCH_FILE for its destination as determined by chronological state. The same guard rule requires a successful file LSTAT before removing a file.

A complete protected checksum read of the exact authenticated transaction marker must immediately precede the protected removal sequence, using the same evidence rule as the fresh operation-lock ownership check. For the isolated stylesheet-change fixture, the host requires an independent guarded absence observation of the initially absent retention registry after private staging and before the rename's own destination check. It requires the complete protected read-back of the installed registry immediately after its rename, with the verified staged digest, before continuing finalization. A later cleanup read cannot substitute for either boundary. Previous live mutation, chronological state, packet reconciliation, nested-absence, lock ownership and final directory inventory checks remain in force.

Four additional regression methods exercise missing initial canonical lookup, missing source and destination leaf checks (and the analogous removal check), missing final marker verification, and missing, delayed or wrong-digest registry checks. Positive synthetic reports now model the complete directory resolution and guarded leaf observations around rename, removal and marker finalization. All 200 previously completed observations passed the strengthened wire validation in read-only preflight. The four real shortened measurements from the eleventh review were rejected by the revised validator. All thirteen fresh isolated OpenSSH omitted-verification variants were rejected, covering the eight earlier omissions and the five new omissions (with the two registry boundaries tested independently). The new messages were `Missing initial SFTP canonical directory lookup`, `Missing fresh SFTP source or target file check before rename`, `Missing fresh SFTP pending marker checksum verification before removal`, `Missing fresh SFTP stylesheet registry absence verification before rename` and `Missing fresh SFTP stylesheet registry read-back after rename`. The deliberately modified variants, exact commands and incomplete result records are retained separately in `build/issue-153-review-file-mutation-guards/review-regressions/` and are excluded from the measurement matrix.

### Authenticated fixture and independent results

The verified base is `e821b7dfe16f608bc700211cba6e68de33dd235c`, including Issues #111 and #112, using authenticated [CI run 52798177728](https://github.com/zhunkoff/world-illustrated/actions/runs/52798177728) and artifact 18260678701. The 173-file authenticated source contains 27,221,540 B. Its ZIP SHA-256 is `3f25263c2d3143b734475df79a7eba8d208b34772aaa2920e6deaf453e54f0c2` and its release-manifest SHA-256 is `e7340ed8272391be086854457e671d176766253e1941728a17f2b3af3a9fa384`. Current artifact and workflow metadata returned the same identities before the run. The three deployment variant source hashes and fixture payloads are unchanged. The updated validator and the pinned Docker image are common to all variants.

The locked benchmarking image is `sha256:69c8bb2a751d8b36d636c9ee444f4c2c14f051571f8dbe3b0120864611bb0bf4`, with Python 3.13.5, Paramiko 3.5.1, OpenSSH 10.0p2 Debian-7+deb13u4 and Linux 6.12.54-linuxkit on x86_64 with 12 logical CPUs visible to the container. The sequential measurement run began at 21:24:23 UTC on 31 December 2026 and finished at 23:45:27 UTC. All profiles finished on the first attempt.

All 200 completed observations passed strengthened host verification, comprising 94 matched baseline/optimized pairs, two directory-only observations and ten smoke observations. The independent revalidation checked 17 result files and 200 recovery ZIPs totaling 175,397,486 B. Each matched pair has identical affected and canonical file checksums, final release audits, manifest identities, recovery inventories and publication/rollback content and control transfers.

The new independent `verify-file-mutation-guards.py` enumeration confirmed 4,567 existing-directory lookups before nested reads, 651 nested rename destination lookups, 32 nested removal destination lookups, 3,830 source and destination leaf checks before renames, 989 removal leaf checks, 200 final pending-marker checksum checks and 26 independent registry checks before and after 13 retention registry renames. The prior `verify-closure-boundaries.py` pass confirmed 407 fresh ownership checks immediately before operation-lock removal, 64 post-absence parent guards in first/final verification and 1,121 separate directory checks in the 200 completed final verification spans. The `verify-live-boundaries.py` enumeration confirmed 207 publish/restore transaction-marker checks, 1,551 fresh live path checks (1,450 checksum checks and 101 absence checks), 194 reused active stylesheet checks and 13 new active stylesheet read-backs. The existing independent replay confirmed 17,456 fresh directory guards before opens, 14,808 read closes and read checksums, 39,201 file LSTAT responses, 56 expected live deletions and 31 commands mutating section listings. All 3,366 metadata mutations succeeded, including 207 exact atomic-overwrite probes. All 5,658 failed metadata responses were NO_SUCH_FILE, including 112 precise timestamped absence observations. The 291,634 client calls and 516,429 native protocol request/response pairs contain 242,251 read/write requests and 1,960,832,329 payload bytes. All 142,876 shaped packet intervals passed RTT and rate checks (minimum margins 1.001 ms and 7.001 ms), and all 737,170 overlapping transfer windows passed shared-rate checks (minimum margin 15.488 ms). All 37 earlier negative-evidence experiments and 13 fresh OpenSSH omitted-verification regressions were rejected.

### Corrected high-delay repeat and single-file results

| Profile | Path | Baseline individual times (s) | Directory-only individual times (s) | Final individual times (s) | Baseline median (s) | Final median (s) | Change (%) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| wan-110ms | repeat | 66.598, 66.451 | — | 67.178, 67.191 | 66.525 | 67.185 | +1.0% |
| wan-110ms | single-file | 79.645, 79.858 | — | 74.834, 74.283 | 79.751 | 74.558 | -6.5% |
| wan-110ms | single-nested-file | 89.668, 89.434 | — | 79.292, 78.972 | 89.551 | 79.132 | -11.6% |
| wan-160ms | repeat | 95.313, 93.650 | — | 95.514, 95.840 | 94.481 | 95.677 | +1.3% |
| wan-160ms | single-file | 110.579, 110.493 | — | 106.357, 106.156 | 110.536 | 106.256 | -3.9% |
| wan-160ms | single-nested-file | 126.270, 128.191 | 120.852, 120.305 | 112.505, 112.914 | 127.230 | 112.710 | -11.4% |
| wan-180ms | repeat | 104.066, 103.102 | — | 106.962, 106.906 | 103.584 | 106.934 | +3.2% |
| wan-180ms | single-file | 123.520, 126.966 | — | 118.943, 118.886 | 125.243 | 118.914 | -5.1% |
| wan-180ms | single-nested-file | 142.780, 142.441 | — | 125.624, 125.474 | 142.611 | 125.549 | -12.0% |

### Calibration and setup

| Profile | Variant | Calibration | Median lstat (ms) | Min–max (ms) | 1 MiB upload (s / Mbit/s) | 1 MiB download (s / Mbit/s) |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| loopback | baseline | before | 0.155 | 0.143–0.543 | 0.953 / 8.798 | 0.262 / 32.043 |
| loopback | baseline | after | 0.181 | 0.152–0.411 | 0.924 / 9.081 | 0.254 / 33.049 |
| loopback | optimized | before | 0.169 | 0.161–0.199 | 0.953 / 8.807 | 0.265 / 31.654 |
| loopback | optimized | after | 0.200 | 0.106–0.339 | 0.899 / 9.335 | 0.250 / 33.610 |
| wan-6ms | baseline | before | 9.983 | 8.347–10.648 | 1.729 / 4.853 | 1.743 / 4.813 |
| wan-6ms | baseline | after | 11.242 | 8.313–12.770 | 1.820 / 4.610 | 1.957 / 4.287 |
| wan-6ms | optimized | before | 10.894 | 9.955–12.258 | 1.818 / 4.615 | 1.939 / 4.327 |
| wan-6ms | optimized | after | 10.029 | 8.528–12.532 | 1.848 / 4.539 | 1.930 / 4.347 |
| wan-6ms-scale | baseline | before | 10.564 | 9.011–12.493 | 1.817 / 4.617 | 1.895 / 4.428 |
| wan-6ms-scale | baseline | after | 10.046 | 8.711–10.782 | 1.731 / 4.847 | 1.707 / 4.914 |
| wan-6ms-scale | optimized | before | 10.432 | 8.649–12.885 | 1.803 / 4.652 | 1.951 / 4.301 |
| wan-6ms-scale | optimized | after | 10.390 | 8.512–12.404 | 1.871 / 4.484 | 1.937 / 4.330 |
| wan-20ms | baseline | before | 26.359 | 24.003–29.113 | 3.041 / 2.759 | 4.164 / 2.015 |
| wan-20ms | baseline | after | 28.018 | 23.794–30.880 | 3.243 / 2.587 | 4.556 / 1.841 |
| wan-20ms | optimized | before | 28.337 | 23.211–32.651 | 3.239 / 2.590 | 4.446 / 1.887 |
| wan-20ms | optimized | after | 27.915 | 23.494–33.000 | 3.241 / 2.588 | 4.477 / 1.874 |
| wan-110ms | baseline | before | 124.636 | 116.457–130.925 | 9.188 / 0.913 | 16.599 / 0.505 |
| wan-110ms | baseline | after | 123.288 | 116.813–128.791 | 9.254 / 0.907 | 16.937 / 0.495 |
| wan-110ms | optimized | before | 121.943 | 116.231–128.453 | 9.173 / 0.914 | 16.659 / 0.504 |
| wan-110ms | optimized | after | 119.616 | 113.840–127.633 | 9.223 / 0.909 | 16.589 / 0.506 |
| wan-160ms | baseline | before | 173.966 | 168.307–182.876 | 12.587 / 0.666 | 24.052 / 0.349 |
| wan-160ms | baseline | after | 175.114 | 165.001–183.760 | 12.638 / 0.664 | 24.255 / 0.346 |
| wan-160ms | directory-only | before | 180.432 | 170.369–183.637 | 12.582 / 0.667 | 24.073 / 0.348 |
| wan-160ms | directory-only | after | 174.757 | 167.964–182.442 | 12.606 / 0.665 | 24.007 / 0.349 |
| wan-160ms | optimized | before | 176.192 | 169.021–181.906 | 12.513 / 0.670 | 23.859 / 0.352 |
| wan-160ms | optimized | after | 175.541 | 169.452–184.083 | 12.608 / 0.665 | 24.015 / 0.349 |
| wan-180ms | baseline | before | 198.145 | 188.550–205.521 | 13.941 / 0.602 | 26.907 / 0.312 |
| wan-180ms | baseline | after | 197.852 | 185.907–203.340 | 13.895 / 0.604 | 26.899 / 0.312 |
| wan-180ms | optimized | before | 199.670 | 192.028–203.089 | 13.946 / 0.602 | 26.679 / 0.314 |
| wan-180ms | optimized | after | 198.118 | 191.854–202.522 | 14.006 / 0.599 | 26.917 / 0.312 |

The nested-file phase counts below include both commands. Each cell gives total client calls (lstat/normalize), median summed SFTP seconds and median elapsed SFTP seconds. Phase medians are calculated independently across individual samples.

| Profile | Phase | Baseline calls / sum / elapsed | Directory-only calls / sum / elapsed | Final calls / sum / elapsed |
| --- | --- | ---: | ---: | ---: |
| wan-110ms | other | 54 (23/17) / 7.008 / 7.008 | — | 60 (25/21) / 7.724 / 7.724 |
| wan-110ms | preparation_backup | 140 (67/47) / 18.649 / 18.649 | — | 125 (56/43) / 22.252 / 15.104 |
| wan-110ms | staging_publish | 304 (140/95) / 39.770 / 39.770 | — | 289 (129/91) / 43.209 / 36.198 |
| wan-110ms | verification | 96 (45/33) / 13.280 / 13.280 | — | 84 (36/30) / 22.155 / 8.340 |
| wan-110ms | finalization | 48 (24/14) / 6.407 / 6.407 | — | 48 (24/14) / 6.615 / 6.615 |
| wan-160ms | other | 54 (23/17) / 9.920 / 9.920 | 54 (23/17) / 10.001 / 10.001 | 60 (25/21) / 11.009 / 11.009 |
| wan-160ms | preparation_backup | 140 (67/47) / 26.239 / 26.239 | 125 (56/43) / 24.020 / 24.020 | 125 (56/43) / 31.429 / 21.556 |
| wan-160ms | staging_publish | 304 (140/95) / 56.767 / 56.767 | 289 (129/91) / 54.400 / 54.400 | 289 (129/91) / 61.842 / 51.915 |
| wan-160ms | verification | 96 (45/33) / 19.148 / 19.148 | 84 (36/30) / 17.017 / 17.017 | 84 (36/30) / 31.978 / 11.911 |
| wan-160ms | finalization | 48 (24/14) / 9.297 / 9.297 | 48 (24/14) / 9.231 / 9.231 | 48 (24/14) / 9.444 / 9.444 |
| wan-180ms | other | 54 (23/17) / 11.141 / 11.141 | — | 60 (25/21) / 12.376 / 12.376 |
| wan-180ms | preparation_backup | 140 (67/47) / 29.711 / 29.711 | — | 125 (56/43) / 35.010 / 24.038 |
| wan-180ms | staging_publish | 304 (140/95) / 63.650 / 63.650 | — | 289 (129/91) / 69.038 / 57.951 |
| wan-180ms | verification | 96 (45/33) / 21.301 / 21.301 | — | 84 (36/30) / 35.312 / 13.255 |
| wan-180ms | finalization | 48 (24/14) / 10.338 / 10.338 | — | 48 (24/14) / 10.343 / 10.343 |

Median exclusive phase wall times for the nested-file workload (seconds). Other includes work outside the explicit phases of each command, including SSH setup; the separately timed local handoff is listed below.

| Profile | Phase | Baseline | Directory-only | Final |
| --- | --- | ---: | ---: | ---: |
| wan-110ms | other | 9.871 | — | 11.347 |
| wan-110ms | preparation_backup | 18.944 | — | 15.386 |
| wan-110ms | staging_publish | 39.905 | — | 36.323 |
| wan-110ms | verification | 14.371 | — | 9.407 |
| wan-110ms | finalization | 6.456 | — | 6.667 |
| wan-160ms | other | 13.777 | 13.885 | 15.971 |
| wan-160ms | preparation_backup | 26.550 | 24.335 | 21.831 |
| wan-160ms | staging_publish | 56.915 | 54.547 | 52.046 |
| wan-160ms | verification | 20.630 | 18.517 | 13.364 |
| wan-160ms | finalization | 9.354 | 9.290 | 9.495 |
| wan-180ms | other | 15.452 | — | 17.865 |
| wan-180ms | preparation_backup | 30.005 | — | 24.334 |
| wan-180ms | staging_publish | 63.792 | — | 58.079 |
| wan-180ms | verification | 22.964 | — | 14.872 |
| wan-180ms | finalization | 10.394 | — | 10.396 |

Per-phase operation counts for the 160 ms nested scenario are shown as baseline → directory-only → final. The two samples in each variant have the same counts.

| Operation | Other | Preparation and backup | Staging and publication | Verification | Finalization |
| --- | ---: | ---: | ---: | ---: | ---: |
| `chmod` | 1 → 1 → 1 | 1 → 1 → 1 | 5 → 5 → 5 | 0 → 0 → 0 | 0 → 0 → 0 |
| `close` | 4 → 4 → 4 | 8 → 8 → 8 | 19 → 19 → 19 | 6 → 6 → 6 | 3 → 3 → 3 |
| `lstat` | 23 → 23 → 25 | 67 → 56 → 56 | 140 → 129 → 129 | 45 → 36 → 36 | 24 → 24 → 24 |
| `mkdir` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `normalize` | 17 → 17 → 21 | 47 → 43 → 43 | 95 → 91 → 91 | 33 → 30 → 30 | 14 → 14 → 14 |
| `open` | 4 → 4 → 4 | 8 → 8 → 8 | 19 → 19 → 19 | 6 → 6 → 6 | 3 → 3 → 3 |
| `posix_rename` | 0 → 0 → 0 | 0 → 0 → 0 | 3 → 3 → 3 | 0 → 0 → 0 | 0 → 0 → 0 |
| `read` | 3 → 3 → 3 | 7 → 7 → 7 | 14 → 14 → 14 | 6 → 6 → 6 | 3 → 3 → 3 |
| `remove` | 1 → 1 → 1 | 1 → 1 → 1 | 1 → 1 → 1 | 0 → 0 → 0 | 1 → 1 → 1 |
| `rename` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `rmdir` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `write` | 1 → 1 → 1 | 1 → 1 → 1 | 5 → 5 → 5 | 0 → 0 → 0 | 0 → 0 → 0 |

| Profile | Variant | SSH connections (count / median s) | SFTP session opens (count / median s) | Local artifact handoff, median s | Public HTTP union, median s |
| --- | --- | ---: | ---: | ---: | ---: |
| wan-110ms | baseline | 2 / 2.055 | 2 / 0.768 | 0.003 | 0.983 |
| wan-110ms | optimized | 2 / 2.095 | 4 / 1.486 | 0.003 | 0.976 |
| wan-160ms | baseline | 2 / 2.750 | 2 / 1.067 | 0.004 | 1.366 |
| wan-160ms | directory-only | 2 / 2.766 | 2 / 1.076 | 0.005 | 1.391 |
| wan-160ms | optimized | 2 / 2.780 | 4 / 2.138 | 0.003 | 1.364 |
| wan-180ms | baseline | 2 / 3.070 | 2 / 1.200 | 0.004 | 1.547 |
| wan-180ms | optimized | 2 / 3.056 | 4 / 2.390 | 0.003 | 1.529 |

Repeat, nested and root operation counts and transferred bytes in the WAN scenarios (15 materials). The per-variant observations agree across the two profiles and both repetitions.

| Variant | Path | Total | lstat | normalize | open/close | read/write | mkdir/rmdir | chmod | posix_rename/rename/remove | Content up/down (B) | Control up/down (B) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| baseline | repeat | 463 | 214 | 138 | 32/32 | 26/6 | 1/1 | 6 | 2/1/4 | 0 / 42,690 | 20,133 / 198,900 |
| baseline | single-file | 562 | 259 | 166 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 89 / 43,261 | 20,133 / 198,900 |
| baseline | single-nested-file | 642 | 299 | 206 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 7,651 / 94,263 | 20,133 / 198,900 |
| directory-only | single-nested-file | 600 | 268 | 195 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 7,651 / 94,263 | 20,133 / 198,900 |
| optimized | repeat | 464 | 211 | 142 | 32/32 | 26/6 | 1/1 | 6 | 2/1/4 | 0 / 42,690 | 20,133 / 198,900 |
| optimized | single-file | 563 | 256 | 170 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 89 / 43,261 | 20,133 / 198,900 |
| optimized | single-nested-file | 606 | 270 | 199 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 7,651 / 94,263 | 20,133 / 198,900 |

### Repeated matched scenario matrix and scaling

The entries list every individual measured active interval. The operation and content-transfer counts are invariant within each set of repetitions. Recovery integrity is verified separately in the interrupted scenario.

| Profile | Materials | Scenario | Baseline times (s) | Final times (s) | Median change | Baseline → final calls | Content up/down (B), baseline → final |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| loopback | 15 | repeat | 0.751, 0.745, 0.754 | 0.750, 0.753, 0.745 | -0.0% | 463 → 464 | 0 / 42,690 (both) |
| loopback | 15 | single-file | 0.792, 0.753, 0.767 | 0.726, 0.727, 0.721 | -5.4% | 562 → 563 | 89 / 43,261 (both) |
| loopback | 15 | single-nested-file | 0.790, 0.769, 0.785 | 0.749, 0.780, 0.773 | -1.6% | 642 → 606 | 7,651 / 94,263 (both) |
| loopback | 15 | guide-update | 4.768, 4.710, 4.667 | 4.556, 4.398, 4.496 | -4.5% | 1655 → 1456 | 1,327,490 / 9,334,224 (both) |
| loopback | 15 | interrupted | 3.434, 3.372, 3.482 | 3.250, 3.408, 3.312 | -3.6% | 1014 → 915 | 1,327,490 / 5,429,975 (both) |
| loopback | 15 | guide-update-large | 18.503, 18.819, 18.662 | 17.770, 17.550, 17.565 | -5.9% | 1655 → 1456 | 5,960,817 / 41,767,513 (both) |
| loopback | 15 | guide-add | 3.323, 3.298, 3.380 | 3.182, 3.215, 3.190 | -4.0% | 2064 → 1899 | 1,367,258 / 4,299,016 (both) |
| loopback | 16 | guide-delete | 2.582, 3.721, 3.656 | 3.623, 2.481, 3.513 | -3.9% | 2094 → 1779 | 38,638 / 5,627,636 (both) |
| loopback | 15 | css | 3.561, 3.588, 3.614 | 3.157, 2.989, 2.886 | -16.7% | 9314 → 7284 | 475,821 / 3,356,277 (both) |
| loopback | 100 | repeat | 1.945, 1.971, 1.932 | 1.941, 1.990, 2.060 | +2.3% | 463 → 464 | 0 / 42,690 (both) |
| loopback | 100 | single-file | 1.970, 1.968, 1.959 | 1.967, 1.944, 1.944 | -1.2% | 562 → 563 | 89 / 43,261 (both) |
| loopback | 100 | single-nested-file | 1.971, 1.999, 1.992 | 2.018, 2.027, 2.006 | +1.3% | 642 → 606 | 7,651 / 94,263 (both) |
| loopback | 100 | guide-update | 5.977, 5.959, 7.069 | 6.625, 5.757, 5.687 | -3.7% | 1655 → 1456 | 1,327,490 / 9,334,224 (both) |
| loopback | 100 | guide-update-large | 19.800, 19.783, 20.036 | 18.965, 18.999, 19.148 | -4.0% | 1655 → 1456 | 5,960,817 / 41,767,513 (both) |
| loopback | 1000 | repeat | 16.568, 16.553, 16.474 | 16.652, 16.542, 16.642 | +0.5% | 463 → 464 | 0 / 42,690 (both) |
| loopback | 1000 | single-file | 22.389, 19.569, 18.138 | 19.124, 18.547, 19.022 | -2.8% | 562 → 563 | 89 / 43,261 (both) |
| loopback | 1000 | single-nested-file | 17.986, 18.865, 19.277 | 18.951, 19.467, 19.572 | +3.2% | 642 → 606 | 7,651 / 94,263 (both) |
| loopback | 1000 | guide-update | 23.616, 22.469, 22.845 | 23.466, 23.600, 23.466 | +2.7% | 1655 → 1456 | 1,327,490 / 9,334,224 (both) |
| loopback | 1000 | guide-update-large | 38.728, 36.262, 37.257 | 37.099, 37.023, 37.224 | -0.4% | 1655 → 1456 | 5,960,817 / 41,767,513 (both) |
| wan-6ms | 15 | repeat | 6.320, 6.281 | 6.978, 6.898 | +10.1% | 463 → 464 | 0 / 42,690 (both) |
| wan-6ms | 15 | single-file | 7.421, 7.542 | 7.572, 7.327 | -0.4% | 562 → 563 | 89 / 43,261 (both) |
| wan-6ms | 15 | single-nested-file | 8.267, 8.268 | 8.011, 7.940 | -3.5% | 642 → 606 | 7,651 / 94,263 (both) |
| wan-6ms | 15 | guide-update | 36.586, 36.505 | 34.461, 34.618 | -5.5% | 1655 → 1456 | 1,327,490 / 9,334,224 (both) |
| wan-6ms | 15 | guide-update-large | 99.299, 108.903 | 95.995, 95.962 | -7.8% | 1655 → 1456 | 5,960,817 / 41,767,513 (both) |
| wan-6ms | 15 | guide-add | 35.944, 36.302 | 30.213, 30.669 | -15.7% | 2064 → 1899 | 1,367,258 / 4,299,016 (both) |
| wan-6ms | 15 | css | 117.307, 117.745 | 79.630, 79.489 | -32.3% | 9314 → 7284 | 475,821 / 3,356,277 (both) |
| wan-6ms-scale | 100 | single-file | 10.651 | 9.972 | -6.4% | 562 → 563 | 89 / 43,261 (both) |
| wan-6ms-scale | 100 | single-nested-file | 11.536 | 10.452 | -9.4% | 642 → 606 | 7,651 / 94,263 (both) |
| wan-6ms-scale | 1000 | single-file | 37.497 | 37.686 | +0.5% | 562 → 563 | 89 / 43,261 (both) |
| wan-6ms-scale | 1000 | single-nested-file | 39.906 | 41.391 | +3.7% | 642 → 606 | 7,651 / 94,263 (both) |
| wan-20ms | 15 | css | 276.225 | 197.882 | -28.4% | 9314 → 7284 | 475,821 / 3,356,277 (both) |

| Materials | Scenario | Baseline → final control upload (B) | Baseline → final control download (B) | Manifest before/after (B) |
| ---: | --- | ---: | ---: | ---: |
| 15 | repeat | 20,133 → 20,133 | 198,900 → 198,900 | 19,772/19,772 |
| 15 | single-file | 20,133 → 20,133 | 198,900 → 198,900 | 19,772/19,772 |
| 15 | single-nested-file | 20,133 → 20,133 | 198,900 → 198,900 | 19,772/19,772 |
| 100 | repeat | 96,463 → 96,463 | 962,200 → 962,200 | 96,102/96,102 |
| 100 | single-file | 96,463 → 96,463 | 962,200 → 962,200 | 96,102/96,102 |
| 100 | single-nested-file | 96,463 → 96,463 | 962,200 → 962,200 | 96,102/96,102 |
| 1000 | repeat | 904,663 → 904,663 | 9,044,200 → 9,044,200 | 904,302/904,302 |
| 1000 | single-file | 904,663 → 904,663 | 9,044,200 → 9,044,200 | 904,302/904,302 |
| 1000 | single-nested-file | 904,663 → 904,663 | 9,044,200 → 9,044,200 | 904,302/904,302 |

| Interrupted rollback (15 materials) | Baseline individual times (s) | Final individual times (s) | Baseline → final calls |
| --- | ---: | ---: | ---: |
| loopback | 3.962, 3.969, 4.009 | 5.069, 4.029, 3.897 | 1400 → 1240 |

### Interpretation and production limitations

The 15-material nested-file baseline requires 642 SFTP operations, the directory-only variant requires 600 and the optimized implementation requires 606. The corresponding baseline and optimized root-file counts are 562 and 563, and repeat counts are 463 and 464. Both variants retain identical content and control transfer vectors in all matched workloads. The 15-, 100- and 1,000-material small-delta observations retain collection-independent content transfers and client operation counts, with larger manifest/control metadata at greater collection sizes. The strengthened validation runs outside the measured commands and leaves the measured deployment implementation and authenticated fixture bytes unchanged.

Nested-file medians improved from 89.551 to 79.132 s at nominal 110 ms (11.6%), from 127.230 to 112.710 s at 160 ms (11.4%), and from 142.611 to 125.549 s at 180 ms (12.0%). The directory-only 160 ms median was 120.579 s. Repeat publication medians increased by 1.0%, 1.3% and 3.2% respectively, while root-file medians improved by 6.5%, 3.9% and 5.1%. The 160 ms optimized nested observations meet the 120 s budget, with actual median LSTAT calibration of 175.541–176.192 ms. Both nominal 180 ms optimized nested-file observations (125.624 and 125.474 s) exceed the budget by 5.624 and 5.474 s, with actual median LSTAT calibration of 198.118–199.670 ms. The maximum measured optimized times at the current collection size were 106.962 s for repeat, 118.943 s for root single-file, 34.618 s for guide update, 95.995 s for large-guide update, 30.669 s for guide addition and 197.882 s for CSS. Nominal 20 ms CSS improved from 276.225 to 197.882 s (28.4%) and 9,314 → 7,284 operations. The 1,000-material nominal 6 ms root-file and nested-file observations increased by 0.5% and 3.7% respectively, while both 100-material observations improved. Loopback results include increases in the 1,000-material repeat (+0.5%) and nested (+3.2%) medians. Sampling variability and actual calibration differences limit the precision of small changes. Individual times, operation counts, traffic and calibration are retained above.

The four new validation defects are corrected and the complete revised validation suite passes. Representative protected production measurements, including a real nested-file change and a repeat publication with exact active-job timing, artifact identities and independent public integrity audit, are still required for the outstanding production criteria. Previously observed production timing remains applicable as context. Issues #153, #149 and #120 remain open. No production deployment was initiated for these corrections.

### Retained evidence and reproduction

The source snapshots, full result files, commands, ordinary and negative verification logs, and exact recovery archives are retained in `build/issue-153-review-file-mutation-guards`. The common launcher SHA-256 is `bfc6e488346e28b0039b98878393ba0deb08f7f9f07563722f4216af5169a127`; the new common benchmark hash and unchanged deployment variant hashes are recorded below. Report table SHA-256 is `e7c1f98d9135d9600370faa33a621736beacecf7bd923d91c424d3bccad6358a`, result manifest SHA-256 is `54daf05aae11b15aa07dd19aeec4b2d489dcdd6dbbe302c0f1cc891bbc43db60`, independent revalidation log SHA-256 is `fa105e0a430ea8492cea95d9642c7bd8832482e4b416219e626f5ac8a4697909`, negative-evidence log SHA-256 is `49ae772f86dec8729fbe287f2b996dc6764a91d4b8b2ed2495192e03c53cfdc6`, live-boundary enumeration log SHA-256 is `d9cd673c0e6272763fe95269447bd396296c0b2eecb8df9eab765873975e746a`, closure-boundary enumeration log SHA-256 is `84d7c2f71996576f8ff4a4fd81ae464d76178cf16ba76640723a13d36608f306`, file-mutation guard enumeration log SHA-256 is `1d6309c48fa1f6140bdb4c49f8e83b98fd6148823548aec4d9bd739871b68f84`, previous-matrix read-only preflight log SHA-256 is `9e43c48ba6113c9d0c1434a318adad87fd0a55d376cdfba293e68beec71855c5` and the real omitted-verification regression log SHA-256 is `74a0c9909eed8102c2866ce43285c32d1c309ae9e66766c421a4f7a0017b7fda`. To reproduce the complete measurement sequence, retain a fresh result directory, the authenticated inputs and matching source snapshots and use `run-all.sh` and `run-matrix.sh`. The separate boundary enumerations use `verify-live-boundaries.py`, `verify-closure-boundaries.py` and `verify-file-mutation-guards.py`. Keep each complete JSON report and all its adjacent run-specific recovery ZIPs.

| Result | Samples | Host verification | SHA-256 | Recovery ZIP bytes | ZIP inventory SHA-256 |
| --- | ---: | --- | --- | ---: | --- |
| `baseline/loopback.json` | 57 | complete | `a4c8b94d0cf8716c98274862e0d4aed5c5de548e0166acd166498ddcfb48d9b6` | 72,571,733 | `c536865c073397a488d238887789c11d5f3f94630512e9541dccc19c30f53dcb` |
| `baseline/wan-6ms.json` | 14 | complete | `438af7045e0fb2b9a6294d70b5d353a488a7231b5c7028624b91b4b1a7c5517c` | 10,445,452 | `77e04c37c79b2a70dc3358dc2711ecc6288872e6b4b0355c0d71fd62caf1cc51` |
| `baseline/wan-6ms-scale.json` | 4 | complete | `dbf6452a2839091cabc7152002284d6ef104fd6c33c10022f7ab0bb1fa16ce33` | 3,163,668 | `559619ae484f28571eb9d58d9dee2f9e2952afb0431c20df7194ac8dc61d6fdf` |
| `baseline/wan-20ms.json` | 1 | complete | `f2f3d4de3b78a88f0e899fc0df7c17f696a9cc09a28b3c245cb2c912d023ac80` | 180,848 | `9909e3bcdc72836aaac9be0975e8214163156d9d7750c8a22faff4439649dcf0` |
| `baseline/wan-110ms.json` | 6 | complete | `f7e0545e675891813bc0a7533eb93ab9223a59661e9127c081ca9a2288dd431e` | 155,320 | `7aa366841cbd1c70a4b3fbc5d90c7dd43abbe8331777c2639473ad2e91f6726d` |
| `baseline/wan-160ms.json` | 6 | complete | `a303c81e2929006d6e7fa4c3afdce0aa8b9216c603473fbb7d9e27fc5228179b` | 155,320 | `891bec3ed2dd961ff6c754fe605ec3c50eb888ca055c41af29af771c52348101` |
| `baseline/wan-180ms.json` | 6 | complete | `bca95d62afcc62f9df1ce926050a519ac5589b9e2165f0ac4b819276eb2bceee` | 155,320 | `10e2b695c35b1b67a9a2ff5d2a22ea8c09d4ce9b54aa8fb287bee304fe0ebd7b` |
| `optimized/loopback.json` | 57 | complete | `8e8089946761fb2d23db28d85afda1f02ad1e88a403a8688379f5bf01fb583df` | 72,571,733 | `f4b28ddc26b12234bb8d820e589447bf6ec7efa8e45a23ef30cadbeb243daa8a` |
| `optimized/wan-6ms.json` | 14 | complete | `333f8d48f055656de39ec01770c64ece3683352e4d16d7951efce249121d601d` | 10,445,452 | `c7fa7eebd91d249315ac391ef8b68411e1c2d1fb90dbeffecc39759d38c740bc` |
| `optimized/wan-6ms-scale.json` | 4 | complete | `ac1d4309b95487eb3dad948e80c2b8c5ddc779e753859ec8964a88e0d97108a9` | 3,163,668 | `ff4bddb0c427808fa2d01aa1839a5de8d1b30b1b45fc1329838959209e13302c` |
| `optimized/wan-20ms.json` | 1 | complete | `3c59dfa7d52206bae3f8053a08130bf68bf1906f6b7006d07c6ab957946d27bf` | 180,848 | `d8a0b7479e31caad95db6c3c6f41b36346703debd8455a928daa5c7ec3e2a635` |
| `optimized/wan-110ms.json` | 6 | complete | `301c176c787e3194f009a19173533145cf64c5152d4d48c3d5d060709b9c7321` | 155,320 | `ff72a35c9cc5eb220d833afad84e0fc7e98d962b10374950b6dbce97d99a05b8` |
| `optimized/wan-160ms.json` | 6 | complete | `1f482aa6d1522bfa1a9b4d08fa6c82373d3ba42d7e2242061b962d1854261cff` | 155,320 | `d50eb09c3c05b05e7cf301f90f6c5063ce802e2a776be72c2644ab7b0e8e302c` |
| `optimized/wan-180ms.json` | 6 | complete | `5bd686be281e1974126ba3200c0dea7422001bff396fab228c6e639bec327dc6` | 155,320 | `1d682949bdd930ead4c809f4a136b84f39286a482fa860b7a9f9b20429594b19` |
| `directory-only/wan-160ms.json` | 2 | complete | `ce06d4af3ea503165a6f3987e9f85ebdc5b376f1eb0442d19a544edd4103a49d` | 55,060 | `81ba978b92dbef906d65d03c9b3471c063e3c80053229eda2ca6543746f0b3dd` |
| `baseline/smoke.json` | 3 | complete | `4463e2cc55d6a37b89d1a44656188a366d8e60874a21c2164b8b4fe343cad4ef` | 77,660 | `e253788deb8dfc90aef1a6b122fb4721b95d132aa83d6d9d5aeba9d5d7dc1bd6` |
| `optimized/smoke.json` | 7 | complete | `2d43be04e5bad14321a13cca16c1888a61b4f9f8fb4052fedf2cd07dd375c45c` | 1,609,444 | `0538beda23248b475fd14b863e9040b692210154b52a0465ddbb2223d968daf7` |

| Source variant | `deploy_site.py` SHA-256 | `benchmark_deployment.py` SHA-256 |
| --- | --- | --- |
| baseline | `c7f71ac13f03ecf9f32719b03e582a4d2afaaf2ac53b4f724f1cbd26d7c6f31f` | `40b4f646681f8839fe9c1c388fabc2a356bc6135622f4b35ae4634481833da6c` |
| directory-only | `a84dd88bdb19f63cba461b93c42a03d69de157a852e57356607b086bb46d8748` | `40b4f646681f8839fe9c1c388fabc2a356bc6135622f4b35ae4634481833da6c` |
| optimized | `9e7ed93e3b47d0be3fbd2b70504f3702635bb72f85c95a4fa420e98204cbb587` | `40b4f646681f8839fe9c1c388fabc2a356bc6135622f4b35ae4634481833da6c` |

### Regression and CI-equivalent verification after the eleventh review

The targeted runtime regression suite passed all 260 tests in 38.512 s (log SHA-256 `0a3940c47c9955ccad40d1138599e6bacd936c3bc05bcdcbc530050d2c21b1c9`). The complete local CI-equivalent site job verified the pinned build recipe, built the isolated `linux/amd64` image `sha256:88d15809bb1a7af7f761c570c1d39ac68d6c3c43ef6d15bae1508aa3b4025ade`, and ran `just build check reproducibility` with networking disabled. All 333 Python tests passed (95.225 s), site validation passed for all 15 materials in both languages, and all five reproducibility comparisons passed across the complete 173-path inventory.

| Reproducibility check | Expected differences | Removed | Added |
| --- | ---: | ---: | ---: |
| Independent clean build | 0 | 0 | 0 |
| CSS change | 51 | 1 | 1 |
| Single material change | 10 | 0 | 0 |
| Base path override | 51 | 0 | 0 |
| Independent preview build | 0 | 0 | 0 |

All five generated navigation, analytics and redirect JavaScript tests passed under Node.js `v25.9.0`. The complete generated site matches the authenticated [CI artifact 18260678701](https://github.com/zhunkoff/world-illustrated/actions/runs/52798177728) across all 173 relative paths and SHA-256 values. The `artifact-digest` command returned `e7340ed8272391be086854457e671d176766253e1941728a17f2b3af3a9fa384`, exactly matching the authenticated source manifest. Complete build/check/reproducibility log SHA-256 is `d78084444616c47c6c65003c5511198fa6083457c97cde5a1c9c2dce3f011063`, JavaScript log SHA-256 is `f974643183138beb87999028d6be149aa457f9da40fb6034c87c7172b236955a` and verified output inventory SHA-256 is `17ab7ae7f59bee7dbf80705c1206717008bbdd9ed4d6d5324d4fabbf9299e7d0`.

The separate deployment runtime job built image `sha256:7093ab897c392470c1a5da8d8db7fee5ac263700b9e026c65bfa9ac33c6101a8`, packaged the archive (SHA-256 `86a19b1a5bfc307b81480152cb5504c6edb5916bbc4ce3f851caf2340df1200a`), verified and loaded it through the deployment wrapper and passed the recovery-metrics smoke test. All 140 network-isolated runtime tests passed (13.438 s, log SHA-256 `88344f7e7657f0c8d10a4a5b30ad342979ddc84f973dfe166044a0683662a796`). Both real OpenSSH directory-substitution regressions passed on all three channels and the outside directory remained intact. The genuine production connection policy verified files using one, two and three channels on disposable servers configured for `MaxSessions` 1, 2 and 10 (log SHA-256 `12f97e2304aa1d3cc7157130b5d83859e011808e910a827589fb02b26cf34a28`). Reproducible commands and logs are retained in `run-all.sh`, `run-ci.sh` and `ci/`. Hosted GitHub CI on a committed integrated revision remains a delivery step.

### Repeated private staging experiment

The additional staging comparison used the same disposable OpenSSH transport at nominal 160 ms with a verified median `lstat` RTT of 175.821 ms. Both variants staged the identical 7,651 B nested HTML payload, 19,772 B commit-bound manifest and two empty probe files. Trial order alternated. Checks covered exclusive creation, read-back hashes, mode bits, atomic probe rename and full private-directory cleanup. Common channel setup and private directory creation/cleanup were outside each timed interval.

| Private staging variant | Individual times (s) | Median (s) | Median summed SFTP (s) | Median SFTP union (s) | Calls |
| --- | --- | ---: | ---: | ---: | ---: |
| Serial | 13.772, 13.907, 13.756 | 13.772 | 13.750 | 13.750 | 77 |
| Two channels | 13.720, 13.830, 13.838 | 13.830 | 25.509 | 13.822 | 77 |

All six trials passed with identical operation and traffic vectors. The two-channel median was 0.057 s (0.42%) slower while summed SFTP durations increased substantially during overlap. The result supports retaining serial private staging with the existing mutation and recovery boundaries. The script `staging-evaluation.py` and its raw log `optimized/staging-evaluation.log` (SHA-256 `051cb5fc521f01e54d9608068649784caa7ec66002841bed666fab4973435c9c`) are retained with the final evidence.

## Issue #153 twelfth review corrections and repeated benchmark

### Effective staging permissions and independent transaction gates

The twelfth review identified five benchmark validation gaps through separate disposable OpenSSH experiments. The host accepted a run with private staging directories changed from `0700` to `0755` and staged files from `0644` to `0666`, despite unchanged operation totals. Omitting the pre-staging file and directory verification reduced a nested-file measurement from 606 to 561 operations. Three further variants each reduced it to 592 operations: omitting the prior manifest and pending-state rechecks during release-record authorization, omitting the pending-state checks before preparation and final SFTP verification, and omitting the lock ownership and pending absence checks before stylesheet cleanup. The previous validator accepted these genuinely shortened measurements with their internally reconciled native and protocol counters. All protections are performed by the unchanged production implementation.

The host now verifies effective permissions in reconciled native and protocol LSTAT responses for private staging directories (`0700`), staged files including the operation lock (`0644`) and newly created public directories (`0755`). The worker and host independently verify the pending state at transaction entry, then the authenticated file checksums or absences and original or interrupted-state directory inventory during preparation and preflight. The pre-staging interval must end before the first private staging directory is created. The existing post-staging file and directory verification remains a separate boundary.

After post-staging verification, the primary channel must show distinct guarded observations of the expected pending state, the authenticated original manifest and pending state again around release-record authorization. A separate transaction check follows authorization before marker installation or the recovery mutation sequence. Rename's own destination LSTAT cannot replace this gate. A protected read of the exact pending marker must follow public verification and precede the final SFTP pass. The fresh marker read before marker removal remains a separate requirement. After removal and before the independent lock-release sequence, stylesheet cleanup requires a fresh authenticated lock read, pending absence, the exact active manifest and the expected registry read or absence in order. The existing wire, lifecycle, chronological state, file guard, stylesheet and final-directory checks remain in force.

Five additional regression methods exercise incorrect permissions, missing or late pre-staging evidence, omitted record-authorization observations, missing entry/final transaction gates, and missing cleanup ownership, pending, manifest or registry evidence. Positive synthetic reports now model the distinct phases explicitly. All 200 previously completed observations passed the strengthened wire validation in read-only preflight. The five real shortened measurements from the twelfth review were rejected by the revised validator. The final run independently measures both permission regressions, file and directory pre-staging omissions, both record-authorization omissions, preparation, publication and final SFTP entry omissions, and both cleanup authorization omissions, in addition to the thirteen prior real OpenSSH omissions. The deliberately modified variants, exact commands and incomplete result records are retained separately in `build/issue-153-review-transaction-gates/review-regressions/` and are excluded from the measurement matrix. A preliminary validation run was stopped before the timing matrix to include the final chronological staging and cleanup registry assertions in every measurement. Its test and negative-variant records are retained in `preliminary-validation/`.

### Authenticated fixture and independent results

The verified base is `e821b7dfe16f608bc700211cba6e68de33dd235c`, including Issues #111 and #112, using authenticated [CI run 52798177728](https://github.com/zhunkoff/world-illustrated/actions/runs/52798177728) and artifact 18260678701. The 173-file authenticated source contains 27,221,540 B. Its ZIP SHA-256 is `3f25263c2d3143b734475df79a7eba8d208b34772aaa2920e6deaf453e54f0c2` and its release-manifest SHA-256 is `e7340ed8272391be086854457e671d176766253e1941728a17f2b3af3a9fa384`. Current artifact and workflow metadata returned the same identities before the run. The three deployment variant source hashes and fixture payloads are unchanged. The updated validator and the pinned Docker image are common to all variants.

The locked benchmarking image is `sha256:69c8bb2a751d8b36d636c9ee444f4c2c14f051571f8dbe3b0120864611bb0bf4`, with Python 3.13.5, Paramiko 3.5.1, OpenSSH 10.0p2 Debian-7+deb13u4 and Linux 6.12.54-linuxkit on x86_64 with 12 logical CPUs visible to the container. The sequential measurement run began at 00:51:19 UTC on 1 January 2027 and finished at 03:12:26 UTC. All profiles finished on the first attempt.

All 200 completed observations passed strengthened host verification, comprising 94 matched baseline/optimized pairs, two directory-only observations and ten smoke observations. The independent revalidation checked 17 result files and 200 recovery ZIPs totaling 175,397,486 B. Each matched pair has identical affected and canonical file checksums, final release audits, manifest identities, recovery inventories and publication/rollback content and control transfers.

The new independent `verify-transaction-gates.py` enumeration checked 2,648 staged-file and lock mode responses, 220 private staging directory modes and 22 new public directory modes, 407 transaction entry checks, 1,613 prepare-file checks and 1,121 prepare-directory checks, 1,870 pre-staging file checks and 1,149 pre-staging directory checks, 414 pre-record manifest and pending checks, 414 transaction gates around release-record authorization, 200 transaction gates before final SFTP verification, 600 cleanup authorization lock/pending/manifest checks and 200 authorized cleanup registry checks. These were checked against the observed SFTP order and recovery plan for every sample.

The independent `verify-file-mutation-guards.py` enumeration confirmed 4,567 existing-directory lookups before nested reads, 651 nested rename destination lookups, 32 nested removal destination lookups, 3,830 source and destination leaf checks before renames, 989 removal leaf checks, 200 final pending-marker checksum checks and 26 independent registry checks before and after 13 retention registry renames. The `verify-closure-boundaries.py` pass confirmed 407 fresh ownership checks immediately before operation-lock removal, 64 post-absence parent guards in first/final verification and 1,121 separate directory checks in the 200 completed final verification spans. The `verify-live-boundaries.py` enumeration confirmed 207 publish/restore transaction-marker checks, 1,551 fresh live path checks (1,450 checksum checks and 101 absence checks), 194 reused active stylesheet checks and 13 new active stylesheet read-backs. The existing independent replay confirmed 17,456 fresh directory guards before opens, 14,808 read closes and read checksums, 39,201 file LSTAT responses, 56 expected live deletions and 31 commands mutating section listings. All 3,366 metadata mutations succeeded, including 207 exact atomic-overwrite probes. All 5,658 failed metadata responses were NO_SUCH_FILE, including 112 precise timestamped absence observations. The 291,634 client calls and 516,429 native protocol request/response pairs contain 242,251 read/write requests and 1,960,832,329 payload bytes. All 142,876 shaped packet intervals passed RTT and rate checks (minimum margins 0.818 ms and 6.818 ms), and all 379,706 overlapping transfer windows passed shared-rate checks (minimum margin 16.896 ms).

All 37 earlier negative-evidence experiments and 24 fresh OpenSSH omitted-verification regressions were rejected. The independent negative harness initially expected the chronological replay error for two altered manifest observations. Both were already rejected by the new cleanup authorization check; the harness was updated to require that exact earlier rejection for the two cases, and all 37 experiments then passed on unchanged measured reports. No measurement or production source was altered during that adjustment.

### Corrected high-delay repeat and single-file results

| Profile | Path | Baseline individual times (s) | Directory-only individual times (s) | Final individual times (s) | Baseline median (s) | Final median (s) | Change (%) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| wan-110ms | repeat | 66.581, 66.679 | — | 67.196, 67.426 | 66.630 | 67.311 | +1.0% |
| wan-110ms | single-file | 79.731, 79.699 | — | 74.072, 74.621 | 79.715 | 74.347 | -6.7% |
| wan-110ms | single-nested-file | 90.300, 89.674 | — | 78.904, 78.964 | 89.987 | 78.934 | -12.3% |
| wan-160ms | repeat | 95.011, 94.819 | — | 96.215, 95.797 | 94.915 | 96.006 | +1.1% |
| wan-160ms | single-file | 113.773, 113.819 | — | 106.197, 106.393 | 113.796 | 106.295 | -6.6% |
| wan-160ms | single-nested-file | 128.168, 127.953 | 120.474, 120.610 | 112.574, 112.602 | 128.061 | 112.588 | -12.1% |
| wan-180ms | repeat | 105.710, 105.630 | — | 107.042, 107.074 | 105.670 | 107.058 | +1.3% |
| wan-180ms | single-file | 127.013, 127.042 | — | 118.887, 118.621 | 127.028 | 118.754 | -6.5% |
| wan-180ms | single-nested-file | 142.652, 142.814 | — | 125.445, 125.678 | 142.733 | 125.562 | -12.0% |

### Calibration and setup

| Profile | Variant | Calibration | Median lstat (ms) | Min–max (ms) | 1 MiB upload (s / Mbit/s) | 1 MiB download (s / Mbit/s) |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| loopback | baseline | before | 0.163 | 0.149–0.500 | 0.974 / 8.610 | 0.284 / 29.571 |
| loopback | baseline | after | 0.177 | 0.166–0.222 | 0.967 / 8.672 | 0.251 / 33.463 |
| loopback | optimized | before | 0.171 | 0.147–0.206 | 0.920 / 9.117 | 0.245 / 34.191 |
| loopback | optimized | after | 0.189 | 0.165–0.229 | 0.945 / 8.876 | 0.239 / 35.117 |
| wan-6ms | baseline | before | 10.432 | 8.837–12.334 | 1.810 / 4.635 | 1.918 / 4.373 |
| wan-6ms | baseline | after | 10.574 | 9.198–12.383 | 1.850 / 4.535 | 1.918 / 4.374 |
| wan-6ms | optimized | before | 11.284 | 9.202–12.772 | 1.834 / 4.574 | 1.937 / 4.332 |
| wan-6ms | optimized | after | 10.000 | 8.871–12.340 | 1.850 / 4.534 | 1.960 / 4.280 |
| wan-6ms-scale | baseline | before | 11.530 | 8.283–12.736 | 1.807 / 4.642 | 1.941 / 4.322 |
| wan-6ms-scale | baseline | after | 10.589 | 8.018–12.482 | 1.850 / 4.533 | 1.953 / 4.296 |
| wan-6ms-scale | optimized | before | 11.673 | 8.861–12.366 | 1.829 / 4.587 | 1.925 / 4.358 |
| wan-6ms-scale | optimized | after | 9.940 | 8.222–11.290 | 1.801 / 4.658 | 1.893 / 4.432 |
| wan-20ms | baseline | before | 28.318 | 25.096–33.200 | 3.204 / 2.618 | 4.472 / 1.876 |
| wan-20ms | baseline | after | 27.944 | 23.197–32.836 | 3.250 / 2.581 | 4.435 / 1.891 |
| wan-20ms | optimized | before | 27.720 | 23.166–31.168 | 3.278 / 2.559 | 4.484 / 1.871 |
| wan-20ms | optimized | after | 27.577 | 22.840–30.990 | 3.255 / 2.577 | 4.522 / 1.855 |
| wan-110ms | baseline | before | 121.600 | 116.155–129.476 | 9.236 / 0.908 | 16.948 / 0.495 |
| wan-110ms | baseline | after | 120.489 | 116.306–130.288 | 9.280 / 0.904 | 16.622 / 0.505 |
| wan-110ms | optimized | before | 123.513 | 116.134–131.379 | 9.248 / 0.907 | 16.866 / 0.497 |
| wan-110ms | optimized | after | 120.327 | 114.886–130.015 | 9.176 / 0.914 | 16.623 / 0.505 |
| wan-160ms | baseline | before | 174.421 | 163.262–182.974 | 12.605 / 0.665 | 24.039 / 0.349 |
| wan-160ms | baseline | after | 177.925 | 167.069–183.664 | 12.512 / 0.670 | 24.101 / 0.348 |
| wan-160ms | directory-only | before | 178.690 | 166.343–183.037 | 12.591 / 0.666 | 23.920 / 0.351 |
| wan-160ms | directory-only | after | 174.839 | 164.815–182.449 | 12.515 / 0.670 | 24.122 / 0.348 |
| wan-160ms | optimized | before | 176.965 | 169.551–182.870 | 12.617 / 0.665 | 24.031 / 0.349 |
| wan-160ms | optimized | after | 174.922 | 166.639–183.736 | 12.549 / 0.668 | 23.964 / 0.350 |
| wan-180ms | baseline | before | 194.302 | 186.624–202.755 | 13.841 / 0.606 | 26.757 / 0.314 |
| wan-180ms | baseline | after | 195.557 | 184.913–203.452 | 13.997 / 0.599 | 26.844 / 0.312 |
| wan-180ms | optimized | before | 195.703 | 184.899–202.518 | 13.891 / 0.604 | 26.715 / 0.314 |
| wan-180ms | optimized | after | 198.471 | 190.305–203.130 | 13.934 / 0.602 | 26.771 / 0.313 |

The nested-file phase counts below include both commands. Each cell gives total client calls (lstat/normalize), median summed SFTP seconds and median elapsed SFTP seconds. Phase medians are calculated independently across individual samples.

| Profile | Phase | Baseline calls / sum / elapsed | Directory-only calls / sum / elapsed | Final calls / sum / elapsed |
| --- | --- | ---: | ---: | ---: |
| wan-110ms | other | 54 (23/17) / 6.967 / 6.967 | — | 60 (25/21) / 7.690 / 7.690 |
| wan-110ms | preparation_backup | 140 (67/47) / 18.657 / 18.657 | — | 125 (56/43) / 22.089 / 15.075 |
| wan-110ms | staging_publish | 304 (140/95) / 39.961 / 39.961 | — | 289 (129/91) / 43.222 / 36.243 |
| wan-110ms | verification | 96 (45/33) / 13.425 / 13.425 | — | 84 (36/30) / 22.382 / 8.345 |
| wan-110ms | finalization | 48 (24/14) / 6.489 / 6.489 | — | 48 (24/14) / 6.459 / 6.459 |
| wan-160ms | other | 54 (23/17) / 9.998 / 9.998 | 54 (23/17) / 10.029 / 10.029 | 60 (25/21) / 11.093 / 11.093 |
| wan-160ms | preparation_backup | 140 (67/47) / 26.633 / 26.633 | 125 (56/43) / 23.958 / 23.958 | 125 (56/43) / 31.400 / 21.449 |
| wan-160ms | staging_publish | 304 (140/95) / 57.145 / 57.145 | 289 (129/91) / 54.380 / 54.380 | 289 (129/91) / 61.710 / 51.814 |
| wan-160ms | verification | 96 (45/33) / 19.137 / 19.137 | 84 (36/30) / 17.016 / 17.016 | 84 (36/30) / 31.587 / 11.846 |
| wan-160ms | finalization | 48 (24/14) / 9.295 / 9.295 | 48 (24/14) / 9.281 / 9.281 | 48 (24/14) / 9.486 / 9.486 |
| wan-180ms | other | 54 (23/17) / 11.090 / 11.090 | — | 60 (25/21) / 12.347 / 12.347 |
| wan-180ms | preparation_backup | 140 (67/47) / 29.695 / 29.695 | — | 125 (56/43) / 35.269 / 24.049 |
| wan-180ms | staging_publish | 304 (140/95) / 63.829 / 63.829 | — | 289 (129/91) / 69.007 / 58.059 |
| wan-180ms | verification | 96 (45/33) / 21.283 / 21.283 | — | 84 (36/30) / 34.850 / 13.178 |
| wan-180ms | finalization | 48 (24/14) / 10.401 / 10.401 | — | 48 (24/14) / 10.308 / 10.308 |

Median exclusive phase wall times for the nested-file workload (seconds). Other includes work outside the explicit phases of each command, including SSH setup; the separately timed local handoff is listed below.

| Profile | Phase | Baseline | Directory-only | Final |
| --- | --- | ---: | ---: | ---: |
| wan-110ms | other | 9.844 | — | 11.292 |
| wan-110ms | preparation_backup | 18.966 | — | 15.362 |
| wan-110ms | staging_publish | 40.109 | — | 36.366 |
| wan-110ms | verification | 14.519 | — | 9.400 |
| wan-110ms | finalization | 6.546 | — | 6.510 |
| wan-160ms | other | 13.874 | 13.952 | 16.050 |
| wan-160ms | preparation_backup | 26.942 | 24.241 | 21.739 |
| wan-160ms | staging_publish | 57.279 | 54.514 | 51.946 |
| wan-160ms | verification | 20.612 | 18.500 | 13.310 |
| wan-160ms | finalization | 9.351 | 9.331 | 9.540 |
| wan-180ms | other | 15.375 | — | 17.854 |
| wan-180ms | preparation_backup | 30.000 | — | 24.335 |
| wan-180ms | staging_publish | 63.969 | — | 58.190 |
| wan-180ms | verification | 22.925 | — | 14.820 |
| wan-180ms | finalization | 10.460 | — | 10.359 |

Per-phase operation counts for the 160 ms nested scenario are shown as baseline → directory-only → final. The two samples in each variant have the same counts.

| Operation | Other | Preparation and backup | Staging and publication | Verification | Finalization |
| --- | ---: | ---: | ---: | ---: | ---: |
| `chmod` | 1 → 1 → 1 | 1 → 1 → 1 | 5 → 5 → 5 | 0 → 0 → 0 | 0 → 0 → 0 |
| `close` | 4 → 4 → 4 | 8 → 8 → 8 | 19 → 19 → 19 | 6 → 6 → 6 | 3 → 3 → 3 |
| `lstat` | 23 → 23 → 25 | 67 → 56 → 56 | 140 → 129 → 129 | 45 → 36 → 36 | 24 → 24 → 24 |
| `mkdir` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `normalize` | 17 → 17 → 21 | 47 → 43 → 43 | 95 → 91 → 91 | 33 → 30 → 30 | 14 → 14 → 14 |
| `open` | 4 → 4 → 4 | 8 → 8 → 8 | 19 → 19 → 19 | 6 → 6 → 6 | 3 → 3 → 3 |
| `posix_rename` | 0 → 0 → 0 | 0 → 0 → 0 | 3 → 3 → 3 | 0 → 0 → 0 | 0 → 0 → 0 |
| `read` | 3 → 3 → 3 | 7 → 7 → 7 | 14 → 14 → 14 | 6 → 6 → 6 | 3 → 3 → 3 |
| `remove` | 1 → 1 → 1 | 1 → 1 → 1 | 1 → 1 → 1 | 0 → 0 → 0 | 1 → 1 → 1 |
| `rename` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `rmdir` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `write` | 1 → 1 → 1 | 1 → 1 → 1 | 5 → 5 → 5 | 0 → 0 → 0 | 0 → 0 → 0 |

| Profile | Variant | SSH connections (count / median s) | SFTP session opens (count / median s) | Local artifact handoff, median s | Public HTTP union, median s |
| --- | --- | ---: | ---: | ---: | ---: |
| wan-110ms | baseline | 2 / 2.063 | 2 / 0.773 | 0.003 | 0.980 |
| wan-110ms | optimized | 2 / 2.071 | 4 / 1.493 | 0.003 | 0.970 |
| wan-160ms | baseline | 2 / 2.757 | 2 / 1.078 | 0.003 | 1.371 |
| wan-160ms | directory-only | 2 / 2.814 | 2 / 1.069 | 0.005 | 1.379 |
| wan-160ms | optimized | 2 / 2.764 | 4 / 2.148 | 0.003 | 1.381 |
| wan-180ms | baseline | 2 / 3.054 | 2 / 1.190 | 0.003 | 1.530 |
| wan-180ms | optimized | 2 / 3.086 | 4 / 2.379 | 0.003 | 1.551 |

Repeat, nested and root operation counts and transferred bytes in the WAN scenarios (15 materials). The per-variant observations agree across the two profiles and both repetitions.

| Variant | Path | Total | lstat | normalize | open/close | read/write | mkdir/rmdir | chmod | posix_rename/rename/remove | Content up/down (B) | Control up/down (B) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| baseline | repeat | 463 | 214 | 138 | 32/32 | 26/6 | 1/1 | 6 | 2/1/4 | 0 / 42,690 | 20,133 / 198,900 |
| baseline | single-file | 562 | 259 | 166 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 89 / 43,261 | 20,133 / 198,900 |
| baseline | single-nested-file | 642 | 299 | 206 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 7,651 / 94,263 | 20,133 / 198,900 |
| directory-only | single-nested-file | 600 | 268 | 195 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 7,651 / 94,263 | 20,133 / 198,900 |
| optimized | repeat | 464 | 211 | 142 | 32/32 | 26/6 | 1/1 | 6 | 2/1/4 | 0 / 42,690 | 20,133 / 198,900 |
| optimized | single-file | 563 | 256 | 170 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 89 / 43,261 | 20,133 / 198,900 |
| optimized | single-nested-file | 606 | 270 | 199 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 7,651 / 94,263 | 20,133 / 198,900 |

### Repeated matched scenario matrix and scaling

The entries list every individual measured active interval. The operation and content-transfer counts are invariant within each set of repetitions. Recovery integrity is verified separately in the interrupted scenario.

| Profile | Materials | Scenario | Baseline times (s) | Final times (s) | Median change | Baseline → final calls | Content up/down (B), baseline → final |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| loopback | 15 | repeat | 0.732, 0.726, 0.711 | 0.736, 0.740, 0.743 | +2.0% | 463 → 464 | 0 / 42,690 (both) |
| loopback | 15 | single-file | 0.740, 0.728, 0.747 | 0.724, 0.725, 0.715 | -2.1% | 562 → 563 | 89 / 43,261 (both) |
| loopback | 15 | single-nested-file | 0.748, 0.749, 0.753 | 0.784, 0.777, 0.794 | +4.8% | 642 → 606 | 7,651 / 94,263 (both) |
| loopback | 15 | guide-update | 4.633, 5.786, 4.659 | 4.503, 4.492, 4.453 | -3.6% | 1655 → 1456 | 1,327,490 / 9,334,224 (both) |
| loopback | 15 | interrupted | 3.354, 3.418, 3.344 | 3.173, 3.245, 3.208 | -4.4% | 1014 → 915 | 1,327,490 / 5,429,975 (both) |
| loopback | 15 | guide-update-large | 18.412, 19.497, 18.604 | 17.904, 18.089, 18.077 | -2.8% | 1655 → 1456 | 5,960,817 / 41,767,513 (both) |
| loopback | 15 | guide-add | 3.294, 3.285, 3.368 | 3.285, 3.235, 3.374 | -0.3% | 2064 → 1899 | 1,367,258 / 4,299,016 (both) |
| loopback | 16 | guide-delete | 2.560, 2.593, 3.620 | 2.529, 3.553, 2.411 | -2.4% | 2094 → 1779 | 38,638 / 5,627,636 (both) |
| loopback | 15 | css | 3.537, 4.562, 3.596 | 4.023, 4.039, 4.001 | +11.9% | 9314 → 7284 | 475,821 / 3,356,277 (both) |
| loopback | 100 | repeat | 1.942, 1.949, 1.973 | 1.958, 1.989, 2.130 | +2.0% | 463 → 464 | 0 / 42,690 (both) |
| loopback | 100 | single-file | 1.976, 1.984, 1.976 | 1.955, 1.958, 1.942 | -1.1% | 562 → 563 | 89 / 43,261 (both) |
| loopback | 100 | single-nested-file | 1.983, 2.021, 2.010 | 2.024, 1.983, 1.978 | -1.3% | 642 → 606 | 7,651 / 94,263 (both) |
| loopback | 100 | guide-update | 6.031, 5.923, 5.960 | 5.835, 5.719, 5.687 | -4.0% | 1655 → 1456 | 1,327,490 / 9,334,224 (both) |
| loopback | 100 | guide-update-large | 19.635, 19.659, 19.653 | 19.401, 19.299, 19.351 | -1.5% | 1655 → 1456 | 5,960,817 / 41,767,513 (both) |
| loopback | 1000 | repeat | 16.098, 16.260, 16.332 | 16.515, 16.074, 16.629 | +1.6% | 463 → 464 | 0 / 42,690 (both) |
| loopback | 1000 | single-file | 18.333, 18.339, 18.132 | 18.934, 19.213, 19.006 | +3.7% | 562 → 563 | 89 / 43,261 (both) |
| loopback | 1000 | single-nested-file | 19.532, 18.533, 18.824 | 19.228, 18.893, 18.652 | +0.4% | 642 → 606 | 7,651 / 94,263 (both) |
| loopback | 1000 | guide-update | 23.579, 22.551, 23.185 | 21.680, 22.473, 22.482 | -3.1% | 1655 → 1456 | 1,327,490 / 9,334,224 (both) |
| loopback | 1000 | guide-update-large | 36.111, 36.599, 36.005 | 35.055, 35.858, 35.656 | -1.3% | 1655 → 1456 | 5,960,817 / 41,767,513 (both) |
| wan-6ms | 15 | repeat | 6.892, 6.948 | 6.845, 6.849 | -1.1% | 463 → 464 | 0 / 42,690 (both) |
| wan-6ms | 15 | single-file | 8.144, 8.159 | 7.489, 7.526 | -7.9% | 562 → 563 | 89 / 43,261 (both) |
| wan-6ms | 15 | single-nested-file | 9.188, 9.133 | 8.008, 7.924 | -13.0% | 642 → 606 | 7,651 / 94,263 (both) |
| wan-6ms | 15 | guide-update | 40.566, 40.580 | 34.080, 34.090 | -16.0% | 1655 → 1456 | 1,327,490 / 9,334,224 (both) |
| wan-6ms | 15 | guide-update-large | 111.048, 109.894 | 99.198, 98.400 | -10.6% | 1655 → 1456 | 5,960,817 / 41,767,513 (both) |
| wan-6ms | 15 | guide-add | 35.976, 36.000 | 30.134, 30.531 | -15.7% | 2064 → 1899 | 1,367,258 / 4,299,016 (both) |
| wan-6ms | 15 | css | 117.769, 118.762 | 78.987, 79.392 | -33.0% | 9314 → 7284 | 475,821 / 3,356,277 (both) |
| wan-6ms-scale | 100 | single-file | 10.807 | 10.028 | -7.2% | 562 → 563 | 89 / 43,261 (both) |
| wan-6ms-scale | 100 | single-nested-file | 11.622 | 10.389 | -10.6% | 642 → 606 | 7,651 / 94,263 (both) |
| wan-6ms-scale | 1000 | single-file | 38.553 | 37.819 | -1.9% | 562 → 563 | 89 / 43,261 (both) |
| wan-6ms-scale | 1000 | single-nested-file | 41.262 | 39.540 | -4.2% | 642 → 606 | 7,651 / 94,263 (both) |
| wan-20ms | 15 | css | 284.878 | 197.693 | -30.6% | 9314 → 7284 | 475,821 / 3,356,277 (both) |

| Materials | Scenario | Baseline → final control upload (B) | Baseline → final control download (B) | Manifest before/after (B) |
| ---: | --- | ---: | ---: | ---: |
| 15 | repeat | 20,133 → 20,133 | 198,900 → 198,900 | 19,772/19,772 |
| 15 | single-file | 20,133 → 20,133 | 198,900 → 198,900 | 19,772/19,772 |
| 15 | single-nested-file | 20,133 → 20,133 | 198,900 → 198,900 | 19,772/19,772 |
| 100 | repeat | 96,463 → 96,463 | 962,200 → 962,200 | 96,102/96,102 |
| 100 | single-file | 96,463 → 96,463 | 962,200 → 962,200 | 96,102/96,102 |
| 100 | single-nested-file | 96,463 → 96,463 | 962,200 → 962,200 | 96,102/96,102 |
| 1000 | repeat | 904,663 → 904,663 | 9,044,200 → 9,044,200 | 904,302/904,302 |
| 1000 | single-file | 904,663 → 904,663 | 9,044,200 → 9,044,200 | 904,302/904,302 |
| 1000 | single-nested-file | 904,663 → 904,663 | 9,044,200 → 9,044,200 | 904,302/904,302 |

| Interrupted rollback (15 materials) | Baseline individual times (s) | Final individual times (s) | Baseline → final calls |
| --- | ---: | ---: | ---: |
| loopback | 3.962, 3.955, 3.915 | 3.962, 3.936, 3.894 | 1400 → 1240 |

### Interpretation and production limitations

The 15-material nested-file baseline requires 642 SFTP operations, the directory-only variant requires 600 and the optimized implementation requires 606. The corresponding baseline and optimized root-file counts are 562 and 563, and repeat counts are 463 and 464. Both variants retain identical content and control transfer vectors in all matched workloads. The 15-, 100- and 1,000-material small-delta observations retain collection-independent content transfers and client operation counts, with larger manifest/control metadata at greater collection sizes. The strengthened validation runs outside the measured commands and leaves the measured deployment implementation and authenticated fixture bytes unchanged.

Nested-file medians improved from 89.987 to 78.934 s at nominal 110 ms (12.3%), from 128.061 to 112.588 s at 160 ms (12.1%), and from 142.733 to 125.562 s at 180 ms (12.0%). The directory-only 160 ms median was 120.542 s. Repeat publication medians increased by 1.0%, 1.1% and 1.3% respectively, while root-file medians improved by 6.7%, 6.6% and 6.5%. The 160 ms optimized nested observations meet the 120 s budget, with actual median LSTAT calibration of 174.922–176.965 ms. Both nominal 180 ms optimized nested-file observations (125.445 and 125.678 s) exceed the budget by 5.445 and 5.678 s, with actual median LSTAT calibration of 195.703–198.471 ms. The maximum measured optimized times at the current collection size were 107.074 s for repeat, 118.887 s for root single-file, 34.090 s for guide update, 99.198 s for large-guide update, 30.531 s for guide addition and 197.693 s for CSS. Nominal 20 ms CSS improved from 284.878 to 197.693 s (30.6%) and 9,314 → 7,284 operations. All four single-file and nested-file scale observations improved at nominal 6 ms, by 7.2% and 10.6% at 100 materials and by 1.9% and 4.2% at 1,000 materials. Loopback measurements include slower repeat medians at all three collection sizes (2.0%, 2.0%, 1.6%), a 4.8% increase for the 15-material nested-file median, an 11.9% increase for the 15-material CSS median and 3.7% and 0.4% increases for the 1,000-material root and nested medians. These short local timings vary between runs, and the scaled WAN scenarios have only one observation each. Sampling variability and actual calibration differences limit the precision of small changes. Individual times, operation counts, traffic and calibration are retained above.

The five new validation defects are corrected and the complete revised validation suite passes. Representative protected production measurements, including a real nested-file change and a repeat publication with exact active-job timing, artifact identities and independent public integrity audit, are still required for the outstanding production criteria. Previously observed production timing remains applicable as context. Issues #153, #149 and #120 remain open. No production deployment was initiated for these corrections.

### Retained evidence and reproduction

The source snapshots, full result files, commands, ordinary and negative verification logs, and exact recovery archives are retained in `build/issue-153-review-transaction-gates`. The common launcher SHA-256 is `bfc6e488346e28b0039b98878393ba0deb08f7f9f07563722f4216af5169a127`; the new common benchmark hash and unchanged deployment variant hashes are recorded below. Regression test source SHA-256 is `955c230511f4994bb46f8c1b89fbc2bf3cbdafe457f48f87b780ff5f7611dd32`.

| Evidence file | SHA-256 |
| --- | --- |
| `comparison.md` | `ca2967de9b026a207559877ca79564facd0acf684bc883901a4fccde4775f796` |
| `evidence-manifest.md` | `ed0b060f4096ec864eaa930a047f4a6302ff99c2ddd6bbce53d9cddef5f07b5d` |
| `verify-evidence.log` | `962567d5d89218818c98e5299caa120fe11209781d583d24876554dff34d46a8` |
| `verify-live-boundaries.log` | `d9cd673c0e6272763fe95269447bd396296c0b2eecb8df9eab765873975e746a` |
| `verify-closure-boundaries.log` | `84d7c2f71996576f8ff4a4fd81ae464d76178cf16ba76640723a13d36608f306` |
| `verify-file-mutation-guards.log` | `1d6309c48fa1f6140bdb4c49f8e83b98fd6148823548aec4d9bd739871b68f84` |
| `verify-transaction-gates.log` | `e5845dd3eb86bb19814ff42942d737c9a6e3e6a45c419beb9c784869db1020d1` |
| `verify-negative-evidence.log` | `b98a2d746bbf12cc9666f968326394fbe48acc404cb4cd0f768b860b1d1089ea` |
| `review-regressions.log` | `4a0ddf395eb4e059cf4711d0d1a5278ad7713400dd9841c4e23c1f0f1a6b5ad6` |
| `targeted-tests.log` | `34f802c99ebbca787defc7394ca88bb221bda5fe11718f941094068ed1baf831` |
| `preflight.log` | `9e43c48ba6113c9d0c1434a318adad87fd0a55d376cdfba293e68beec71855c5` |

To reproduce the complete measurement sequence, retain a fresh result directory, the authenticated inputs and matching source snapshots and use `run-all.sh` and `run-matrix.sh`. The separate boundary enumerations use `verify-live-boundaries.py`, `verify-closure-boundaries.py`, `verify-file-mutation-guards.py` and `verify-transaction-gates.py`. Keep each complete JSON report and all its adjacent run-specific recovery ZIPs. The final CI, OpenSSH race and staging steps were resumed separately with `finish-ci.sh`; the corrected negative harness finished during the site build.

| Result | Samples | Host verification | SHA-256 | Recovery ZIP bytes | ZIP inventory SHA-256 |
| --- | ---: | --- | --- | ---: | --- |
| `baseline/loopback.json` | 57 | complete | `1bf60012a057b6a8adf576a0331cefe3a58213c6dfc184455d1479d89800d305` | 72,571,733 | `a1d16d52a0ab6e891179c73954714c26685808016a6db9e1b72c6abf3980b50c` |
| `baseline/wan-6ms.json` | 14 | complete | `a688d55738c28a7220b70ddc158c25f2a39a479277bc022bd5ea6bd1f1bb4043` | 10,445,452 | `c590789265e712d46ffb62eebba8576829dcc76a80fe150d77844abfea7977c6` |
| `baseline/wan-6ms-scale.json` | 4 | complete | `07edf1a03cb36fcb9a012c7d6c16841c5dd204370c53e7148431092e1c9df1f7` | 3,163,668 | `431757361e3e28b922e299eb39ae4996795ac34088c79acf7f6e906ecf94e205` |
| `baseline/wan-20ms.json` | 1 | complete | `99e6e4add338ab4254e613a0f32169e11f3fcb7a2c3371e96cb7ce7ae9d49b95` | 180,848 | `5987356881a4a607d321c46f99601142633984290ca8970b3bf98a134d0855d2` |
| `baseline/wan-110ms.json` | 6 | complete | `34bd06e6405ca95d119efac76119e7439f49a2519598eba3047f77803fb6c5f2` | 155,320 | `ad06cc3d38713ef24ad7d5a18c334ad75fdca5147f66471fddd45cefbe4685ce` |
| `baseline/wan-160ms.json` | 6 | complete | `6aa80954ada8e145a44e834f919c5409401bbc5a261f962ad344faf263bb897a` | 155,320 | `2d8338e9e32592fba96a129b6c1011ef7542ac9fe2904f315ba0ff0771b573fd` |
| `baseline/wan-180ms.json` | 6 | complete | `b28ed23331dbe6ab180f1201dc68bf17ce0d488756a2da19e070cf3620c352b7` | 155,320 | `f9fdcf0e156efc3291375a32be6ffc074bb1e27cef0bc7016fc20cef8bbb2e0c` |
| `optimized/loopback.json` | 57 | complete | `62ec719534309d2389e02418dbe2601c4be75376fc448c12aed27f36f5d24fdb` | 72,571,733 | `f6b5a3059faa44445a27c85683556d13583adf3db1617302d0d7a93496ebca03` |
| `optimized/wan-6ms.json` | 14 | complete | `e573a53f0b1f5e5e9f921f7c78f09729ab11c0f317268455021c44fc4f3ef8eb` | 10,445,452 | `fc3266ff8470bf85229022bfdc89e9fe5138b13c21f50ae60408ba333fcc12dd` |
| `optimized/wan-6ms-scale.json` | 4 | complete | `e986f90436a0dd5d8ef9df6d012b6ac7b14e7e7a66109ba7552eaf283fb5c9e1` | 3,163,668 | `d801f5da3793a010c0eb4e68a178ca2305b1db8695b0696ac9129c18bce217bb` |
| `optimized/wan-20ms.json` | 1 | complete | `18d0158659c1a3abfd6c59fc4d1e5c7597ed5c80cc8f5159dad029aff3df6c17` | 180,848 | `1e9d86a2b67b840ded9d2de2af58845813fd8a7523e6de5638ef984e2c08f5b9` |
| `optimized/wan-110ms.json` | 6 | complete | `647dcd0076235b60abf3a1b8bca3c703841cafdeb14d32a26c0c73fe4ea70f4b` | 155,320 | `cb94de3ee1f6c61b9d3130dcd5805230fe9a2c6e2b5e440fa52c36d9de4ea064` |
| `optimized/wan-160ms.json` | 6 | complete | `94fba4153347c8fd4e0291e6045cfecd37753e4186ad22e015b246ff4837cb22` | 155,320 | `914411438235051e59a596c972b3fc203faa3a0e92f0f930a8b75c6de635e881` |
| `optimized/wan-180ms.json` | 6 | complete | `3a2b04b5c8bd221c9715e51afe65a3868652f045969aa058c4a0ee31fbac144e` | 155,320 | `baf8651117b8c85555ef3249f03e4bdb7af489d11301295b3437bb7d817f2e90` |
| `directory-only/wan-160ms.json` | 2 | complete | `323fccabc116a33eeabaab4037e36af921f7c7c5d4ae1aafc236b2f41bb5310d` | 55,060 | `4e6ecee3030a427831352efdd1feb2605ea15a8cf977727896da0ccc225a91c5` |
| `baseline/smoke.json` | 3 | complete | `9b7ec9ab60e2715d61ddaadcef8b6540ee4bc3747a06625ea424dd1ee0d14001` | 77,660 | `c5e63dfb22a9852e231a3044f77055beda6ba3654570706cfdba6831a93ffd6d` |
| `optimized/smoke.json` | 7 | complete | `ff98297b99b30b92e6b23db09120af30e7805f8579a800f42c899f83336de604` | 1,609,444 | `1301f1ff8baf5e6493c6efce2a4d08229af88a99992e67034598a783ed78f62e` |

| Source variant | `deploy_site.py` SHA-256 | `benchmark_deployment.py` SHA-256 |
| --- | --- | --- |
| baseline | `c7f71ac13f03ecf9f32719b03e582a4d2afaaf2ac53b4f724f1cbd26d7c6f31f` | `1cad357ba9e13417783a859a55641dc0bfd0eef9ede1e758e3d2b80573912cbf` |
| directory-only | `a84dd88bdb19f63cba461b93c42a03d69de157a852e57356607b086bb46d8748` | `1cad357ba9e13417783a859a55641dc0bfd0eef9ede1e758e3d2b80573912cbf` |
| optimized | `9e7ed93e3b47d0be3fbd2b70504f3702635bb72f85c95a4fa420e98204cbb587` | `1cad357ba9e13417783a859a55641dc0bfd0eef9ede1e758e3d2b80573912cbf` |

### Regression and CI-equivalent verification after the twelfth review

The targeted runtime regression suite passed all 265 tests in 40.686 s (log SHA-256 `34f802c99ebbca787defc7394ca88bb221bda5fe11718f941094068ed1baf831`). The complete local CI-equivalent site job verified the pinned build recipe, built the isolated `linux/amd64` image `sha256:cb7d0c56c8a6b609a7fc57fcd8783bdae5ac077447acff25635c0fbc7731753e`, and ran `just build check reproducibility` with networking disabled. All 338 Python tests passed (98.654 s), site validation passed for all 15 materials in both languages, and all five reproducibility comparisons passed across the complete 173-path inventory.

| Reproducibility check | Expected differences | Removed | Added |
| --- | ---: | ---: | ---: |
| Independent clean build | 0 | 0 | 0 |
| CSS change | 51 | 1 | 1 |
| Single material change | 10 | 0 | 0 |
| Base path override | 51 | 0 | 0 |
| Independent preview build | 0 | 0 | 0 |

All five generated navigation, analytics and redirect JavaScript tests passed under Node.js `v25.9.0`. The complete generated site matches the authenticated [CI artifact 18260678701](https://github.com/zhunkoff/world-illustrated/actions/runs/52798177728) across all 173 relative paths and SHA-256 values. The `artifact-digest` command returned `e7340ed8272391be086854457e671d176766253e1941728a17f2b3af3a9fa384`, exactly matching the authenticated source manifest. Complete build/check/reproducibility log SHA-256 is `371f4ea69bb302d159d3ce453e6cff41c4e2bd49dbdfd58d15f7fb3b1fe6eb4a`, JavaScript log SHA-256 is `abc50eb17baa97aebc2f6453432c97d0fac3d7eaa39b92bb384e2164d5cd4050` and verified output inventory SHA-256 is `17ab7ae7f59bee7dbf80705c1206717008bbdd9ed4d6d5324d4fabbf9299e7d0`.

The separate deployment runtime job built image `sha256:7093ab897c392470c1a5da8d8db7fee5ac263700b9e026c65bfa9ac33c6101a8`, packaged the archive (SHA-256 `ffd032afbb6f962742c45939c776910e383456b426f69cacf4adc39132b0a8b7`), verified and loaded it through the deployment wrapper and passed the recovery-metrics smoke test. All 140 network-isolated runtime tests passed (13.332 s, log SHA-256 `198760a92a78ebd969c620750d5a66733fabed9f42eb93ceaad70866134cc527`). Both real OpenSSH directory-substitution regressions passed on all three channels and the outside directory remained intact. The genuine production connection policy verified files using one, two and three channels on disposable servers configured for `MaxSessions` 1, 2 and 10 (log SHA-256 `12f97e2304aa1d3cc7157130b5d83859e011808e910a827589fb02b26cf34a28`). Reproducible commands and logs are retained in `run-all.sh`, `run-ci.sh`, `finish-ci.sh` and `ci/`. Hosted GitHub CI on a committed integrated revision remains a delivery step.

### Repeated private staging experiment

The additional staging comparison used the same disposable OpenSSH transport at nominal 160 ms with a verified median `lstat` RTT of 175.286 ms. Both variants staged the identical 7,651 B nested HTML payload, 19,772 B commit-bound manifest and two empty probe files. Trial order alternated. Checks covered exclusive creation, read-back hashes, mode bits, atomic probe rename and full private-directory cleanup. Common channel setup and private directory creation/cleanup were outside each timed interval.

| Private staging variant | Individual times (s) | Median (s) | Median summed SFTP (s) | Median SFTP union (s) | Calls |
| --- | --- | ---: | ---: | ---: | ---: |
| Serial | 13.851, 13.827, 13.775 | 13.827 | 13.804 | 13.804 | 77 |
| Two channels | 13.783, 13.827, 13.793 | 13.793 | 25.476 | 13.785 | 77 |

All six trials passed with identical operation and traffic vectors. The two-channel median was 0.034 s (0.24%) faster, a small change within the variation of the individual trials, while summed SFTP durations increased substantially during overlap. The result supports retaining serial private staging with the existing mutation and recovery boundaries. The script `staging-evaluation.py` and its raw log `optimized/staging-evaluation.log` (SHA-256 `ad80ec5c6626ad1efd1f21ced9530069e8bbd8ef2d69e5a81d8e0f67805e469b`) are retained with the final evidence.

## Issue #153 thirteenth review corrections and repeated benchmark

### Stylesheet activation and retirement, and independent recovery authorization

The thirteenth review identified five benchmark validation gaps through six separate disposable OpenSSH experiments. Omitting the initial retention registry checks in prepare and publication preflight reduced the nested-file workload from 606 to 600 operations. Skipping stylesheet activation after the transaction marker reduced the CSS scenario from 7,284 to 7,270 operations. The two separate finalization variants omitted either the initial retirement registry read or the old stylesheet checksum read, reducing the same workload to 7,281 and 7,270 operations respectively. Substituting archived data for the authorization reads of the recovery marker and manifest reduced rollback from 1,240 to 1,218 operations. Skipping the restored-directory verification before public verification reduced rollback to 1,228 operations. The previous validator accepted these genuinely shortened measurements with their internally reconciled native and protocol counters. All protections are performed by the unchanged production implementation.

The host now requires a fresh protected absence check of the initially absent retention registry in prepare and publish/restore preflight. Prepare must independently read the authenticated previous manifest before the registry check, then verify the affected paths and directory inventory. Publish and restore must check the registry after the transaction entry gate and before the independent file and directory checks. Recovery additionally requires protected reads of the exact pending marker and authenticated previous manifest in the distinct authorization interval preceding the restore preflight. After durable marker authorization and before the first live mutation, the primary channel must observe the initial registry absence and read the authenticated prior manifest for stylesheet activation. Advancing the boundary beyond both checks ensures that subsequent reused-CSS and live-file checks cannot substitute for them, including the independent manifest check in a repeat publication.

After final SFTP verification and before any retirement registry staging or the separate pending-marker removal read, the host requires the initial retirement registry observation and the checksum of each retired immutable stylesheet expected by the isolated fixture. The existing independent registry absence and read-back immediately around its rename remain separate. Restore also requires the expected directory inventory after the first post-apply verification and stage directory cleanup and before the public HTTPS verification pass. Its final post-HTTPS directory inventory remains a separate requirement. The existing mode, file-guard, release identity, lifecycle and chronological state validation remains in force.

Five additional regression methods exercise missing or delayed registry/activation checks, retirement registry and retired stylesheet checks, missing or reordered recovery authorization observations, and missing or delayed restored directory checks. Positive synthetic reports now model the distinct registry and activation operations. All 200 previously completed observations passed the strengthened wire validation in read-only preflight. The six genuinely shortened measurements from the thirteenth review are now rejected by the revised validation. Ten additional isolated OpenSSH omitted-verification variants cover prepare, publish and restore registry checks separately; activation registry and manifest; retirement registry and stylesheet checksum; recovery authorization marker and manifest; and restored directory verification before public HTTPS. The deliberately modified variants, exact commands and incomplete result records are retained in `build/issue-153-review-retention-recovery/review-regressions/` and are excluded from the measurement matrix.

### Authenticated fixture and independent results

The verified base is `e821b7dfe16f608bc700211cba6e68de33dd235c`, including Issues #111 and #112, using authenticated [CI run 52798177728](https://github.com/zhunkoff/world-illustrated/actions/runs/52798177728) and artifact 18260678701. The 173-file authenticated source contains 27,221,540 B. Its ZIP SHA-256 is `3f25263c2d3143b734475df79a7eba8d208b34772aaa2920e6deaf453e54f0c2` and its release-manifest SHA-256 is `e7340ed8272391be086854457e671d176766253e1941728a17f2b3af3a9fa384`. Current artifact and workflow metadata returned the same identities before the run. The three deployment variant source hashes and fixture payloads are unchanged. The updated validator and the pinned Docker image are common to all variants.

The locked benchmarking image is `sha256:69c8bb2a751d8b36d636c9ee444f4c2c14f051571f8dbe3b0120864611bb0bf4`, with Python 3.13.5, Paramiko 3.5.1, OpenSSH 10.0p2 Debian-7+deb13u4 and Linux 6.12.54-linuxkit on x86_64 with 12 logical CPUs visible to the container. The sequential measurement run began at 08:05:33 UTC on 1 January 2027 and finished at 10:26:33 UTC. All profiles finished on the first attempt.

All 200 completed observations passed strengthened host verification, comprising 94 matched baseline/optimized pairs, two directory-only observations and ten smoke observations. The independent revalidation checked 17 result files and 200 recovery ZIPs totaling 175,397,486 B. Each matched pair has identical affected and canonical file checksums, final release audits, manifest identities, recovery inventories and publication/rollback content and control transfers.

The new independent `verify-retention-recovery.py` enumeration confirmed 407 early registry checks during preparation or preflight, 414 activation registry and manifest checks, 200 separate retirement registry checks, 13 retired stylesheet checksum checks, 14 recovery authorization marker and manifest checks, and 28 restored-directory checks before public verification. It checked the observed order of these boundaries for all 200 completed samples, including the independent manifest read for a repeat publication. The same enumeration passed on the preceding matrix before the timing run.

The independent `verify-transaction-gates.py` enumeration confirmed 2,648 staged-file and lock mode responses, 220 private staging directory modes and 22 new public directory modes, 407 transaction entry checks, 1,613 prepare-file checks and 1,121 prepare-directory checks, 1,870 pre-staging file checks and 1,149 pre-staging directory checks, 414 pre-record manifest and pending checks, 414 transaction gates around release-record authorization, 200 transaction gates before final SFTP verification, 600 cleanup authorization lock/pending/manifest checks and 200 authorized cleanup registry checks.

The independent `verify-file-mutation-guards.py` enumeration confirmed 4,567 existing-directory lookups before nested reads, 651 nested rename destination lookups, 32 nested removal destination lookups, 3,830 source and destination leaf checks before renames, 989 removal leaf checks, 200 final pending-marker checksum checks and 26 independent registry checks before and after 13 retention registry renames. The `verify-closure-boundaries.py` pass confirmed 407 fresh ownership checks immediately before operation-lock removal, 64 post-absence parent guards in first/final verification and 1,121 separate directory checks in the 200 completed final verification spans. The `verify-live-boundaries.py` enumeration confirmed 207 publish/restore transaction-marker checks, 1,551 fresh live path checks (1,450 checksum checks and 101 absence checks), 194 reused active stylesheet checks and 13 new active stylesheet read-backs. The existing independent replay confirmed 17,456 fresh directory guards before opens, 14,808 read closes and read checksums, 39,201 file LSTAT responses, 56 expected live deletions and 31 commands mutating section listings. All 3,366 metadata mutations succeeded, including 207 exact atomic-overwrite probes. All 5,658 failed metadata responses were NO_SUCH_FILE, including 112 precise timestamped absence observations. The 291,634 client calls and 516,429 native protocol request/response pairs contain 242,251 read/write requests and 1,960,832,329 payload bytes. All 142,876 shaped packet intervals passed RTT and rate checks (minimum margins 0.896 ms and 6.896 ms), and all 386,173 overlapping transfer windows passed shared-rate checks (minimum margin 16.372 ms). All 37 earlier negative-evidence experiments and 34 fresh OpenSSH omitted-verification regressions were rejected.

### Corrected high-delay repeat and single-file results

| Profile | Path | Baseline individual times (s) | Directory-only individual times (s) | Final individual times (s) | Baseline median (s) | Final median (s) | Change (%) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| wan-110ms | repeat | 66.647, 65.612 | — | 67.362, 67.879 | 66.129 | 67.620 | +2.3% |
| wan-110ms | single-file | 80.143, 79.999 | — | 74.985, 74.498 | 80.071 | 74.741 | -6.7% |
| wan-110ms | single-nested-file | 89.186, 89.349 | — | 78.623, 78.723 | 89.267 | 78.673 | -11.9% |
| wan-160ms | repeat | 94.131, 95.186 | — | 93.389, 93.215 | 94.658 | 93.302 | -1.4% |
| wan-160ms | single-file | 110.665, 110.652 | — | 105.992, 106.888 | 110.659 | 106.440 | -3.8% |
| wan-160ms | single-nested-file | 124.434, 127.023 | 119.132, 117.912 | 112.782, 112.411 | 125.728 | 112.597 | -10.4% |
| wan-180ms | repeat | 106.141, 106.046 | — | 107.393, 107.249 | 106.093 | 107.321 | +1.2% |
| wan-180ms | single-file | 127.061, 127.088 | — | 118.598, 118.731 | 127.075 | 118.664 | -6.6% |
| wan-180ms | single-nested-file | 142.858, 142.595 | — | 125.534, 125.762 | 142.727 | 125.648 | -12.0% |

### Calibration and setup

| Profile | Variant | Calibration | Median lstat (ms) | Min–max (ms) | 1 MiB upload (s / Mbit/s) | 1 MiB download (s / Mbit/s) |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| loopback | baseline | before | 0.165 | 0.155–0.584 | 0.972 / 8.629 | 0.273 / 30.740 |
| loopback | baseline | after | 0.162 | 0.153–0.189 | 0.972 / 8.634 | 0.252 / 33.227 |
| loopback | optimized | before | 0.167 | 0.152–0.200 | 0.961 / 8.729 | 0.267 / 31.397 |
| loopback | optimized | after | 0.157 | 0.148–0.193 | 0.960 / 8.738 | 0.259 / 32.355 |
| wan-6ms | baseline | before | 11.004 | 8.829–12.673 | 1.842 / 4.555 | 1.943 / 4.317 |
| wan-6ms | baseline | after | 10.898 | 9.331–12.827 | 1.800 / 4.661 | 1.925 / 4.358 |
| wan-6ms | optimized | before | 10.475 | 9.105–22.424 | 1.840 / 4.558 | 1.900 / 4.416 |
| wan-6ms | optimized | after | 11.754 | 8.520–12.566 | 1.793 / 4.677 | 1.967 / 4.264 |
| wan-6ms-scale | baseline | before | 10.559 | 8.576–12.824 | 1.823 / 4.602 | 1.947 / 4.307 |
| wan-6ms-scale | baseline | after | 10.367 | 8.514–12.655 | 1.860 / 4.509 | 1.948 / 4.307 |
| wan-6ms-scale | optimized | before | 11.421 | 9.498–13.244 | 1.804 / 4.649 | 1.977 / 4.243 |
| wan-6ms-scale | optimized | after | 9.989 | 8.389–11.503 | 1.825 / 4.597 | 1.928 / 4.350 |
| wan-20ms | baseline | before | 29.308 | 24.486–32.908 | 3.257 / 2.575 | 4.483 / 1.871 |
| wan-20ms | baseline | after | 26.001 | 24.187–28.388 | 3.029 / 2.769 | 4.191 / 2.001 |
| wan-20ms | optimized | before | 29.419 | 24.250–32.381 | 3.267 / 2.568 | 4.510 / 1.860 |
| wan-20ms | optimized | after | 28.686 | 23.295–33.336 | 3.215 / 2.609 | 4.416 / 1.900 |
| wan-110ms | baseline | before | 124.467 | 116.652–127.398 | 9.203 / 0.911 | 16.816 / 0.499 |
| wan-110ms | baseline | after | 122.490 | 116.556–129.579 | 9.158 / 0.916 | 16.684 / 0.503 |
| wan-110ms | optimized | before | 121.759 | 115.882–130.797 | 9.167 / 0.915 | 16.768 / 0.500 |
| wan-110ms | optimized | after | 121.931 | 112.596–127.826 | 9.129 / 0.919 | 16.628 / 0.504 |
| wan-160ms | baseline | before | 169.952 | 167.190–175.043 | 12.161 / 0.690 | 23.290 / 0.360 |
| wan-160ms | baseline | after | 175.617 | 164.252–182.514 | 12.518 / 0.670 | 24.005 / 0.349 |
| wan-160ms | directory-only | before | 170.876 | 167.182–174.297 | 12.194 / 0.688 | 23.317 / 0.360 |
| wan-160ms | directory-only | after | 169.003 | 164.156–174.112 | 12.207 / 0.687 | 23.249 / 0.361 |
| wan-160ms | optimized | before | 169.561 | 163.929–174.321 | 12.197 / 0.688 | 23.333 / 0.360 |
| wan-160ms | optimized | after | 175.216 | 165.203–183.098 | 12.555 / 0.668 | 24.044 / 0.349 |
| wan-180ms | baseline | before | 197.114 | 189.195–203.016 | 13.952 / 0.601 | 26.704 / 0.314 |
| wan-180ms | baseline | after | 193.874 | 188.785–202.442 | 14.003 / 0.599 | 26.771 / 0.313 |
| wan-180ms | optimized | before | 194.603 | 188.948–201.028 | 13.952 / 0.601 | 26.939 / 0.311 |
| wan-180ms | optimized | after | 194.968 | 183.985–202.576 | 13.999 / 0.599 | 26.756 / 0.314 |

The nested-file phase counts below include both commands. Each cell gives total client calls (lstat/normalize), median summed SFTP seconds and median elapsed SFTP seconds. Phase medians are calculated independently across individual samples.

| Profile | Phase | Baseline calls / sum / elapsed | Directory-only calls / sum / elapsed | Final calls / sum / elapsed |
| --- | --- | ---: | ---: | ---: |
| wan-110ms | other | 54 (23/17) / 6.977 / 6.977 | — | 60 (25/21) / 7.698 / 7.698 |
| wan-110ms | preparation_backup | 140 (67/47) / 18.552 / 18.552 | — | 125 (56/43) / 21.894 / 15.065 |
| wan-110ms | staging_publish | 304 (140/95) / 39.502 / 39.502 | — | 289 (129/91) / 42.817 / 36.013 |
| wan-110ms | verification | 96 (45/33) / 13.283 / 13.283 | — | 84 (36/30) / 22.122 / 8.291 |
| wan-110ms | finalization | 48 (24/14) / 6.503 / 6.503 | — | 48 (24/14) / 6.435 / 6.435 |
| wan-160ms | other | 54 (23/17) / 9.784 / 9.784 | 54 (23/17) / 9.831 / 9.831 | 60 (25/21) / 11.057 / 11.057 |
| wan-160ms | preparation_backup | 140 (67/47) / 25.840 / 25.840 | 125 (56/43) / 23.582 / 23.582 | 125 (56/43) / 31.614 / 21.516 |
| wan-160ms | staging_publish | 304 (140/95) / 56.240 / 56.240 | 289 (129/91) / 53.383 / 53.383 | 289 (129/91) / 61.810 / 51.997 |
| wan-160ms | verification | 96 (45/33) / 18.846 / 18.846 | 84 (36/30) / 16.717 / 16.717 | 84 (36/30) / 31.484 / 11.831 |
| wan-160ms | finalization | 48 (24/14) / 9.160 / 9.160 | 48 (24/14) / 9.131 / 9.131 | 48 (24/14) / 9.285 / 9.285 |
| wan-180ms | other | 54 (23/17) / 11.126 / 11.126 | — | 60 (25/21) / 12.334 / 12.334 |
| wan-180ms | preparation_backup | 140 (67/47) / 29.729 / 29.729 | — | 125 (56/43) / 35.373 / 24.060 |
| wan-180ms | staging_publish | 304 (140/95) / 63.694 / 63.694 | — | 289 (129/91) / 68.957 / 57.954 |
| wan-180ms | verification | 96 (45/33) / 21.347 / 21.347 | — | 84 (36/30) / 35.462 / 13.304 |
| wan-180ms | finalization | 48 (24/14) / 10.353 / 10.353 | — | 48 (24/14) / 10.397 / 10.397 |

Median exclusive phase wall times for the nested-file workload (seconds). Other includes work outside the explicit phases of each command, including SSH setup; the separately timed local handoff is listed below.

| Profile | Phase | Baseline | Directory-only | Final |
| --- | --- | ---: | ---: | ---: |
| wan-110ms | other | 9.848 | — | 11.323 |
| wan-110ms | preparation_backup | 18.838 | — | 15.352 |
| wan-110ms | staging_publish | 39.641 | — | 36.130 |
| wan-110ms | verification | 14.378 | — | 9.375 |
| wan-110ms | finalization | 6.559 | — | 6.490 |
| wan-160ms | other | 13.628 | 13.692 | 16.016 |
| wan-160ms | preparation_backup | 26.158 | 23.897 | 21.814 |
| wan-160ms | staging_publish | 56.392 | 53.531 | 52.132 |
| wan-160ms | verification | 20.331 | 18.208 | 13.293 |
| wan-160ms | finalization | 9.216 | 9.188 | 9.338 |
| wan-180ms | other | 15.463 | — | 17.826 |
| wan-180ms | preparation_backup | 30.028 | — | 24.345 |
| wan-180ms | staging_publish | 63.833 | — | 58.086 |
| wan-180ms | verification | 22.991 | — | 14.933 |
| wan-180ms | finalization | 10.409 | — | 10.454 |

Per-phase operation counts for the 160 ms nested scenario are shown as baseline → directory-only → final. The two samples in each variant have the same counts.

| Operation | Other | Preparation and backup | Staging and publication | Verification | Finalization |
| --- | ---: | ---: | ---: | ---: | ---: |
| `chmod` | 1 → 1 → 1 | 1 → 1 → 1 | 5 → 5 → 5 | 0 → 0 → 0 | 0 → 0 → 0 |
| `close` | 4 → 4 → 4 | 8 → 8 → 8 | 19 → 19 → 19 | 6 → 6 → 6 | 3 → 3 → 3 |
| `lstat` | 23 → 23 → 25 | 67 → 56 → 56 | 140 → 129 → 129 | 45 → 36 → 36 | 24 → 24 → 24 |
| `mkdir` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `normalize` | 17 → 17 → 21 | 47 → 43 → 43 | 95 → 91 → 91 | 33 → 30 → 30 | 14 → 14 → 14 |
| `open` | 4 → 4 → 4 | 8 → 8 → 8 | 19 → 19 → 19 | 6 → 6 → 6 | 3 → 3 → 3 |
| `posix_rename` | 0 → 0 → 0 | 0 → 0 → 0 | 3 → 3 → 3 | 0 → 0 → 0 | 0 → 0 → 0 |
| `read` | 3 → 3 → 3 | 7 → 7 → 7 | 14 → 14 → 14 | 6 → 6 → 6 | 3 → 3 → 3 |
| `remove` | 1 → 1 → 1 | 1 → 1 → 1 | 1 → 1 → 1 | 0 → 0 → 0 | 1 → 1 → 1 |
| `rename` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `rmdir` | 0 → 0 → 0 | 0 → 0 → 0 | 1 → 1 → 1 | 0 → 0 → 0 | 0 → 0 → 0 |
| `write` | 1 → 1 → 1 | 1 → 1 → 1 | 5 → 5 → 5 | 0 → 0 → 0 | 0 → 0 → 0 |

| Profile | Variant | SSH connections (count / median s) | SFTP session opens (count / median s) | Local artifact handoff, median s | Public HTTP union, median s |
| --- | --- | ---: | ---: | ---: | ---: |
| wan-110ms | baseline | 2 / 2.068 | 2 / 0.759 | 0.003 | 0.986 |
| wan-110ms | optimized | 2 / 2.069 | 4 / 1.513 | 0.003 | 0.988 |
| wan-160ms | baseline | 2 / 2.748 | 2 / 1.049 | 0.004 | 1.369 |
| wan-160ms | directory-only | 2 / 2.770 | 2 / 1.050 | 0.006 | 1.377 |
| wan-160ms | optimized | 2 / 2.795 | 4 / 2.118 | 0.003 | 1.373 |
| wan-180ms | baseline | 2 / 3.106 | 2 / 1.189 | 0.003 | 1.537 |
| wan-180ms | optimized | 2 / 3.092 | 4 / 2.357 | 0.003 | 1.536 |

Repeat, nested and root operation counts and transferred bytes in the WAN scenarios (15 materials). The per-variant observations agree across the two profiles and both repetitions.

| Variant | Path | Total | lstat | normalize | open/close | read/write | mkdir/rmdir | chmod | posix_rename/rename/remove | Content up/down (B) | Control up/down (B) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| baseline | repeat | 463 | 214 | 138 | 32/32 | 26/6 | 1/1 | 6 | 2/1/4 | 0 / 42,690 | 20,133 / 198,900 |
| baseline | single-file | 562 | 259 | 166 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 89 / 43,261 | 20,133 / 198,900 |
| baseline | single-nested-file | 642 | 299 | 206 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 7,651 / 94,263 | 20,133 / 198,900 |
| directory-only | single-nested-file | 600 | 268 | 195 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 7,651 / 94,263 | 20,133 / 198,900 |
| optimized | repeat | 464 | 211 | 142 | 32/32 | 26/6 | 1/1 | 6 | 2/1/4 | 0 / 42,690 | 20,133 / 198,900 |
| optimized | single-file | 563 | 256 | 170 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 89 / 43,261 | 20,133 / 198,900 |
| optimized | single-nested-file | 606 | 270 | 199 | 40/40 | 33/7 | 1/1 | 7 | 3/1/4 | 7,651 / 94,263 | 20,133 / 198,900 |

### Repeated matched scenario matrix and scaling

The entries list every individual measured active interval. The operation and content-transfer counts are invariant within each set of repetitions. Recovery integrity is verified separately in the interrupted scenario.

| Profile | Materials | Scenario | Baseline times (s) | Final times (s) | Median change | Baseline → final calls | Content up/down (B), baseline → final |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| loopback | 15 | repeat | 0.749, 0.712, 0.747 | 0.761, 0.740, 0.741 | -0.9% | 463 → 464 | 0 / 42,690 (both) |
| loopback | 15 | single-file | 0.774, 0.740, 0.777 | 0.775, 0.772, 0.745 | -0.3% | 562 → 563 | 89 / 43,261 (both) |
| loopback | 15 | single-nested-file | 0.786, 0.789, 0.781 | 0.786, 0.784, 0.768 | -0.3% | 642 → 606 | 7,651 / 94,263 (both) |
| loopback | 15 | guide-update | 4.710, 4.732, 4.718 | 5.600, 4.469, 4.533 | -3.9% | 1655 → 1456 | 1,327,490 / 9,334,224 (both) |
| loopback | 15 | interrupted | 3.430, 3.388, 3.402 | 3.252, 3.267, 3.281 | -4.0% | 1014 → 915 | 1,327,490 / 5,429,975 (both) |
| loopback | 15 | guide-update-large | 18.696, 18.509, 18.446 | 18.167, 18.195, 17.961 | -1.8% | 1655 → 1456 | 5,960,817 / 41,767,513 (both) |
| loopback | 15 | guide-add | 3.291, 3.263, 3.387 | 3.272, 4.392, 3.264 | -0.6% | 2064 → 1899 | 1,367,258 / 4,299,016 (both) |
| loopback | 16 | guide-delete | 3.614, 3.687, 2.610 | 2.510, 2.488, 3.655 | -30.6% | 2094 → 1779 | 38,638 / 5,627,636 (both) |
| loopback | 15 | css | 4.581, 3.528, 3.968 | 2.984, 3.564, 3.165 | -20.2% | 9314 → 7284 | 475,821 / 3,356,277 (both) |
| loopback | 100 | repeat | 1.942, 1.994, 2.019 | 2.005, 1.963, 1.939 | -1.5% | 463 → 464 | 0 / 42,690 (both) |
| loopback | 100 | single-file | 1.955, 1.965, 1.926 | 2.113, 2.029, 2.010 | +3.8% | 562 → 563 | 89 / 43,261 (both) |
| loopback | 100 | single-nested-file | 1.988, 1.988, 1.997 | 1.993, 2.005, 1.991 | +0.2% | 642 → 606 | 7,651 / 94,263 (both) |
| loopback | 100 | guide-update | 5.925, 5.835, 5.849 | 5.720, 5.780, 5.581 | -2.2% | 1655 → 1456 | 1,327,490 / 9,334,224 (both) |
| loopback | 100 | guide-update-large | 19.175, 19.212, 19.185 | 19.755, 19.222, 18.759 | +0.2% | 1655 → 1456 | 5,960,817 / 41,767,513 (both) |
| loopback | 1000 | repeat | 16.310, 16.433, 16.462 | 17.335, 17.124, 16.280 | +4.2% | 463 → 464 | 0 / 42,690 (both) |
| loopback | 1000 | single-file | 18.855, 18.933, 18.698 | 18.965, 19.335, 18.808 | +0.6% | 562 → 563 | 89 / 43,261 (both) |
| loopback | 1000 | single-nested-file | 18.479, 18.974, 19.282 | 20.328, 19.519, 19.517 | +2.9% | 642 → 606 | 7,651 / 94,263 (both) |
| loopback | 1000 | guide-update | 22.799, 23.783, 23.251 | 23.409, 23.314, 23.385 | +0.6% | 1655 → 1456 | 1,327,490 / 9,334,224 (both) |
| loopback | 1000 | guide-update-large | 37.101, 36.349, 37.064 | 36.536, 36.184, 36.246 | -2.2% | 1655 → 1456 | 5,960,817 / 41,767,513 (both) |
| wan-6ms | 15 | repeat | 6.980, 6.934 | 6.896, 6.852 | -1.2% | 463 → 464 | 0 / 42,690 (both) |
| wan-6ms | 15 | single-file | 8.211, 8.235 | 7.707, 7.593 | -7.0% | 562 → 563 | 89 / 43,261 (both) |
| wan-6ms | 15 | single-nested-file | 9.191, 9.087 | 7.948, 7.983 | -12.8% | 642 → 606 | 7,651 / 94,263 (both) |
| wan-6ms | 15 | guide-update | 40.913, 40.673 | 34.176, 33.852 | -16.6% | 1655 → 1456 | 1,327,490 / 9,334,224 (both) |
| wan-6ms | 15 | guide-update-large | 111.938, 109.650 | 89.846, 88.446 | -19.5% | 1655 → 1456 | 5,960,817 / 41,767,513 (both) |
| wan-6ms | 15 | guide-add | 36.136, 36.023 | 27.597, 27.489 | -23.7% | 2064 → 1899 | 1,367,258 / 4,299,016 (both) |
| wan-6ms | 15 | css | 117.932, 118.301 | 72.762, 78.855 | -35.8% | 9314 → 7284 | 475,821 / 3,356,277 (both) |
| wan-6ms-scale | 100 | single-file | 10.584 | 10.110 | -4.5% | 562 → 563 | 89 / 43,261 (both) |
| wan-6ms-scale | 100 | single-nested-file | 11.559 | 10.413 | -9.9% | 642 → 606 | 7,651 / 94,263 (both) |
| wan-6ms-scale | 1000 | single-file | 38.516 | 38.708 | +0.5% | 562 → 563 | 89 / 43,261 (both) |
| wan-6ms-scale | 1000 | single-nested-file | 41.389 | 41.821 | +1.0% | 642 → 606 | 7,651 / 94,263 (both) |
| wan-20ms | 15 | css | 275.965 | 198.059 | -28.2% | 9314 → 7284 | 475,821 / 3,356,277 (both) |

| Materials | Scenario | Baseline → final control upload (B) | Baseline → final control download (B) | Manifest before/after (B) |
| ---: | --- | ---: | ---: | ---: |
| 15 | repeat | 20,133 → 20,133 | 198,900 → 198,900 | 19,772/19,772 |
| 15 | single-file | 20,133 → 20,133 | 198,900 → 198,900 | 19,772/19,772 |
| 15 | single-nested-file | 20,133 → 20,133 | 198,900 → 198,900 | 19,772/19,772 |
| 100 | repeat | 96,463 → 96,463 | 962,200 → 962,200 | 96,102/96,102 |
| 100 | single-file | 96,463 → 96,463 | 962,200 → 962,200 | 96,102/96,102 |
| 100 | single-nested-file | 96,463 → 96,463 | 962,200 → 962,200 | 96,102/96,102 |
| 1000 | repeat | 904,663 → 904,663 | 9,044,200 → 9,044,200 | 904,302/904,302 |
| 1000 | single-file | 904,663 → 904,663 | 9,044,200 → 9,044,200 | 904,302/904,302 |
| 1000 | single-nested-file | 904,663 → 904,663 | 9,044,200 → 9,044,200 | 904,302/904,302 |

| Interrupted rollback (15 materials) | Baseline individual times (s) | Final individual times (s) | Baseline → final calls |
| --- | ---: | ---: | ---: |
| loopback | 3.950, 3.975, 3.984 | 3.981, 3.898, 3.924 | 1400 → 1240 |

### Interpretation and production limitations

The 15-material nested-file baseline requires 642 SFTP operations, the directory-only variant requires 600 and the optimized implementation requires 606. The corresponding baseline and optimized root-file counts are 562 and 563, and repeat counts are 463 and 464. Both variants retain identical content and control transfer vectors in all matched workloads. The 15-, 100- and 1,000-material small-delta observations retain collection-independent content transfers and client operation counts, with larger manifest/control metadata at greater collection sizes. The strengthened validation runs outside the measured commands and leaves the measured deployment implementation and authenticated fixture bytes unchanged.

Nested-file medians improved from 89.267 to 78.673 s at nominal 110 ms (11.9%), from 125.728 to 112.597 s at 160 ms (10.4%), and from 142.727 to 125.648 s at 180 ms (12.0%). The directory-only 160 ms median was 118.522 s. Repeat publication medians increased by 2.3% at 110 ms and 1.2% at 180 ms, and decreased by 1.4% at 160 ms. Root-file medians improved by 6.7%, 3.8% and 6.6% respectively. The 160 ms optimized nested observations meet the 120 s budget, with actual median LSTAT calibration of 169.561–175.216 ms. Both nominal 180 ms optimized nested-file observations (125.534 and 125.762 s) exceed the budget by 5.534 and 5.762 s, with actual median LSTAT calibration of 194.603–194.968 ms. The maximum measured optimized times at the current collection size were 107.393 s for repeat, 118.731 s for root single-file, 34.176 s for guide update, 89.846 s for large-guide update, 27.597 s for guide addition and 198.059 s for CSS. Nominal 20 ms CSS improved from 275.965 to 198.059 s (28.2%) and 9,314 → 7,284 operations. The 100-material nominal 6 ms root and nested observations improved by 4.5% and 9.9%, while the 1,000-material observations increased by 0.5% and 1.0%. Loopback results include increases in the 100-material root (3.8%), nested (0.2%) and large-guide (0.2%) medians and in the 1,000-material repeat (4.2%), root (0.6%), nested (2.9%) and guide-update (0.6%) medians. These short local timings vary between runs, and the scaled WAN scenarios have only one observation each. Sampling variability and realized calibration differences limit the precision of small changes. Individual times, operation counts, traffic and calibration are retained above.

The five new validation defects are corrected and the complete revised validation suite passes. Representative protected production measurements, including a real nested-file change and a repeat publication with exact active-job timing, artifact identities and independent public integrity audit, are still required for the outstanding production criteria. Previously observed production timing remains applicable as context. Issues #153, #149 and #120 remain open. No production deployment was initiated for these corrections.

### Retained evidence and reproduction

The source snapshots, full result files, commands, ordinary and negative verification logs, and exact recovery archives are retained in `build/issue-153-review-retention-recovery`. The common launcher SHA-256 is `bfc6e488346e28b0039b98878393ba0deb08f7f9f07563722f4216af5169a127`; the new common benchmark hash and unchanged deployment variant hashes are recorded below. Regression test source SHA-256 is `53cef8f0302c3e12591e613926652d9c081e92b0f0a7774d1bddcb44efd428d3`.

| Evidence file | SHA-256 |
| --- | --- |
| `comparison.md` | `758469a4d53836cd364e639ca8d4ef9186eb63d03cd38fd435d6aeb9b657fa88` |
| `evidence-manifest.md` | `7829601ea1ecf0ffb2c895de3f0f3df68b5d80c9e9c90d11b5a82f548b4f3437` |
| `verify-evidence.log` | `369d28229a8544e200c9cabcc3c48e618ccb4efbafaf2a6da4f54d1be5ce65a6` |
| `verify-live-boundaries.log` | `d9cd673c0e6272763fe95269447bd396296c0b2eecb8df9eab765873975e746a` |
| `verify-closure-boundaries.log` | `84d7c2f71996576f8ff4a4fd81ae464d76178cf16ba76640723a13d36608f306` |
| `verify-file-mutation-guards.log` | `1d6309c48fa1f6140bdb4c49f8e83b98fd6148823548aec4d9bd739871b68f84` |
| `verify-transaction-gates.log` | `e5845dd3eb86bb19814ff42942d737c9a6e3e6a45c419beb9c784869db1020d1` |
| `verify-retention-recovery.log` | `8baa94f079a5c0b9ab6b0d84a2feb7a568aa5fcb948ddfe0ae98598d5f98eeb7` |
| `verify-negative-evidence.log` | `5e85d82d9f0308d65b1770748c4bd790f08982f52928e95ba0f45942ba9b2e8e` |
| `review-regressions.log` | `30818198481b2896c0bfbfef693cafc489386ba5d0884f69670760d52925bb30` |
| `targeted-tests.log` | `f96eba852a144cba645f0e120cec64f0c545bfc7adcd9cc4577acd8d7b116f1d` |
| `preflight.log` | `9e43c48ba6113c9d0c1434a318adad87fd0a55d376cdfba293e68beec71855c5` |
| `previous-retention-recovery.log` | `8baa94f079a5c0b9ab6b0d84a2feb7a568aa5fcb948ddfe0ae98598d5f98eeb7` |

To reproduce the complete measurement sequence, retain a fresh result directory, the authenticated inputs and matching source snapshots and use `run-all.sh` and `run-matrix.sh`. The separate boundary enumerations use `verify-live-boundaries.py`, `verify-closure-boundaries.py`, `verify-file-mutation-guards.py`, `verify-transaction-gates.py` and `verify-retention-recovery.py`. Keep each complete JSON report and all its adjacent run-specific recovery ZIPs.

| Result | Samples | Host verification | SHA-256 | Recovery ZIP bytes | ZIP inventory SHA-256 |
| --- | ---: | --- | --- | ---: | --- |
| `baseline/loopback.json` | 57 | complete | `47eb520ddee4468021aa48395d823e799fe1f7fd3b8b541a1a0369fef978418e` | 72,571,733 | `5af5ba4bb8fe5fdba23b21796cb8789cabcb4f5a6d7c0452e78b5fd020247679` |
| `baseline/wan-6ms.json` | 14 | complete | `4fa44b72ffc085a14bd4aa1ac7ec0fa245109165a1c3db78d9eb7852c2cb5358` | 10,445,452 | `f440f6416a7b923272ce7310f7a375c4c0f9bd0d1ade6b4d38804c20f4eb1e60` |
| `baseline/wan-6ms-scale.json` | 4 | complete | `2f76d05228f0f72331dada888354d885f882a3cb8997e55c94ddcbdc29d09dde` | 3,163,668 | `ebec15641efdb43bcdcfdee6b0342db7208205e2044f2f4d2f6e5c7ed1c65cd9` |
| `baseline/wan-20ms.json` | 1 | complete | `d073eeae7d5c22a2e1765af7d6aa8854d527374c59aa0ad70d4f2b9be4bc066e` | 180,848 | `a6736e83ab6be825283bd080e873925fe510d01b3929b5450ec5ba17919eb8af` |
| `baseline/wan-110ms.json` | 6 | complete | `1062d81d81db79329b612ab26e01a83649008c4bb5ba8124fcee6a54f2eb59e7` | 155,320 | `cc9d91cc8eac7430dd46497a27dd31f7e9a87222c0af348ca4e5ef42daa24f1f` |
| `baseline/wan-160ms.json` | 6 | complete | `98d25cf14bce7ca19479a74f51a45d632564506d5997de3f9ab3013de65a7833` | 155,320 | `8ae50ee6b9136d32c42ff7b04f74e41132019721ff9219673112f71b29bc7453` |
| `baseline/wan-180ms.json` | 6 | complete | `e5daabe6f8ee72eb763a346fb68085ee724ae094bd1b7947b6b69f9b03d14111` | 155,320 | `71ac0edfff9cedda831c4ce93699b8d75c9bba0ff014f5fd488e32a34539dd86` |
| `optimized/loopback.json` | 57 | complete | `78762c27288c3f1945cc0507428c9f034097202c39df6495514ab4b2adca21d3` | 72,571,733 | `26b53e9ba7370141903575aee695d7984a14bc3862a09e0ab1b61de4f400bbeb` |
| `optimized/wan-6ms.json` | 14 | complete | `60e4dd8155b2ef4c67a7da8ec2e10967d7d15a9d203f64aa84f7f612052585a5` | 10,445,452 | `4b957a2a9c6bda8b37042ed33df6cbd62f5f226f5fd4902680b30506e5fc569e` |
| `optimized/wan-6ms-scale.json` | 4 | complete | `7132d921a2829b3437580bdc6bcd5d430911df455ab8ef349d5054338638b4ee` | 3,163,668 | `ae7abdbc8126f63a7784b993d6b4833cfee2257a5cd6ab6314cafd55a91c4f64` |
| `optimized/wan-20ms.json` | 1 | complete | `52bd38ee1c8352a9814b6fcca1c34b301cd56e1fe1fdee9bc793929a9b73930d` | 180,848 | `328a22294e72f27bc53d1070802e896563d57f65c9d93d75d0bf422368a26d38` |
| `optimized/wan-110ms.json` | 6 | complete | `709441955fd334bf44edc64cbcc23ad0f771f9b2648aef7715c5359a9cb58d60` | 155,320 | `27e3e4c550ffa723a6c657cfcc6f838b29fda64c5bbc7fdb6defcca773b60eb1` |
| `optimized/wan-160ms.json` | 6 | complete | `2e8805e8fd841401b58de0a982521e34c98161858f16fc675e86ca666a00abf7` | 155,320 | `a3a83ed032bbe196cdf6a6a56226b75eb3edaf53a949d27e9027803bb164aabc` |
| `optimized/wan-180ms.json` | 6 | complete | `62613039c9d907ff6f21ac26a34f9bc12f51d36a149fe0e14e8b3b2edb4010da` | 155,320 | `f5aa3be86a63becd9959881f0da07e6a71777d8fec28d438ac7e5832418261bc` |
| `directory-only/wan-160ms.json` | 2 | complete | `43fb499b8a4df44059d474a57650bf9c86f9b8c2a6445264ab9c93f55425ea56` | 55,060 | `8dc378a092b697bbc7e52d3d54c230cf6356d50cd0477b162c0f16463c69af34` |
| `baseline/smoke.json` | 3 | complete | `568ecebc0e5fda0d2601fc0d246510027861eaf51010f5b20ea831059fe17588` | 77,660 | `8bf5e26d4f3190d63a667ca8f4fd73bf7f8ab2ab86d109ed7c4f26df5b3514e5` |
| `optimized/smoke.json` | 7 | complete | `312a894b111bd813be4d7af33aab32c0f2117ea66bca88a6cc228e431608be10` | 1,609,444 | `e20e80c6fa86312458ecbec75d4119eb202f8dd5ac16a4eb51fce981368280e1` |

| Source variant | `deploy_site.py` SHA-256 | `benchmark_deployment.py` SHA-256 |
| --- | --- | --- |
| baseline | `c7f71ac13f03ecf9f32719b03e582a4d2afaaf2ac53b4f724f1cbd26d7c6f31f` | `07b3e9dbd55cebf6a6bcc3b585262ee59ca36bde8ea236544d32482711f7946d` |
| directory-only | `a84dd88bdb19f63cba461b93c42a03d69de157a852e57356607b086bb46d8748` | `07b3e9dbd55cebf6a6bcc3b585262ee59ca36bde8ea236544d32482711f7946d` |
| optimized | `9e7ed93e3b47d0be3fbd2b70504f3702635bb72f85c95a4fa420e98204cbb587` | `07b3e9dbd55cebf6a6bcc3b585262ee59ca36bde8ea236544d32482711f7946d` |

### Regression and CI-equivalent verification after the thirteenth review

The targeted runtime regression suite passed all 270 tests in 41.449 s (log SHA-256 `f96eba852a144cba645f0e120cec64f0c545bfc7adcd9cc4577acd8d7b116f1d`). The complete local CI-equivalent site job verified the pinned build recipe, built the isolated `linux/amd64` image `sha256:10c83b58267dfa210717c09304e46dac755effd26776e0ad633985fd684c07fc`, and ran `just build check reproducibility` with networking disabled. All 343 Python tests passed (99.919 s), site validation passed for all 15 materials in both languages, and all five reproducibility comparisons passed across the complete 173-path inventory.

| Reproducibility check | Expected differences | Removed | Added |
| --- | ---: | ---: | ---: |
| Independent clean build | 0 | 0 | 0 |
| CSS change | 51 | 1 | 1 |
| Single material change | 10 | 0 | 0 |
| Base path override | 51 | 0 | 0 |
| Independent preview build | 0 | 0 | 0 |

All five generated navigation, analytics and redirect JavaScript tests passed under Node.js `v25.9.0`. The complete generated site matches the authenticated [CI artifact 18260678701](https://github.com/zhunkoff/world-illustrated/actions/runs/52798177728) across all 173 relative paths and SHA-256 values. The `artifact-digest` command returned `e7340ed8272391be086854457e671d176766253e1941728a17f2b3af3a9fa384`, exactly matching the authenticated source manifest. Complete build/check/reproducibility log SHA-256 is `8dd35381dcc8389b359a2ade1d91494b7f9ac768c15cbdab01ea75e3728fead7`, JavaScript log SHA-256 is `4b496c3ee03b2d9e00ff0a40a64b9ae0797ac288e309fa04fd67a1b775398e05` and verified output inventory SHA-256 is `17ab7ae7f59bee7dbf80705c1206717008bbdd9ed4d6d5324d4fabbf9299e7d0`.

The separate deployment runtime job built image `sha256:7093ab897c392470c1a5da8d8db7fee5ac263700b9e026c65bfa9ac33c6101a8`, packaged the archive (SHA-256 `c9bb5651b7e2b732dd694d978e4e7cb31c8245456542e6d0efbad4a0774f947b`), verified and loaded it through the deployment wrapper and passed the recovery-metrics smoke test. All 140 network-isolated runtime tests passed (13.423 s, log SHA-256 `bf953f4e8549aed4633bf62f235f93458e7ce1cf9e8aa5653cfd03738dbfc7c4`). Both real OpenSSH directory-substitution regressions passed on all three channels and the outside directory remained intact. The genuine production connection policy verified files using one, two and three channels on disposable servers configured for `MaxSessions` 1, 2 and 10 (log SHA-256 `12f97e2304aa1d3cc7157130b5d83859e011808e910a827589fb02b26cf34a28`). Reproducible commands and logs are retained in `run-all.sh`, `run-ci.sh` and `ci/`. Hosted GitHub CI on a committed integrated revision remains a delivery step.

### Repeated private staging experiment

The additional staging comparison used the same disposable OpenSSH transport at nominal 160 ms with a verified median `lstat` RTT of 170.783 ms. Both variants staged the identical 7,651 B nested HTML payload, 19,772 B commit-bound manifest and two empty probe files. Trial order alternated. Checks covered exclusive creation, read-back hashes, mode bits, atomic probe rename and full private-directory cleanup. Common channel setup and private directory creation/cleanup were outside each timed interval.

| Private staging variant | Individual times (s) | Median (s) | Median summed SFTP (s) | Median SFTP union (s) | Calls |
| --- | --- | ---: | ---: | ---: | ---: |
| Serial | 13.530, 13.908, 13.971 | 13.908 | 13.885 | 13.885 | 77 |
| Two channels | 13.372, 13.836, 13.868 | 13.836 | 25.520 | 13.830 | 77 |

All six trials passed with identical operation and traffic vectors. The two-channel median was 0.072 s (0.52%) faster, while summed SFTP durations increased substantially during overlap. The result supports retaining serial private staging with the existing mutation and recovery boundaries. The script `staging-evaluation.py` and its raw log `optimized/staging-evaluation.log` (SHA-256 `aa22c0ef69e8b413bb763e9403929238b7934aa56b2c77d70a94c49676505839`) are retained with the final evidence.
