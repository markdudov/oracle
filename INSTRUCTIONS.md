# 📖 Zero-Friction Setup Guide: 24/7 Oracle VM Auto-Claimer

Set up your continuous Oracle Cloud Always Free VM claimer in **under 3 minutes** using **GitHub Actions**.

Once started, it runs **24/7 continuously in the cloud for free** until it captures an Always Free ARM instance (`VM.Standard.A1.Flex` with **2 OCPUs and 12 GB RAM**).

---

> [!IMPORTANT]
> **Oracle Cloud Always Free ARM Policy Notice**:  
> Oracle updated its Always Free compute limits for Ampere A1 (`VM.Standard.A1.Flex`) instances:  
> - **Current Free Tier Limit:** 1,500 OCPU hours and 9,000 GB-hours per month (equivalent to **2 OCPUs and 12 GB RAM**).  
> - Requesting 4 OCPUs and 24 GB RAM on an Always Free tier account will now trigger quota errors or unexpected billing.  
> - This repository defaults strictly to **2 OCPUs and 12 GB RAM** to guarantee 100% free operation within Oracle's updated rules.

---

## ⚡ What is 100% Automated For You?
- 🧠 **Zero Configuration Parsing**: Just copy-paste the raw Oracle preview text — no manual JSON editing!
- 🌐 **Automatic Subnet Resolution**: Automatically finds your public subnet (or creates a VCN + Subnet if your account is blank).
- 💿 **Automatic OS Image Resolution**: Automatically picks the latest Canonical Ubuntu LTS image for your region.
- 🔑 **Automatic SSH Key Generation**: Don't have an SSH key? The bot generates one automatically and uploads the private key to GitHub Artifacts for you!
- 🔄 **Autonomous 24/7 Self-Dispatch Loop**: Never stops until your machine is created.

---

## ⏱️ Quick Step-by-Step (Only 2 Secrets Needed!)

### Step 1: Fork this Repository
Click the **Fork** button at the top-right corner of this GitHub page to create your own copy.

---

### Step 2: Generate an Oracle Cloud API Key
1. Log into your [Oracle Cloud Console](https://cloud.oracle.com).
2. Click your **Profile icon** (top right) $\to$ **User Settings**.
3. Under **Resources** (bottom-left menu), click **API Keys** $\to$ **Add API Key**.
4. Choose **Generate API Key Pair**:
   - Click **Download Private Key** (saves as `...key.pem`).
   - Click **Add**.
5. A popup titled **Configuration File Preview** will appear. **Copy the entire text block**. It looks like this:
   ```ini
   [DEFAULT]
   user=ocid1.user.oc1..aaaaaaa...
   fingerprint=xx:xx:xx:xx:xx:xx:xx:xx:xx:xx:xx:xx:xx:xx:xx:xx
   key_file=<path to your private keyfile> # TODO
   tenancy=ocid1.tenancy.oc1..aaaaaaa...
   region=eu-frankfurt-1
   ```

---

### Step 3: Add Secrets to Your GitHub Repository
In your **forked GitHub repository**:
1. Go to **Settings** $\to$ **Secrets and variables** $\to$ **Actions**.
2. Click **New repository secret** and add these **two secrets**:

| Secret Name | What to Paste | Required |
| :--- | :--- | :---: |
| `OCI_CONFIG` | Paste the **entire text block** you copied from the Oracle "Configuration File Preview" in Step 2. | **Yes** |
| `OCI_API_KEY_PEM` | Open your downloaded `.pem` private key file with any text editor, and paste the entire content (including `-----BEGIN RSA PRIVATE KEY-----` and `-----END RSA PRIVATE KEY-----`). | **Yes** |
| `SSH_PUBLIC_KEY` | *(Optional)* Your public SSH key (`id_ed25519.pub`). If left empty, the bot **automatically generates a fresh key for you**! | No |
| `TELEGRAM_BOT_TOKEN` | *(Optional)* Telegram Bot Token for launch alerts. | No |
| `TELEGRAM_CHAT_ID` | *(Optional)* Telegram Chat ID for launch alerts. | No |
| `DISCORD_WEBHOOK_URL`| *(Optional)* Discord Webhook URL for launch alerts. | No |

---

### Step 4: Enable Workflow Write Permissions (Crucial!)
To allow the GitHub Actions runner to automatically re-trigger itself in an infinite continuous chain:
1. Go to **Settings** $\to$ **Actions** $\to$ **General**.
2. Scroll to **Workflow permissions**.
3. Select **Read and write permissions**.
4. Click **Save**.

---

### Step 5: Start the 24/7 Claimer!
1. Go to the **Actions** tab in your repository.
2. Click **I understand my workflows, go ahead and enable them** (if prompted).
3. In the left sidebar, click **Oracle Cloud Free Tier Auto-Retry**.
4. Click **Run workflow** (on the right) $\to$ **Run workflow**.

That's it! Your workflow is now spinning 24/7 in the cloud.

---

## 🔑 How to SSH Into Your New Server

When Oracle capacity frees up and your machine is provisioned:

1. **If you provided `SSH_PUBLIC_KEY`**:
   ```bash
   ssh -i ~/.ssh/id_ed25519 ubuntu@<YOUR_INSTANCE_PUBLIC_IP>
   ```

2. **If you let the bot auto-generate your SSH key**:
   - Go to the successful **Actions** run.
   - Scroll down to the **Artifacts** section at the bottom.
   - Download the `oracle-ssh-private-key` artifact (contains `oracle_vm_key`).
   - Run:
     ```bash
     chmod 600 oracle_vm_key
     ssh -i oracle_vm_key ubuntu@<YOUR_INSTANCE_PUBLIC_IP>
     ```

---

## ❓ Common Questions

- **Do I need to keep my computer on?**  
  No! The script runs entirely on GitHub's cloud servers.
- **What happens when the machine is created?**  
  The workflow detects creation, writes a success stop marker, halts the loop, and notifies you immediately via Telegram/Discord (if configured).
