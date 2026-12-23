# Rapid MMM's hosted demo: business F's dashboard and client report, built
# once from the bundled sample and served read-only. No MCP server, no
# uploads, no API keys, no user data. docs/hosting.md has the Cloud Run steps.
#
#   docker build -t rapid-mmm-demo deploy/demo
#   docker run --rm -p 8080:8080 -e PORT=8080 rapid-mmm-demo
#
# Its own folder, not the root Dockerfile: that one is the MCP server image
# (and what registries build from), and gcloud run deploy --source builds the
# Dockerfile in the folder it is given. Installs the released package from
# PyPI, so VERSION must be a published release.

# Build stage: install rapid-mmm with the report extra and write the pages.
FROM python:3.12-slim-bookworm AS build
ARG VERSION=0.12.1.post1
RUN pip install --no-cache-dir "rapid-mmm[report]==${VERSION}"
RUN set -e; \
    RUN_FILE="$(python -c 'import pathlib, rapid_mmm; print(pathlib.Path(rapid_mmm.__file__).parent / "sample_data" / "business_f" / "report_2026-12-19.json")')"; \
    rapid-mmm report "$RUN_FILE" --out /site/report --formats html,pdf; \
    rapid-mmm dashboard --run "$RUN_FILE" --out /site \
      --title "Rapid MMM demo: business F (synthetic data)" \
      --link "Client report" report/report.html \
      --link "Client report (PDF)" report/report.pdf
# Demo build only: a line on the dashboard and the report's first page saying
# the data is a synthetic sample. The package's pages don't change.
COPY label.py label.py
RUN python label.py /site
# A gzip copy beside each text file, for serve.py to send when the browser
# accepts gzip (-n: no name or time in the file, so rebuilds match).
RUN find /site -type f \( -name '*.html' -o -name '*.js' -o -name '*.css' -o -name '*.json' \) \
      -exec gzip -9 -k -n {} + \
 && find /site -type f -exec ls -l {} +

# Runtime stage: Python's standard library and the finished files only.
FROM python:3.12-slim-bookworm
LABEL org.opencontainers.image.title="rapid-mmm hosted demo" \
      org.opencontainers.image.description="Business F's dashboard and client report, read-only" \
      org.opencontainers.image.licenses="MIT"
COPY --from=build /site /site
COPY serve.py /app/serve.py
RUN useradd --no-create-home --shell /usr/sbin/nologin app \
 && chmod -R a-w /site /app
USER app
ENV PORT=8080
EXPOSE 8080
CMD ["python", "-I", "/app/serve.py", "/site"]
