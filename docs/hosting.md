# Hosting the demo

A free, read-only demo on Google Cloud Run: business F's dashboard and
client report, built from the bundled sample. Back to the
[README](../README.md).

## What it serves

The image in [`deploy/demo/`](../deploy/demo/) installs rapid-mmm with the
`report` extra from PyPI, builds the pages once, and keeps only the
finished files:

- `/` the dashboard ([dashboard.md](dashboard.md)), from business F's
  report run (`report_2026-12-23.json`, the three models the default sample
  loads in the pinned 0.12.2, with their grades), with links to the
  report;
- `/report/report.html` and `/report/report.pdf`, the client report, and
  `/report/report.json`, the slide model the report writes beside them.

In the demo build only (`deploy/demo/label.py`, not the package), the
dashboard, the report's HTML and the first page of its PDF open with one
line: "Demo: business F is a synthetic sample, not a real client's data."

The build also writes a gzip copy of each HTML and JSON file. When the
browser accepts gzip, the server sends that copy (`Content-Encoding: gzip`,
the page's own `Content-Type`, `Vary: Accept-Encoding`); otherwise the
file as it is. Measured on 2026-12-25 on the pages with three models, built
with the image's commands from the 0.12.2 wheel on my laptop (Python 3.13,
Windows), not in the image itself:

| File | As it is | Gzipped |
|---|---|---|
| dashboard (`index.html`) | 4,319,623 bytes | 1,212,596 bytes (28%) |
| report (`report.html`) | 686,195 bytes | 108,885 bytes (16%) |
| slide model (`report.json`) | 311,399 bytes | 45,693 bytes (15%) |

The PDF (292,000 bytes) is already compressed and goes out as it is.

The running container is Python's standard library and those files
(`deploy/demo/serve.py`). It answers GET and HEAD only; any other method
gets 405, and a folder without an `index.html` gets 404 (no listings), as
does a `.gz` copy asked for by name. It
has no MCP server, no upload, no form, no API key and no user data, and it
writes nothing: the files are read-only to the non-root user it runs as.
The dashboard loads Chart.js from jsDelivr, as the published page does;
everything else comes from the container.

The demo is synthetic data only. Cloud Run's own request logs (Cloud
Logging) record each visitor's IP address and user agent; the demo itself
keeps nothing.

The root [`Dockerfile`](../Dockerfile) is a different image (the MCP server
over stdio, which registries build from), so the demo has its own folder:
`gcloud run deploy --source` builds the Dockerfile in the folder it is
given, and Google's docs give no flag for a Dockerfile under another name.

## Try it locally

```powershell
docker build -t rapid-mmm-demo deploy/demo
```

```powershell
docker run --rm -p 8080:8080 -e PORT=8080 rapid-mmm-demo
```

Then open `http://localhost:8080/`. `--build-arg VERSION=…` picks another
published release (default `0.12.2`; an earlier one also needs its own run
file, below). The first build took about
12 minutes on my laptop, most of it installing packages and writing the
report; the runtime image holds none of those packages.

## Deploy to Cloud Run

Run these from the repository's root, with the
[gcloud CLI](https://cloud.google.com/sdk/docs/install) signed in to an
account with billing set up. Replace `PROJECT_ID` with your project and
`REGION` with a Tier 1 region such as `us-central1`, `us-east1` or
`europe-west1` (cheaper rates, and the free tier is priced at Tier 1).

```powershell
gcloud config set project PROJECT_ID
```

```powershell
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com
```

```powershell
gcloud run deploy rapid-mmm-demo --source deploy/demo --region REGION --allow-unauthenticated --min-instances 0 --max-instances 2 --cpu 1 --memory 512Mi --cpu-throttling --timeout 30s --port 8080
```

```powershell
gcloud run services describe rapid-mmm-demo --region REGION --format "value(status.url)"
```

The first deploy uploads `deploy/demo/`, builds it with Cloud Build and
stores the image in an Artifact Registry repository it creates, named
`cloud-run-source-deploy`, in `REGION`. The build's service account (by
default the Compute Engine default service account) needs the
`roles/run.builder` role.

What each setting does:

| Flag | Why |
|---|---|
| `--min-instances 0` | scales to zero: nothing runs, and nothing is billed, between visits |
| `--max-instances 2` | caps the cost of a burst of traffic |
| `--cpu 1` `--memory 512Mi` | one instance serves many visitors at once (Cloud Run's default concurrency); below 1 vCPU Cloud Run allows only one request per instance |
| `--cpu-throttling` | request-based billing: CPU is billed only while a request is handled (Cloud Run's default, set explicitly) |
| `--timeout 30s` | a file answer takes milliseconds; a stuck request ends early |
| `--allow-unauthenticated` | anyone with the address can read the pages |
| `--port 8080` | the port the container listens on (`$PORT`) |

Concurrency is left at Cloud Run's default, so each of the two instances
handles many requests at once; a large page being sent to one visitor
doesn't hold the instance for the next. I didn't size it below 1 vCPU:
there Cloud Run requires a concurrency of 1, so two instances would serve
only two visitors at a time.

### If the deploy refuses public access

A project under the "domain restricted sharing" organization policy can't
grant access to `allUsers`, so `--allow-unauthenticated` fails. Google's
documented alternative turns the invoker check off instead:

```powershell
gcloud run deploy rapid-mmm-demo --source deploy/demo --region REGION --no-invoker-iam-check --min-instances 0 --max-instances 2 --cpu 1 --memory 512Mi --cpu-throttling --timeout 30s --port 8080
```

An administrator can forbid that too (`constraints/run.managed.requireInvokerIam`).

## Cost

Request-based billing has a monthly free tier (checked 2026-12-23 on
[Cloud Run pricing](https://cloud.google.com/run/pricing)): 180,000
vCPU-seconds, 360,000 GiB-seconds and 2 million requests. Under
request-based billing an instance is billed while it handles requests, and
requests handled at the same time share that time, so a demo's traffic
should stay well inside it.

To verify before relying on it:

- that the free tier applies in the region you chose (the pricing page
  lists us-central1, us-east1, europe-west1 and others under request-based
  billing, but doesn't say the list is exhaustive);
- Cloud Build's free build minutes and Artifact Registry's free storage
  (the image is 199 MB in local Docker), which these steps also use and
  which I didn't check;
- Cloud Run's default concurrency per instance: the `gcloud run deploy`
  reference doesn't state the number.

A [budget alert](https://cloud.google.com/billing/docs/how-to/budgets) on
the project is a cheap safety net.

## Update or remove it

To publish a new release, change `VERSION` in `deploy/demo/Dockerfile` and
run the same `gcloud run deploy` command again. If that release ships
another report run for business F, change the run's file name there in the
same commit: 0.12.2 ships `report_2026-12-23.json`, where 0.12.1.post1
shipped `report_2026-12-19.json`.

To remove everything:

```powershell
gcloud run services delete rapid-mmm-demo --region REGION
```

```powershell
gcloud artifacts repositories delete cloud-run-source-deploy --location REGION
```

Deleting the service leaves its images in Artifact Registry, hence the
second command. Delete the repository only if nothing else in the project
deploys from source to that region.

## Sources

Checked 2026-12-23:
[deploying from source](https://cloud.google.com/run/docs/deploying-source-code),
[`gcloud run deploy`](https://cloud.google.com/sdk/gcloud/reference/run/deploy),
[CPU limits](https://cloud.google.com/run/docs/configuring/services/cpu),
[billing settings](https://cloud.google.com/run/docs/configuring/billing-settings),
[public access](https://cloud.google.com/run/docs/authenticating/public),
[managing services](https://cloud.google.com/run/docs/managing/services),
[pricing](https://cloud.google.com/run/pricing).
