#!/usr/bin/env python3
"""
Autonomous LinkedIn AI Content & Feedback Loop Engine
- Researches trending AI tools, agents, LLMs, and automation workflows.
- Synthesizes insights from PostgreSQL 'linkedin_learning_memory' (what works vs what doesn't).
- Generates viral, high-engagement LinkedIn posts with optimized hooks, whitespace, and conversation starters.
- Publishes automatically via LinkedIn API (/rest/posts).
- Tracks post metrics (Impressions, Reactions, Comments, Reposts) in PostgreSQL 'linkedin_posts'.
- Runs an AI Feedback Loop to evaluate performance and continuously update the learning memory.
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
  """Fetches latest winning hooks and negative patterns from PostgreSQL."""
  sql = """
    SELECT json_agg(t) FROM (
        SELECT winning_hooks, low_performing_patterns, top_topics, insights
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
  }


def call_openai_chat(api_key, messages, model="chatgpt-5.6", base_url="https://api.openai.com/v1", temperature=0.7):
  """Calls any OpenAI-compatible API endpoint (OpenAI, GLM/Zhipu, OpenRouter, etc.)."""
  clean_base = base_url.rstrip("/")
  url = f"{clean_base}/chat/completions"
  payload = {
      "model": model,
      "messages": messages,
      "temperature": temperature,
      "max_tokens": 1200,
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


def generate_linkedin_post(openai_key, model="chatgpt-5.6", base_url="https://api.openai.com/v1"):
  """Generates an optimized LinkedIn post based on current trends and AI learning memory."""
  memory = get_learning_memory()

  system_prompt = """You are a top 1% LinkedIn Creator and Senior AI Engineer specialized in Artificial Intelligence, autonomous agents, and workflow automation (n8n, Python, LLMs).

Your mission is to write a high-engagement, authentic, thought-provoking LinkedIn post.

STRICT LINKEDIN FORMATTING RULES:
1. Hook (Lines 1-2): Must grab attention instantly. No greetings (never start with "Hey LinkedIn" or "Excited to share"). Jump straight into a compelling insight, counter-intuitive fact, or practical breakthrough.
2. Readability: Leave blank lines between every 1-2 sentences. Absolutely NO walls of text.
3. Substance: Focus on actionable knowledge, how an AI tool/architecture solves a real problem, or why a common belief about AI is wrong.
4. Call to Action (End): End with a specific, engaging open question that encourages readers to share their opinion in the comments (the LinkedIn algorithm rewards comments 4x more than likes).
5. Hashtags: Maximum 3 relevant hashtags at the very bottom (e.g., #ArtificialIntelligence #Automation #AI).
6. Tone: Pragmatic, authoritative yet humble, engaging, zero cringe, zero generic corporate fluff."""

  user_prompt = f"""Generate today's LinkedIn post focusing on a cutting-edge topic in AI Tools, Autonomous Agents, or Practical Automation.

LEARNING FROM OUR HISTORICAL PERFORMANCE DATA:
- WINNING PATTERNS TO REPLICATE: {memory.get('winning_hooks')}
- PATTERNS THAT FAILED OR CAUSED LOW ENGAGEMENT (AVOID THESE): {memory.get('low_performing_patterns')}
- TOPICS OUR AUDIENCE CARES ABOUT MOST: {memory.get('top_topics')}
- KEY ENGAGEMENT INSIGHT: {memory.get('insights')}

Format the output as clean JSON with these exact keys:
{{
  "topic": "Concise topic title (e.g., Autonomous Agent Memory Architecture)",
  "hook_type": "The hook strategy used (e.g., Counter-Intuitive Truth, Before-After Breakdown)",
  "content": "The full post ready to publish on LinkedIn"
}}"""

  messages = [
      {"role": "system", "content": system_prompt},
      {"role": "user", "content": user_prompt},
  ]

  log("🧠 Consulting OpenAI to generate today's LinkedIn post...")
  raw_response = call_openai_chat(
      openai_key, messages, model="gpt-4o", temperature=0.75
  )

  # Parse JSON from response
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

  # Fallback to /v2/me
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
  """Saves published post into PostgreSQL table 'linkedin_posts'."""
  clean_urn = post_urn.replace("'", "''")
  clean_topic = topic.replace("'", "''")
  clean_hook = hook_type.replace("'", "''")
  clean_content = content.replace("'", "''")

  sql = f"""
    INSERT INTO linkedin_posts (linkedin_post_urn, topic, hook_type, content, published_at)
    VALUES ('{clean_urn}', '{clean_topic}', '{clean_hook}', '{clean_content}', NOW())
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


def run_daily_publishing_pipeline():
  """Full Daily Job: Generate -> Publish -> Save."""
  log("==================================================")
  log("🚀 Starting LinkedIn Daily Content Publisher Job...")
  config = load_config()

  openai_key = config.get("openai_api_key")
  linkedin_token = config.get("linkedin_access_token")
  author_urn = config.get("linkedin_author_urn")

  if not openai_key:
    log(
        "❌ Missing OpenAI API key. Please configure 'openai_api_key' in"
        f" {CONFIG_FILE}."
    )
    return False

  if not linkedin_token:
    log(
        "❌ Missing LinkedIn Access Token. Please configure"
        f" 'linkedin_access_token' in {CONFIG_FILE}."
    )
    return False

  model = config.get("model", "chatgpt-5.6")
  base_url = config.get("base_url", "https://api.openai.com/v1")

  post_data = generate_linkedin_post(openai_key, model=model, base_url=base_url)
  post_urn = publish_to_linkedin(
      post_data["content"], linkedin_token, author_urn
  )
  save_post_to_db(
      post_urn,
      post_data["topic"],
      post_data.get("hook_type", "General"),
      post_data["content"],
  )

  log("🏁 Daily Publishing Pipeline completed successfully!")
  return True


def run_feedback_loop_pipeline():
  """Analytics Job: Poll stats -> AI Analysis -> Update Learning Memory."""
  log("==================================================")
  log("📊 Starting LinkedIn AI Engagement & Feedback Loop Analyzer...")
  config = load_config()

  openai_key = config.get("openai_api_key")
  linkedin_token = config.get("linkedin_access_token")
  model = config.get("model", "chatgpt-5.6")
  base_url = config.get("base_url", "https://api.openai.com/v1")

  if not openai_key or not linkedin_token:
    log("⚠️ Missing credentials for feedback loop.")
    return False

  # Fetch recent posts from DB
  sql = """
    SELECT json_agg(t) FROM (
        SELECT id, linkedin_post_urn, topic, hook_type, content, published_at, likes, comments, impressions, engagement_rate
        FROM linkedin_posts
        WHERE published_at >= NOW() - INTERVAL '14 days'
        ORDER BY id DESC
        LIMIT 10
    ) t;
    """
  out = run_psql(sql)
  if not out or out == "null":
    log("ℹ️ No published posts found in DB yet to analyze.")
    return False

  posts = json.loads(out)
  log(f"📈 Found {len(posts)} recent posts to update and analyze...")

  for p in posts:
    urn = p.get("linkedin_post_urn")
    if urn and not urn.startswith("urn:li:share:test"):
      stats = fetch_linkedin_social_actions(urn, linkedin_token)
      likes = stats.get("likes", 0)
      comments = stats.get("comments", 0)
      # Calculate score: comments are weighted 3x higher than likes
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

  # Run AI Synthesis
  analysis_prompt = f"""You are an elite LinkedIn Growth Scientist. Analyze our recent posts performance and update our strategic learning memory.

POST DATA (Last 14 days):
{json.dumps(posts, indent=2)}

TASK:
Identify what hooks, topics, and structures caused the highest vs lowest engagement (especially comments and shares). Formulate concrete, sharp rules for the next generation.

Format the response strictly as valid JSON:
{{
  "winning_hooks": "Clear summary of 2-3 top hook styles that generated maximum interest",
  "low_performing_patterns": "What patterns fell flat, looked cliché, or got ignored",
  "top_topics": "The topics that resonated most with tech/AI professionals",
  "insights": "Actionable strategic guideline for writing the next batch of posts"
}}"""

  log(f"🧠 Synthesizing performance insights with {model}...")
  raw_analysis = call_openai_chat(
      openai_key,
      [
          {
              "role": "system",
              "content": (
                  "You analyze social media data and extract actionable rules"
                  " for virality."
              ),
          },
          {"role": "user", "content": analysis_prompt},
      ],
      model=model,
      base_url=base_url,
      temperature=0.3,
  )

  match = re.search(r"\{.*\}", raw_analysis, re.DOTALL)
  if match:
    insights_json = json.loads(match.group(0))
    wh = insights_json.get("winning_hooks", "").replace("'", "''")
    lp = insights_json.get("low_performing_patterns", "").replace("'", "''")
    tt = insights_json.get("top_topics", "").replace("'", "''")
    ins = insights_json.get("insights", "").replace("'", "''")

    sql_save = f"""
        INSERT INTO linkedin_learning_memory (category, winning_hooks, low_performing_patterns, top_topics, insights, updated_at)
        VALUES ('ai_automations', '{wh}', '{lp}', '{tt}', '{ins}', NOW());
        """
    run_psql(sql_save)
    log("🎉 Successfully updated LinkedIn Learning Memory in PostgreSQL!")
    return True

  return False


if __name__ == "__main__":
  cmd = sys.argv[1] if len(sys.argv) > 1 else "publish"
  if cmd == "publish":
    run_daily_publishing_pipeline()
  elif cmd == "feedback":
    run_feedback_loop_pipeline()
  else:
    print(
        "Usage: python3 linkedin_ai_engine.py [publish|feedback]"
    )
