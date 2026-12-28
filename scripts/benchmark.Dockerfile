# check=skip=InvalidDefaultArgInFrom
ARG BUILD_ENV_IMAGE
FROM ${BUILD_ENV_IMAGE}
ARG BUILD_ENV_IMAGE
ENV BENCHMARK_BUILD_ENV_IMAGE=${BUILD_ENV_IMAGE}

# Use the same signed Debian snapshot as the reference build. The test daemon
# and its throwaway keys are created only at runtime in an isolated container.
RUN apt-get -o APT::Update::Error-Mode=any -o Acquire::Retries=2 update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        openssh-server python3-paramiko iproute2 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /work
