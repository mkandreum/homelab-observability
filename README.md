# Homelab Observability & Automation

Infrastructure-as-code for my self-hosted PaaS (Coolify on Linux):

- **Ansible** – baseline configuration and hardening of the Coolify host.
- **OpenTelemetry Collector** – collects host and container metrics and receives OTLP telemetry from apps.
- **Prometheus** – stores the metrics.
- **Grafana** – dashboards and alerting.
- **GitOps** – Coolify redeploys the stack automatically on every push to `main`.

```
 Coolify host
 ┌──────────────────────────────────────────────────────────┐
 │  host /proc, /sys ─┐                                     │
 │  docker.sock ──────┼─► OTel Collector ─► Prometheus ─► Grafana ─► Traefik (HTTPS)
 │  apps (OTLP) ──────┘     :4317/:4318      :9090        :3000     │
 └──────────────────────────────────────────────────────────┘
        ▲
        │ ssh
   Ansible (playbook.yml)
```

## Repository layout

| Path | Purpose |
|---|---|
| `ansible/playbook.yml` | Packages, timezone, unattended upgrades, fail2ban, SSH hardening, ufw, Docker check |
| `ansible/inventory.ini` | Target hosts |
| `docker-compose.yml` | Observability stack deployed by Coolify |
| `otel-collector/config.yaml` | Receivers (hostmetrics, docker_stats, OTLP), processors and exporters |
| `prometheus/prometheus.yml` | Scrape configuration |
| `grafana/provisioning/` | Grafana datasource and dashboards provisioned as code |
| `grafana/build_dashboard.py` | Generates the overview dashboard JSON (CPU, memory, disk, I/O, top containers) |
| `*/Dockerfile` | Bake each config into a small image, so the stack works on any Docker host or PaaS without bind-mounting files |

## 1. Configure the server with Ansible

```bash
cd ansible
ansible-galaxy collection install community.general
ansible-playbook playbook.yml --check --diff   # dry run
ansible-playbook playbook.yml                  # apply
```

## 2. Deploy the observability stack with Coolify

1. Coolify → **New Resource** → **Public/Private Repository** → this repo, build pack **Docker Compose**.
2. Environment variables → add `GRAFANA_ADMIN_PASSWORD` (and optionally `HOST_NAME`, the server name shown in metrics).
3. Set a domain for the **grafana** service only (e.g. `https://grafana.example.com`).
4. Deploy. Enable **Auto Deploy** so every push redeploys the stack.

## 3. Send telemetry from your apps

Any app on the same Docker network can send traces and metrics with the standard OpenTelemetry variables:

```
OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4318
OTEL_SERVICE_NAME=my-app
```

## Roadmap

- [x] Grafana dashboards as code (JSON provisioning)
- [ ] Alert rules (disk > 85 %, container restarts)
- [ ] Logs pipeline with Loki
- [ ] Traces backend with Tempo
- [ ] GitHub Actions: lint YAML and run `ansible-lint` on every PR
