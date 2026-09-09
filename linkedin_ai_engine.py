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
import html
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

  # Auto-sync client_secret to postgres if present
  if config.get("linkedin_client_secret"):
    try:
      sec = config["linkedin_client_secret"].replace("'", "''")
      run_psql(f"UPDATE linkedin_auth SET client_secret = '{sec}' WHERE id = 1 AND (client_secret IS NULL OR client_secret = '');")
    except Exception:
      pass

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
               optimal_posting_hour, optimal_posting_minute, timing_insights, next_scheduled_post_at,
               visual_strategy, visual_metrics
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
      "visual_strategy": "A/B test: start by testing clean technical workflow cards vs pure text.",
      "visual_metrics": {"should_generate_visual": True}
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

    # Map friendly names to official Anthropic model IDs
    anthropic_model = model
    if model in ["claude-sonnet-5", "claude-5-sonnet", "sonnet-5", "claude-sonnet"]:
      anthropic_model = "claude-3-5-sonnet-latest"

    payload = {
        "model": anthropic_model,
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

  openai_model = model
  if "openai.com" in clean_base:
    if any(k in model.lower() for k in ["claude", "gpt-5", "5.6", "sol", "luna", "terra"]):
      openai_model = "gpt-4o"

  all_messages = []
  if system_prompt:
    all_messages.append({"role": "system", "content": system_prompt})
  all_messages.extend(messages)

  payload = {
      "model": openai_model,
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


SUPPORTED_LINKEDIN_API_VERSIONS = ["202608", "202601", "202509", "202503"]
DEFAULT_LINKEDIN_API_VERSION = "202608"


def get_linkedin_api_version():
  """Returns the verified active LinkedIn REST API version."""
  return DEFAULT_LINKEDIN_API_VERSION


def generate_infographic_card(title, subtitle, steps=None, badge="AI WORKFLOW ARCHITECTURE", stats=None):
  """Generates a sleek, high-converting, developer-grade architecture diagram card."""
  try:
    from PIL import Image, ImageDraw, ImageFont
  except ImportError:
    log("⚠️ Pillow not installed; skipping visual generation.")
    return None

  W, H = 1200, 1200
  img = Image.new("RGB", (W, H), color="#070A12")
  draw = ImageDraw.Draw(img)

  # 1. Background Technical Grid
  for x in range(40, W, 40):
    for y in range(40, H, 40):
      draw.rectangle([x, y, x + 1, y + 1], fill="#151F33")

  # Priority Font Loaders (Inter, JetBrains Mono, Roboto, DejaVu)
  def load_font(font_family, size, bold=False):
    candidates = []
    if font_family == "inter":
      if bold:
        candidates = [
            "/usr/share/fonts/opentype/inter/InterDisplay-Bold.otf",
            "/usr/share/fonts/opentype/inter/Inter-Bold.otf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ]
      else:
        candidates = [
            "/usr/share/fonts/opentype/inter/Inter-Regular.otf",
            "/usr/share/fonts/opentype/inter/Inter-Medium.otf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
    elif font_family == "mono":
      if bold:
        candidates = [
            "/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
        ]
      else:
        candidates = [
            "/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Medium.ttf",
            "/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        ]
    for fp in candidates:
      if os.path.exists(fp):
        try:
          return ImageFont.truetype(fp, size)
        except Exception:
          pass
    return ImageFont.load_default()

  font_title = load_font("inter", 42, bold=True)
  font_sub = load_font("inter", 20, bold=False)
  font_node_title = load_font("inter", 24, bold=True)
  font_mono = load_font("mono", 17, bold=False)
  font_tag = load_font("mono", 14, bold=True)
  font_footer = load_font("inter", 19, bold=False)
  font_stat_val = load_font("inter", 34, bold=True)
  font_stat_lbl = load_font("inter", 15, bold=False)

  # 2. Main Architecture Window
  x0, y0, x1, y1 = 70, 60, 1130, 1140
  draw.rounded_rectangle([x0, y0, x1, y1], radius=24, fill="#0D1322", outline="#1E293B", width=2)

  # Window Header
  draw.line([(x0, y0 + 64), (x1, y0 + 64)], fill="#1E293B", width=2)
  # Traffic Lights
  draw.ellipse([x0 + 26, y0 + 24, x0 + 42, y0 + 40], fill="#EF4444")
  draw.ellipse([x0 + 52, y0 + 24, x0 + 68, y0 + 40], fill="#F59E0B")
  draw.ellipse([x0 + 78, y0 + 24, x0 + 94, y0 + 40], fill="#10B981")

  # Window Title in center
  draw.text((x0 + 120, y0 + 24), "pipeline.architecture.ts  —  n8n autonomous engine", fill="#64748B", font=font_mono)

  # Status Pill on right
  draw.rounded_rectangle([x1 - 175, y0 + 18, x1 - 25, y0 + 46], radius=14, fill="#0F291E", outline="#10B981", width=1)
  draw.ellipse([x1 - 160, y0 + 29, x1 - 152, y0 + 37], fill="#10B981")
  draw.text((x1 - 142, y0 + 25), "LIVE SYSTEM", fill="#10B981", font=font_tag)

  # Content Header inside Window
  clean_badge = badge.replace("⚡", "").replace("✦", "").strip().upper() or "ARCHITECTURE BLUEPRINT"
  draw.rounded_rectangle([x0 + 50, y0 + 95, x0 + 290, y0 + 122], radius=6, fill="#064E3B", outline="#10B981", width=1)
  draw.text((x0 + 62, y0 + 100), clean_badge[:26], fill="#10B981", font=font_tag)

  clean_title = (title[:42] + "...") if len(title) > 42 else title
  draw.text((x0 + 50, y0 + 135), clean_title, fill="#F8FAFC", font=font_title)

  clean_sub = (subtitle[:75] + "...") if len(subtitle) > 75 else subtitle
  draw.text((x0 + 50, y0 + 195), clean_sub, fill="#94A3B8", font=font_sub)

  # 3 Connected Nodes
  default_nodes = [
      {
          "badge": "01 / INGESTION",
          "badge_color": "#38BDF8",
          "badge_bg": "#082F49",
          "title": "Webhook Event Listener (n8n)",
          "code": "trigger: webhook.inbound()  |  validate_signature(hmac)  |  status: 200 OK",
          "meta": "Latency: 14ms   |   Payload: Unstructured Task & Lead Stream"
      },
      {
          "badge": "02 / COGNITION",
          "badge_color": "#34D399",
          "badge_bg": "#064E3B",
          "title": "Contextual Reasoning Agent (LLM Core)",
          "code": "agent: parse_context()  ->  extract_entities()  ->  synthesize_response()",
          "meta": "Model: Claude 3.5 / GPT Core   |   Zero Hallucination Guardrails"
      },
      {
          "badge": "03 / DISPATCH",
          "badge_color": "#A78BFA",
          "badge_bg": "#3B0764",
          "title": "Database Upsert & Automated Execution",
          "code": "postgres.upsert(record)  ->  slack.alert()  ->  email.dispatch(queue)",
          "meta": "State: Pipeline Completed   |   Zero Human Intervention Required"
      }
  ]

  node_colors = [
      ("#38BDF8", "#082F49"),
      ("#34D399", "#064E3B"),
      ("#A78BFA", "#3B0764")
  ]

  items_to_render = []
  if isinstance(steps, list) and len(steps) > 0:
    for idx, s in enumerate(steps[:3]):
      b_color, b_bg = node_colors[idx % len(node_colors)]
      s_badge = s.get("badge") or f"0{idx+1} / STEP"
      s_title = s.get("title") or f"Module {idx+1}"
      s_code = s.get("code") or f"execute: step_{idx+1}() -> validate() -> emit_event()"
      s_meta = s.get("meta") or s.get("desc") or "Automated execution pipeline"
      items_to_render.append({
          "badge": s_badge[:16],
          "badge_color": b_color,
          "badge_bg": b_bg,
          "title": s_title[:38],
          "code": s_code[:85],
          "meta": s_meta[:75]
      })
  else:
    items_to_render = default_nodes

  cur_y = y0 + 245
  for i, n in enumerate(items_to_render[:3]):
    nx0, ny0, nx1, ny1 = x0 + 50, cur_y, x1 - 50, cur_y + 160
    draw.rounded_rectangle([nx0, ny0, nx1, ny1], radius=16, fill="#11192C", outline="#22304A", width=1)

    # Badge
    draw.rounded_rectangle([nx0 + 24, ny0 + 18, nx0 + 175, ny0 + 44], radius=8, fill=n["badge_bg"])
    draw.text((nx0 + 35, ny0 + 23), n["badge"], fill=n["badge_color"], font=font_tag)

    # Title
    draw.text((nx0 + 190, ny0 + 19), n["title"], fill="#F1F5F9", font=font_node_title)

    # Code strip
    draw.rounded_rectangle([nx0 + 24, ny0 + 56, nx1 - 24, ny0 + 102], radius=8, fill="#080C16", outline="#1A2438", width=1)
    draw.text((nx0 + 38, ny0 + 68), n["code"], fill="#38BDF8", font=font_mono)

    # Meta / Status
    draw.text((nx0 + 26, ny0 + 120), n["meta"], fill="#64748B", font=font_sub)

    # Connector Arrow to next node
    if i < len(items_to_render) - 1:
      conn_x = nx0 + 60
      draw.line([(conn_x, ny1), (conn_x, ny1 + 35)], fill="#10B981", width=2)
      draw.polygon([(conn_x - 5, ny1 + 25), (conn_x + 5, ny1 + 25), (conn_x, ny1 + 33)], fill="#10B981")

    cur_y += 200

  # 4. Metrics Strip at bottom
  my0, my1 = y0 + 875, y0 + 955
  draw.rounded_rectangle([x0 + 50, my0, x1 - 50, my1], radius=14, fill="#131D33", outline="#1E293B", width=1)

  rendered_stats = stats or [
      ("80%", "Repetitive Work Automated"),
      ("$0 / mo", "Zero Added Infrastructure Cost"),
      ("< 400ms", "End-to-End Execution Latency")
  ]
  col_w = (x1 - x0 - 100) / 3
  for j, item in enumerate(rendered_stats[:3]):
    val = item[0] if isinstance(item, (list, tuple)) else item.get("val", "")
    lbl = item[1] if isinstance(item, (list, tuple)) else item.get("lbl", "")
    cx = x0 + 50 + j * col_w + 30
    draw.text((cx, my0 + 14), str(val), fill="#10B981", font=font_stat_val)
    draw.text((cx, my0 + 52), str(lbl), fill="#94A3B8", font=font_stat_lbl)

  # Footer credit line - Minimalist, Authoritative, NO gimmick buttons
  draw.line([(x0 + 50, y0 + 985), (x1 - 50, y0 + 985)], fill="#1E293B", width=1)
  draw.text((x0 + 50, y0 + 1010), "Mark Dudov  •  AI & Workflow Automations Studio", fill="#64748B", font=font_footer)

  ts = int(time.time())
  out_path = f"/var/lib/linkedin_media/infographic_{ts}.png"
  try:
    img.save(out_path, format="PNG")
    log(f"🎨 Generated professional architecture card: {out_path}")
    return out_path
  except Exception as e:
    log(f"⚠️ Failed to save image to {out_path}: {e}")
    return None


def upload_image_to_linkedin(image_path, access_token, author_urn):
  """Uploads an image binary to LinkedIn via the official REST Images API with version fallback."""
  init_url = "https://api.linkedin.com/rest/images?action=initializeUpload"
  payload = {"initializeUploadRequest": {"owner": author_urn}}

  upload_url = None
  image_urn = None

  for api_version in SUPPORTED_LINKEDIN_API_VERSIONS:
    headers = {
        "Authorization": f"Bearer {access_token}",
        "LinkedIn-Version": api_version,
        "X-Restli-Protocol-Version": "2.0.0",
        "Content-Type": "application/json"
    }
    req = urllib.request.Request(init_url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    try:
      with urllib.request.urlopen(req, timeout=30) as resp:
        res = json.loads(resp.read().decode("utf-8"))
        upload_url = res["value"]["uploadUrl"]
        image_urn = res["value"]["image"]
        break
    except urllib.error.HTTPError as e:
      if e.code == 426:
        log(f"⚠️ LinkedIn REST Images API rejected version {api_version} (426). Trying fallback...")
        continue
      log(f"⚠️ Error initializing LinkedIn image upload: {e}")
      return None
    except Exception as e:
      log(f"⚠️ Error initializing LinkedIn image upload: {e}")
      return None

  if not upload_url or not image_urn:
    return None

  try:
    with open(image_path, "rb") as f:
      img_data = f.read()

    put_req = urllib.request.Request(
        upload_url,
        data=img_data,
        headers={"Authorization": f"Bearer {access_token}", "Content-Type": "image/png"},
        method="PUT"
    )
    with urllib.request.urlopen(put_req, timeout=45) as put_resp:
      if put_resp.status in [200, 201]:
        log(f"🖼️ Successfully uploaded infographic to LinkedIn! Image URN: {image_urn}")
        return image_urn
  except Exception as e:
    log(f"⚠️ Error uploading image binary to LinkedIn: {e}")
  return None


def fetch_daily_trending_signals():
  """Fetches real-time tech & AI signals across 8 premium sources:

  Hacker News, Techmeme, GitHub Trending, OpenAI Official, Google AI,
  OpenRouter, Reddit (LocalLLaMA & n8n), and Hugging Face.
  """
  signals = []
  keywords = {
      "ai", "llm", "agent", "agents", "automation", "claude", "openai", "gpt",
      "anthropic", "n8n", "python", "model", "models", "workflow", "coding",
      "framework", "rag", "local", "developer", "software", "api", "database",
      "infrastructure", "benchmark", "reasoning", "gemini", "deepseek"
  }
  headers = {"User-Agent": "Mozilla/5.0 (compatible; AIEngine/1.0)"}
  reddit_headers = {"User-Agent": "MarkDudovBot/1.0 (contact: markantoni66@gmail.com)"}

  # 1. Hacker News Top Stories
  try:
    req = urllib.request.Request("https://hacker-news.firebaseio.com/v0/topstories.json", headers=headers)
    with urllib.request.urlopen(req, timeout=4) as resp:
      ids = json.loads(resp.read().decode())[:25]
    for item_id in ids:
      try:
        i_req = urllib.request.Request(f"https://hacker-news.firebaseio.com/v0/item/{item_id}.json", headers=headers)
        with urllib.request.urlopen(i_req, timeout=2) as i_resp:
          item = json.loads(i_resp.read().decode())
          title = item.get("title", "")
          words = set(re.findall(r"[a-zA-Z0-9_-]+", title.lower()))
          if words & keywords:
            signals.append({
                "title": title,
                "source": "Hacker News",
                "url": item.get("url", f"https://news.ycombinator.com/item?id={item_id}"),
                "score": item.get("score", 0),
            })
      except Exception:
        continue
  except Exception as e:
    log(f"⚠️ Note: Hacker News fetch error: {e}")

  # 2. Techmeme AI & Tech Feeds
  try:
    req = urllib.request.Request("https://www.techmeme.com/feed.xml", headers=headers)
    with urllib.request.urlopen(req, timeout=4) as resp:
      import xml.etree.ElementTree as ET
      root = ET.fromstring(resp.read())
    for item in root.findall(".//item")[:15]:
      title = item.findtext("title") or ""
      link = item.findtext("link") or ""
      words = set(re.findall(r"[a-zA-Z0-9_-]+", title.lower()))
      if words & keywords:
        signals.append({
            "title": title,
            "source": "Techmeme",
            "url": link,
            "score": 140,
        })
  except Exception as e:
    log(f"⚠️ Note: Techmeme fetch error: {e}")

  # 3. OpenAI Official Newsroom
  try:
    req = urllib.request.Request("https://openai.com/news/rss.xml", headers=headers)
    with urllib.request.urlopen(req, timeout=4) as resp:
      import xml.etree.ElementTree as ET
      root = ET.fromstring(resp.read())
    for item in root.findall(".//item")[:3]:
      signals.append({
          "title": item.findtext("title") or "",
          "source": "OpenAI Official",
          "url": item.findtext("link") or "https://openai.com/news",
          "score": 300,
      })
  except Exception as e:
    log(f"⚠️ Note: OpenAI News fetch error: {e}")

  # 4. Google DeepMind & AI Blog
  try:
    req = urllib.request.Request("https://blog.google/technology/ai/rss/", headers=headers)
    with urllib.request.urlopen(req, timeout=4) as resp:
      import xml.etree.ElementTree as ET
      root = ET.fromstring(resp.read())
    for item in root.findall(".//item")[:3]:
      signals.append({
          "title": item.findtext("title") or "",
          "source": "Google AI Official",
          "url": item.findtext("link") or "https://blog.google/technology/ai/",
          "score": 280,
      })
  except Exception as e:
    log(f"⚠️ Note: Google AI Blog fetch error: {e}")

  # 5. OpenRouter Newly Released Models & Pricing
  try:
    req = urllib.request.Request("https://openrouter.ai/api/v1/models", headers=headers)
    with urllib.request.urlopen(req, timeout=4) as resp:
      m_data = json.loads(resp.read().decode())
      sorted_m = sorted(m_data.get("data", []), key=lambda x: x.get("created", 0), reverse=True)
      for m in sorted_m[:3]:
        m_name = m.get("name", "")
        ctx = m.get("context_length", 0)
        signals.append({
            "title": f"New Model on OpenRouter: {m_name} ({ctx//1000}k context)",
            "source": "OpenRouter",
            "url": "https://openrouter.ai/models/" + m.get("id", ""),
            "score": 260,
        })
  except Exception as e:
    log(f"⚠️ Note: OpenRouter API fetch error: {e}")

  # 6. GitHub Trending & Emerging Repos
  try:
    week_ago = (datetime.datetime.now() - datetime.timedelta(days=7)).strftime("%Y-%m-%d")
    url = f"https://api.github.com/search/repositories?q=created:>{week_ago}+ai+agent+automation&sort=stars&order=desc"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=4) as resp:
      gh_data = json.loads(resp.read().decode())
    for repo in gh_data.get("items", [])[:5]:
      repo_name = repo.get("name", "")
      desc = repo.get("description") or ""
      signals.append({
          "title": f"{repo_name}: {desc}",
          "source": "GitHub Trending",
          "url": repo.get("html_url", ""),
          "score": repo.get("stargazers_count", 0),
      })
  except Exception as e:
    log(f"⚠️ Note: GitHub Trending fetch error: {e}")

  # 7. Reddit Practitioner Discussions (r/LocalLLaMA & r/n8n)
  for sub in ["LocalLLaMA", "n8n"]:
    try:
      url = f"https://www.reddit.com/r/{sub}.rss"
      req = urllib.request.Request(url, headers=reddit_headers)
      with urllib.request.urlopen(req, timeout=3) as resp:
        content = resp.read().decode("utf-8", errors="ignore")
        entries = re.findall(r"<entry>.*?<title>([^<]+)</title>.*?<link href=\"([^\"]+)\"", content, re.DOTALL)
        for title, link in entries[:3]:
          clean_t = html.unescape(title).strip()
          if len(clean_t) > 10:
            signals.append({
                "title": clean_t,
                "source": f"Reddit r/{sub}",
                "url": link,
                "score": 220,
            })
    except Exception:
      # Reddit often applies IP-level rate-limiting to cloud hosting; ignore gracefully
      pass

  # 8. Hugging Face Breakthrough Research Papers
  try:
    req = urllib.request.Request("https://huggingface.co/api/daily_papers?limit=3", headers=headers)
    with urllib.request.urlopen(req, timeout=4) as resp:
      papers = json.loads(resp.read().decode())
      for p in papers[:3]:
        p_data = p.get("paper", {})
        signals.append({
            "title": f"Paper: {p_data.get('title', '')}",
            "source": "HuggingFace Research",
            "url": "https://huggingface.co/papers/" + str(p_data.get("id", "")),
            "score": 190,
        })
  except Exception as e:
    log(f"⚠️ Note: Hugging Face fetch error: {e}")

  seen = set()
  unique_signals = []
  for s in sorted(signals, key=lambda x: x.get("score", 0), reverse=True):
    norm_title = s["title"].lower().strip()
    if norm_title not in seen and len(norm_title) > 8:
      seen.add(norm_title)
      unique_signals.append(s)

  log(f"📡 Multi-Source Trend Scanner captured {len(unique_signals)} niche signals across OpenAI, Google, OpenRouter, HN, GitHub, Reddit & HuggingFace.")
  return unique_signals[:14]


def curate_best_trending_topic(signals, api_key, model="claude-sonnet-5", base_url=""):
  """Uses AI to evaluate real-time signals and pick the #1 winning developer/automation topic."""
  if not signals:
    return None

  signals_text = "\n".join([
      f"{idx+1}. [{s['source']}] (Score: {s.get('score', 0)}) {s['title']} | URL: {s['url']}"
      for idx, s in enumerate(signals)
  ])

  prompt = f"""You are an elite Tech Curator, AI Researcher, and Senior Systems Architect.

Below are 10 real-time tech/AI signals detected in the last 24 hours across developer channels:
{signals_text}

TASK:
1. Filter out anything non-technical or consumer-only. Strictly prioritize:
   - Autonomous AI Agents & Real-World Workflows (n8n, Python, terminal agents, local models)
   - Breakthrough LLM features, latency/cost reductions, or coding agent updates
   - Software Architecture & developer productivity
2. Select the single #1 topic that has the highest potential for thought leadership, heated debate, and actionable insight for founders and engineers on LinkedIn.
3. Identify the core controversy, unexpected insight, or architecture trade-off.

Format your output STRICTLY as clean JSON with these keys:
{{
  "title": "Exact title of chosen story",
  "source": "Source name",
  "url": "Source URL",
  "why_relevant": "Why engineers and founders care right now (1 sentence)",
  "core_angle": "The counter-intuitive engineering takeaway or tension to discuss",
  "visual_theme": "Key architectural flow to visualize (e.g. Local vs Cloud, Webhook to Agent loop)"
}}"""

  try:
    res = call_ai_chat(
        api_key,
        messages=[{"role": "user", "content": prompt}],
        system_prompt="You are an expert AI curator. Return strictly JSON.",
        model=model,
        base_url=base_url,
        temperature=0.4,
    )
    json_match = re.search(r"\{.*\}", res, re.DOTALL)
    if json_match:
      curated = json.loads(json_match.group(0))
      log(f"🔥 Curated Winning Daily Trend: '{curated.get('title')}' ({curated.get('source')})")
      return curated
  except Exception as e:
    log(f"⚠️ Error curating trending topic with AI: {e}")

  top = signals[0]
  return {
      "title": top["title"],
      "source": top["source"],
      "url": top["url"],
      "why_relevant": "High engagement signal from developer community",
      "core_angle": "Actionable architecture and workflow automation insights",
      "visual_theme": "Workflow Automation Engine"
  }


def generate_linkedin_post(
    api_key, model="claude-sonnet-5", base_url="https://api.openai.com/v1", with_visual=False, trending_topic=None
):
  """Generates an optimized LinkedIn post powered by Claude Sonnet 5, optionally anchored on a live daily trend."""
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

  visual_instruction = ""
  if with_visual:
    visual_instruction = """
7. INFOGRAPHIC ARCHITECTURE DESIGN: This post will have an accompanying technical architecture diagram card. Also provide:
   - "generate_visual": true
   - "visual_badge": "ARCHITECTURE BLUEPRINT" (or relevant 2-3 word topic)
   - "visual_title": "Concise punchy title (max 40 chars)"
   - "visual_subtitle": "Subtitle explaining the takeaway (max 70 chars)"
   - "visual_nodes": [
       {"badge": "01 / INGESTION", "title": "Node title", "code": "trigger: ... | ...", "meta": "Latency: ... | Payload: ..."},
       {"badge": "02 / COGNITION", "title": "Node title", "code": "agent: ... -> ...", "meta": "Model: ... | Guardrails"},
       {"badge": "03 / DISPATCH", "title": "Node title", "code": "dispatch: ... -> ...", "meta": "State: ... | Action"}
     ],
   - "visual_stats": [
       {"val": "80%", "lbl": "Tasks Automated"},
       {"val": "$0 / mo", "lbl": "Infrastructure Cost"},
       {"val": "< 400ms", "lbl": "Execution Latency"}
     ]"""

  trend_section = ""
  if trending_topic:
    trend_section = f"""
BREAKING / TODAY'S TOP TECH TREND:
- Story: {trending_topic.get('title')} (Source: {trending_topic.get('source')})
- Link: {trending_topic.get('url')}
- Why It Matters Today: {trending_topic.get('why_relevant')}
- Core Tension / Debate: {trending_topic.get('core_angle')}
- Visual Theme: {trending_topic.get('visual_theme')}

MANDATE FOR TODAY'S POST:
Anchor the post around this breaking real-world trend.
- Hook the audience with this news or the debate immediately.
- Break down the underlying architecture or engineering trade-off.
- Provide actionable lessons for automation engineers and founders (e.g. n8n workflows, local vs cloud agents, latency/cost).
- Ensure the visual diagram nodes directly illustrate this architecture!
"""

  user_prompt = f"""Generate today's LinkedIn post focusing on a high-impact topic in AI Tools, Autonomous Agents, or Real-World Automation Workflows.
{trend_section}
LEARNINGS FROM OUR POST PERFORMANCE DATABASE:
- WINNING PATTERNS TO REPLICATE: {memory.get('winning_hooks')}
- PATTERNS THAT FAILED OR CAUSED LOW ENGAGEMENT (AVOID THESE): {memory.get('low_performing_patterns')}
- TOPICS OUR AUDIENCE CARES ABOUT MOST: {memory.get('top_topics')}
- STRATEGIC INSIGHT: {memory.get('insights')}
{visual_instruction}

Format the output strictly as clean JSON with these keys:
{{
  "topic": "Concise topic title",
  "hook_type": "The hook strategy used",
  "content": "The full post ready to publish on LinkedIn"{', "generate_visual": true, "visual_badge": "...", "visual_title": "...", "visual_subtitle": "...", "visual_nodes": [...], "visual_stats": [...]' if with_visual else ''}
}}"""

  log(f"🧠 Consulting {model} to generate today's LinkedIn post (format: {'infographic card' if with_visual else 'text-only'})...")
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
        "generate_visual": False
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


def publish_to_linkedin(content, access_token, author_urn=None, media_urn=None):
  """Publishes post to LinkedIn via the official /rest/posts API with automatic version fallback."""
  if not author_urn:
    author_urn = get_linkedin_author_urn(access_token)
    if not author_urn:
      raise ValueError("Could not determine LinkedIn author URN from token.")

  url = "https://api.linkedin.com/rest/posts"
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

  if media_urn:
    payload["content"] = {
        "media": {
            "id": media_urn,
            "title": "AI & Automation Workflow"
        }
    }

  data = json.dumps(payload).encode("utf-8")

  for api_version in SUPPORTED_LINKEDIN_API_VERSIONS:
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
        "X-Restli-Protocol-Version": "2.0.0",
        "LinkedIn-Version": api_version,
    }
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")

    try:
      with urllib.request.urlopen(req, timeout=30) as resp:
        post_urn = resp.headers.get("x-restli-id") or resp.headers.get(
            "X-LinkedIn-Id"
        )
        media_tag = " [with Infographic]" if media_urn else " [Text Only]"
        log(f"🚀 Successfully published to LinkedIn{media_tag}! Post URN: {post_urn}")
        return post_urn or f"urn:li:share:{int(time.time())}"
    except urllib.error.HTTPError as e:
      if e.code == 426:
        log(f"⚠️ LinkedIn REST Posts API returned 426 for version {api_version}. Trying fallback version...")
        continue
      if media_urn:
        log(f"⚠️ LinkedIn publish failed with media ({e}). Retrying immediately as text-only...")
        return publish_to_linkedin(content, access_token, author_urn=author_urn, media_urn=None)
      err_body = e.read().decode("utf-8") if e.fp else ""
      log(f"❌ LinkedIn publish failed with HTTP {e.code}: {err_body}")
      raise

  raise RuntimeError("All supported LinkedIn API versions failed with HTTP 426.")


def save_post_to_db(
    post_urn, topic, hook_type, content, post_format="text_only", media_urn=None, image_path=None,
    trend_source_title=None, trend_source_url=None
):
  """Saves published post into PostgreSQL table 'linkedin_posts' with format and trend metadata."""
  clean_urn = post_urn.replace("'", "''")
  clean_topic = topic.replace("'", "''")
  clean_hook = hook_type.replace("'", "''")
  clean_content = content.replace("'", "''")
  clean_format = (post_format or "text_only").replace("'", "''")
  clean_media = (media_urn or "").replace("'", "''")
  clean_path = (image_path or "").replace("'", "''")
  clean_trend_title = (trend_source_title or "").replace("'", "''")
  clean_trend_url = (trend_source_url or "").replace("'", "''")

  sql = f"""
    INSERT INTO linkedin_posts (
        linkedin_post_urn, topic, hook_type, content, post_format, media_urn, image_path,
        trend_source_title, trend_source_url,
        published_at, hour_of_day, day_of_week
    )
    VALUES (
        '{clean_urn}', '{clean_topic}', '{clean_hook}', '{clean_content}', '{clean_format}', '{clean_media}', '{clean_path}',
        '{clean_trend_title}', '{clean_trend_url}', NOW(),
        EXTRACT(HOUR FROM NOW()), TRIM(TO_CHAR(NOW(), 'Day'))
    )
    ON CONFLICT (linkedin_post_urn) DO NOTHING;
    """
  run_psql(sql)
  log(f"💾 Post [{clean_format}] recorded in PostgreSQL database with URN: {post_urn}")


def fetch_linkedin_social_actions(post_urn, access_token):
  """Fetches social engagement (likes, comments) for a given post URN with version fallback."""
  encoded_urn = urllib.parse.quote(post_urn)
  url = f"https://api.linkedin.com/rest/socialActions/{encoded_urn}"
  
  for api_version in SUPPORTED_LINKEDIN_API_VERSIONS:
    headers = {
        "Authorization": f"Bearer {access_token}",
        "X-Restli-Protocol-Version": "2.0.0",
        "LinkedIn-Version": api_version,
    }
    req = urllib.request.Request(url, headers=headers)
    try:
      with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        likes = data.get("likesSummary", {}).get("totalLikes", 0)
        comments = data.get("commentsSummary", {}).get("totalComments", 0)
        return {"likes": likes, "comments": comments}
    except urllib.error.HTTPError as e:
      if e.code == 426:
        continue
      log(f"⚠️ Error fetching social actions for {post_urn}: {e}")
      return {"likes": 0, "comments": 0}
    except Exception as e:
      log(f"⚠️ Error fetching social actions for {post_urn}: {e}")
      return {"likes": 0, "comments": 0}

  return {"likes": 0, "comments": 0}


def execute_publish_job():
  """Generates, publishes, and logs a post anchored on daily live tech trends with adaptive A/B format selection."""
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

  # 1. Fetch & Curate Daily Trending Topic across Developer Channels
  trending_topic = None
  try:
    signals = fetch_daily_trending_signals()
    if signals:
      trending_topic = curate_best_trending_topic(signals, api_key, model=model, base_url=base_url)
  except Exception as e:
    log(f"⚠️ Note: Trend scanner exception (falling back to evergreen database): {e}")

  # 2. Check visual strategy recommendation from AI memory
  memory = get_learning_memory()
  v_metrics = memory.get("visual_metrics") or {}
  if isinstance(v_metrics, str):
    try:
      v_metrics = json.loads(v_metrics)
    except Exception:
      v_metrics = {}
  should_visual = v_metrics.get("should_generate_visual", True)

  post_data = generate_linkedin_post(
      api_key, model=model, base_url=base_url, with_visual=should_visual, trending_topic=trending_topic
  )

  media_urn = None
  image_path = None
  post_format = "text_only"

  if should_visual and post_data.get("generate_visual"):
    image_path = generate_infographic_card(
        title=post_data.get("visual_title", post_data.get("topic", "AI Workflow Architecture")),
        subtitle=post_data.get("visual_subtitle", "Zero-cost, event-driven infrastructure eliminating 80% of operational tasks"),
        steps=post_data.get("visual_nodes", post_data.get("visual_steps", [])),
        badge=post_data.get("visual_badge", "ARCHITECTURE BLUEPRINT"),
        stats=post_data.get("visual_stats", None)
    )
    if image_path:
      media_urn = upload_image_to_linkedin(image_path, linkedin_token, author_urn)
      if media_urn:
        post_format = "infographic"

  post_urn = publish_to_linkedin(
      post_data["content"], linkedin_token, author_urn, media_urn=media_urn
  )
  save_post_to_db(
      post_urn,
      post_data["topic"],
      post_data.get("hook_type", "General"),
      post_data["content"],
      post_format=post_format,
      media_urn=media_urn,
      image_path=image_path,
      trend_source_title=trending_topic.get("title") if trending_topic else None,
      trend_source_url=trending_topic.get("url") if trending_topic else None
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

  # Compute A/B format metrics (text_only vs infographic)
  format_sql = """
    SELECT json_agg(t) FROM (
        SELECT post_format, COUNT(*) as post_count, 
               COALESCE(ROUND(AVG(engagement_rate)::numeric, 2), 0) as avg_engagement_score,
               COALESCE(ROUND(AVG(likes)::numeric, 2), 0) as avg_likes,
               COALESCE(ROUND(AVG(comments)::numeric, 2), 0) as avg_comments
        FROM linkedin_posts
        WHERE published_at >= NOW() - INTERVAL '30 days'
        GROUP BY post_format
    ) t;
    """
  format_out = run_psql(format_sql)
  format_stats = json.loads(format_out) if format_out and format_out != "null" else []

  # Run Claude Sonnet 5 Synthesis for Content + Dynamic Posting Hour + Visual A/B Strategy
  analysis_prompt = f"""You are an elite LinkedIn Growth Scientist. Analyze our historical post performance data, identify content patterns, and CALCULATE THE OPTIMAL POSTING TIME AND VISUAL FORMAT FOR {target_day_name.upper()}.
Note: We publish strictly Monday through Friday, 1 post per day.

HISTORICAL POST DATA:
{json.dumps(posts, indent=2)}

FORMAT PERFORMANCE (A/B TESTING DATA):
{json.dumps(format_stats, indent=2)}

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
4. A/B TEST EVALUATION:
   - Compare performance of `text_only` vs `infographic` posts.
   - RULE 1: If infographics generate equal or higher engagement (or if we have < 3 infographic posts tested), set "should_generate_visual": true.
   - RULE 2: CRITICAL AUDIENCE DEFENSE: If infographics suffer lower engagement or fewer comments than text-only posts, IMMEDIATELY set "should_generate_visual": false! Revert to pure high-impact text to protect organic reach.

Format the response strictly as valid JSON:
{{
  "winning_hooks": "Clear summary of 2-3 top hook styles that generated maximum interest",
  "low_performing_patterns": "What patterns fell flat or got ignored",
  "top_topics": "Topics that resonated most with tech/AI professionals",
  "insights": "Strategic copywriting directive for upcoming posts",
  "optimal_posting_hour_sofia": 9,
  "optimal_posting_minute": 30,
  "timing_insights": "Detailed rationale explaining why this specific time was chosen based on the data",
  "should_generate_visual": true,
  "visual_strategy_recommendation": "Detailed reason explaining why visuals are enabled or paused for tomorrow"
}}"""

  log(f"🧠 Synthesizing performance, timing & A/B visual strategy with {model}...")
  raw_analysis = call_ai_chat(
      api_key,
      messages=[{"role": "user", "content": analysis_prompt}],
      system_prompt=(
          "You analyze social media data and optimize both content virality, delivery timing, and multi-format A/B performance."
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

    # A/B visual strategy
    should_vis = bool(res.get("should_generate_visual", True))
    v_strat = res.get("visual_strategy_recommendation", "").replace("'", "''")
    v_metrics_json = json.dumps({
        "should_generate_visual": should_vis,
        "format_stats": format_stats,
        "updated_at": datetime.datetime.now().isoformat()
    }).replace("'", "''")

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
            visual_strategy, visual_metrics,
            next_scheduled_post_at, updated_at
        )
        VALUES (
            'ai_automations', '{wh}', '{lp}', '{tt}', '{ins}',
            {opt_hour}, {opt_min}, '{ti}',
            '{v_strat}', '{v_metrics_json}'::jsonb,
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
    log(f"🎨 Visual A/B Strategy: {'[ENABLED: Generating Infographic Card]' if should_vis else '[PAUSED: Audience prefers Text Only]'}")
    log(f"📋 Rationale: {res.get('visual_strategy_recommendation')}")
    # Also check token expiry during the daily feedback loop
    check_token_expiry_and_alert()
    return True

  return False


def send_expiry_alert_email(remaining_days, expires_at_str, client_id, alert_email, smtp_cfg, is_urgent=False):
  import smtplib
  from email.mime.multipart import MIMEMultipart
  from email.mime.text import MIMEText

  host = smtp_cfg.get("smtp_host", "smtp.gmail.com")
  port = int(smtp_cfg.get("smtp_port", 587))
  user = smtp_cfg.get("smtp_user", alert_email)
  pwd = smtp_cfg.get("smtp_pass")

  if not pwd:
    log("⚠️ Cannot send alert email: missing SMTP password in config.")
    return False

  renew_url = (
      f"https://www.linkedin.com/oauth/v2/authorization?"
      f"response_type=code&client_id={client_id}&"
      f"redirect_uri=https://n8n.markdudov.com/webhook/linkedin-oauth-callback&"
      f"scope=w_member_social%20openid%20profile"
  )

  if is_urgent:
    subject = "🚨 СПЕШНО: Твоят LinkedIn токен изтича след по-малко от 24 часа! (1 клик за подновяване)"
    badge_html = '<span style="display:inline-block;background:#ffebee;color:#c62828;padding:6px 14px;border-radius:12px;font-weight:bold;font-size:13px;">🚨 ПОСЛЕДНО НАПОМНЯНЕ (< 24 часа)</span>'
    header_color = "#c62828"
    btn_color = "#d32f2f"
    urgency_text = f"""
    <p style="color:#c62828;font-weight:bold;font-size:16px;">⚠️ Внимание: Първото напомняне беше изпратено преди 2 дни, но токенът все още не е подновен!</p>
    <p>Твоят <strong>LinkedIn Access Token</strong> изтича точно на <strong>{expires_at_str}</strong> (след по-малко от <strong>24 часа</strong>). Ако не го подновиш сега, утрешните автоматични публикации ще спрат.</p>
    """
  else:
    subject = f"⚠️ LinkedIn Автономно Публикуване: Токенът изтича след {int(remaining_days)} дни (1 клик за подновяване)"
    badge_html = '<span style="display:inline-block;background:#fff3cd;color:#856404;padding:6px 14px;border-radius:12px;font-weight:bold;font-size:13px;">⏳ Напомняне за подновяване (3 дни)</span>'
    header_color = "#0a66c2"
    btn_color = "#0a66c2"
    urgency_text = f"""
    <p>Твоят <strong>LinkedIn Access Token</strong> за автономно публикуване на постове изтича на <strong>{expires_at_str}</strong> (остават приблизително <strong>{int(remaining_days)} дни</strong>).</p>
    """

  html_content = f"""<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; background-color: #f4f6f8; margin: 0; padding: 25px; }}
    .container {{ max-width: 600px; margin: 0 auto; background: #ffffff; border-radius: 12px; padding: 35px; box-shadow: 0 4px 16px rgba(0,0,0,0.06); }}
    h2 {{ color: {header_color}; margin-top: 0; font-size: 22px; }}
    p {{ color: #444444; line-height: 1.6; font-size: 15px; }}
    .btn {{ display: inline-block; background-color: {btn_color}; color: #ffffff !important; text-decoration: none; padding: 15px 32px; border-radius: 8px; font-weight: bold; font-size: 16px; margin: 25px 0; }}
    .footer {{ font-size: 12px; color: #888888; border-top: 1px solid #eeeeee; padding-top: 15px; margin-top: 25px; }}
  </style>
</head>
<body>
  <div class="container">
    <h2>🔔 LinkedIn Autonomous AI Engine</h2>
    <p>{badge_html}</p>
    <p>Здравей, Марк,</p>
    {urgency_text}
    <p>За да продължи системата да генерира и публикува постове без никакво прекъсване, просто кликни бутона по-долу. Тъй като си вписан в LinkedIn през браузъра, подновяването става за 1 секунда с 1 клик:</p>
    <div style="text-align: center;">
      <a href="{renew_url}" class="btn">👉 Поднови LinkedIn токена с 1 клик</a>
    </div>
    <p style="font-size: 13px; color: #666;">Ако бутонът не работи, можеш да кликнеш директно тук:<br>
    <a href="{renew_url}" style="color: {header_color}; word-break: break-all;">{renew_url}</a></p>
    <div class="footer">
      Това е автоматично системно съобщение от Oracle VM Always Free сървъра на Марк Дудов.
    </div>
  </div>
</body>
</html>"""

  msg = MIMEMultipart("alternative")
  msg["Subject"] = subject
  msg["From"] = f"LinkedIn AI Engine <{user}>"
  msg["To"] = alert_email
  msg.attach(MIMEText(html_content, "html", "utf-8"))

  try:
    with smtplib.SMTP(host, port, timeout=15) as server:
      server.starttls()
      server.login(user, pwd)
      server.send_message(msg)
    urg_label = "URGENT (24h)" if is_urgent else "Standard (3d)"
    log(f"📧 Expiry alert email [{urg_label}] successfully sent to {alert_email}!")
    return True
  except Exception as e:
    log(f"❌ Error sending alert email: {e}")
    return False


def check_token_expiry_and_alert():
  """Checks if LinkedIn token expires in <= 3 days (Stage 1) or <= 1 day (Stage 2 Urgent) and sends staged alerts."""
  try:
    sql = "SELECT json_agg(t) FROM (SELECT client_id, expires_at, alert_email, alert_sent_at, alert_stage FROM linkedin_auth WHERE id = 1) t;"
    out = run_psql(sql)
    if not out or out == "null":
      return
    data = json.loads(out)[0]
    expires_at_str = data.get("expires_at")
    if not expires_at_str:
      return

    exp_dt = datetime.datetime.fromisoformat(expires_at_str.replace("Z", "+00:00"))
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    remaining_sec = (exp_dt - now_utc).total_seconds()
    remaining_days = remaining_sec / 86400.0
    alert_stage = data.get("alert_stage") or 0

    log(f"🔑 LinkedIn Token check: expires in {remaining_days:.1f} days ({exp_dt.strftime('%Y-%m-%d %H:%M UTC')}) | Alert Stage: {alert_stage}.")

    # Stage 2: Urgent Reminder (<= 1.0 day / 24 hours left, and Stage 2 not yet sent)
    if remaining_days <= 1.0 and alert_stage < 2:
      config = load_config()
      sent = send_expiry_alert_email(
          remaining_days,
          exp_dt.strftime("%d.%m.%Y %H:%M UTC"),
          data.get("client_id", "77vfwia3r70c6k"),
          data.get("alert_email", "markantoni66@gmail.com"),
          config,
          is_urgent=True,
      )
      if sent:
        run_psql("UPDATE linkedin_auth SET alert_stage = 2, alert_sent_at = NOW() WHERE id = 1;")

    # Stage 1: Initial Reminder (<= 3.0 days left, and Stage 1 not yet sent)
    elif remaining_days <= 3.0 and alert_stage < 1:
      config = load_config()
      sent = send_expiry_alert_email(
          remaining_days,
          exp_dt.strftime("%d.%m.%Y %H:%M UTC"),
          data.get("client_id", "77vfwia3r70c6k"),
          data.get("alert_email", "markantoni66@gmail.com"),
          config,
          is_urgent=False,
      )
      if sent:
        run_psql("UPDATE linkedin_auth SET alert_stage = 1, alert_sent_at = NOW() WHERE id = 1;")
  except Exception as e:
    log(f"⚠️ Error checking token expiry: {e}")


def exchange_oauth_code(code):
  """Exchanges LinkedIn authorization code for Access Token and updates DB & config."""
  config = load_config()
  client_id = config.get("linkedin_client_id", "77vfwia3r70c6k")
  client_secret = config.get("linkedin_client_secret", "")
  redirect_uri = "https://n8n.markdudov.com/webhook/linkedin-oauth-callback"

  if not client_secret:
    log("❌ Cannot exchange code: missing linkedin_client_secret in config or DB.")
    return False

  url = "https://www.linkedin.com/oauth/v2/accessToken"
  data = urllib.parse.urlencode({
      "grant_type": "authorization_code",
      "code": code,
      "redirect_uri": redirect_uri,
      "client_id": client_id,
      "client_secret": client_secret,
  }).encode("utf-8")

  req = urllib.request.Request(
      url,
      data=data,
      headers={"Content-Type": "application/x-www-form-urlencoded"},
  )
  try:
    with urllib.request.urlopen(req, timeout=20) as resp:
      res = json.loads(resp.read().decode("utf-8"))
      new_token = res.get("access_token")
      expires_in = res.get("expires_in", 5184000)
      if new_token:
        author_urn = get_linkedin_author_urn(new_token)
        sql = f"""
        UPDATE linkedin_auth
        SET access_token = '{new_token}',
            author_urn = '{author_urn}',
            created_at = NOW(),
            expires_at = NOW() + INTERVAL '{expires_in} seconds',
            alert_stage = 0,
            alert_sent_at = NULL
        WHERE id = 1;
        """
        run_psql(sql)
        run_psql(sql)
        config["linkedin_access_token"] = new_token
        if author_urn:
          config["linkedin_author_urn"] = author_urn
        with open(CONFIG_FILE, "w") as f:
          json.dump(config, f, indent=2)
        log(
            "🎉 Successfully renewed LinkedIn access token via OAuth callback!"
            " Active for next 60 days."
        )
        return True
  except Exception as e:
    log(f"❌ Error exchanging OAuth code: {e}")
    return False


if __name__ == "__main__":
  cmd = sys.argv[1] if len(sys.argv) > 1 else "check_and_publish"
  if cmd == "publish":
    execute_publish_job()
  elif cmd == "check_and_publish":
    check_token_expiry_and_alert()
    check_and_publish_dynamically()
  elif cmd == "feedback":
    run_feedback_loop_pipeline()
  elif cmd == "check_expiry":
    check_token_expiry_and_alert()
  elif cmd == "exchange_code":
    code = sys.argv[2] if len(sys.argv) > 2 else ""
    exchange_oauth_code(code)
  else:
    print(
        "Usage: python3 linkedin_ai_engine.py"
        " [publish|check_and_publish|feedback|check_expiry|exchange_code <code>]"
    )
