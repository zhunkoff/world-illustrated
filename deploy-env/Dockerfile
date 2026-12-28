FROM debian:trixie-slim@sha256:8aa5a7bf5a1955bddbe7d74fcdd0b91ab30e74362a8b73af672b0481b35b44a0

LABEL org.opencontainers.image.source="https://github.com/zhunkoff/world-illustrated" \
      org.opencontainers.image.description="The World, Illustrated deployment runtime"

ENV LANG=C.UTF-8 LC_ALL=C.UTF-8 TZ=UTC
SHELL ["/bin/bash", "-e", "-o", "pipefail", "-c"]

# Build from the same signed Debian snapshot as the reference build image.
# Prepare this small runtime before production approval; it needs no secrets.
COPY debian.sources /etc/apt/sources.list.d/debian.sources
RUN apt-get -o APT::Update::Error-Mode=any -o Acquire::Retries=3 update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        ca-certificates gh python3 python3-paramiko \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /usr/local/share/world-illustrated-deploy-env \
    && dpkg-query -W -f='${binary:Package}\t${Version}\n' | sort \
        > /usr/local/share/world-illustrated-deploy-env/packages.tsv

WORKDIR /work
CMD ["python3", "--version"]
