# TaskForge pipeline image. Mount the host Docker socket and this repository at the same
# absolute path (see docker-compose.yml) so Harbor's bind mounts resolve on the host.
FROM python:3.12-slim

RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
       git make ca-certificates curl \
    && install -m 0755 -d /etc/apt/keyrings \
    && curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc \
    && echo "deb [signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/debian bookworm stable" \
       > /etc/apt/sources.list.d/docker.list \
    && apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
       docker-ce-cli docker-compose-plugin \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/taskforge
COPY pyproject.toml README.md ./
COPY taskforge ./taskforge
RUN pip install --no-cache-dir -e ".[harbor]" \
    && git config --global --add safe.directory '*'

ENTRYPOINT ["taskforge"]
CMD ["--help"]
