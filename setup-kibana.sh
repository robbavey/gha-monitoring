#!/bin/bash
# Sets up the Kibana data view, runtime fields, and dashboard.
# Reads KIBANA_URL and ELASTIC_API_KEY from .env (or environment).
set -e

# Load .env if present
if [ -f "$(dirname "$0")/.env" ]; then
  set -a; source "$(dirname "$0")/.env"; set +a
fi

KIBANA="${KIBANA_URL:-http://localhost:5601}"
AUTH=()
if [ -n "$ELASTIC_API_KEY" ]; then
  AUTH=(-H "Authorization: ApiKey ${ELASTIC_API_KEY}")
fi

echo "Waiting for Kibana at $KIBANA..."
until curl -sf "${AUTH[@]}" "$KIBANA/api/status" > /dev/null 2>&1; do sleep 2; done
echo "Kibana is up."

# Create data view
echo "Creating data view..."
curl -sf "${AUTH[@]}" -X POST "$KIBANA/api/data_views/data_view" \
  -H 'kbn-xsrf: true' -H 'Content-Type: application/json' \
  -d '{"data_view":{"id":"ci-traces","title":"traces-apm-*","timeFieldName":"@timestamp","name":"CI Traces"}}' \
  > /dev/null 2>&1 || echo "  (data view already exists, skipping)"

# Create runtime fields
echo "Creating runtime fields..."
for field in stack_version is_snapshot repo_short test_type; do
  curl -s "${AUTH[@]}" -X DELETE "$KIBANA/api/data_views/data_view/ci-traces/runtime_field/$field" \
    -H 'kbn-xsrf: true' > /dev/null 2>&1 || true
done

curl -sf "${AUTH[@]}" -X POST "$KIBANA/api/data_views/data_view/ci-traces/runtime_field" \
  -H 'kbn-xsrf: true' -H 'Content-Type: application/json' -d @- > /dev/null <<'EOF'
{"name":"stack_version","runtimeField":{"type":"keyword","script":{"source":"if (doc['labels.ci_github_workflow_job_name'].size() > 0) { def name = doc['labels.ci_github_workflow_job_name'].value; def m = /ES\\s+([\\w.]+)/.matcher(name); if (m.find()) { emit(m.group(1)); } }"}}}
EOF

curl -sf "${AUTH[@]}" -X POST "$KIBANA/api/data_views/data_view/ci-traces/runtime_field" \
  -H 'kbn-xsrf: true' -H 'Content-Type: application/json' -d @- > /dev/null <<'EOF'
{"name":"is_snapshot","runtimeField":{"type":"keyword","script":{"source":"if (doc['labels.ci_github_workflow_job_name'].size() > 0) { def name = doc['labels.ci_github_workflow_job_name'].value; if (name.contains('Snapshot')) { emit('true'); } else { emit('false'); } }"}}}
EOF

curl -sf "${AUTH[@]}" -X POST "$KIBANA/api/data_views/data_view/ci-traces/runtime_field" \
  -H 'kbn-xsrf: true' -H 'Content-Type: application/json' -d @- > /dev/null <<'EOF'
{"name":"repo_short","runtimeField":{"type":"keyword","script":{"source":"if (doc['labels.scm_git_repo'].size() > 0) { def repo = doc['labels.scm_git_repo'].value; if (repo.contains('/')) { emit(repo.substring(repo.indexOf('/')+1)); } else { emit(repo); } }"}}}
EOF

curl -sf "${AUTH[@]}" -X POST "$KIBANA/api/data_views/data_view/ci-traces/runtime_field" \
  -H 'kbn-xsrf: true' -H 'Content-Type: application/json' -d @- > /dev/null <<'EOF'
{"name":"test_type","runtimeField":{"type":"keyword","script":{"source":"if (doc['labels.ci_github_workflow_job_name'].size() > 0) { def name = doc['labels.ci_github_workflow_job_name'].value; if (name.contains('Secure Integration')) { emit('secure-integration'); } else if (name.contains('Integration')) { emit('integration'); } else if (name.contains('Performance')) { emit('performance'); } else { emit('unit'); } }"}}}
EOF

echo "  stack_version, is_snapshot, repo_short, test_type"

# Create dashboard
echo "Creating dashboard..."
KIBANA_URL="$KIBANA" ELASTIC_API_KEY="$ELASTIC_API_KEY" \
  python3 "$(dirname "$0")/create-dashboard.py"

echo ""
echo "Done. Open Kibana: $KIBANA/app/dashboards#/view/ci-monitoring-dashboard"
