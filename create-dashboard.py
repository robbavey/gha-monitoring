#!/usr/bin/env python3
"""
Create CI monitoring dashboard with by-value (inline) Lens panels.
No separate Lens saved objects needed — everything is embedded in the dashboard.
"""
import json
import os
import subprocess

KIBANA = os.environ.get("KIBANA_URL", "http://localhost:5601")
ELASTIC_API_KEY = os.environ.get("ELASTIC_API_KEY", "")
DATA_VIEW_ID = "ci-traces"

def make_terms(label, field, size=10, order_col="col-count"):
    return {
        "label": label, "dataType": "string", "operationType": "terms",
        "sourceField": field, "isBucketed": True, "scale": "ordinal",
        "params": {"size": size, "orderBy": {"type": "column", "columnId": order_col}, "orderDirection": "desc", "otherBucket": False, "missingBucket": False}
    }

def make_count(label="Count"):
    return {"label": label, "dataType": "number", "operationType": "count", "isBucketed": False, "scale": "ratio", "sourceField": "___records___", "params": {}}

def make_date(label="Time"):
    return {"label": label, "dataType": "date", "operationType": "date_histogram", "sourceField": "@timestamp", "isBucketed": True, "scale": "interval", "params": {"interval": "auto", "includeEmptyRows": True}}

def make_layer(columns, column_order):
    return {"indexPatternId": DATA_VIEW_ID, "columns": columns, "columnOrder": column_order, "incompleteColumns": {}}

def make_lens_panel(panel_id, title, grid, vis_type, vis_config, layer_config, query=""):
    """Create a by-value Lens panel for embedding in dashboard."""
    state = {
        "visualization": vis_config,
        "query": {"query": query, "language": "kuery"},
        "filters": [],
        "datasourceStates": {"formBased": {"layers": {"layer1": layer_config}}},
        "adHocDataViews": {},
        "internalReferences": []
    }
    return {
        "type": "lens",
        "gridData": grid,
        "panelIndex": panel_id,
        "title": title,
        "embeddableConfig": {
            "attributes": {
                "title": title,
                "visualizationType": vis_type,
                "state": state,
                "references": [
                    {"id": DATA_VIEW_ID, "name": "indexpattern-datasource-layer-layer1", "type": "index-pattern"}
                ]
            },
            "hidePanelTitles": False
        }
    }

# ─── Panels ───

JOB_QUERY = 'processor.event: span AND (labels.ci_github_workflow_job_step_name: "Run tests" OR labels.ci_github_workflow_job_step_name: "Run integration tests" OR labels.ci_github_workflow_job_step_name: "Run secure integration tests")'
TXN_QUERY = "processor.event: transaction"

panels = []

# 1. CI Health Overview (donut)
panels.append(make_lens_panel("p1", "CI Health Overview - Workflow Outcomes",
    {"x": 0, "y": 0, "w": 24, "h": 15, "i": "p1"}, "lnsPie",
    {"shape": "donut", "layers": [{"layerId": "layer1", "primaryGroups": ["col-outcome"], "metrics": ["col-count"], "layerType": "data", "numberDisplay": "percent", "categoryDisplay": "default", "legendDisplay": "default"}]},
    make_layer({"col-outcome": make_terms("Outcome", "event.outcome", 5), "col-count": make_count("Workflow Runs")}, ["col-outcome", "col-count"]),
    TXN_QUERY
))

# 2. Job Results by Repository (table)
panels.append(make_lens_panel("p2", "Job Results by Repository",
    {"x": 24, "y": 0, "w": 24, "h": 15, "i": "p2"}, "lnsDatatable",
    {"layerId": "layer1", "layerType": "data", "columns": [{"columnId": "col-repo"}, {"columnId": "col-job"}, {"columnId": "col-result"}, {"columnId": "col-branch"}, {"columnId": "col-count"}]},
    make_layer({
        "col-repo": make_terms("Repository", "repo_short", 20),
        "col-job": make_terms("Job", "labels.ci_github_workflow_job_name", 30),
        "col-result": make_terms("Result", "labels.ci_github_workflow_job_conclusion", 5),
        "col-branch": make_terms("Branch", "labels.ci_github_workflow_job_head_branch", 10),
        "col-count": make_count("Count")
    }, ["col-repo", "col-job", "col-result", "col-branch", "col-count"]),
    JOB_QUERY
))

# 3. Results by Stack Version (stacked bar)
panels.append(make_lens_panel("p3", "Results by Stack Version",
    {"x": 0, "y": 15, "w": 24, "h": 15, "i": "p3"}, "lnsXY",
    {"legend": {"isVisible": True, "position": "right"}, "preferredSeriesType": "bar_stacked", "valueLabels": "hide",
     "layers": [{"layerId": "layer1", "accessors": ["col-count"], "xAccessor": "col-version", "splitAccessor": "col-result", "layerType": "data", "seriesType": "bar_stacked"}]},
    make_layer({
        "col-version": make_terms("Stack Version", "stack_version", 10),
        "col-result": make_terms("Result", "labels.ci_github_workflow_job_conclusion", 5),
        "col-count": make_count("Jobs")
    }, ["col-version", "col-result", "col-count"]),
    JOB_QUERY
))

# 4. Workflow Runs Over Time (stacked bar)
panels.append(make_lens_panel("p4", "Workflow Runs Over Time",
    {"x": 24, "y": 15, "w": 24, "h": 15, "i": "p4"}, "lnsXY",
    {"legend": {"isVisible": True, "position": "right"}, "preferredSeriesType": "bar_stacked", "valueLabels": "hide",
     "layers": [{"layerId": "layer1", "accessors": ["col-count"], "xAccessor": "col-date", "splitAccessor": "col-outcome", "layerType": "data", "seriesType": "bar_stacked"}]},
    make_layer({
        "col-date": make_date(),
        "col-outcome": make_terms("Outcome", "event.outcome", 5),
        "col-count": make_count("Runs")
    }, ["col-date", "col-outcome", "col-count"]),
    TXN_QUERY
))

# 5. Job Duration (horizontal bar)
panels.append(make_lens_panel("p5", "Job Duration by Matrix Cell",
    {"x": 0, "y": 30, "w": 48, "h": 15, "i": "p5"}, "lnsXY",
    {"legend": {"isVisible": True, "position": "right"}, "preferredSeriesType": "bar_horizontal", "valueLabels": "hide",
     "layers": [{"layerId": "layer1", "accessors": ["col-dur"], "xAccessor": "col-job", "splitAccessor": "col-result", "layerType": "data", "seriesType": "bar_horizontal"}]},
    make_layer({
        "col-job": make_terms("Job", "labels.ci_github_workflow_job_name", 30),
        "col-result": make_terms("Result", "labels.ci_github_workflow_job_conclusion", 5),
        "col-dur": {"label": "Avg Duration (μs)", "dataType": "number", "operationType": "average", "sourceField": "span.duration.us", "isBucketed": False, "scale": "ratio", "params": {}}
    }, ["col-job", "col-result", "col-dur"]),
    JOB_QUERY
))

# 6. Flaky Tests (table)
panels.append(make_lens_panel("p6", "Potential Flaky Tests (Same SHA, Different Outcomes)",
    {"x": 0, "y": 45, "w": 48, "h": 15, "i": "p6"}, "lnsDatatable",
    {"layerId": "layer1", "layerType": "data", "columns": [{"columnId": "col-repo"}, {"columnId": "col-sha"}, {"columnId": "col-job"}, {"columnId": "col-distinct"}, {"columnId": "col-count"}]},
    make_layer({
        "col-repo": make_terms("Repository", "repo_short", 20),
        "col-sha": make_terms("Commit SHA", "labels.ci_github_workflow_job_head_sha", 20),
        "col-job": make_terms("Job", "labels.ci_github_workflow_job_name", 30),
        "col-distinct": {"label": "Distinct Results", "dataType": "number", "operationType": "unique_count", "sourceField": "labels.ci_github_workflow_job_conclusion", "isBucketed": False, "scale": "ratio", "params": {}},
        "col-count": make_count("Run Count")
    }, ["col-repo", "col-sha", "col-job", "col-distinct", "col-count"]),
    JOB_QUERY
))

# ─── Dashboard NDJSON (single object, by-value panels) ───
dashboard = {
    "id": "ci-monitoring-dashboard",
    "type": "dashboard",
    "typeMigrationVersion": "10.3.0",
    "coreMigrationVersion": "8.8.0",
    "attributes": {
        "title": "Plugin CI Monitoring",
        "description": "CI monitoring for logstash-plugins GHA workflows",
        "panelsJSON": json.dumps(panels),
        "optionsJSON": json.dumps({"useMargins": True, "syncColors": False, "syncCursor": True, "syncTooltips": False, "hidePanelTitles": False}),
        "timeRestore": True,
        "timeTo": "now",
        "timeFrom": "now-7d",
        "refreshInterval": {"pause": True, "value": 60000},
        "kibanaSavedObjectMeta": {
            "searchSourceJSON": json.dumps({"query": {"query": "", "language": "kuery"}, "filter": []})
        }
    },
    "references": [
        {"id": DATA_VIEW_ID, "name": "p1:indexpattern-datasource-layer-layer1", "type": "index-pattern"},
        {"id": DATA_VIEW_ID, "name": "p2:indexpattern-datasource-layer-layer1", "type": "index-pattern"},
        {"id": DATA_VIEW_ID, "name": "p3:indexpattern-datasource-layer-layer1", "type": "index-pattern"},
        {"id": DATA_VIEW_ID, "name": "p4:indexpattern-datasource-layer-layer1", "type": "index-pattern"},
        {"id": DATA_VIEW_ID, "name": "p5:indexpattern-datasource-layer-layer1", "type": "index-pattern"},
        {"id": DATA_VIEW_ID, "name": "p6:indexpattern-datasource-layer-layer1", "type": "index-pattern"},
    ]
}

import tempfile
ndjson_path = tempfile.mktemp(suffix=".ndjson")
with open(ndjson_path, "w") as f:
    f.write(json.dumps(dashboard) + "\n")

print(f"Generated 1 dashboard object (by-value panels) in {ndjson_path}")

cmd = ["curl", "-s", "-X", "POST",
       f"{KIBANA}/api/saved_objects/_import?overwrite=true",
       "-H", "kbn-xsrf: true",
       "--form", f"file=@{ndjson_path}"]
if ELASTIC_API_KEY:
    cmd += ["-H", f"Authorization: ApiKey {ELASTIC_API_KEY}"]
result = subprocess.run(cmd, capture_output=True, text=True)

resp = json.loads(result.stdout)
print(json.dumps(resp, indent=2))

if resp.get("success"):
    print(f"\nDashboard: {KIBANA}/app/dashboards#/view/ci-monitoring-dashboard")
else:
    print("\nFAILED")

os.unlink(ndjson_path)
