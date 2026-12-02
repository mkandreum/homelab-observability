"""Generate the Grafana dashboard JSON (dashboards as code).

Run:  python grafana/build_dashboard.py
Writes grafana/provisioning/dashboards/json/homelab-overview.json
"""
import json
from pathlib import Path

DS = {"type": "prometheus", "uid": "prometheus"}
FS = 'type=~"ext4|xfs|btrfs|zfs"'
DISK = 'device!~"loop.*|ram.*|sr.*"'  # hide snap loop devices, ramdisks, CD-ROM
RATE = "$__rate_interval"

_next_id = 0


def pid():
    global _next_id
    _next_id += 1
    return _next_id


def target(expr, legend="", ref="A", instant=False, table=False):
    t = {"datasource": DS, "expr": expr, "legendFormat": legend, "refId": ref}
    if instant:
        t["instant"] = True
        t["range"] = False
    if table:
        t["format"] = "table"
    return t


def row(title, y):
    return {"type": "row", "title": title, "id": pid(), "collapsed": False,
            "gridPos": {"h": 1, "w": 24, "x": 0, "y": y}, "panels": []}


def stat(title, expr, unit, x, y, w=4, thresholds=(70, 85), desc="", decimals=1, mappings=None):
    panel = {
        "type": "stat", "title": title, "id": pid(), "datasource": DS, "description": desc,
        "gridPos": {"h": 4, "w": w, "x": x, "y": y},
        "targets": [target(expr)],
        "options": {"reduceOptions": {"calcs": ["lastNotNull"]}, "colorMode": "background",
                    "graphMode": "area", "textMode": "value"},
        "fieldConfig": {"defaults": {
            "unit": unit, "decimals": decimals,
            "thresholds": {"mode": "absolute", "steps": [
                {"color": "green", "value": None},
                {"color": "orange", "value": thresholds[0]},
                {"color": "red", "value": thresholds[1]}]}}, "overrides": []},
    }
    if mappings:
        panel["fieldConfig"]["defaults"]["mappings"] = mappings
    return panel


UP_MAPPING = [{"type": "value", "options": {
    "1": {"text": "OK", "color": "green", "index": 0},
    "0": {"text": "Caído", "color": "red", "index": 1}}}]


def timeseries(title, targets, unit, x, y, w=12, h=8, stack=False, desc="", minv=None, maxv=None):
    defaults = {"unit": unit, "custom": {"fillOpacity": 25 if stack else 10, "lineWidth": 1,
                                         "stacking": {"mode": "normal" if stack else "none"},
                                         "showPoints": "never"}}
    if minv is not None:
        defaults["min"] = minv
    if maxv is not None:
        defaults["max"] = maxv
    return {
        "type": "timeseries", "title": title, "id": pid(), "datasource": DS, "description": desc,
        "gridPos": {"h": h, "w": w, "x": x, "y": y},
        "targets": targets,
        "options": {"legend": {"displayMode": "table", "placement": "right",
                               "calcs": ["lastNotNull", "max"]},
                    "tooltip": {"mode": "multi", "sort": "desc"}},
        "fieldConfig": {"defaults": defaults, "overrides": []},
    }


CPU_PCT = (f'100 * (1 - sum(rate(system_cpu_time_seconds_total{{state="idle"}}[{RATE}]))'
           f' / sum(rate(system_cpu_time_seconds_total[{RATE}])))')
MEM_PCT = ('100 * sum(system_memory_usage_bytes{state="used"})'
           ' / sum(system_memory_usage_bytes)')
DISK_PCT_BY_MOUNT = (f'100 * sum by (mountpoint) (system_filesystem_usage_bytes{{state="used",{FS}}})'
                     f' / sum by (mountpoint) (system_filesystem_usage_bytes{{{FS}}})')

panels = []
y = 0

# ---------------- Server ----------------
panels.append(row("Servidor", y)); y += 1
panels += [
    stat("CPU", CPU_PCT, "percent", 0, y),
    stat("Memoria", MEM_PCT, "percent", 4, y),
    stat("Disco (más lleno)", f"max({DISK_PCT_BY_MOUNT})", "percent", 8, y, thresholds=(80, 90)),
    stat("Load average 1m", "max(system_cpu_load_average_1m)", "short", 12, y, thresholds=(4, 8)),
    stat("Contenedores", "count(container_cpu_utilization_ratio)", "short", 16, y,
         thresholds=(1e9, 1e9), decimals=0, desc="Contenedores en ejecución que reporta docker_stats"),
    stat("Collector", 'up{job="otel-collector"}', "short", 20, y, thresholds=(1e9, 1e9),
         decimals=0, mappings=UP_MAPPING,
         desc="OK = Prometheus está leyendo métricas del OpenTelemetry Collector"),
]
y += 4

panels += [
    timeseries("CPU por estado (%)", [target(
        f'100 * sum by (state) (rate(system_cpu_time_seconds_total{{state!="idle"}}[{RATE}]))'
        f' / scalar(sum(rate(system_cpu_time_seconds_total[{RATE}])))', "{{state}}")],
        "percent", 0, y, stack=True, minv=0),
    timeseries("Memoria por estado", [target(
        "sum by (state) (system_memory_usage_bytes)", "{{state}}")],
        "bytes", 12, y, stack=True, minv=0),
]
y += 8

panels += [
    timeseries("Uso de disco por punto de montaje (%)", [target(DISK_PCT_BY_MOUNT, "{{mountpoint}}")],
               "percent", 0, y, minv=0, maxv=100),
    timeseries("E/S de disco", [
        target(f'sum by (device) (rate(system_disk_io_bytes_total{{direction="read",{DISK}}}[{RATE}]))',
               "{{device}} lectura", "A"),
        target(f'-sum by (device) (rate(system_disk_io_bytes_total{{direction="write",{DISK}}}[{RATE}]))',
               "{{device}} escritura", "B")],
        "Bps", 12, y, desc="Lectura hacia arriba, escritura hacia abajo (sin dispositivos loop de snap)"),
]
y += 8

# ---------------- Containers ----------------
panels.append(row("Contenedores (Coolify)", y)); y += 1
panels += [
    timeseries("Top 10 contenedores por CPU (%)", [target(
        "topk(10, sum by (container_name) (container_cpu_utilization_ratio))", "{{container_name}}")],
        "percent", 0, y, minv=0),
    timeseries("Top 10 contenedores por memoria", [target(
        "topk(10, sum by (container_name) (container_memory_usage_total_bytes))", "{{container_name}}")],
        "bytes", 12, y, minv=0),
]
y += 8

panels.append(timeseries("Tráfico de red por contenedor (top 10)", [
    target(f"topk(10, sum by (container_name) (rate(container_network_io_usage_rx_bytes_total[{RATE}])))",
           "{{container_name}} rx", "A"),
    target(f"-topk(10, sum by (container_name) (rate(container_network_io_usage_tx_bytes_total[{RATE}])))",
           "{{container_name}} tx", "B")],
    "Bps", 0, y, w=24, desc="Recepción hacia arriba, envío hacia abajo"))
y += 8

panels.append({
    "type": "table", "title": "Todos los contenedores", "id": pid(), "datasource": DS,
    "gridPos": {"h": 10, "w": 24, "x": 0, "y": y},
    "targets": [
        target("sum by (container_name, container_image_name) (container_cpu_utilization_ratio)",
               ref="A", instant=True, table=True),
        target("sum by (container_name, container_image_name) (container_memory_usage_total_bytes)",
               ref="B", instant=True, table=True),
        target("sum by (container_name, container_image_name) (container_memory_percent_ratio)",
               ref="C", instant=True, table=True),
    ],
    "transformations": [
        {"id": "merge", "options": {}},
        {"id": "organize", "options": {
            "excludeByName": {"Time": True},
            "renameByName": {"container_name": "Contenedor", "container_image_name": "Imagen",
                             "Value #A": "CPU %", "Value #B": "Memoria", "Value #C": "Memoria %"}}},
        {"id": "sortBy", "options": {"sort": [{"field": "CPU %", "desc": True}]}},
    ],
    "fieldConfig": {"defaults": {}, "overrides": [
        {"matcher": {"id": "byName", "options": "CPU %"},
         "properties": [{"id": "unit", "value": "percent"}, {"id": "decimals", "value": 2}]},
        {"matcher": {"id": "byName", "options": "Memoria"},
         "properties": [{"id": "unit", "value": "bytes"}]},
        {"matcher": {"id": "byName", "options": "Memoria %"},
         "properties": [{"id": "unit", "value": "percent"}, {"id": "decimals", "value": 2},
                        {"id": "custom.cellOptions", "value": {"type": "gauge", "mode": "basic"}},
                        {"id": "max", "value": 100}]},
    ]},
})

dashboard = {
    "uid": "homelab-overview",
    "title": "Homelab · Servidor y contenedores",
    "description": "Host and container metrics collected by the OpenTelemetry Collector",
    "tags": ["homelab", "opentelemetry", "coolify"],
    "timezone": "browser",
    "refresh": "30s",
    "time": {"from": "now-6h", "to": "now"},
    "schemaVersion": 39,
    "editable": True,
    "panels": panels,
}

out = Path(__file__).parent / "provisioning" / "dashboards" / "json" / "homelab-overview.json"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(dashboard, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
print(f"Wrote {out} ({len(panels)} panels)")
