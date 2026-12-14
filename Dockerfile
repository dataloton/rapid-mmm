# Rapid MMM: the MCP server and the client report only. No modelling engine
# (Meridian, PyMC-Marketing, Robyn, hb) is installed: fit elsewhere and mount
# the export folders. The all-engines image is planned for v0.13.
#
#   docker build -t rapid-mmm .
#   docker run -i --rm rapid-mmm                     # the MCP server over stdio
#   docker run --rm -v "$PWD:/work" --entrypoint rapid-mmm-report rapid-mmm --help
#
# Keep results with a volume: --mount type=volume,src=rapid-mmm-data,dst=/data
# -e RAPID_MMM_HOME=/data. Installs the released package from PyPI, so
# VERSION must be a published release.
FROM python:3.12-slim-bookworm
ARG VERSION=0.11.3
LABEL org.opencontainers.image.title="rapid-mmm (server and report only)" \
      org.opencontainers.image.description="Rapid MMM's MCP server and client report; no modelling engines" \
      org.opencontainers.image.licenses="MIT"
RUN pip install --no-cache-dir "rapid-mmm[report]==${VERSION}" \
 && useradd --create-home app
USER app
WORKDIR /work
ENTRYPOINT ["rapid-mmm-server"]
