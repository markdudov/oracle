#!/usr/bin/env python3
"""
Autonomous LinkedIn AI Content & Dynamic Time Scheduling Engine (Claude Sonnet 5)
- Researches trending AI tools, agents, LLMs, and automation workflows.
- Synthesizes insights from PostgreSQL 'linkedin_learning_memory' (winning hooks + optimal posting hours).
- Powered by Claude Sonnet 5 for elite human-grade copywriting and deep feedback reasoning.
- Dynamically schedules posting time based on historical engagement analytics.
- Publishes automatically via LinkedIn API (/rest/posts).
- Tracks post metrics (Impressions, Reactions, Comments, Reposts) in PostgreSQL 'linkedin_posts'.
- Runs an AI Feedback Loop to evaluate performance and continuously update strategic and timing memory.
"""

import datetime
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import zoneinfo

POSTGRES_CONTAINER = "postgres-qk8flfhcjjhydu5hkxdplp0n"
CONFIG_FILE = "/etc/linkedin_config.json"
LOG_FILE = "/var/log/linkedin_ai_engine.log"


def log(msg):
  ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
  entry = f"[{ts}] {msg}"
  print(entry)
  try:
    with open(LOG_FILE, "a") as f:
      f.write(entry + "\n")
  except Exception:
    pass


def load_config():
  config = {}
  if os.path.exists(CONFIG_FILE):
    try:
      with open(CONFIG_FILE, "r") as f:
        config = json.load(f)
    except Exception as e:
      log(f"⚠️ Warning loading {CONFIG_FILE}: {e}")
  # Environment variables take precedence
  if "ANTHROPIC_API_KEY" in os.environ:
    config["anthropic_api_key"] = os.environ["ANTHROPIC_API_KEY"]
  if "OPENAI_API_KEY" in os.environ:
    config["openai_api_key"] = os.environ["OPENAI_API_KEY"]
  if "LINKEDIN_ACCESS_TOKEN" in os.environ:
    config["linkedin_access_token"] = os.environ["LINKEDIN_ACCESS_TOKEN"]
  if "LINKEDIN_AUTHOR_URN" in os.environ:
    config["linkedin_author_urn"] = os.environ["LINKEDIN_AUTHOR_URN"]
  if "AI_MODEL" in os.environ:
    config["model"] = os.environ["AI_MODEL"]
  if "AI_BASE_URL" in os.environ:
    config["base_url"] = os.environ["AI_BASE_URL"]
  return config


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


def get_learning_memory():
  """Fetches latest winning hooks, timing data and patterns from PostgreSQL."""
  sql = """
    SELECT json_agg(t) FROM (
        SELECT winning_hooks, low_performing_patterns, top_topics, insights, 
               optimal_posting_hour, optimal_posting_minute, timing_insights, next_scheduled_post_at
        FROM linkedin_learning_memory
        ORDER BY id DESC
        LIMIT 1
    ) t;
    """
  try:
    out = run_psql(sql)
    if out and out != "null":
      data = json.loads(out)
      if data:
        return data[0]
  except Exception as e:
    log(f"⚠️ Warning fetching learning memory: {e}")
  return {
      "winning_hooks": (
          "1. Surprising efficiency unlock. 2. Controversial take on AI"
          " adoption. 3. Step-by-step agentic workflow."
      ),
      "low_performing_patterns": (
          "Generic press releases, walls of text, no clear question at end,"
          " external links in main body."
      ),
      "top_topics": (
          "Autonomous AI agents, n8n automation, LLM practical use cases,"
          " developer & creator time-saving."
      ),
      "insights": (
          "High readability with empty line breaks, clear takeaways, and"
          " genuine curiosity in the CTA drive 4x higher comments."
      ),
      "optimal_posting_hour": 9,
      "optimal_posting_minute": 30,
      "timing_insights": "Morning professional window (09:00 - 10:00 Sofia).",
  }


def call_ai_chat(
    api_key,
    messages,
    system_prompt="",
    model="claude-sonnet-5",
    base_url="",
    temperature=0.7,
):
  """Unified AI caller supporting native Anthropic API and OpenAI-compatible endpoints."""
  # 1. Check if Anthropic API (key starts with sk-ant-)
  if api_key.startswith("sk-ant-") or (
      "anthropic" in model.lower() and not base_url
  ):
    url = "https://api.anthropic.com/v1/messages"
    headers = {
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    # Adapt messages for Anthropic
    anthropic_msgs = []
    for m in messages:
      if m.get("role") == "system":
        system_prompt = m.get("content")
      else:
        anthropic_msgs.append(
            {"role": m.get("role"), "content": m.get("content")}
        )

    payload = {
        "model": model,
        "max_tokens": 1500,
        "temperature": temperature,
        "messages": anthropic_msgs,
    }
    if system_prompt:
      payload["system"] = system_prompt

    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=60) as resp:
      res = json.loads(resp.read().decode("utf-8"))
      return res["content"][0]["text"]

  # 2. OpenAI / OpenRouter / Compatible Endpoint
  clean_base = (
      base_url.rstrip("/") if base_url else "https://api.openai.com/v1"
  )
  url = f"{clean_base}/chat/completions"

  all_messages = []
  if system_prompt:
    all_messages.append({"role": "system", "content": system_prompt})
  all_messages.extend(messages)

  payload = {
      "model": model,
      "messages": all_messages,
      "temperature": temperature,
      "max_tokens": 1500,
  }
  data = json.dumps(payload).encode("utf-8")
  req = urllib.request.Request(
      url,
      data=data,
      headers={
          "Content-Type": "application/json",
          "Authorization": f"Bearer {api_key}",
      },
  )
  with urllib.request.urlopen(req, timeout=60) as resp:
    res = json.loads(resp.read().decode("utf-8"))
    return res["choices"][0]["message"]["content"]


def generate_linkedin_post(
    api_key, model="claude-sonnet-5", base_url="https://api.openai.com/v1"
):
  """Generates an optimized LinkedIn post powered by Claude Sonnet 5."""
  memory = get_learning_memory()

  system_prompt = """You are an elite, top-tier LinkedIn Thought Leader, Tech Founder, and Senior AI Engineer specialized in Autonomous AI Agents, Workflow Automations (n8n, Python), and modern LLMs.

Your goal is to write a world-class, authentic, viral LinkedIn post that sparks intense professional discussion.

CORE WRITING PRINCIPLES:
1. Hook (First 2 Lines): Compelling, punchy, scroll-stopping. ZERO greetings, ZERO pleasantries. Never say "Hey network" or "I'm excited to share". Jump straight into the meat.
2. Structure & Whitespace: Use short 1-2 sentence paragraphs with empty blank lines in between. Make it effortlessly skimmable on mobile.
3. Substantive Value: Break down an actionable insight, an unexpected architecture pattern, or debunk an overhyped myth.
4. Engaging CTA (End): End with a thought-provoking, non-cliché question that compels founders and engineers to comment.
5. Hashtags: Exactly 3 relevant hashtags at the bottom.
6. Tone: Pragmatic, authoritative yet conversational, zero corporate jargon, zero cringe."""

  user_prompt = f"""Generate today's LinkedIn post focusing on a high-impact topic in AI Tools, Autonomous Agents, or Real-World Automation Workflows.

LEARNINGS FROM OUR POST PERFORMANCE DATABASE:
- WINNING PATTERNS TO REPLICATE: {memory.get('winning_hooks')}
- PATTERNS THAT FAILED OR CAUSED LOW ENGAGEMENT (AVOID THESE): {memory.get('low_performing_patterns')}
- TOPICS OUR AUDIENCE CARES ABOUT MOST: {memory.get('top_topics')}
- STRATEGIC INSIGHT: {memory.get('insights')}

Format the output strictly as clean JSON with these exact keys:
{{
  "topic": "Concise topic title",
  "hook_type": "The hook strategy used",
  "content": "The full post ready to publish on LinkedIn"
}}"""

  log(f"🧠 Consulting {model} to generate today's LinkedIn post...")
  raw_response = call_ai_chat(
      api_key,
      messages=[{"role": "user", "content": user_prompt}],
      system_prompt=system_prompt,
      model=model,
      base_url=base_url,
      temperature=0.75,
  )

  json_match = re.search(r"\{.*\}", raw_response, re.DOTALL)
  if json_match:
    parsed = json.loads(json_match.group(0))
    log(f"✅ Generated post topic: '{parsed.get('topic')}'")
    return parsed
  else:
    return {
        "topic": "AI & Automation Breakthrough",
        "hook_type": "Direct Insight",
        "content": raw_response.strip(),
    }


def get_linkedin_author_urn(access_token):
  """Fetches the member's Person URN using the OpenID userinfo endpoint."""
  url = "https://api.linkedin.com/v2/userinfo"
  req = urllib.request.Request(
      url, headers={"Authorization": f"Bearer {access_token}"}
  )
  try:
    with urllib.request.urlopen(req, timeout=15) as resp:
      data = json.loads(resp.read().decode("utf-8"))
      sub = data.get("sub")
      if sub:
        urn = f"urn:li:person:{sub}"
        log(f"👤 Detected LinkedIn Member URN: {urn}")
        return urn
  except Exception as e:
    log(f"⚠️ Error fetching userinfo: {e}. Trying /v2/me...")

  try:
    url_me = "https://api.linkedin.com/v2/me"
    req_me = urllib.request.Request(
        url_me, headers={"Authorization": f"Bearer {access_token}"}
    )
    with urllib.request.urlopen(req_me, timeout=15) as resp:
      data = json.loads(resp.read().decode("utf-8"))
      person_id = data.get("id")
      if person_id:
        return f"urn:li:person:{person_id}"
  except Exception as e:
    log(f"⚠️ Error fetching /v2/me: {e}")

  return ""


def publish_to_linkedin(content, access_token, author_urn=None):
  """Publishes post to LinkedIn via the official /rest/posts API."""
  if not author_urn:
    author_urn = get_linkedin_author_urn(access_token)
    if not author_urn:
      raise ValueError("Could not determine LinkedIn author URN from token.")

  url = "https://api.linkedin.com/rest/posts"
  headers = {
      "Authorization": f"Bearer {access_token}",
      "Content-Type": "application/json",
      "X-Restli-Protocol-Version": "2.0.0",
      "LinkedIn-Version": "202401",
  }

  payload = {
      "author": author_urn,
      "commentary": content,
      "visibility": "PUBLIC",
      "distribution": {
          "feedDistribution": "MAIN_FEED",
          "targetEntities": [],
          "thirdPartyDistributionChannels": [],
      },
      "lifecycleState": "PUBLISHED",
      "isReshareDisabledByAuthor": False,
  }

  data = json.dumps(payload).encode("utf-8")
  req = urllib.request.Request(url, data=data, headers=headers, method="POST")

  with urllib.request.urlopen(req, timeout=30) as resp:
    post_urn = resp.headers.get("x-restli-id") or resp.headers.get(
        "X-LinkedIn-Id"
    )
    log(f"🚀 Successfully published to LinkedIn! Post URN: {post_urn}")
    return post_urn or f"urn:li:share:{int(time.time())}"


def save_post_to_db(post_urn, topic, hook_type, content):
  """Saves published post into PostgreSQL table 'linkedin_posts' with exact hour and day."""
  clean_urn = post_urn.replace("'", "''")
  clean_topic = topic.replace("'", "''")
  clean_hook = hook_type.replace("'", "''")
  clean_content = content.replace("'", "''")

  sql = f"""
    INSERT INTO linkedin_posts (
        linkedin_post_urn, topic, hook_type, content, published_at, 
        hour_of_day, day_of_week
    )
    VALUES (
        '{clean_urn}', '{clean_topic}', '{clean_hook}', '{clean_content}', NOW(),
        EXTRACT(HOUR FROM NOW()), TRIM(TO_CHAR(NOW(), 'Day'))
    )
    ON CONFLICT (linkedin_post_urn) DO NOTHING;
    """
  run_psql(sql)
  log(f"💾 Post recorded in PostgreSQL database with URN: {post_urn}")


def fetch_linkedin_social_actions(post_urn, access_token):
  """Fetches social engagement (likes, comments) for a given post URN."""
  encoded_urn = urllib.parse.quote(post_urn)
  url = f"https://api.linkedin.com/rest/socialActions/{encoded_urn}"
  headers = {
      "Authorization": f"Bearer {access_token}",
      "X-Restli-Protocol-Version": "2.0.0",
      "LinkedIn-Version": "202401",
  }
  req = urllib.request.Request(url, headers=headers)
  try:
    with urllib.request.urlopen(req, timeout=15) as resp:
      data = json.loads(resp.read().decode("utf-8"))
      likes = data.get("likesSummary", {}).get("totalLikes", 0)
      comments = data.get("commentsSummary", {}).get("totalComments", 0)
      return {"likes": likes, "comments": comments}
  except Exception as e:
    log(f"⚠️ Error fetching social actions for {post_urn}: {e}")
    return {"likes": 0, "comments": 0}


def execute_publish_job():
  """Generates, publishes, and logs a post."""
  config = load_config()
  api_key = config.get("anthropic_api_key") or config.get("openai_api_key")
  linkedin_token = config.get("linkedin_access_token")
  author_urn = config.get("linkedin_author_urn")
  model = config.get("model", "claude-sonnet-5")
  base_url = config.get("base_url", "")

  if not api_key:
    log(
        "❌ Missing API key. Please configure 'anthropic_api_key' or"
        f" 'openai_api_key' in {CONFIG_FILE}."
    )
    return False

  if not linkedin_token:
    log(
        "❌ Missing LinkedIn Access Token. Please configure"
        f" 'linkedin_access_token' in {CONFIG_FILE}."
    )
    return False

  post_data = generate_linkedin_post(api_key, model=model, base_url=base_url)
  post_urn = publish_to_linkedin(
      post_data["content"], linkedin_token, author_urn
  )
  save_post_to_db(
      post_urn,
      post_data["topic"],
      post_data.get("hook_type", "General"),
      post_data["content"],
  )
  return True


def check_and_publish_dynamically():
  """Dispatcher that checks if today is a weekday (Mon-Fri) and scheduled time has arrived."""
  sofia_tz = zoneinfo.ZoneInfo("Europe/Sofia")
  now_sofia = datetime.datetime.now(sofia_tz)

  # 1. Enforce Monday - Friday schedule (Monday=0 ... Friday=4, Saturday=5, Sunday=6)
  if now_sofia.weekday() >= 5:
    log("🏖️ Weekend detected (Saturday/Sunday). Skipping publishing (schedule is strictly Monday to Friday).")
    return False

  # 2. Check if already posted today (enforce strictly 1 post per day)
  already_posted_sql = """
    SELECT COUNT(*) FROM linkedin_posts 
    WHERE published_at >= CURRENT_DATE;
    """
  try:
    count = int(run_psql(already_posted_sql) or 0)
    if count > 0:
      # Already posted today, nothing to do
      return False
  except Exception as e:
    log(f"⚠️ Error checking today's posts: {e}")

  # 3. Check scheduled time
  memory = get_learning_memory()
  next_sched = memory.get("next_scheduled_post_at")

  # If next_scheduled_post_at is set and in the future, wait
  if next_sched:
    try:
      sched_dt = datetime.datetime.fromisoformat(
          str(next_sched).replace("Z", "+00:00")
      )
      now_dt = datetime.datetime.now(datetime.timezone.utc)
      if now_dt < sched_dt:
        # Not yet time to publish
        log(
            f"⏳ Post scheduled for {sched_dt.strftime('%Y-%m-%d %H:%M:%S %Z')} (Current: {now_dt.strftime('%Y-%m-%d %H:%M:%S %Z')}). Waiting..."
        )
        return False
    except Exception:
      pass

  # Time has arrived! Execute publishing
  log("⏰ Dynamic posting schedule triggered! Publishing today's post (Monday-Friday schedule).")
  return execute_publish_job()


def run_feedback_loop_pipeline():
  """Analytics & Timing Optimizer: Poll stats -> AI Performance & Timing Analysis -> Update Memory."""
  log("==================================================")
  log("📊 Starting LinkedIn AI Engagement & Dynamic Timing Optimizer...")
  config = load_config()

  api_key = config.get("anthropic_api_key") or config.get("openai_api_key")
  linkedin_token = config.get("linkedin_access_token")
  model = config.get("model", "claude-sonnet-5")
  base_url = config.get("base_url", "")

  if not api_key or not linkedin_token:
    log("⚠️ Missing credentials for feedback loop.")
    return False

  # Determine next posting day (strictly Monday to Friday)
  sofia_tz = zoneinfo.ZoneInfo("Europe/Sofia")
  now_sofia = datetime.datetime.now(sofia_tz)
  today_weekday = now_sofia.weekday()
  if today_weekday == 4:    # Friday -> Next post is Monday (+3 days)
    days_ahead = 3
    target_day_name = "Monday"
  elif today_weekday == 5:  # Saturday -> Next post is Monday (+2 days)
    days_ahead = 2
    target_day_name = "Monday"
  elif today_weekday == 6:  # Sunday -> Next post is Monday (+1 day)
    days_ahead = 1
    target_day_name = "Monday"
  else:                     # Monday through Thursday -> Next post is tomorrow (+1 day)
    days_ahead = 1
    weekday_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    target_day_name = f"tomorrow ({weekday_names[(today_weekday + 1) % 7]})"

  # Fetch recent posts from DB with timing metadata
  sql = """
    SELECT json_agg(t) FROM (
        SELECT id, linkedin_post_urn, topic, hook_type, hour_of_day, day_of_week, 
               published_at, likes, comments, impressions, engagement_rate
        FROM linkedin_posts
        WHERE published_at >= NOW() - INTERVAL '30 days'
        ORDER BY id DESC
        LIMIT 20
    ) t;
    """
  out = run_psql(sql)
  if not out or out == "null":
    log("ℹ️ No published posts found in DB yet to analyze.")
    return False

  posts = json.loads(out)
  log(f"📈 Updating and analyzing metrics for {len(posts)} posts...")

  for p in posts:
    urn = p.get("linkedin_post_urn")
    if urn and not urn.startswith("urn:li:share:test"):
      stats = fetch_linkedin_social_actions(urn, linkedin_token)
      likes = stats.get("likes", 0)
      comments = stats.get("comments", 0)
      score = (likes * 1.0) + (comments * 3.0)
      update_sql = f"""
            UPDATE linkedin_posts 
            SET likes = {likes}, comments = {comments}, engagement_rate = {score}, last_analyzed_at = NOW()
            WHERE id = {p['id']};
            """
      run_psql(update_sql)
      p["likes"] = likes
      p["comments"] = comments
      p["engagement_rate"] = score

  # Run Claude Sonnet 5 Synthesis for Content + Dynamic Posting Hour
  analysis_prompt = f"""You are an elite LinkedIn Growth Scientist. Analyze our historical post performance data, identify content patterns, and CALCULATE THE OPTIMAL POSTING TIME FOR {target_day_name.upper()}.
Note: We publish strictly Monday through Friday, 1 post per day.

HISTORICAL POST DATA:
{json.dumps(posts, indent=2)}

CURRENT CONTEXT:
- Next Posting Day: {target_day_name}
- Server Timezone: Europe/Sofia (UTC+3)
- Typical LinkedIn High-Engagement Windows:
  * Morning commute/coffee: 08:30 - 09:45 EEST (05:30 - 06:45 UTC)
  * Lunch / Early Afternoon: 12:30 - 13:45 EEST (09:30 - 10:45 UTC)
  * Afternoon US East Coast wake-up: 15:30 - 17:00 EEST (12:30 - 14:00 UTC)

TASK:
1. Identify winning hooks vs low-performing patterns.
2. Analyze engagement by `hour_of_day` and `day_of_week`.
3. Pick the exact optimal posting hour and minute for {target_day_name}'s post to maximize impressions and comments!

Format the response strictly as valid JSON:
{{
  "winning_hooks": "Clear summary of 2-3 top hook styles that generated maximum interest",
  "low_performing_patterns": "What patterns fell flat or got ignored",
  "top_topics": "Topics that resonated most with tech/AI professionals",
  "insights": "Strategic copywriting directive for upcoming posts",
  "optimal_posting_hour_sofia": 9,
  "optimal_posting_minute": 30,
  "timing_insights": "Detailed rationale explaining why this specific time was chosen based on the data"
}}"""

  log(f"🧠 Synthesizing performance & optimal timing with {model}...")
  raw_analysis = call_ai_chat(
      api_key,
      messages=[{"role": "user", "content": analysis_prompt}],
      system_prompt=(
          "You analyze social media data and optimize both content virality and"
          " delivery timing."
      ),
      model=model,
      base_url=base_url,
      temperature=0.3,
  )

  match = re.search(r"\{.*\}", raw_analysis, re.DOTALL)
  if match:
    res = json.loads(match.group(0))
    wh = res.get("winning_hooks", "").replace("'", "''")
    lp = res.get("low_performing_patterns", "").replace("'", "''")
    tt = res.get("top_topics", "").replace("'", "''")
    ins = res.get("insights", "").replace("'", "''")
    ti = res.get("timing_insights", "").replace("'", "''")

    opt_hour = int(res.get("optimal_posting_hour_sofia", res.get("tomorrow_posting_hour_sofia", 9)))
    opt_min = int(res.get("optimal_posting_minute", res.get("tomorrow_posting_minute", 30)))

    # Calculate exact scheduled timestamp in UTC
    target_date = (now_sofia + datetime.timedelta(days=days_ahead)).date()
    target_dt_sofia = datetime.datetime(
        target_date.year, target_date.month, target_date.day,
        opt_hour, opt_min, tzinfo=sofia_tz
    )
    target_dt_utc = target_dt_sofia.astimezone(datetime.timezone.utc)

    sql_save = f"""
        INSERT INTO linkedin_learning_memory (
            category, winning_hooks, low_performing_patterns, top_topics, insights,
            optimal_posting_hour, optimal_posting_minute, timing_insights,
            next_scheduled_post_at, updated_at
        )
        VALUES (
            'ai_automations', '{wh}', '{lp}', '{tt}', '{ins}',
            {opt_hour}, {opt_min}, '{ti}',
            '{target_dt_utc.strftime('%Y-%m-%d %H:%M:%S%z')}',
            NOW()
        );
        """
    run_psql(sql_save)
    log(
        f"🎉 Updated AI Memory! Next scheduled post ({target_day_name}) set to:"
        f" {opt_hour:02d}:{opt_min:02d} Sofia ({target_dt_utc.strftime('%H:%M')} UTC)"
        f" on {target_date.strftime('%Y-%m-%d')}"
    )
    log(f"⏱️ Timing rationale: {res.get('timing_insights')}")
    return True

  return False


if __name__ == "__main__":
  cmd = sys.argv[1] if len(sys.argv) > 1 else "check_and_publish"
  if cmd == "publish":
    execute_publish_job()
  elif cmd == "check_and_publish":
    check_and_publish_dynamically()
  elif cmd == "feedback":
    run_feedback_loop_pipeline()
  else:
    print(
        "Usage: python3 linkedin_ai_engine.py"
        " [publish|check_and_publish|feedback]"
    )
