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
