#!/usr/bin/env bash
set -euo pipefail

image=${DEPLOYMENT_RUNTIME_IMAGE:?Missing verified deployment runtime image ID}
[[ "$image" =~ ^sha256:[0-9a-f]{64}$ ]] || { printf 'Invalid deployment runtime image ID\n' >&2; exit 1; }

case "${1:?Expected load or run}" in
  load)
    archive=${2:?Missing deployment runtime archive}
    checksum=${DEPLOYMENT_RUNTIME_ARCHIVE_SHA256:?Missing deployment runtime archive digest}
    [[ "$checksum" =~ ^[0-9a-f]{64}$ ]] || { printf 'Invalid deployment runtime archive digest\n' >&2; exit 1; }
    actual_checksum=$(sha256sum "$archive" | cut -d ' ' -f 1) || exit 1
    [[ "$actual_checksum" == "$checksum" ]] || { printf 'Deployment runtime archive digest mismatch\n' >&2; exit 1; }
    loaded=$(docker image load --input "$archive") || exit 1
    printf '%s\n' "$loaded"
    # Packaging saves precisely one image by its immutable ID, without a tag.
    loaded_images=$(printf '%s\n' "$loaded" | grep '^Loaded image') || exit 1
    [[ "$loaded_images" == "Loaded image ID: $image" ]] || { printf 'Loaded deployment runtime differs from the verified ID\n' >&2; exit 1; }
    [[ "$(docker image inspect --format '{{.Id}}' "$image")" == "$image" ]] || exit 1
    [[ "$(docker image inspect --format '{{.Architecture}}' "$image")" == amd64 ]] || exit 1
    [[ "$(docker image inspect --format '{{.Os}}' "$image")" == linux ]] || exit 1
    printf 'Deployment runtime image ID: %s\nDeployment runtime archive SHA-256: %s\n' "$image" "$checksum"
    printf 'Deployment runtime loaded and verified in %s s\n' "$SECONDS"
    ;;
  run)
    shift
    run_directory=${RUNNER_TEMP:?Missing runner temporary directory}/world-illustrated-deployment
    summary=${GITHUB_STEP_SUMMARY:?Missing GitHub step summary path}
    mkdir -p "$run_directory" || exit 1
    touch "$summary" || exit 1
    # Mount the checked-out code and downloaded site read-only. Only the run's
    # backup/metrics directory and the current step summary are writable.
    exec docker run --rm --pull=never --platform linux/amd64 --read-only --tmpfs /tmp:rw,nosuid,nodev \
      --user "$(id -u):$(id -g)" \
      --volume "$PWD:/work:ro" --volume "$run_directory:/run-data:rw" \
      --volume "$summary:/step-summary:rw" \
      --env HOME=/tmp --env GH_CONFIG_DIR=/tmp/gh-config --env GITHUB_STEP_SUMMARY=/step-summary \
      --env GH_TOKEN --env SFTP_USERNAME --env SFTP_PRIVATE_KEY \
      --env GITHUB_ACTIONS --env GITHUB_REPOSITORY --env GITHUB_RUN_ID --env GITHUB_RUN_ATTEMPT \
      --env GITHUB_SHA --env GITHUB_REF --env GITHUB_JOB --env GITHUB_WORKFLOW_REF \
      "$image" python3 -B scripts/deploy_site.py "$@"
    ;;
  *)
    printf 'Unknown deployment runtime command: %s\n' "$1" >&2
    exit 2
    ;;
esac
