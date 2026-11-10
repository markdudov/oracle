# 📖 Complete Step-by-Step Setup Guide (24/7 Free VM Claimer)

Follow this quick guide to set up the **Oracle Cloud Always Free VM Auto-Claimer** using **GitHub Actions**. Once configured, it will run **24/7 continuously in the cloud for free** until it successfully provisions your machine.

---

## ⏱️ Quick Summary (5 Minutes Setup)
1. **Fork** this repository.
2. **Generate an API Key** in Oracle Cloud Console and download the `.pem` private key.
3. **Add Secrets** in your GitHub repository.
4. **Enable Workflow Write Permissions** in GitHub Settings.
5. **Click "Run workflow"** — the bot will run automatically 24/7!

---

## 📋 Step 1: Fork this Repository
1. Look at the top right of this repository page on GitHub.
2. Click the **Fork** button to create your own copy of this project under your personal GitHub account.

---

## 🔑 Step 2: Generate an Oracle Cloud API Key
To allow the script to check availability and launch your machine, Oracle requires an API key.

1. Log into your [Oracle Cloud Console](https://cloud.oracle.com).
2. In the top-right corner, click on your **Profile icon** (User Avatar) $\to$ Select **User Settings** (or your username).
3. Scroll down on the left navigation to the **Resources** menu and click **API Keys**.
4. Click **Add API Key**:
   - Select **Generate API Key Pair**.
   - Click **Download Private Key** (saves as a `.pem` file, e.g., `oracle_api_key.pem`). **Keep this file safe!**
   - Click **Add**.
5. Oracle will show a popup window titled **Configuration File Preview**. Copy or take note of these 4 fields:
   - `user` (User OCID: `ocid1.user.oc1..aaaaaaa...`)
   - `fingerprint` (`xx:xx:xx:xx:xx:xx:xx:xx:xx:xx:xx:xx:xx:xx:xx:xx`)
   - `tenancy` (Tenancy OCID: `ocid1.tenancy.oc1..aaaaaaa...`)
   - `region` (Your home region, e.g., `eu-frankfurt-1`, `us-ashburn-1`)

---

## 🔐 Step 3: Add Secrets in GitHub

Go to your **forked repository on GitHub**:
1. Click **Settings** (tab at the top).
2. In the left sidebar, click **Secrets and variables** $\to$ **Actions**.
3. Under **Repository secrets**, click **New repository secret**.

You have **two easy ways** to configure your secrets:

### Option A: The Simplest Way (Individual Secrets)
Add each secret individually (no JSON editing required!):

| Secret Name | Value | Required |
| :--- | :--- | :---: |
| `OCI_USER_OCID` | Your user OCID (`ocid1.user.oc1..`) | **Yes** |
| `OCI_TENANCY_OCID` | Your tenancy OCID (`ocid1.tenancy.oc1..`) | **Yes** |
| `OCI_FINGERPRINT` | Your key fingerprint (`xx:xx:xx...`) | **Yes** |
| `OCI_REGION` | Your region (e.g. `eu-frankfurt-1`) | **Yes** |
| `OCI_API_KEY_PEM` | Full text of your downloaded private key (`.pem`) including the `-----BEGIN...` and `-----END...` headers | **Yes** |
| `SSH_PUBLIC_KEY` | Your public SSH key (`id_ed25519.pub` or `id_rsa.pub`) | **Yes** |
| `TELEGRAM_BOT_TOKEN` | Your Telegram Bot token (optional, for alerts) | No |
| `TELEGRAM_CHAT_ID` | Your Telegram Chat ID (optional, for alerts) | No |
| `DISCORD_WEBHOOK_URL`| Your Discord Webhook URL (optional, for alerts) | No |

> 💡 **Subnet & OS Image Auto-Detection**:
> You **do not** need to search for Subnet OCID or Image OCID! The script automatically queries Oracle Cloud to detect your default public subnet and the latest Canonical Ubuntu ARM image for your region.

---

### Option B: Single JSON Secret (`OCI_CONFIG_JSON`)
Alternatively, create one secret named `OCI_CONFIG_JSON` containing the JSON:

```json
{
  "user_ocid": "ocid1.user.oc1..aaaaaaa...",
  "tenancy_ocid": "ocid1.tenancy.oc1..aaaaaaa...",
  "fingerprint": "xx:xx:xx:xx:xx:xx:xx:xx:xx:xx:xx:xx:xx:xx:xx:xx",
  "region": "eu-frankfurt-1",
  "ssh_public_key": "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI... (or your ssh-rsa key)",
  "shape": "VM.Standard.A1.Flex",
  "ocpus": 4,
  "memory_in_gbs": 24,
  "boot_volume_size_in_gbs": 50,
  "telegram_bot_token": "",
  "telegram_chat_id": "",
  "discord_webhook_url": ""
}
```
And add `OCI_API_KEY_PEM` with your `.pem` key content.

---

## ⚡ Step 4: Enable Workflow Write Permissions (Crucial!)
To allow the GitHub Actions workflow to automatically re-dispatch itself 24/7 until capacity is found:

1. In your forked repository, go to **Settings** $\to$ **Actions** $\to$ **General**.
2. Scroll down to **Workflow permissions**.
3. Select **Read and write permissions**.
4. Click **Save**.

---

## 🚀 Step 5: Start the 24/7 Claimer Loop

1. In your repository, click the **Actions** tab at the top.
2. If prompted, click **I understand my workflows, go ahead and enable them**.
3. In the left sidebar, click **Oracle Cloud Free Tier Auto-Retry**.
4. Click the **Run workflow** dropdown on the right, and click the green **Run workflow** button.

---

## 🔄 How the 24/7 Loop Operates

- **Continuous Chain**: Each run executes up to 10 attempt cycles (~8 minutes). If all Availability Domains report `Out of host capacity`, the workflow automatically triggers the next run via `gh workflow run`, creating an infinite loop.
- **Safety Net Cron**: Even if GitHub transiently delays an action, a scheduled cron trigger (`15,45 * * * *`) fires every 30 minutes to resume the chain.
- **Automatic Termination**: As soon as Oracle grants capacity and creates your VM:
  1. The script writes a success marker (`/tmp/vm_created`).
  2. The workflow stops re-dispatching automatically.
  3. You immediately receive a **Telegram** or **Discord** message with the server's Instance ID!

---

## 🛠️ Connecting to Your New Server

Once created, find your VM's public IP in the Oracle Cloud Console (under **Compute** $\to$ **Instances**) and connect:

```bash
ssh -i ~/.ssh/id_ed25519 ubuntu@<YOUR_PUBLIC_IP>
```

Congratulations! Your Always Free Oracle Cloud ARM VM is now live!
