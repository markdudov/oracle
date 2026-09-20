#!/usr/bin/env python3
"""
Production Reoon Email Verification & SalesBlink Synchronization Pipeline
- Iteratively drains ALL available Reoon Daily Credits (Multi-Pass Auto-Drain).
- Fetches EXACTLY the number of available daily credits from PostgreSQL.
- Submits bulk verification task to Reoon Email Verifier API.
- Polls for completion, updates PostgreSQL with statuses & scores.
- Pushes SAFE verified leads directly to SalesBlink via Official REST API:
  POST https://run.salesblink.io/api/public/v1.0.0/contacts
- Marks synced leads in PostgreSQL with timestamps ONLY on successful HTTP 200 push.
"""

import datetime
import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request

CONFIG_FILE = "/etc/reoon_config.json"
SALESBLINK_LIST_ID = "034f362a-1a45-4d61-84ed-4bdb7f2d9405"
SALESBLINK_API_KEY = (
    "key-65ff93901953f8484edafdb5fffc0f73a1019c9fd9a9e4e91994450d9a9a44e0"
)
SALESBLINK_API_URL = "https://run.salesblink.io/api/public/v1.0.0/contacts"
POSTGRES_CONTAINER = "postgres-qk8flfhcjjhydu5hkxdplp0n"
LOG_FILE = "/var/log/reoon_salesblink_pipeline.log"
DEFAULT_DAILY_LIMIT = 4500
MIN_CREDIT_THRESHOLD = 1


def log(msg):
  ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
  entry = f"[{ts}] {msg}"
  print(entry)
  try:
    with open(LOG_FILE, "a") as f:
      f.write(entry + "\n")
  except Exception:
    pass


def get_reoon_accounts():
  """Loads Reoon accounts from /etc/reoon_config.json or REOON_API_KEY env.

  Supports:
    - {"reoon_accounts": [{"name": "...", "api_key": "..."}, ...]}
    - {"reoon_api_keys": ["key1", "key2", ...]}
    - {"reoon_api_key": "key1"} (legacy single key)
  """
  accounts = []
  if os.path.exists(CONFIG_FILE):
    try:
      with open(CONFIG_FILE, "r") as f:
        data = json.load(f)
        if "reoon_accounts" in data and isinstance(data["reoon_accounts"], list):
          for item in data["reoon_accounts"]:
            if isinstance(item, dict) and item.get("api_key"):
              accounts.append({
                  "name": item.get("name", f"Account {len(accounts)+1}"),
                  "api_key": item.get("api_key").strip(),
              })
        elif "reoon_api_keys" in data and isinstance(data["reoon_api_keys"], list):
          for i, key in enumerate(data["reoon_api_keys"]):
            if key:
              accounts.append({
                  "name": f"Account {i+1}",
                  "api_key": str(key).strip(),
              })
        elif "reoon_api_key" in data and data["reoon_api_key"]:
          accounts.append({
              "name": "Default Account",
              "api_key": data["reoon_api_key"].strip(),
          })
    except Exception as e:
      log(f"⚠️ Error reading config file {CONFIG_FILE}: {e}")

  if not accounts:
    env_key = os.environ.get("REOON_API_KEY", "").strip()
    if env_key:
      accounts.append({
          "name": "Env Account",
          "api_key": env_key,
      })

  return accounts


def get_reoon_api_key():
  accounts = get_reoon_accounts()
  return accounts[0]["api_key"] if accounts else ""


def get_remaining_daily_credits(api_key):
  url = (
      "https://emailverifier.reoon.com/api/v1/check-account-balance/?key="
      + api_key
  )
  try:
    req = urllib.request.Request(url)
    with urllib.request.urlopen(req, timeout=15) as resp:
      res = json.loads(resp.read().decode("utf-8"))
      credits = res.get("remaining_daily_credits")
      if credits is not None:
        log(f"💳 Reoon Account Balance: {credits} Daily Credits remaining.")
        return int(credits)
  except Exception as e:
    log(f"⚠️ Warning querying Reoon balance: {e}. Falling back to default.")
  return DEFAULT_DAILY_LIMIT


def run_psql(sql):
  cmd = [
      "docker",
      "exec",
      POSTGRES_CONTAINER,
      "psql",
      "-U",
      "n8n",
      "-d",
      "n8n",
      "-t",
      "-A",
      "-c",
      sql,
  ]
  res = subprocess.run(cmd, capture_output=True, text=True, check=True)
  return res.stdout.strip()


def fetch_unverified_leads(limit):
  if limit <= 0:
    return []
  sql = f"""
    SELECT json_agg(t) FROM (
        SELECT id, email, first_name, channel_name, niche, country, country_code, language, subscribers, recent_video_title, channel_url, source
        FROM leads_pipeline
        WHERE verification_status IS NULL
        ORDER BY id ASC
        LIMIT {limit}
    ) t;
    """
  out = run_psql(sql)
  if not out or out == "null":
    return []
  return json.loads(out)


def submit_reoon_bulk_task(api_key, emails):
  url = "https://emailverifier.reoon.com/api/v1/create-bulk-verification-task/"
  task_name = (
      f"n8n_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}"
  )  # max 25 chars
  payload = {"name": task_name, "emails": emails, "key": api_key}
  data = json.dumps(payload).encode("utf-8")
  req = urllib.request.Request(
      url, data=data, headers={"Content-Type": "application/json"}
  )
  with urllib.request.urlopen(req, timeout=30) as resp:
    res = json.loads(resp.read().decode("utf-8"))
    return res


def poll_reoon_task_results(api_key, task_id, max_wait=3600, interval=10):
  url = f"https://emailverifier.reoon.com/api/v1/get-result-bulk-verification-task/?key={api_key}&task_id={task_id}"
  waited = 0
  consecutive_errors = 0
  while waited < max_wait:
    try:
      req = urllib.request.Request(url)
      with urllib.request.urlopen(req, timeout=60) as resp:
        res = json.loads(resp.read().decode("utf-8"))
        status = str(res.get("status", "")).lower()
        if status in ["completed", "success", "finished"]:
          return res
        pct = res.get("progress_percentage", 0)
        checked = res.get("count_checked", 0)
        total = res.get("count_total", 0)
        log(
            f"⏳ Reoon verification task {task_id} in progress: {pct}% "
            f"({checked}/{total} checked, waited {waited}s)..."
        )
        consecutive_errors = 0
    except Exception as e:
      consecutive_errors += 1
      log(f"⚠️ Warning polling Reoon task (attempt error #{consecutive_errors}): {e}")
      if consecutive_errors > 10:
        raise
    time.sleep(interval)
    waited += interval
  raise TimeoutError(f"Reoon task {task_id} did not complete within {max_wait}s")


def update_lead_verification(email, status, score):
  clean_email = email.replace("'", "''")
  clean_status = status.replace("'", "''")
  try:
    score_val = int(score)
  except Exception:
    score_val = 0
  sql = f"""
    UPDATE leads_pipeline
    SET verification_status = '{clean_status}', reoon_score = {score_val}, verified_at = NOW()
    WHERE email = '{clean_email}';
    """
  run_psql(sql)


def batch_update_lead_verifications(verifications):
  """Fast batch update of hundreds/thousands of leads in PostgreSQL using a single multi-row VALUES query."""
  if not verifications:
    return
  chunk_size = 400
  for i in range(0, len(verifications), chunk_size):
    chunk = verifications[i : i + chunk_size]
    values_rows = []
    for email, status, score in chunk:
      clean_email = email.replace("'", "''")
      clean_status = status.replace("'", "''")
      try:
        score_val = int(score)
      except Exception:
        score_val = 0
      values_rows.append(f"('{clean_email}', '{clean_status}', {score_val})")

    values_sql = ",\n".join(values_rows)
    sql = f"""
      UPDATE leads_pipeline AS l
      SET verification_status = v.status, reoon_score = v.score::int, verified_at = NOW()
      FROM (VALUES
        {values_sql}
      ) AS v(email, status, score)
      WHERE l.email = v.email;
    """
    run_psql(sql)


def push_to_salesblink(contacts):
  if not contacts:
    return 0

  total_synced = 0
  chunk_size = 400

  for i in range(0, len(contacts), chunk_size):
    chunk = contacts[i : i + chunk_size]
    payload = {
        "list_id": SALESBLINK_LIST_ID,
        "remove_duplicates": True,
        "contacts": chunk,
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        SALESBLINK_API_URL,
        data=data,
        headers={
            "Content-Type": "application/json",
            "Authorization": SALESBLINK_API_KEY,
        },
        method="POST",
    )
    try:
      with urllib.request.urlopen(req, timeout=45) as resp:
        res = json.loads(resp.read().decode("utf-8"))
        if res.get("success") is True or resp.status == 200:
          synced_count = len(chunk)
          total_synced += synced_count
          log(
              f"✅ Pushed batch of {synced_count} SAFE contacts to SalesBlink"
              f" list {SALESBLINK_LIST_ID}!"
          )
        else:
          log(f"⚠️ SalesBlink API returned unexpected response: {res}")
    except Exception as e:
      log(f"⚠️ SalesBlink REST sync error for batch: {e}")

  return total_synced


def mark_leads_salesblink_synced(emails):
  if not emails:
    return
  for i in range(0, len(emails), 200):
    chunk = emails[i : i + 200]
    escaped_chunk = [e.replace("'", "''") for e in chunk]
    email_list = ", ".join(f"'{e}'" for e in escaped_chunk)
    sql = f"""
        UPDATE leads_pipeline
        SET salesblink_synced = TRUE, salesblink_synced_at = NOW()
        WHERE email IN ({email_list});
        """
    run_psql(sql)


def sync_pending_safe_leads_to_salesblink():
  """Finds verified SAFE leads in DB that have not yet been synced to SalesBlink and syncs them."""
  sql = """
    SELECT json_agg(t) FROM (
        SELECT email, first_name, channel_name AS company_name, niche AS job_title,
               country, country_code, language, subscribers, recent_video_title,
               channel_url, source, reoon_score
        FROM leads_pipeline
        WHERE verification_status = 'safe' AND salesblink_synced = FALSE
        ORDER BY id ASC
    ) t;
    """
  out = run_psql(sql)
  if not out or out == "null":
    return 0
  safe_leads = json.loads(out)
  if not safe_leads:
    return 0

  log(
      f"🔄 Found {len(safe_leads)} verified SAFE leads pending sync to"
      " SalesBlink..."
  )
  pushed_count = push_to_salesblink(safe_leads)
  if pushed_count > 0:
    emails = [l["email"] for l in safe_leads[:pushed_count]]
    mark_leads_salesblink_synced(emails)
    log(
        f"🎉 Successfully synced {pushed_count} SAFE contacts to SalesBlink"
        " list: SilenceTrimmer Youtubers Contacts!"
    )
  return pushed_count


def process_single_batch(api_key, batch_size):
  leads = fetch_unverified_leads(batch_size)
  if not leads:
    log("🎉 All leads in the pipeline have already been verified!")
    return {"status": "all_completed", "verified": 0, "safe": 0}

  log(f"📋 Fetched {len(leads)} unverified leads from PostgreSQL.")
  emails = [l["email"] for l in leads]

  log(f"📤 Submitting {len(emails)} emails to Reoon Bulk Verification API...")
  task_res = submit_reoon_bulk_task(api_key, emails)
  task_id = task_res.get("task_id") or task_res.get("id")
  if not task_id:
    log(f"❌ Error creating Reoon task: {task_res}")
    return {"status": "error", "verified": 0, "safe": 0}

  log(
      "✅ Reoon task created successfully! Task ID:"
      f" {task_id}. Polling for results..."
  )
  results_data = poll_reoon_task_results(api_key, task_id)

  results = results_data.get("results", {})
  safe_leads_for_salesblink = []
  safe_emails = []

  leads_map = {l["email"]: l for l in leads}

  verified_count = 0
  safe_count = 0
  invalid_count = 0
  disposable_count = 0
  catch_all_count = 0

  if isinstance(results, dict):
    items = results.items()
  elif isinstance(results, list):
    items = [(r.get("email"), r) for r in results]
  else:
    items = []

  verifications_to_save = []
  processed_emails = set()

  for email, res in items:
    if not email:
      continue
    status = str(res.get("status", "unknown")).lower()
    score = res.get("overall_score") or res.get("score") or 0
    verifications_to_save.append((email, status, score))
    processed_emails.add(email)
    verified_count += 1

    if status == "safe":
      safe_count += 1
      lead_info = leads_map.get(email, {})
      contact = {
          "email": email,
          "first_name": lead_info.get("first_name") or "",
          "company_name": lead_info.get("channel_name") or "",
          "job_title": lead_info.get("niche") or "Content Creator",
          "country": lead_info.get("country") or "",
          "country_code": lead_info.get("country_code") or "",
          "language": lead_info.get("language") or "",
          "subscribers": lead_info.get("subscribers") or "",
          "recent_video_title": lead_info.get("recent_video_title") or "",
          "channel_url": lead_info.get("channel_url") or "",
          "source": lead_info.get("source") or "Curated YouTube ICP",
          "reoon_score": score,
      }
      safe_leads_for_salesblink.append(contact)
      safe_emails.append(email)
    elif status == "invalid":
      invalid_count += 1
    elif status == "disposable":
      disposable_count += 1
    elif status == "catch_all":
      catch_all_count += 1

  # Handle any emails rejected by Reoon syntax filter that were omitted from results
  missing_emails = [e for e in emails if e not in processed_emails]
  if missing_emails:
    log(f"⚠️ {len(missing_emails)} emails omitted from results (rejected syntax/format). Marking as rejected.")
    for e in missing_emails:
      verifications_to_save.append((e, "rejected_by_verifier", 0))

  log(f"💾 Updating {len(verifications_to_save)} verification results in PostgreSQL...")
  batch_update_lead_verifications(verifications_to_save)

  log(
      f"📊 Verification Summary: Total: {verified_count} | Safe: {safe_count} |"
      f" CatchAll: {catch_all_count} | Invalid: {invalid_count} | Disposable:"
      f" {disposable_count}"
  )

  pushed_count = 0
  if safe_leads_for_salesblink:
    log(
        f"🚀 Pushing {len(safe_leads_for_salesblink)} SAFE verified leads to"
        " SalesBlink..."
    )
    pushed_count = push_to_salesblink(safe_leads_for_salesblink)
    if pushed_count > 0:
      mark_leads_salesblink_synced(safe_emails[:pushed_count])
      log(
          f"🎉 Successfully synced {pushed_count} verified leads to SalesBlink"
          " list: SilenceTrimmer Youtubers Contacts!"
      )

  return {
      "status": "success",
      "verified": verified_count,
      "safe": safe_count,
      "pushed": pushed_count,
  }


def run_pipeline():
  log("==================================================")
  log(
      "🚀 Starting Multi-Account Auto-Drain Reoon Verification & SalesBlink"
      " Pipeline..."
  )

  accounts = get_reoon_accounts()
  if not accounts:
    log(
        "❌ Error: No valid Reoon accounts or API keys found in"
        f" {CONFIG_FILE} or REOON_API_KEY env."
    )
    sys.exit(1)

  log(f"📋 Loaded {len(accounts)} Reoon account(s) for verification rotation:")
  for acc in accounts:
    log(f"   • {acc['name']} (Key: ...{acc['api_key'][-6:]})")

  grand_total_verified = 0
  grand_total_safe = 0
  grand_total_pushed = 0

  for acc_idx, account in enumerate(accounts, 1):
    acc_name = account["name"]
    api_key = account["api_key"]

    log("--------------------------------------------------")
    log(f"🔄 [{acc_idx}/{len(accounts)}] Processing {acc_name}...")

    pass_num = 1
    max_passes = 10
    acc_verified = 0
    acc_safe = 0

    while pass_num <= max_passes:
      available_credits = get_remaining_daily_credits(api_key)
      if available_credits < MIN_CREDIT_THRESHOLD:
        log(
            f"✨ [{acc_name}] Only {available_credits} credits remaining"
            f" (< {MIN_CREDIT_THRESHOLD}). Daily credits fully drained to ZERO!"
        )
        break

      batch_size = min(available_credits, DEFAULT_DAILY_LIMIT)
      log(
          f"🎯 [{acc_name}] [Pass {pass_num}] Target verification batch size:"
          f" {batch_size} emails (Available Daily Credits: {available_credits})."
      )

      res = process_single_batch(api_key, batch_size)
      if res.get("status") == "all_completed":
        log(
            "🎉 All leads in database are already verified! Nothing left to"
            " process."
        )
        break

      batch_verified = res.get("verified", 0)
      batch_safe = res.get("safe", 0)

      if batch_verified == 0 and res.get("status") != "success":
        log(
            f"⚠️ [{acc_name}] No leads were verified in this pass. Moving to"
            " next account."
        )
        break

      acc_verified += batch_verified
      acc_safe += batch_safe
      grand_total_pushed += res.get("pushed", 0)

      pass_num += 1
      time.sleep(3)

    grand_total_verified += acc_verified
    grand_total_safe += acc_safe

    final_acc_credits = get_remaining_daily_credits(api_key)
    log(
        f"✅ [{acc_name}] Completed! Verified: {acc_verified} | Safe:"
        f" {acc_safe} | Remaining Credits: {final_acc_credits}"
    )

  # Final safety check: sync any pending verified safe leads across all batches
  sync_pending_safe_leads_to_salesblink()

  log("==================================================")
  log("🏁 Multi-Account Pipeline Run Completed Successfully!")
  log(
      f"📊 Grand Totals: Accounts Processed: {len(accounts)} | Total Verified:"
      f" {grand_total_verified} | Total Safe: {grand_total_safe} | Total Synced"
      f" to SalesBlink: {grand_total_pushed}"
  )
  log("==================================================")

  return {
      "status": "success",
      "accounts_count": len(accounts),
      "total_verified": grand_total_verified,
      "total_safe": grand_total_safe,
      "total_pushed": grand_total_pushed,
  }


if __name__ == "__main__":
  run_pipeline()
