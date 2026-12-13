#!/usr/bin/env python3
"""Create an idempotent demo data view and log dashboard in Kibana 8.15."""
import json
import os
import urllib.request

base = os.environ.get("KIBANA_URL", "http://127.0.0.1:15601").rstrip("/")

def save(kind, object_id, attributes, references=None):
    body = json.dumps({"attributes": attributes, "references": references or []}).encode()
    request = urllib.request.Request(f"{base}/api/saved_objects/{kind}/{object_id}?overwrite=true",
                                     data=body, headers={"Content-Type": "application/json", "kbn-xsrf": "spe-devops"}, method="POST")
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)

save("index-pattern", "spe-logs", {"title": "spe-logs-*", "timeFieldName": "@timestamp"})
vis = {"title": "Application log events over time", "type": "histogram", "params": {
    "type": "histogram", "grid": {"categoryLines": False},
    "categoryAxes": [{"id": "CategoryAxis-1", "type": "category", "position": "bottom", "show": True,
                      "scale": {"type": "linear"}, "labels": {"show": True}, "title": {}}],
    "valueAxes": [{"id": "ValueAxis-1", "name": "LeftAxis-1", "type": "value", "position": "left",
                   "show": True, "scale": {"type": "linear", "mode": "normal"}, "labels": {"show": True},
                   "title": {"text": "Events"}}],
    "seriesParams": [{"show": "true", "type": "histogram", "mode": "stacked", "data": {"label": "Count", "id": "1"},
                      "valueAxis": "ValueAxis-1", "drawLinesBetweenPoints": True, "showCircles": True}],
    "addTooltip": True, "addLegend": True, "legendPosition": "right"},
    "aggs": [{"id": "1", "enabled": True, "type": "count", "schema": "metric", "params": {}},
             {"id": "2", "enabled": True, "type": "date_histogram", "schema": "segment",
              "params": {"field": "@timestamp", "interval": "auto", "min_doc_count": 1}}]}
search = {"indexRefName": "kibanaSavedObjectMeta.searchSourceJSON.index", "query": {"language": "kuery", "query": ""}, "filter": []}
save("visualization", "spe-log-events", {"title": vis["title"], "visState": json.dumps(vis),
     "uiStateJSON": "{}", "kibanaSavedObjectMeta": {"searchSourceJSON": json.dumps(search)}},
     [{"name": "kibanaSavedObjectMeta.searchSourceJSON.index", "type": "index-pattern", "id": "spe-logs"}])
panel = {"version": "8.15.5", "type": "visualization", "panelIndex": "1", "embeddableConfig": {},
         "gridData": {"x": 0, "y": 0, "w": 48, "h": 18, "i": "1"}, "panelRefName": "panel_1"}
save("dashboard", "spe-application-logs", {"title": "SPE application logs", "description": "Learner API and gateway events over time",
     "panelsJSON": json.dumps([panel]), "optionsJSON": json.dumps({"useMargins": True, "hidePanelTitles": False}),
     "timeRestore": False, "kibanaSavedObjectMeta": {"searchSourceJSON": json.dumps({"query": {"language": "kuery", "query": ""}, "filter": []})}},
     [{"name": "panel_1", "type": "visualization", "id": "spe-log-events"}])
print("Created data view and dashboard: " + base + "/app/dashboards#/view/spe-application-logs")
