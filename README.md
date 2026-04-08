# CI Monitoring POC

POC for monitoring logstash-plugins GitHub Actions CI using an Elastic Stack + OpenTelemetry.

## How it works

```
GitHub webhooks → ngrok → OTel Collector → APM Server → Elasticsearch → Kibana
```

GitHub sends webhook events (workflow_run, workflow_job) to an [OpenTelemetry Collector](https://github.com/v1v/opentelemetry-github-actions-receiver) that converts them to traces. Traces go through APM Server into Elasticsearch. Kibana dashboards visualize the data.

This is the same approach the `elastic` org uses internally via [observability-robots](https://github.com/elastic/observability-robots/blob/main/docs/teams/ci/opentelemetry-collector-github-actions.md).

**Key properties:**
- Push model — webhooks, no polling. Zero changes to workflows.
- Each workflow run = a trace (transaction). Each job step = a span.
- Matrix parameters (stack version, snapshot) are embedded in the job name string. Runtime fields in Kibana extract them.

## What's in the dashboard

| Panel | Use case |
|-------|----------|
| CI Health Overview (donut) | Overall pass/fail rate across all plugins |
| Job Results by Repository (table) | Failing jobs by repo, branch, matrix cell |
| Results by Stack Version (bar) | Which stack versions are breaking |
| Workflow Runs Over Time (bar) | Trends over time |
| Job Duration by Matrix Cell (bar) | Slow jobs |
| Potential Flaky Tests (table) | Same SHA + job with different outcomes |

## Setup

### Prerequisites

- Docker
- [ngrok](https://ngrok.com/) (`brew install ngrok`)
- GitHub PAT with `actions:read` on the target org
- Admin access to configure webhooks on the repos

### 1. Configure

Edit `.env` — set `GITHUB_TOKEN` to your PAT.

### 2. Start the stack

```bash
docker compose up -d
```

Wait ~30s for Elasticsearch to become healthy.

### 3. Set up Kibana

```bash
./setup-kibana.sh
```

This creates the data view, runtime fields, and dashboard.

### 4. Start ngrok

In a separate terminal:

```bash
ngrok http 19418
```

### 5. Configure webhooks

On each repo (Settings → Webhooks → Add webhook):

- **Payload URL:** `https://<your-ngrok-url>/events`
- **Content type:** `application/json`
- **Secret:** `logstash-ci-poc` (or whatever you set in `.env`)
- **Events:** Workflow jobs, Workflow runs

### 6. Trigger a build and check the dashboard

```bash
open "http://localhost:5601/app/dashboards#/view/ci-monitoring-dashboard"
```

## Files

```
.env                  # GitHub token + webhook secret (don't commit real tokens)
docker-compose.yml    # ES, Kibana, APM Server, OTel Collector
otel-config.yml       # OTel Collector pipeline config
setup-kibana.sh       # Creates data view, runtime fields, dashboard
create-dashboard.py   # Dashboard definition (called by setup-kibana.sh)
```

## Limitations / known gaps

- Matrix parameters (stack version, snapshot) are extracted from the job name string via regex. This works for our naming convention but isn't structured data from GitHub.
- Flaky test detection only works at the job level (same SHA + same job name with different conclusions). It doesn't look inside test results.
- The "ships with Logstash" filter isn't implemented. Would need a lookup index mapping repo → tier.
- ngrok free tier URLs change on restart — you'd need to update webhooks each time (or use a paid ngrok plan / deploy this somewhere permanent).
- Log receiver (port 19419) is configured but log pipeline visualization isn't in the dashboard yet.
