# 🚀 Oracle Cloud Always Free VM Auto-Claimer (24/7 Provisioning Bot)

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![OCI SDK](https://img.shields.io/badge/Oracle%20Cloud-OCI%20SDK-red.svg)](https://docs.oracle.com/en-us/iaas/Content/API/SDKDocs/pythonsdk.htm)

Automated toolkit designed to reliably secure **Oracle Cloud Infrastructure (OCI) Always Free Instances** (`VM.Standard.A1.Flex` ARM with up to 4 OCPUs and 24 GB RAM or `VM.Standard.E2.1.Micro`).

Because Oracle Cloud's Always Free ARM resources are in extreme demand, attempts to create instances via the web console almost always fail with:
> `Error: Out of host capacity` or `500 Internal Server Error`

This repository provides a lightweight, resilient script that continuously rotates across all Availability Domains (ADs) 24/7 until capacity becomes available and your VM is provisioned.

---

## ✨ Features

- 🔄 **24/7 Continuous Auto-Retry**: Rotates across all Availability Domains (`AD-1`, `AD-2`, `AD-3`) automatically.
- ☁️ **GitHub Actions Autonomous Cloud Loop**: Run 100% free in the cloud without keeping your local computer powered on. Uses a self-dispatching loop with backup cron scheduling.
- 🛡️ **Duplicate Instance Prevention**: Checks if your instance is already active or provisioning before making requests, avoiding duplicate resource creation.
- 🔍 **Interactive Setup Inspector (`helper_setup.py`)**: Tests your API credentials and automatically lists your exact Subnet OCIDs, Image OCIDs, and Availability Domains.
- 🔔 **Instant Multi-Channel Alerts**: Sends immediate alerts via **Telegram** and **Discord Webhooks** the second your instance is provisioned.
- ⚙️ **Configurable Specs**: Supports custom OCPUs (1–4), RAM (6–24 GB), boot disk size (50–200 GB), and SSH keys.

---

## 📁 Repository Structure

```text
├── main.py                     # Main 24/7 auto-provisioning script
├── helper_setup.py             # Setup helper to discover ADs, Subnet and Image OCIDs
├── config.example.json         # Configuration template
├── requirements.txt            # Python dependencies (oci, requests, python-dotenv)
├── .gitignore                  # Ignores private keys, config.json, logs, and venv
├── .github/
│   └── workflows/
│       └── oracle_retry.yml    # Unstoppable GitHub Actions 24/7 claiming workflow
└── README.md                   # Documentation and setup guide
```

---

## 🛠️ Step-by-Step Setup Guide

### 1. Prerequisites
- An active Oracle Cloud account (Free Tier or Pay-As-You-Go).
- Python 3.10 or higher.
- An OCI API Key (generated via OCI Console under **Profile** $\to$ **API Keys** $\to$ **Add API Key**).

---

### 2. Installation & Dependency Setup

Clone the repository and install required packages:

```bash
git clone https://github.com/markdudov/oracle.git
cd oracle

python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

---

### 3. Obtain Credentials & Run Setup Helper

1. Download your private API key (`.pem`) from Oracle Cloud and note down:
   - User OCID (`ocid1.user.oc1..`)
   - Tenancy OCID (`ocid1.tenancy.oc1..`)
   - Fingerprint (`xx:xx:xx:...`)
   - Region (e.g. `eu-frankfurt-1`, `us-ashburn-1`, etc.)

2. Copy the example configuration:
   ```bash
   cp config.example.json config.json
   ```

3. Fill in your `user_ocid`, `tenancy_ocid`, `fingerprint`, and `key_file_path` in `config.json`.

4. Run `helper_setup.py` to auto-discover your Subnet OCID, Image OCID, and Availability Domains:
   ```bash
   python helper_setup.py
   ```
   *The helper will print out your tenancy's subnets and Ubuntu OS images for ARM A1.Flex. Copy those OCIDs into your `config.json`.*

---

### 4. Configuration Reference (`config.json`)

```json
{
  "user_ocid": "ocid1.user.oc1..aaaaaaa...",
  "tenancy_ocid": "ocid1.tenancy.oc1..aaaaaaa...",
  "fingerprint": "xx:xx:xx:xx:xx:xx:xx:xx:xx:xx:xx:xx:xx:xx:xx:xx",
  "key_file_path": "~/.oci/oci_api_key.pem",
  "region": "eu-frankfurt-1",
  "compartment_ocid": "ocid1.tenancy.oc1..aaaaaaa...",
  "subnet_ocid": "ocid1.subnet.oc1.eu-frankfurt-1...aaaaaaa...",
  "image_ocid": "ocid1.image.oc1.eu-frankfurt-1...aaaaaaa...",
  "ssh_public_key": "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI... or ssh-rsa AAAAB3NzaC1yc2E...",
  "shape": "VM.Standard.A1.Flex",
  "ocpus": 4,
  "memory_in_gbs": 24,
  "display_name": "oracle-arm-instance",
  "boot_volume_size_in_gbs": 50,
  "retry_interval_seconds": 60,
  "availability_domains": [],
  "telegram_bot_token": "",
  "telegram_chat_id": "",
  "discord_webhook_url": ""
}
```

| Parameter | Type | Required | Description |
| :--- | :---: | :---: | :--- |
| `user_ocid` | String | Yes | OCID of your OCI user |
| `tenancy_ocid` | String | Yes | OCID of your Tenancy |
| `fingerprint` | String | Yes | Fingerprint of your uploaded API key |
| `key_file_path` | String | Yes* | Path to your downloaded private key (`.pem`). (*Not required if using GitHub Actions secret) |
| `region` | String | Yes | OCI region identifier (e.g. `eu-frankfurt-1`) |
| `subnet_ocid` | String | Yes | OCID of your Virtual Cloud Network (VCN) Subnet |
| `image_ocid` | String | Yes | OCID of the operating system image (Canonical Ubuntu) |
| `ssh_public_key` | String | Yes | Your public SSH key (`id_ed25519.pub` or `id_rsa.pub`) |
| `shape` | String | No | Target VM shape (Default: `VM.Standard.A1.Flex`) |
| `ocpus` | Number | No | Number of OCPUs (Default: `4` for Always Free max ARM) |
| `memory_in_gbs` | Number | No | RAM in GB (Default: `24` for Always Free max ARM) |
| `display_name` | String | No | Name for your instance in OCI Console |
| `boot_volume_size_in_gbs`| Number | No | Disk size in GB (50–200 GB Always Free) |
| `retry_interval_seconds` | Number | No | Delay between attempts (Default: `60`) |
| `telegram_bot_token` | String | No | Optional Telegram bot token for instant launch alerts |
| `telegram_chat_id` | String | No | Optional Telegram chat ID |
| `discord_webhook_url` | String | No | Optional Discord webhook URL for instant launch alerts |

---

## 🚀 Running the Script

### Option A: Run 24/7 Locally or on a VPS

Start the script:
```bash
python main.py
```

To run continuously in the background using `tmux` or `nohup`:
```bash
nohup python3 main.py > oracle_claimer.log 2>&1 &
```

Or run inside a persistent `tmux` session:
```bash
tmux new -s oracle
python main.py
# Press Ctrl+B then D to detach
```

---

### Option B: Run 24/7 in the Cloud (GitHub Actions)

You can run the script completely in GitHub Actions without keeping any local computer running.

1. Go to your GitHub repository: **Settings** $\to$ **Secrets and variables** $\to$ **Actions**.
2. Add the following repository secrets:
   - `OCI_CONFIG_JSON`: The entire contents of your completed `config.json`.
   - `OCI_API_KEY_PEM`: The entire raw contents of your private API key (`.pem` file), including the `-----BEGIN RSA PRIVATE KEY-----` and `-----END RSA PRIVATE KEY-----` headers.
3. Enable GitHub Actions workflow permissions:
   - Go to **Settings** $\to$ **Actions** $\to$ **General**.
   - Under **Workflow permissions**, select **Read and write permissions** (required so the workflow can dispatch its next run).
   - Save.
4. Go to **Actions** tab $\to$ Select **Oracle Cloud Free Tier Auto-Retry** $\to$ Click **Run workflow**.

> 💡 **How the 24/7 GitHub Actions loop works:**
> The workflow runs 10 retry loops (~8 minutes) per job. If capacity is not yet available, the workflow automatically triggers the next run via `gh workflow run`, creating an infinite continuous loop. In addition, a cron schedule runs every 30 minutes as a self-healing fallback. Once the instance is successfully created, the marker file stops the chain and sends you a notification!

---

## ❓ Frequently Asked Questions (FAQ)

### 1. How long does it usually take to get an ARM instance?
Oracle Cloud capacity frees up whenever other users terminate instances or when Oracle provisions new server racks in the data center. Depending on your region, it can take anywhere from a few hours to several days. The script is designed to run silently 24/7 until a slot opens.

### 2. Can I get banned for running this script?
No. The script queries the official Oracle Cloud Infrastructure API using documented rate-compliant intervals (45–60s) with proper backoff, respecting all OCI API service policies.

### 3. What happens once the machine is created?
The script prints the new Instance ID, writes a success marker (`/tmp/vm_created`), sends you a Telegram/Discord notification, and terminates cleanly. You can then immediately SSH into your new server using your public key and the public IP assigned by Oracle.

---

## 📄 License

This project is licensed under the [MIT License](LICENSE).
