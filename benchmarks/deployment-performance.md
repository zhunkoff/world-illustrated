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
