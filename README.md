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

The repository includes `server_history.py` (installed globally as `server-history`), a CLI tool for inspecting real-time and historical CPU and RAM utilization directly from the terminal.

### 🎯 Accurate Modern Memory Standard
Unlike legacy `sar` reporting which omitted critical shared buffers (such as PostgreSQL shared buffers and Docker IPC memory), `server-history` calculates actual memory utilization based on the modern Linux kernel `MemAvailable` standard:

$$\text{RAM Used \%} = 100\% - \left(\frac{\text{MemAvailable}}{\text{MemTotal}} \times 100\right)$$

This guarantees 1:1 mathematical parity with `htop`, `free -m`, and official Oracle Cloud Infrastructure (OCI) Monitoring Console metrics.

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

### 📥 Installation / Update

To deploy or update `server-history` on the Oracle VM from your local machine:

```bash
scp server_history.py oracle:/tmp/server-history && ssh oracle "sudo mv /tmp/server-history /usr/local/bin/server-history && sudo chmod +x /usr/local/bin/server-history"
```

Or if cloned directly on the server:
```bash
sudo cp server_history.py /usr/local/bin/server-history && sudo chmod +x /usr/local/bin/server-history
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
