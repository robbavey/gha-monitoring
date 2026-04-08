#!/bin/bash
# Sets up the Kibana data view, runtime fields, and dashboard.
# Run this after `docker compose up -d` and Kibana is healthy.
set -e

KIBANA="http://localhost:5601"

echo "Waiting for Kibana..."
until curl -sf "$KIBANA/api/status" > /dev/null 2>&1; do sleep 2; done
echo "Kibana is up."

# Create data view
echo "Creating data view..."
curl -sf -X POST "$KIBANA/api/data_views/data_view" \
  -H 'kbn-xsrf: true' -H 'Content-Type: application/json' \
  -d '{"data_view":{"id":"ci-traces","title":"traces-apm-*","timeFieldName":"@timestamp","name":"CI Traces"}}' \
  > /dev/null 2>&1 || echo "  (data view already exists, skipping)"

# Create runtime fields
echo "Creating runtime fields..."
for field in stack_version is_snapshot repo_short test_type; do
  curl -s -X DELETE "$KIBANA/api/data_views/data_view/ci-traces/runtime_field/$field" \
    -H 'kbn-xsrf: true' > /dev/null 2>&1 || true
done

curl -sf -X POST "$KIBANA/api/data_views/data_view/ci-traces/runtime_field" \
  -H 'kbn-xsrf: true' -H 'Content-Type: application/json' -d @- > /dev/null <<'EOF'
{"name":"stack_version","runtimeField":{"type":"keyword","script":{"source":"if (doc['labels.ci_github_workflow_job_name'].size() > 0) { def name = doc['labels.ci_github_workflow_job_name'].value; def m = /ES\\s+([\\w.]+)/.matcher(name); if (m.find()) { emit(m.group(1)); } }"}}}
EOF

curl -sf -X POST "$KIBANA/api/data_views/data_view/ci-traces/runtime_field" \
  -H 'kbn-xsrf: true' -H 'Content-Type: application/json' -d @- > /dev/null <<'EOF'
{"name":"is_snapshot","runtimeField":{"type":"keyword","script":{"source":"if (doc['labels.ci_github_workflow_job_name'].size() > 0) { def name = doc['labels.ci_github_workflow_job_name'].value; if (name.contains('Snapshot')) { emit('true'); } else { emit('false'); } }"}}}
EOF

curl -sf -X POST "$KIBANA/api/data_views/data_view/ci-traces/runtime_field" \
  -H 'kbn-xsrf: true' -H 'Content-Type: application/json' -d @- > /dev/null <<'EOF'
{"name":"repo_short","runtimeField":{"type":"keyword","script":{"source":"if (doc['labels.scm_git_repo'].size() > 0) { def repo = doc['labels.scm_git_repo'].value; if (repo.contains('/')) { emit(repo.substring(repo.indexOf('/')+1)); } else { emit(repo); } }"}}}
EOF

curl -sf -X POST "$KIBANA/api/data_views/data_view/ci-traces/runtime_field" \
  -H 'kbn-xsrf: true' -H 'Content-Type: application/json' -d @- > /dev/null <<'EOF'
{"name":"test_type","runtimeField":{"type":"keyword","script":{"source":"if (doc['labels.ci_github_workflow_job_name'].size() > 0) { def name = doc['labels.ci_github_workflow_job_name'].value; if (name.contains('Secure Integration')) { emit('secure-integration'); } else if (name.contains('Integration')) { emit('integration'); } else if (name.contains('Performance')) { emit('performance'); } else { emit('unit'); } }"}}}
EOF

echo "  stack_version, is_snapshot, repo_short, test_type"

# Create dashboard
echo "Creating dashboard..."
python3 "$(dirname "$0")/create-dashboard.py"

echo ""
echo "Done. Open Kibana: http://localhost:5601/app/dashboards#/view/ci-monitoring-dashboard"
