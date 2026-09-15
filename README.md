# 🚀 Oracle Cloud Always Free VM Instance (Frankfurt Region)

Complete toolkit, automation scripts, and management guides for creating, maintaining, monitoring, and protecting an **Always Free ARM Virtual Machine** (`VM.Standard.A1.Flex`) on Oracle Cloud Infrastructure (OCI) in the Frankfurt region (`eu-frankfurt-1`).

---

## 🖥️ Server Specifications

| Parameter | Value |
| :--- | :--- |
| **Instance Name** | `oracle-arm-instance` |
| **Status** | 🟢 `RUNNING` |
| **Region & AD** | Frankfurt (`YsKy:EU-FRANKFURT-1-AD-3`) |
| **Processors (OCPU)** | **2.0 OCPU** (Ampere Altra ARM A1) |
| **Memory (RAM)** | **12.0 GB RAM** |
| **Storage (NVMe/SSD)** | **200.0 GB** |
| **Operating System** | Canonical Ubuntu 24.04 LTS (`aarch64`) |

### 🔑 SSH Connection
Connect securely to your server from your terminal:
```bash
ssh -i ~/.ssh/id_ed25519_oracle ubuntu@<YOUR_SERVER_IP>
```

---

## 📊 Real-Time & Historical Server Load Analyzer (`server-history`)

The server monitoring is managed via the standalone open-source tool [**`server-history`**](https://github.com/markdudov/server-history), which tracks real-time and historical CPU and RAM utilization directly from the terminal.

### 🎯 Accurate Modern Memory Standard
`server-history` calculates actual memory utilization based on the modern Linux kernel `MemAvailable` standard ($100 - \frac{\text{MemAvailable}}{\text{MemTotal}} \times 100$), ensuring 100% mathematical parity with `htop`, `free -m`, and official Oracle Cloud Infrastructure (OCI) Monitoring Console metrics.

---

### 🚀 CLI Usage & Commands

| Command | Description |
| :--- | :--- |
| `server-history` | Shows today's hourly load breakdown (`00:00`, `01:00`...) |
| `server-history 1m` | Shows the last 60 minutes with **1-minute resolution** |
| `server-history 5m` | Shows today with **5-minute intervals** |
| `server-history 10m` | Shows today with **10-minute intervals** |
| `server-history 15:00` | Shows 1-minute breakdown specifically for hour `15:00 - 15:59` |
| `server-history yesterday` | Shows yesterday's full hourly load |
| `server-history yesterday 10m` | Shows yesterday's load with 10-minute intervals |
| `server-history 3 10m` | Shows load from 3 days ago with 10-minute intervals |
| `server-history 2026-09-10` | Shows load for a specific date (`YYYY-MM-DD`) |
| `server-history month` | Shows daily averages and total monthly average |
| `server-history 1m all` | Shows the entire 24-hour day in 1-minute resolution |

---

### 📥 1-Line Installation / Update

To install or update `server-history` directly from its repository:

```bash
curl -sSL https://raw.githubusercontent.com/markdudov/server-history/main/install_server_history.sh | sudo bash
```

---

## 🛡️ Anti-Idle Protection & Production Status

According to Oracle Cloud's Always Free policy, instances are eligible for reclamation if CPU, RAM, and network utilization all remain below **20%** over a continuous 7-day period.

### 🟢 Production Status: Active Workloads (Keep-Alive Retired)
With active production services running on the machine:
- **Coolify & Traefik Reverse Proxy**
- **Twenty CRM Stack** (Web, Worker, PostgreSQL 16, Redis 7)
- **n8n Automation Engine** (Core, Task Runners, PostgreSQL)
- **Email Validation & Sync Pipelines**

The server maintains a natural baseline of **~28-30% RAM (~3.4 GB)** and continuous network/CPU activity. Therefore, artificial load generators (`oracle_keepalive.py`) have been **safely retired and removed**, freeing over 3 GB of RAM and 22% CPU back to actual workloads.

### 📋 Legacy Setup (Only for Fresh/Blank Instances)
If the server is ever wiped and left completely empty, the lightweight anti-idle service can be re-installed using:

```bash
curl -sSL https://raw.githubusercontent.com/markdudov/oracle/main/anti_idle_setup.sh | sudo bash
```

---

## 💽 Disk Expansion to 200 GB (If Reinstalled)

If you ever reinstall Ubuntu and the partition shows 50 GB instead of 200 GB, run:

```bash
# 1. Trigger kernel disk rescan
echo 1 | sudo tee /sys/class/block/sda/device/rescan

# 2. Expand partition and filesystem
sudo growpart /dev/sda 1
sudo resize2fs /dev/sda1

# 3. Verify expanded storage
df -h
```

---

## 🔄 Automated Zero-Downtime Monthly System & Docker Updates

The server is equipped with an intelligent, self-healing auto-updater (`/usr/local/bin/docker-system-auto-update.sh`) managed via a systemd timer (`docker-system-auto-update.timer`).

### 🛡️ Key Features & Safeguards
1. **Live-Restore Enabled**: Docker daemon updates run with `"live-restore": true`, keeping all 13 production containers (Twenty CRM, Coolify, n8n, PostgreSQL, Redis) running during daemon updates without restarts.
2. **Pre-Flight Safety Checks**:
   - Requires $\ge 3$ GB free disk space on root `/`.
   - Requires 1-minute CPU load average $< 2.5$.
   - Verifies 0 running workflows in n8n PostgreSQL database before applying any package changes.
   - Takes a snapshot of all active containers.
3. **Automated Non-Interactive Upgrades**:
   - Updates package indices and applies Docker CE + Ubuntu system updates safely (`--force-confdef --force-confold`).
   - Cleans unused orphaned dependencies with `apt autoremove` and `apt clean`.
4. **Post-Update Multi-Tier Health Checks**:
   - Verifies Docker socket responsiveness.
   - Verifies all snapshot containers are still running (with auto-healing `docker start` if any container stopped).
   - HTTP Health check for Twenty CRM (`https://crm.markdudov.com/healthz` $\to$ 200 OK).
   - HTTP Health check for n8n (`https://n8n.markdudov.com/healthz` $\to$ 200 OK).
   - HTTP Health check for Coolify (`http://localhost:8000` $\to$ 200/302 OK).
5. **Logging & Rotation**:
   - Structured logs with timestamps in `/var/log/docker_auto_update.log`.
   - Monthly logrotate configuration (`/etc/logrotate.d/docker-system-auto-update`) keeping 12 months of logs.

### 📅 Schedule & Verification
- **Schedule**: `*-*-01 03:30:00` (Every 1st of the month at 03:30 AM).
- **Manual Trigger**:
  ```bash
  sudo /usr/local/bin/docker-system-auto-update.sh
  ```
- **Check Timer Status**:
  ```bash
  sudo systemctl list-timers docker-system-auto-update.timer
  ```
- **Inspect Logs**:
  ```bash
  tail -n 50 /var/log/docker_auto_update.log
  ```

