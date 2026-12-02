# Automated Web Server Deployment and Monitoring System using Ansible and Puppet

A local-only DevOps automation and observability project built for **macOS (Apple Silicon M2)** that combines **Ansible** (push-based deployment and health verification), **Puppet / OpenVox** (declarative configuration management and drift remediation), **Nginx** (single Homebrew-managed web server serving two isolated sites), and a **Python 3 standard-library web dashboard** for real-time health monitoring.

> **Environment Scope:** Designed and verified natively on macOS (`arm64`) using Homebrew—with **no AWS, cloud infrastructure, virtual machines, Docker, or paid external services**.

---

## Table of Contents

1. [Project Title](#automated-web-server-deployment-and-monitoring-system-using-ansible-and-puppet)
2. [Project Overview](#2-project-overview)
3. [Problem Statement](#3-problem-statement)
4. [Project Objectives](#4-project-objectives)
5. [Technologies and Tools Used](#5-technologies-and-tools-used)
6. [System Architecture](#6-system-architecture)
7. [Project Workflow](#7-project-workflow)
8. [Project Directory Structure](#8-project-directory-structure)
9. [Ansible Implementation](#9-ansible-implementation)
10. [Puppet/OpenVox Implementation](#10-puppetopenvox-implementation)
11. [Nginx Configuration and Integration](#11-nginx-configuration-and-integration)
12. [Python Monitoring Dashboard](#12-python-monitoring-dashboard)
13. [Installation and Prerequisites](#13-installation-and-prerequisites)
14. [Step-by-Step Execution Instructions](#14-step-by-step-execution-instructions)
15. [Important Commands](#15-important-commands)
16. [Testing and Verification](#16-testing-and-verification)
17. [Expected Results](#17-expected-results)
18. [Screenshots](#18-screenshots)
19. [Limitations](#19-limitations)
20. [Future Enhancements](#20-future-enhancements)
21. [Conclusion](#21-conclusion)

---

## 2. Project Overview

Modern infrastructure workflows often pair **configuration orchestration** (Ansible) with **declarative desired-state enforcement** (Puppet). In this project, both tools operate side by side on a single Apple Silicon macOS host without overwriting each other's files:

- **Ansible** deploys and configures the primary website (`http://localhost:8080/`) and main Nginx configuration (`/opt/homebrew/etc/nginx/nginx.conf`), and also provides a read-only CLI health-check playbook that logs status snapshots to `logs/nginx_health.log`.
- **Puppet (OpenVox 8.34.0)** runs locally via unprivileged `puppet apply` to manage a separate Nginx virtual host (`http://127.0.0.1:8081/`) inside `/opt/homebrew/etc/nginx/servers/puppet_8081.conf` and its dedicated demonstration site under `/opt/homebrew/var/www/puppet-demo/`, complete with isolated pre-commit configuration validation and automatic drift correction.
- **Nginx (1.31.10)** runs as a single Homebrew `launchd`-managed process (`sh.brew.nginx`) serving both websites simultaneously on ports `8080` and `8081`.
- **Python Monitoring Dashboard** runs independently on `http://127.0.0.1:8090`, checking the Nginx master PID and live HTTP endpoints for both servers every 10 seconds with manual on-demand refresh.

---

## 3. Problem Statement

Manual web server setup and configuration maintenance introduce common operational problems:
1. **Inconsistent deployments:** Manual editing of web server files and configs is error-prone and non-repeatable.
2. **Configuration drift:** Ad-hoc edits to server configuration files can break production routing or silently diverge from expected baselines.
3. **Unsafe config reloads:** Applying a broken Nginx configuration directly to a live directory can cause reloads to fail and leave invalid configuration files behind.
4. **Lack of visibility:** Without continuous health checks covering both process liveness and HTTP endpoints, silent failures or port-level regressions can go unnoticed.

---

## 4. Project Objectives

- Automate local Nginx configuration and static site deployment idempotently using **Ansible**.
- Implement declarative virtual host management, isolated syntax pre-validation, and drift remediation using **Puppet / OpenVox (`puppet apply`)**.
- Ensure **Ansible and Puppet coexist cleanly** on the same Nginx instance with zero file ownership conflicts.
- Build a lightweight, zero-dependency **Python monitoring dashboard** that checks live process and HTTP endpoints without hardcoded statuses.
- Keep everything **100% local on macOS Apple Silicon** without cloud accounts, VMs, or containers.

---

## 5. Technologies and Tools Used

| Component | Tool / Version Verified | Purpose in Project |
| :--- | :--- | :--- |
| **Operating System** | macOS `26.5.2` (Apple Silicon M2, `arm64`) | Local execution host (`/opt/homebrew` prefix) |
| **Deployment Automation** | Ansible `15.0.0` (`ansible-core 2.22.0`), `community.general 14.0.1` | Deploys `:8080` site & main `nginx.conf`; runs CLI health monitoring |
| **Configuration Management** | OpenVox Agent `8.34.0` (`puppet 8.34.0`, `facter 5.7.4`) | Declarative `:8081` vhost management & drift remediation via local `puppet apply` |
| **Web Server** | Nginx `1.31.10` (Homebrew `sh.brew.nginx`) | Serves `:8080` (Ansible) and `:8081` (Puppet) from one master process |
| **Monitoring Backend** | Python `3.15.2` (standard library only) | HTTP server & health checker on `127.0.0.1:8090` |
| **Dashboard Frontend** | HTML5, CSS3, Vanilla JavaScript | Responsive UI with 10s auto-refresh and manual refresh |

---

## 6. System Architecture

```text
                       +--------------------------------------+
                       |      Homebrew launchd (sh.brew.nginx)|
                       |   Single Nginx 1.31.10 Master Process|
                       |   PID: /opt/homebrew/var/run/nginx.pid
                       +-------------------+------------------+
                                           |
             +-----------------------------+-----------------------------+
             |                                                           |
             v                                                           v
+---------------------------------+                       +---------------------------------+
|   Ansible (Push Orchestration)  |                       | Puppet / OpenVox (puppet apply) |
|  playbooks/deploy_nginx.yml     |                       |  puppet/manifests/site.pp       |
|  playbooks/monitor_nginx.yml    |                       |  module: nginx_vhost            |
+----------------+----------------+                       +----------------+----------------+
                 |                                                         |
                 | manages                                                 | manages
                 v                                                         v
+---------------------------------+                       +---------------------------------+
| /opt/homebrew/etc/nginx/        | -- include servers/* ->| /opt/homebrew/etc/nginx/servers/|
|   nginx.conf (Port 8080)        |                       |   puppet_8081.conf (Port 8081)  |
| Web root:                       |                       | Web root:                       |
| /opt/homebrew/var/www/          |                       | /opt/homebrew/var/www/          |
|   devops-automation/index.html  |                       |   puppet-demo/index.html        |
| Endpoints: /, /health,          |                       | Endpoints: /, /health           |
|            /nginx_status        |                       |                                 |
+----------------+----------------+                       +----------------+----------------+
                 ^                                                         ^
                 | HTTP GET / & /health                                    | HTTP GET / & /health
                 +-------------------------+   +---------------------------+
                                           |   |
                              +------------+---+------------+
                              |  Python Monitoring Server   |
                              |  monitoring/monitor_server.py|
                              |  http://127.0.0.1:8090      |
                              |  - Checks nginx.pid (kill 0)|
                              |  - Polls every 10s + ?refresh=1
                              |  - Retains 20 checks in RAM |
                              +-----------------------------+
```

### How Ansible and Puppet Coexist Without Conflicts

1. **Disjoint configuration ownership:**
   - Ansible exclusively owns `/opt/homebrew/etc/nginx/nginx.conf` (port `8080`) and `/opt/homebrew/var/www/devops-automation/`.
   - Puppet exclusively owns `/opt/homebrew/etc/nginx/servers/puppet_8081.conf` (`127.0.0.1:8081`) and `/opt/homebrew/var/www/puppet-demo/`.
2. **Modular Nginx inclusion:**
   - Ansible's `nginx.conf.j2` ends with `include /opt/homebrew/etc/nginx/servers/*;`, allowing Nginx to load Puppet's vhost automatically without Puppet touching `nginx.conf`.
3. **Backup safety in `servers/*`:**
   - Because `include .../servers/*;` matches any non-dotfile in `servers/`, Puppet sets `backup => false` on `puppet_8081.conf` so stray backup files are never left behind to be double-loaded by Nginx.
4. **Shared unprivileged ownership:**
   - Both Ansible (`become = False`) and `puppet apply` (user-level `--confdir` and `--vardir`, no `sudo`) run as the local macOS user, matching Homebrew `/opt/homebrew` permissions and `sh.brew.nginx`.

---

## 7. Project Workflow

1. **Deployment (Ansible):** `deploy_nginx.yml` verifies macOS and Homebrew Nginx, provisions directories, deploys the `:8080` website, validates and writes `nginx.conf` (creating a backup first), reloads Nginx if changed, and checks HTTP `200` on `/` and `/health`.
2. **CLI Health Audit (Ansible):** `monitor_nginx.yml` verifies Nginx binary, `nginx -t`, master PID liveness, TCP port `8080`, HTTP responses (`/`, `/health`, `/nginx_status`), tails `error.log`, and logs a line to `logs/nginx_health.log`.
3. **VHost Provisioning & Drift Control (Puppet):** `puppet apply` compiles `nginx_vhost`, creates `/opt/homebrew/var/www/puppet-demo/index.html`, stages `puppet_8081.conf` via EPP, runs `validate_nginx_vhost.sh` against an isolated temporary Nginx config tree, updates the file only if validation succeeds, and reloads Nginx only on change when the master PID is alive.
4. **Continuous Monitoring (Python Dashboard):** `monitor_server.py` starts on `127.0.0.1:8090`, polls the Nginx PID and all four HTTP endpoints (`8080/`, `8080/health`, `8081/`, `8081/health`) every 10 seconds, and updates the browser UI automatically or via the **Refresh Now** button.

---

## 8. Project Directory Structure

```text
DevOps-Automation/
├── .gitignore
├── README.md
├── ansible/
│   ├── ansible.cfg
│   ├── files/
│   │   └── index.html
│   ├── inventory/
│   │   └── hosts
│   ├── playbooks/
│   │   ├── deploy_nginx.yml
│   │   └── monitor_nginx.yml
│   └── templates/
│       └── nginx.conf.j2
├── puppet/
│   ├── manifests/
│   │   └── site.pp
│   └── modules/
│       └── nginx_vhost/
│           ├── files/
│           │   ├── index.html
│           │   └── validate_nginx_vhost.sh
│           ├── manifests/
│           │   └── init.pp
│           └── templates/
│               └── puppet_8081.conf.epp
├── monitoring/
│   ├── dashboard.css
│   ├── dashboard.js
│   ├── index.html
│   └── monitor_server.py
└── logs/
    └── .gitkeep
```

---

## 9. Ansible Implementation

| File | Role |
| :--- | :--- |
| `ansible/ansible.cfg` | Sets `inventory = ./inventory/hosts`, `interpreter_python = auto_silent`, `host_key_checking = False`, `retry_files_enabled = False`, `local_tmp = /tmp/ansible-local-tmp`, and `[privilege_escalation] become = False`. |
| `ansible/inventory/hosts` | Defines `[local]` (`localhost ansible_connection=local ansible_python_interpreter=auto_silent`) and `[webservers:children]`. |
| `ansible/files/index.html` | Static HTML page served on `http://localhost:8080/` with client-side `/health` status fetch. |
| `ansible/templates/nginx.conf.j2` | Renders `/opt/homebrew/etc/nginx/nginx.conf` preserving port `8080` (IPv4 & IPv6), `server_tokens off`, `/health`, `/nginx_status` (loopback-restricted), and `include /opt/homebrew/etc/nginx/servers/*;`. |
| `ansible/playbooks/deploy_nginx.yml` | Checks `Darwin` OS and existing `/opt/homebrew/bin/nginx` (does not install/reinstall Nginx), creates directories, copies `index.html`, templates `nginx.conf` with `backup: true` and `validate: "/opt/homebrew/bin/nginx -t -c %s"`, starts Nginx only if PID is inactive, flushes `Reload Nginx` handler, and verifies HTTP `200` on `/` and `/health`. |
| `ansible/playbooks/monitor_nginx.yml` | Non-destructive check verifying Nginx binary, version, `nginx -t`, master PID, port `8080`, HTTP `/`, optional `/health` and `/nginx_status`, `error.log` tail, and appends a summary line to `logs/nginx_health.log`. |

---

## 10. Puppet/OpenVox Implementation

Puppet runs locally using **`puppet apply`** (no Puppet Server/Master and no running Puppet Agent daemon) with user-level `--confdir "$HOME/.puppetlabs/etc/puppet"` and `--vardir "$HOME/.puppetlabs/var"`.

> **Important:** Puppet does **not** install or start the Nginx package/service from scratch. Nginx is pre-installed via Homebrew and managed by `launchd` (`sh.brew.nginx`); Puppet manages the `:8081` site, its vhost file, and triggers `nginx -s reload` only when `puppet_8081.conf` changes and the Nginx master PID is alive.

| File | Role |
| :--- | :--- |
| `puppet/manifests/site.pp` | Entry manifest declaring `node default { include nginx_vhost }`. |
| `puppet/modules/nginx_vhost/manifests/init.pp` | Parameterized `nginx_vhost` class using core Puppet types (`String`, `Integer[1024, 65535]`, `Optional[String]`, no `stdlib` dependency). Stages `validate_nginx_vhost.sh` into `${settings::vardir}`, manages `/opt/homebrew/var/www/puppet-demo`, `index.html`, `/opt/homebrew/etc/nginx/servers/puppet_8081.conf` (`backup => false`, `validate_cmd`), and `Exec['nginx_reload_puppet_vhost']` (`refreshonly => true`, `provider => 'shell'`). |
| `puppet/modules/nginx_vhost/templates/puppet_8081.conf.epp` | Typed EPP template (`$bind_address`, `$port`, `$server_name`, `$docroot`) rendering `listen 127.0.0.1:8081;`, `server_tokens off;`, `location /`, and `location = /health` (`200 "OK\n"`). |
| `puppet/modules/nginx_vhost/files/index.html` | Dedicated demonstration page served on `http://127.0.0.1:8081/` with live `/health` check. |
| `puppet/modules/nginx_vhost/files/validate_nginx_vhost.sh` | Pre-commit validation script executed by `validate_cmd`. Builds an isolated `/tmp/puppet-nginx-validate.XXXXXX` tree reproducing `servers/*` (excluding only hidden files, `puppet_8081.conf`, and the staged candidate filename), rewrites `pid`/logs/`include` in a temp `nginx.conf`, and runs `/opt/homebrew/bin/nginx -t -c` before Puppet touches the live file. |

---

## 11. Nginx Configuration and Integration

- **Main config (`/opt/homebrew/etc/nginx/nginx.conf`):** Managed by Ansible. Listens on `8080` and `[::]:8080`, serves `/opt/homebrew/var/www/devops-automation`, provides `/health` and loopback-only `/nginx_status`, and includes `/opt/homebrew/etc/nginx/servers/*`.
- **Virtual host (`/opt/homebrew/etc/nginx/servers/puppet_8081.conf`):** Managed by Puppet. Listens on `127.0.0.1:8081`, serves `/opt/homebrew/var/www/puppet-demo`, and provides `/health`.
- **Process management:** Handled by Homebrew's `launchd` service `sh.brew.nginx` (`nginx -g daemon off;`), keeping the active Nginx master PID intact across graceful `nginx -s reload` calls from both Ansible and Puppet.

---

## 12. Python Monitoring Dashboard

| File | Role |
| :--- | :--- |
| `monitoring/monitor_server.py` | Python `3.15.2` standard-library HTTP server bound to `127.0.0.1:8090` (`allow_reuse_address = True`). Serves allowlisted static assets (`/`, `/index.html`, `/dashboard.css`, `/dashboard.js`) and `/api/status` (plus `/api/status?refresh=1`). |
| `monitoring/index.html` | Responsive UI with overall health badge, **Refresh Now** button, Nginx Master Process card, separate **Ansible (:8080)** and **Puppet (:8081)** cards, and check history table. |
| `monitoring/dashboard.css` | Offline local stylesheet defining `online`/`running` (green), `offline`/`stopped` (red), `error` (amber), and `checking` (slate) visual states. |
| `monitoring/dashboard.js` | Auto-polls `/api/status` every `10` seconds, handles manual refresh, renders DOM safely via `createElement` + `textContent` (no `innerHTML`), and clears stale metrics when unreachable. |

**Key Monitoring Behaviors:**
- **Process check:** Reads `/opt/homebrew/var/run/nginx.pid` and verifies OS process liveness with `os.kill(pid, 0)`.
- **Endpoint checks:** Probes `http://localhost:8080/`, `http://localhost:8080/health`, `http://127.0.0.1:8081/`, and `http://127.0.0.1:8081/health`, trimming whitespace (`strip()`) on `/health` bodies before validating `"OK"`.
- **Check counters & history:** Displays `successful_checks / total_checks` (no uptime percentage) and keeps up to the **last 20 checks in memory** (history resets whenever `monitor_server.py` restarts).
- **Zero external dependencies:** Uses only Python 3 standard library modules and local static assets (no pip packages, no CDNs, no `/nginx_status` dependency).

---

## 13. Installation and Prerequisites

- **OS:** macOS on Apple Silicon (`arm64`)
- **Homebrew:** Installed at `/opt/homebrew`
- **Python:** `/opt/homebrew/bin/python3` (`3.15.2` verified)
- **Tools required:**

```bash
# 1. Install Ansible (includes ansible-core and community.general) and Nginx
brew install ansible nginx

# 2. Start Nginx via Homebrew services
brew services start nginx

# 3. Install OpenVox 8 Agent (native ARM64 Puppet 8 implementation)
brew tap openvoxproject/openvox
brew trust --cask openvoxproject/openvox/openvox8-agent
brew install --cask openvoxproject/openvox/openvox8-agent
```

Verify installations:

```bash
ansible --version
nginx -v
/opt/puppetlabs/bin/puppet --version
/opt/puppetlabs/bin/facter --version
/opt/homebrew/bin/python3 --version
```

---

## 14. Step-by-Step Execution Instructions

### Step 1: Run Ansible Deployment & Monitoring

```bash
cd ./ansible

# Test local inventory connectivity
ansible localhost -m ping

# Syntax check playbooks
ansible-playbook --syntax-check playbooks/deploy_nginx.yml playbooks/monitor_nginx.yml

# Deploy / verify main Nginx config and port 8080 website
ansible-playbook playbooks/deploy_nginx.yml

# Run Ansible health-check playbook (logs to logs/nginx_health.log)
ansible-playbook playbooks/monitor_nginx.yml
```

### Step 2: Validate & Apply Puppet Configuration (No `sudo`)

Run from the repository root (`DevOps-Automation/`):

```bash
# 1. Validate Puppet manifests, shell validator, and EPP template separately
/opt/puppetlabs/bin/puppet parser validate \
  puppet/manifests/site.pp \
  puppet/modules/nginx_vhost/manifests/init.pp

/bin/sh -n puppet/modules/nginx_vhost/files/validate_nginx_vhost.sh

/opt/puppetlabs/bin/puppet epp validate \
  puppet/modules/nginx_vhost/templates/puppet_8081.conf.epp

# 2. Dry-run (--noop) using user-level confdir and vardir
/opt/puppetlabs/bin/puppet apply --noop --show_diff --detailed-exitcodes \
  --confdir "$HOME/.puppetlabs/etc/puppet" \
  --vardir "$HOME/.puppetlabs/var" \
  --modulepath "$PWD/puppet/modules" \
  puppet/manifests/site.pp

# 3. Apply Puppet configuration (expect exit code 2 on first apply, 0 when unchanged)
/opt/puppetlabs/bin/puppet apply --detailed-exitcodes --show_diff \
  --confdir "$HOME/.puppetlabs/etc/puppet" \
  --vardir "$HOME/.puppetlabs/var" \
  --modulepath "$PWD/puppet/modules" \
  puppet/manifests/site.pp
```

### Step 3: Validate Live Nginx Configuration

```bash
/opt/homebrew/bin/nginx -t
```

### Step 4: Start, Access, and Stop the Monitoring Dashboard

Run from the repository root (`DevOps-Automation/`):

```bash
# Start dashboard in background on http://127.0.0.1:8090
nohup /opt/homebrew/bin/python3 -B monitoring/monitor_server.py \
  --host 127.0.0.1 --port 8090 --interval 10 \
  --pid-file /tmp/devops-monitor-dashboard.pid \
  < /dev/null > /tmp/devops-monitor-dashboard.log 2>&1 &
```

- **Dashboard Access URL:** `http://127.0.0.1:8090`
- **API Status Endpoint:** `http://127.0.0.1:8090/api/status` (`?refresh=1` for immediate probe)
- **Stop Dashboard Command:**

```bash
kill "$(cat /tmp/devops-monitor-dashboard.pid)"
```

---

## 15. Important Commands

*(Run from the repository root `DevOps-Automation/` unless noted)*

| Action | Exact Command |
| :--- | :--- |
| **Ansible Ping** | `cd ./ansible && ansible localhost -m ping` |
| **Ansible Deploy** | `cd ./ansible && ansible-playbook playbooks/deploy_nginx.yml` |
| **Ansible Monitor** | `cd ./ansible && ansible-playbook playbooks/monitor_nginx.yml` |
| **Puppet Parser Check** | `/opt/puppetlabs/bin/puppet parser validate puppet/manifests/site.pp puppet/modules/nginx_vhost/manifests/init.pp` |
| **EPP Validation** | `/opt/puppetlabs/bin/puppet epp validate puppet/modules/nginx_vhost/templates/puppet_8081.conf.epp` |
| **Puppet Apply** | `/opt/puppetlabs/bin/puppet apply --detailed-exitcodes --confdir "$HOME/.puppetlabs/etc/puppet" --vardir "$HOME/.puppetlabs/var" --modulepath "$PWD/puppet/modules" puppet/manifests/site.pp` |
| **Nginx Syntax Check** | `/opt/homebrew/bin/nginx -t` |
| **Check Ports** | `lsof -i :8080 -i :8081 -i :8090` |
| **Endpoint Checks** | `curl -i http://localhost:8080/health && curl -i http://127.0.0.1:8081/health` |
| **Dashboard Start** | `nohup /opt/homebrew/bin/python3 -B monitoring/monitor_server.py --host 127.0.0.1 --port 8090 --interval 10 --pid-file /tmp/devops-monitor-dashboard.pid < /dev/null > /tmp/devops-monitor-dashboard.log 2>&1 &` |
| **Dashboard Stop** | `kill "$(cat /tmp/devops-monitor-dashboard.pid)"` |

---

## 16. Testing and Verification

The following tests were executed on this system with verified results:

| Test Case | Command / Method | Observed Result |
| :--- | :--- | :--- |
| **Ansible Connectivity** | `ansible localhost -m ping` | `SUCCESS`, `"ping": "pong"` |
| **Ansible Initial Deploy** | `ansible-playbook playbooks/deploy_nginx.yml` | `ok=12 changed=4 failed=0` (backup created, `nginx.conf` updated, reloaded) |
| **Ansible Idempotency** | `ansible-playbook playbooks/deploy_nginx.yml` (2nd run) | `ok=11 changed=0 failed=0` (exit code `0`) |
| **Ansible Health Monitor** | `ansible-playbook playbooks/monitor_nginx.yml` | `ok=14 changed=0 failed=0`; logged to `logs/nginx_health.log` |
| **Puppet Static & EPP Checks** | `puppet parser validate`, `sh -n`, `puppet epp validate` | Exit code `0` for all files |
| **Puppet Initial Apply** | `puppet apply --detailed-exitcodes ...` | Exit code `2`; created `/opt/homebrew/var/www/puppet-demo`, `index.html`, `puppet_8081.conf`, reloaded Nginx (master PID unchanged) |
| **Puppet Idempotency** | Re-run `puppet apply --detailed-exitcodes ...` | Exit code `0`; zero resource changes, no reload triggered |
| **Puppet Drift Remediation** | Appended `# manual drift test` to `puppet_8081.conf`, ran `puppet apply --detailed-exitcodes` | Exit code `2`; removed drift comment, restored exact SHA256, reloaded Nginx; subsequent run returned exit code `0` |
| **Ansible + Puppet Coexistence** | Ran `deploy_nginx.yml`, `monitor_nginx.yml`, then `puppet apply` | `deploy_nginx.yml` `changed=0`, `puppet apply` exit `0`, SHA256 hashes of all 4 managed files unchanged |
| **Dashboard Backend & API** | `monitor_server.py` syntax/AST, `--help`, `node --check dashboard.js`, live `GET /`, `/api/status`, `/api/status?refresh=1`, `404` on `/monitor_server.py`, ephemeral probe tests | All checks passed (`200` on static UI & API, `404` on source file, `3 / 3` checks recorded, whitespace-trimmed `"OK"`, `error` on `404`/bad body, `offline` on closed port) |

### Drift Remediation Test Commands (Reproducible Demo)

Run from the repository root (`DevOps-Automation/`):

```bash
# Append harmless comment to simulate manual configuration drift
printf "\n# manual drift test\n" >> /opt/homebrew/etc/nginx/servers/puppet_8081.conf

# Puppet detects drift, restores desired state, validates, and reloads (exit code 2)
/opt/puppetlabs/bin/puppet apply --detailed-exitcodes --show_diff \
  --confdir "$HOME/.puppetlabs/etc/puppet" \
  --vardir "$HOME/.puppetlabs/var" \
  --modulepath "$PWD/puppet/modules" \
  puppet/manifests/site.pp

# Confirm steady state (exit code 0)
/opt/puppetlabs/bin/puppet apply --detailed-exitcodes \
  --confdir "$HOME/.puppetlabs/etc/puppet" \
  --vardir "$HOME/.puppetlabs/var" \
  --modulepath "$PWD/puppet/modules" \
  puppet/manifests/site.pp
```

---

## 17. Expected Results

| Endpoint / Check | Expected Output |
| :--- | :--- |
| `http://localhost:8080/` | `HTTP 200 OK` — Ansible-managed landing page (`Server Health: OK`) |
| `http://localhost:8080/health` | `HTTP 200 OK` — `OK` |
| `http://localhost:8080/nginx_status` | `HTTP 200 OK` — Nginx `stub_status` metrics (loopback only) |
| `http://127.0.0.1:8081/` | `HTTP 200 OK` — Puppet-managed virtual host page (`VHost Health: OK`) |
| `http://127.0.0.1:8081/health` | `HTTP 200 OK` — `OK` |
| `http://127.0.0.1:8090/` | `HTTP 200 OK` — Interactive monitoring dashboard UI |
| `http://127.0.0.1:8090/api/status` | `HTTP 200 OK` — JSON payload with Nginx PID, Ansible & Puppet statuses, and up to 20 history entries |

---

## 18. Screenshots

> **Note:** Capture and insert live screenshots from your local environment before final report submission.

- **[Screenshot Placeholder 1]:** Ansible deployment & monitoring playbook output (`ansible-playbook playbooks/deploy_nginx.yml` and `playbooks/monitor_nginx.yml`).
  `<!-- ![Ansible Output](docs/screenshots/ansible-deploy-monitor.png) -->`
- **[Screenshot Placeholder 2]:** Puppet apply & drift-remediation run (`puppet apply --detailed-exitcodes --show_diff`).
  `<!-- ![Puppet Drift Remediation](docs/screenshots/puppet-drift-test.png) -->`
- **[Screenshot Placeholder 3]:** Ansible-managed website running on `http://localhost:8080/`.
  `<!-- ![Ansible Site 8080](docs/screenshots/website-8080.png) -->`
- **[Screenshot Placeholder 4]:** Puppet-managed website running on `http://127.0.0.1:8081/`.
  `<!-- ![Puppet Site 8081](docs/screenshots/website-8081.png) -->`
- **[Screenshot Placeholder 5]:** Python monitoring dashboard on `http://127.0.0.1:8090` showing both cards Online and Nginx Master PID.
  `<!-- ![Monitoring Dashboard 8090](docs/screenshots/dashboard-8090.png) -->`

---

## 19. Limitations

1. **Local single-host scope:** Targets `localhost` on macOS Apple Silicon (`/opt/homebrew`); not configured for multi-node SSH inventories or Linux systemd paths.
2. **In-memory dashboard history:** `monitor_server.py` retains at most 20 check cycles in memory; history and `successful_checks / total_checks` counters reset whenever the dashboard process restarts.
3. **Nginx lifecycle assumption:** Puppet assumes Homebrew Nginx is already installed and started (`sh.brew.nginx`); it validates and reloads Nginx on vhost changes rather than installing or starting Nginx from scratch.
4. **HTTP only:** Both `:8080` and `:8081` serve plain HTTP on localhost without TLS/HTTPS certificates.
5. **Working-directory sensitivity for Ansible:** `ansible/ansible.cfg` uses relative `inventory = ./inventory/hosts`, so Ansible commands should be executed from the `ansible/` directory (or with `ANSIBLE_CONFIG` set).
6. **Dashboard loopback binding:** `monitor_server.py` binds specifically to `127.0.0.1:8090` (IPv4 loopback) for predictable macOS behavior.

---

## 20. Future Enhancements

*(Not currently implemented in the project)*

1. **Persistent monitoring storage:** Persist health-check history and downtime events to SQLite or a rotating JSONL file under `logs/`.
2. **`launchd` service for the dashboard:** Add a user `LaunchAgent` plist so `monitor_server.py` can start/stop via `launchctl` alongside `sh.brew.nginx`.
3. **Alerting & notifications:** Trigger local macOS desktop notifications or webhook alerts when a server transitions from `online` to `offline`/`error`.
4. **HTTPS / TLS support:** Generate local self-signed or `mkcert` certificates for ports `8443` / `8444`.
5. **Unified orchestration script:** Add a single CLI runner or Makefile to run Ansible checks, Puppet apply, and dashboard startup/teardown in one command.

---

## 21. Conclusion

This project demonstrates a practical, conflict-free integration of **Ansible** and **Puppet/OpenVox** on macOS Apple Silicon using a single Homebrew Nginx instance. Ansible provides repeatable deployment and CLI health auditing for the primary site on port `8080`, Puppet provides declarative virtual host management with isolated pre-commit validation and drift remediation on port `8081`, and the lightweight Python 3 standard-library dashboard on `127.0.0.1:8090` delivers real-time visibility into Nginx process liveness and endpoint health without cloud or container overhead.

Deployment Link:https://automated-web-server-monitoring.vercel.app/
