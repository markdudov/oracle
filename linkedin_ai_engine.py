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

import base64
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
               visual_strategy, visual_metrics, upcoming_topic, visual_design_notes,
               recommended_format, client_acquisition_notes,
               COALESCE(target_audience_window, 'GLOBAL_TRANSATLANTIC') as target_audience_window,
               COALESCE(comment_magnets, '') as comment_magnets,
               COALESCE(optimal_posting_hour_utc, 13) as optimal_posting_hour_utc,
               COALESCE(optimal_posting_minute_utc, 45) as optimal_posting_minute_utc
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
      "optimal_posting_hour": 16,
      "optimal_posting_minute": 45,
      "optimal_posting_hour_utc": 13,
      "optimal_posting_minute_utc": 45,
      "target_audience_window": "GLOBAL_TRANSATLANTIC",
      "comment_magnets": "Direct engineering trade-off questions (e.g. Latency vs Reasoning, Local vs Cloud APIs, Deterministic vs Agentic pipelines).",
      "timing_insights": "Global Transatlantic Sweet Spot (13:45 UTC / 16:45 Sofia / 09:45 EST / 06:45 PST).",
      "visual_strategy": "A/B test: start by testing clean technical workflow cards vs pure text.",
      "visual_metrics": {"should_generate_visual": True},
      "recommended_format": "carousel",
      "client_acquisition_notes": "Focus on high-level architecture breakdowns, latency vs fidelity trade-offs, and sparking thoughtful peer debates in the comments without gimmicky freebie giveaways.",
      "upcoming_topic": None,
      "visual_design_notes": None
  }


def set_upcoming_topic(topic_dict):
  """Sets a priority scheduled topic for the next post."""
  data = json.dumps(topic_dict).replace("'", "''")
  sql = f"""
    UPDATE linkedin_learning_memory 
    SET upcoming_topic = '{data}'::jsonb 
    WHERE id = (SELECT id FROM linkedin_learning_memory ORDER BY id DESC LIMIT 1);
    """
  run_psql(sql)
  log(f"📌 Prioritized upcoming topic successfully scheduled in database: {topic_dict.get('title', '')[:60]}...")


def clear_upcoming_topic():
  """Clears the upcoming topic after it has been consumed."""
  sql = """
    UPDATE linkedin_learning_memory 
    SET upcoming_topic = NULL 
    WHERE id = (SELECT id FROM linkedin_learning_memory ORDER BY id DESC LIMIT 1);
    """
  try:
    run_psql(sql)
  except Exception as e:
    log(f"⚠️ Note: Error clearing upcoming topic: {e}")



def call_ai_chat(
    api_key,
    messages,
    system_prompt="",
    model="gpt-5.6-sol",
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
  if any(k in model.lower() for k in ["chatgpt 5.6 sol", "chatgpt-5.6-sol", "5.6 sol", "5.6-sol", "sol"]):
    openai_model = "gpt-5.6-sol"
  elif "claude" in model.lower() and "openai.com" in clean_base:
    openai_model = "gpt-5.6-sol"

  all_messages = []
  if system_prompt:
    all_messages.append({"role": "system", "content": system_prompt})
  all_messages.extend(messages)

  payload = {
      "model": openai_model,
      "messages": all_messages,
  }

  is_nextgen = any(k in openai_model.lower() for k in ["sol", "luna", "terra", "o1", "o3", "gpt-5"])
  if is_nextgen:
    payload["max_completion_tokens"] = 6000
    # Omit temperature: gpt-5.6-sol only supports default temperature
  else:
    payload["max_tokens"] = 2000
    payload["temperature"] = temperature

  data = json.dumps(payload).encode("utf-8")
  req = urllib.request.Request(
      url,
      data=data,
      headers={
          "Content-Type": "application/json",
          "Authorization": f"Bearer {api_key}",
      },
  )
  with urllib.request.urlopen(req, timeout=90) as resp:
    res = json.loads(resp.read().decode("utf-8"))
    return res["choices"][0]["message"]["content"]


SUPPORTED_LINKEDIN_API_VERSIONS = ["202608", "202601", "202509", "202503"]
DEFAULT_LINKEDIN_API_VERSION = "202608"


def get_linkedin_api_version():
  """Returns the verified active LinkedIn REST API version."""
  return DEFAULT_LINKEDIN_API_VERSION


def get_media_dir():
  """Returns a writable directory for LinkedIn media assets."""
  for p in ["/var/lib/linkedin_media", "/tmp/linkedin_media"]:
    try:
      os.makedirs(p, exist_ok=True)
      return p
    except Exception:
      pass
  return "/tmp"


def load_font(font_family, size, bold=False):
  """Loads professional system fonts (Inter, JetBrains Mono) with cross-platform fallbacks."""
  try:
    from PIL import ImageFont
  except ImportError:
    return None

  candidates = []
  if font_family == "inter":
    if bold:
      candidates = [
          "/usr/share/fonts/opentype/inter/InterDisplay-Bold.otf",
          "/usr/share/fonts/opentype/inter/Inter-Bold.otf",
          "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
          "/System/Library/Fonts/Helvetica.ttc",
          "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
      ]
    else:
      candidates = [
          "/usr/share/fonts/opentype/inter/Inter-Regular.otf",
          "/usr/share/fonts/opentype/inter/Inter-Medium.otf",
          "/System/Library/Fonts/Supplemental/Arial.ttf",
          "/System/Library/Fonts/Helvetica.ttc",
          "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
      ]
  elif font_family == "mono":
    if bold:
      candidates = [
          "/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Bold.ttf",
          "/System/Library/Fonts/Monaco.dfont",
          "/System/Library/Fonts/Menlo.ttc",
          "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
      ]
    else:
      candidates = [
          "/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Medium.ttf",
          "/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Regular.ttf",
          "/System/Library/Fonts/Monaco.dfont",
          "/System/Library/Fonts/Menlo.ttc",
          "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
      ]
  for fp in candidates:
    if os.path.exists(fp):
      try:
        return ImageFont.truetype(fp, size)
      except Exception:
        pass
  return ImageFont.load_default()


def wrap_text(text, font, max_w, draw):
  """Splits text into multiple lines that fit within max_w pixels."""
  words = str(text or "").split()
  if not words:
    return []
  lines = []
  cur = words[0]
  for w in words[1:]:
    t = f"{cur} {w}"
    bb = draw.textbbox((0, 0), t, font=font)
    if bb[2] - bb[0] <= max_w:
      cur = t
    else:
      lines.append(cur)
      cur = w
  lines.append(cur)
  return lines


def generate_infographic_card(title, subtitle, steps=None, badge="AI WORKFLOW ARCHITECTURE", stats=None):
  """Generates a sleek, high-converting, developer-grade architecture diagram card."""
  try:
    from PIL import Image, ImageDraw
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
  draw.text((x0 + 62, y0 + 100), f"[ {clean_badge[:22]} ]", fill="#10B981", font=font_tag)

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

  media_dir = get_media_dir()
  ts = int(time.time())
  out_path = os.path.join(media_dir, f"infographic_{ts}.png")
  try:
    img.save(out_path, format="PNG")
    log(f"🎨 Generated professional architecture card: {out_path}")
    return out_path
  except Exception as e:
    log(f"⚠️ Failed to save image to {out_path}: {e}")
    return None


def synthesize_human_visual_prompt(post_data, design_notes, api_key, model="gpt-5.6-sol", base_url=""):
  """
  Uses ChatGPT 5.6 Sol as an elite Technical Art Director & Human Illustrator to craft a bespoke,
  anti-AI, 100% human-grade architectural diagram prompt for gpt-image-2.5-sunburst / flare.
  """
  title = post_data.get("visual_title") or post_data.get("topic") or "Event-Driven System Architecture"
  badge = post_data.get("visual_badge", "SYSTEM DESIGN")
  subtitle = post_data.get("visual_subtitle", "From webhook ingestion to intelligent processing and database dispatch")
  nodes = post_data.get("visual_nodes") or post_data.get("visual_steps") or []

  system_prompt = """You are an elite Senior Staff Systems Architect and Technical Illustrator.
Your job is to generate a prompt for OpenAI's 'gpt-image-2.5-sunburst' (and flare) that will produce an authentic, hand-drawn software architecture diagram sketched on a digital whiteboard (Excalidraw / iPad Apple Pencil style).

CRITICAL DIRECTIVE: THE RESULT MUST LOOK 100% HUMAN-MADE.
It must look like a real senior software engineer sketched it during a technical architecture review.
There must be ZERO signs of generative AI cliché.

THE ANTI-AI HUMAN DESIGN CODEX:
1. Anti-AI Negative Rules (STRICTLY PROHIBITED):
   - NO glowing neon cyan, emerald, or magenta outlines.
   - NO sci-fi glowing brain icons, floating holographic rings, or cyber globes.
   - NO 3D shiny glass buttons, glossy chrome, or artificial gradient bubbles.
   - NO generic stock clipart or cartoon characters.
   - NO fake pseudocode gibberish.

2. Human Craft & Authenticity Rules (MANDATORY):
   - Style: Hand-drawn chalk lines on a deep matte dark whiteboard (#121212 canvas).
   - Organic sketch imperfections: Slightly non-perfect box corners, hand-sketched arrowheads, subtle hand-drawn dashed lines for return feedback loops.
   - Typography: Clean, neat architectural drafting handwriting (all caps for headers, clean script for notes). 100% legible.
   - Real Software Engineering Shorthand: Use actual protocols and syntax:
     * e.g., 'POST /webhooks/inbound', 'hmac_sha256(secret)', 'INSERT INTO ... ON CONFLICT DO UPDATE', 'pgvector cosine_sim > 0.82', 'retry: 3x exp backoff'.
   - Color Palette: Off-white chalk lines (#E4E4E7), muted pastel accents (soft pastel teal #5EEAD4, soft pastel purple #C084FC, warm amber #FCD34D).

3. Incorporate Past Learnings:
   - Carefully review the 'PAST VISUAL DESIGN NOTES' provided by the feedback loop and apply every critique and refinement.

Output ONLY the final detailed prompt for gpt-image-2.5-sunburst without any introduction, markdown fences, or conversational text."""

  user_prompt = f"""Create the ultimate human-grade architectural whiteboard sketch prompt for this topic:
TOPIC / TITLE: {title}
CATEGORY: {badge}
SUBTITLE / CORE BENEFIT: {subtitle}
ARCHITECTURE COMPONENTS / NODES:
{json.dumps(nodes, indent=2)}

PAST VISUAL DESIGN NOTES & REINFORCEMENT LEARNING FROM DATABASE:
{design_notes or "Hand-drawn Excalidraw sketch on #121212 canvas with real SQL/JSON syntax and dashed return feedback loops produced maximum credibility. Avoid all neon glow."}

Draft the exact prompt to send to gpt-image-2.5-sunburst to render this architecture diagram like an authentic human sketch."""

  try:
    res = call_ai_chat(
        api_key,
        messages=[{"role": "user", "content": user_prompt}],
        system_prompt=system_prompt,
        model=model,
        base_url=base_url,
        temperature=0.4
    )
    cleaned = res.strip()
    if cleaned.startswith("```"):
      cleaned = re.sub(r"^```[a-zA-Z]*\n?", "", cleaned)
      cleaned = re.sub(r"\n?```$", "", cleaned)
    log(f"🧠 AI Art Director synthesized human visual prompt: {cleaned[:90]}...")
    return cleaned.strip()
  except Exception as e:
    log(f"⚠️ Error synthesizing visual prompt with AI Art Director: {e}. Using default human whiteboard prompt.")
    return None


def generate_flare_architecture_diagram(post_data, openai_api_key, design_notes=None, api_key=None, model="gpt-5.6-sol", base_url=""):
  """
  Generates an authentic, human-grade software architecture diagram using OpenAI gpt-image-2.5-sunburst (with fallback to gpt-image-2.5-flare).
  Styled as an authentic hand-drawn digital whiteboard sketch (Excalidraw / iPad Apple Pencil).
  Uses ChatGPT 5.6 Sol as an AI Art Director to continually adapt and incorporate past visual design notes.
  Zero neon glow, zero robotic clichés. Falls back gracefully if unavailable.
  """
  if not openai_api_key:
    return None

  title = post_data.get("visual_title") or post_data.get("topic") or "Event-Driven System Architecture"
  badge = post_data.get("visual_badge", "SYSTEM DESIGN")
  subtitle = post_data.get("visual_subtitle", "From webhook ingestion to intelligent processing and database dispatch")
  nodes = post_data.get("visual_nodes") or post_data.get("visual_steps") or []

  node_descriptions = []
  if nodes and isinstance(nodes, list):
    for idx, node in enumerate(nodes[:3]):
      if isinstance(node, dict):
        b = node.get("badge", f"0{idx+1}")
        t = node.get("title", "")
        c = node.get("code", "")
        node_descriptions.append(f"- Box {idx+1} ({b}): \"{t}\" with hand-sketched note: {c}")
      elif isinstance(node, str):
        node_descriptions.append(f"- Box {idx+1}: {node}")

  nodes_str = "\n".join(node_descriptions) if node_descriptions else (
      "- Box 1: \"Webhook Ingestion (n8n)\" with sketched JSON payload curly braces\n"
      "- Connecting sketched arrow: \"hmac validated -> async dispatch\"\n"
      "- Box 2: \"Contextual AI Agent\" with sketched neural icon and \"LLM + pgvector memory\"\n"
      "- Connecting sketched arrow: \"tool call -> execute\"\n"
      "- Box 3: \"PostgreSQL & API Actions\" with neat database cylinder sketch and \"200 OK sent\""
  )

  # 1. Synthesize human visual prompt dynamically using ChatGPT 5.6 Sol (AI Art Director)
  visual_prompt = None
  if api_key:
    visual_prompt = synthesize_human_visual_prompt(post_data, design_notes, api_key, model=model, base_url=base_url)

  # 2. Fallback to deterministic human whiteboard template if AI synthesis was skipped or failed
  if not visual_prompt:
    visual_prompt = f"""An authentic hand-drawn software architecture diagram sketched on a digital whiteboard (Excalidraw / iPad Apple Pencil style).
Aesthetic: Dark mode technical whiteboard (#121212 canvas).
Hand-drawn sketch lines with subtle organic imperfections, clean architectural handwriting (neat engineer drafting lettering, 100% legible).

Top Header (sketched neatly at the top):
- Category tag: "// {badge.upper()}" in small neat architectural handwriting.
- Main title: "{title}" in bold hand-lettered architectural caps.
- Subtitle note: "{subtitle}" in neat handwritten script.

Horizontal System Architecture Flow:
3 hand-sketched rectangular boxes connected by hand-drawn directional arrows with handwritten technical annotations:
{nodes_str}

Colors & Visual Styling:
- Off-white chalk lines (#E4E4E7) on deep matte dark canvas (#121212).
- Muted pastel accent fills (soft pastel teal #5EEAD4, soft pastel purple #C084FC).
- Hand-sketched technical icons (database cylinder, code brackets, minimal neural sketch).
- Looks 100% human, like a Staff Software Engineer sketched it during a system design review on an iPad.

Strictly prohibited:
No 3D renders, no shiny chrome, no generic AI glowing neon, no futuristic holograms, no artificial gradients, no robotic gloss, no stock clipart."""

  # 3. Try gpt-image-2.5-sunburst first, then fallback to gpt-image-2.5-flare
  for img_model in ["gpt-image-2.5-sunburst", "gpt-image-2.5-flare"]:
    try:
      log(f"✨ Calling OpenAI {img_model} with Human Whiteboard prompt...")
      payload = {
          "model": img_model,
          "prompt": visual_prompt,
          "n": 1,
          "size": "1024x1024"
      }
      data = json.dumps(payload).encode("utf-8")
      req = urllib.request.Request(
          "https://api.openai.com/v1/images/generations",
          data=data,
          headers={
              "Authorization": f"Bearer {openai_api_key}",
              "Content-Type": "application/json"
          }
      )
      img_timeout = 150 if "sunburst" in img_model else 75
      with urllib.request.urlopen(req, timeout=img_timeout) as resp:
        res = json.loads(resp.read().decode("utf-8"))
        data_list = res.get("data", [])
        if not data_list:
          continue

        b64_img = data_list[0].get("b64_json")
        if not b64_img:
          img_url = data_list[0].get("url")
          if img_url:
            img_req = urllib.request.Request(img_url, headers={"User-Agent": "AIEngine/1.0"})
            with urllib.request.urlopen(img_req, timeout=30) as img_resp:
              img_bytes = img_resp.read()
          else:
            continue
        else:
          img_bytes = base64.b64decode(b64_img)

        media_dir = get_media_dir()
        ts = int(time.time())
        tag = "sunburst" if "sunburst" in img_model else "flare"
        out_path = os.path.join(media_dir, f"{tag}_{ts}.png")
        with open(out_path, "wb") as f_out:
          f_out.write(img_bytes)

        log(f"✅ OpenAI {img_model} architecture diagram generated successfully: {out_path} ({len(img_bytes)} bytes)")
        return out_path
    except Exception as e:
      log(f"⚠️ Warning: {img_model} attempt failed ({e}). Trying next fallback...")

  log("⚠️ All OpenAI image models failed. Gracefully falling back to Pillow infographic...")
  return None


def generate_carousel_deck(topic_data, sunburst_cover_path=None):
  """
  Generates a high-retention 5-slide PDF carousel document for LinkedIn dwell time optimization.
  Slide 1: High-fidelity hand-drawn Sunburst architecture diagram (the thumb-stopping hook).
  Slide 2: Layer 01 — Webhook Ingestion & Cryptographic Verification (HMAC, sub-15ms ack).
  Slide 3: Layer 02 — Cognition & Agent Swarm (gpt-5.6-sol orchestrator, planner, executor, critic).
  Slide 4: Layer 03 — PostgreSQL Queue & Persistence ($0 extra infra, SKIP LOCKED, LISTEN/NOTIFY).
  Slide 5: Production Playbook & Inbound Client Conversion (Lead magnet & commercial CTA).
  """
  try:
    from PIL import Image, ImageDraw
  except ImportError:
    log("⚠️ Pillow not installed; skipping carousel generation.")
    return None

  W, H = 1200, 1200
  font_hero = load_font("inter", 46, bold=True)
  font_title = load_font("inter", 36, bold=True)
  font_sub = load_font("inter", 20, bold=False)
  font_tag = load_font("mono", 14, bold=True)
  font_mono = load_font("mono", 16, bold=False)
  font_card_title = load_font("inter", 22, bold=True)
  font_card_body = load_font("inter", 16, bold=False)
  font_footer = load_font("inter", 18, bold=False)
  font_stat_val = load_font("inter", 44, bold=True)
  font_stat_lbl = load_font("inter", 15, bold=False)
  font_slide_num = load_font("mono", 15, bold=True)

  def base_slide(num, total=5):
    img = Image.new("RGB", (W, H), color="#070A12")
    draw = ImageDraw.Draw(img)
    # Background Technical Grid
    for x in range(40, W, 40):
      for y in range(40, H, 40):
        draw.rectangle([x, y, x + 1, y + 1], fill="#151F33")
    # Top header bar
    draw.text((70, 45), f"0{num} / 0{total}", fill="#10B981", font=font_slide_num)
    draw.text((150, 45), "MARK DUDOV // AI & WORKFLOW ARCHITECTURE", fill="#64748B", font=font_tag)
    draw.line([(70, 80), (1130, 80)], fill="#1E293B", width=1)
    # Bottom footer bar
    draw.line([(70, 1120), (1130, 1120)], fill="#1E293B", width=1)
    draw.text((70, 1145), "AI & Workflow Architecture Series", fill="#64748B", font=font_footer)
    action_text = "Swipe next ->" if num < total else "Connect & DM 'ARCHITECTURE'"
    draw.text((860, 1145), action_text, fill="#10B981", font=font_footer)
    return img, draw

  c_data = topic_data.get("carousel_data") or {}
  clean_badge = (c_data.get("badge") or topic_data.get("visual_badge") or "ARCHITECTURE BLUEPRINT").replace("⚡", "").replace("✦", "").strip().upper()

  # -------------------------------------------------------------
  # SLIDE 1: PURE HIGH-FIDELITY COVER (ZERO ARTIFICIAL OVERLAYS)
  # -------------------------------------------------------------
  if sunburst_cover_path and os.path.exists(sunburst_cover_path):
    try:
      with Image.open(sunburst_cover_path) as s_img:
        if s_img.size != (W, H):
          from PIL import ImageOps
          s1 = Image.new("RGB", (W, H), color="#070A12")
          s_img_fitted = ImageOps.contain(s_img.convert("RGB"), (W, H), method=Image.Resampling.LANCZOS)
          px = (W - s_img_fitted.width) // 2
          py = (H - s_img_fitted.height) // 2
          s1.paste(s_img_fitted, (px, py))
        else:
          s1 = s_img.convert("RGB")
    except Exception as err:
      log(f"⚠️ Error loading cover image: {err}")
      s1, d1 = base_slide(1)
  else:
    s1, d1 = base_slide(1)
    d1.rounded_rectangle([70, 150, 380, 185], radius=6, fill="#064E3B", outline="#10B981", width=1)
    d1.text((85, 158), f"[ {clean_badge[:22]} ]", fill="#10B981", font=font_tag)

    s1_title = c_data.get("slide1_title") or topic_data.get("visual_title") or topic_data.get("topic") or "Building Zero-Cost\nAutonomous AI Agents"
    title_lines = [l.strip() for l in s1_title.split("\n") if l.strip()][:2]
    if not title_lines:
      title_lines = ["Building Zero-Cost", "Autonomous AI Agents"]
    elif len(title_lines) == 1 and len(title_lines[0]) > 32:
      w_title = wrap_text(title_lines[0], font_hero, 1000, d1)
      title_lines = w_title[:2]

    ty = 225
    for tl in title_lines:
      d1.text((70, ty), tl, fill="#F8FAFC", font=font_hero)
      ty += 60

    s1_sub = c_data.get("slide1_subtitle") or topic_data.get("visual_subtitle") or "How engineering teams eliminate 18h/week of mundane operations using lightweight Python & n8n event-driven architecture."
    w_sub = wrap_text(s1_sub, font_sub, 1040, d1)[:2]
    sy = ty + 10
    for sl in w_sub:
      d1.text((70, sy), sl, fill="#94A3B8", font=font_sub)
      sy += 30

    d1.rounded_rectangle([70, 520, 1130, 970], radius=20, fill="#0D1322", outline="#1E293B", width=2)
    d1.text((110, 565), "WHAT YOU WILL LEARN IN THIS GUIDE:", fill="#10B981", font=font_tag)

    default_learnings = [
        "The flawed old cloud approach vs. modern lightweight agents",
        "Complete end-to-end production architecture blueprint",
        "Real performance metrics: $0/mo cost & sub-400ms latency",
        "Actionable implementation steps you can deploy today"
    ]
    learnings = c_data.get("slide1_learnings") or default_learnings
    for idx, text in enumerate(learnings[:4]):
      iy = 625 + idx * 78
      d1.rounded_rectangle([110, iy, 160, iy + 45], radius=8, fill="#11192C", outline="#22304A", width=1)
      d1.text((122, iy + 12), f"0{idx+1}", fill="#38BDF8", font=font_slide_num)
      d1.text((185, iy + 12), str(text)[:75], fill="#E2E8F0", font=font_card_body)

  # -------------------------------------------------------------
  # SLIDE 2: LAYER 01 — WEBHOOK INGESTION & SECURITY GATE
  # -------------------------------------------------------------
  s2, d2 = base_slide(2)
  d2.rounded_rectangle([70, 120, 360, 155], radius=6, fill="#064E3B", outline="#10B981", width=1)
  d2.text((85, 128), "[ LAYER 01: INGESTION & SECURITY ]", fill="#10B981", font=font_tag)
  d2.text((70, 185), "Webhook Ingestion & Cryptographic Auth", fill="#F8FAFC", font=font_title)
  d2.text((70, 240), "How to ingest high-frequency webhook streams with sub-15ms latency and zero duplicate tasks.", fill="#94A3B8", font=font_sub)

  # Terminal Box
  d2.rounded_rectangle([70, 300, 1130, 680], radius=16, fill="#080C16", outline="#1E293B", width=2)
  d2.ellipse([95, 320, 107, 332], fill="#EF4444")
  d2.ellipse([115, 320, 127, 332], fill="#F59E0B")
  d2.ellipse([135, 320, 147, 332], fill="#10B981")
  d2.text((165, 318), "POST /webhooks/inbound  —  FastAPI / n8n Gateway", fill="#64748B", font=font_mono)
  d2.rounded_rectangle([920, 312, 1105, 340], radius=6, fill="#064E3B")
  d2.text((935, 318), "202 ACCEPTED (< 14ms)", fill="#34D399", font=font_tag)

  code_lines = [
      ("POST /webhooks/inbound HTTP/1.1", "#38BDF8"),
      ("X-Signature: hmac_sha256(webhook_secret, raw_payload)", "#FCD34D"),
      ("Payload: {", "#F8FAFC"),
      ('   "event_id": "evt_9841", "type": "task.created", "priority": "high",', "#34D399"),
      ('   "source": "stripe_or_github", "action": "sync_customer_state"', "#34D399"),
      ("}", "#F8FAFC"),
      ("Edge Security: reject_replay_attack if abs(timestamp - now) > 300s", "#F87171"),
      ("Deduplication: redis.setnx(f'dedup:{event_id}', ttl=86400) -> return 202", "#A78BFA"),
  ]
  cy = 370
  for cl, col in code_lines:
    d2.text((100, cy), cl, fill=col, font=font_mono)
    cy += 35

  cards_s2 = [
      ("Cryptographic HMAC Guard", "Validates payload authenticity before invoking any downstream LLM or agent."),
      ("Sub-15ms Immediate Ack", "Returns HTTP 202 before processing to prevent external webhook provider timeouts."),
      ("Idempotency Replay Defense", "Prevents duplicate agent execution during network retry storms using event IDs.")
  ]
  for idx, (head, desc) in enumerate(cards_s2):
    cx0 = 70 + idx * 365
    cx1 = cx0 + 345
    d2.rounded_rectangle([cx0, 715, cx1, 1080], radius=16, fill="#0D1322", outline="#1E293B", width=2)
    d2.rounded_rectangle([cx0 + 20, 740, cx0 + 65, 775], radius=8, fill="#064E3B")
    d2.text((cx0 + 30, 748), f"0{idx+1}", fill="#10B981", font=font_tag)
    d2.text((cx0 + 20, 800), head, fill="#F8FAFC", font=font_card_title)
    wls = wrap_text(desc, font_card_body, 305, d2)
    dy = 850
    for wl in wls:
      d2.text((cx0 + 20, dy), wl, fill="#94A3B8", font=font_card_body)
      dy += 26

  # -------------------------------------------------------------
  # SLIDE 3: LAYER 02 — COGNITION & AGENT SWARM
  # -------------------------------------------------------------
  s3, d3 = base_slide(3)
  d3.rounded_rectangle([70, 120, 390, 155], radius=6, fill="#064E3B", outline="#10B981", width=1)
  d3.text((85, 128), "[ LAYER 02: COGNITION & AGENT SWARM ]", fill="#10B981", font=font_tag)
  d3.text((70, 185), "Contextual Reasoning Core (LLM Swarm)", fill="#F8FAFC", font=font_title)
  d3.text((70, 240), "How gpt-5.6-sol coordinates autonomous sub-agents with strict Pydantic schemas.", fill="#94A3B8", font=font_sub)

  # Mesh Box
  d3.rounded_rectangle([70, 300, 1130, 680], radius=16, fill="#0D1322", outline="#1E293B", width=2)
  d3.text((100, 325), "AGENT ORCHESTRATION TOPOLOGY", fill="#38BDF8", font=font_tag)

  mesh_nodes = [
      ("PLANNER AGENT", "Decomposes unstructured task into typed DAG steps", "#38BDF8"),
      ("RESEARCHER AGENT", "Fetches internal database state & docs via pgvector", "#34D399"),
      ("EXECUTOR AGENT", "Executes deterministic API & database mutations", "#FCD34D"),
      ("CRITIC AGENT", "Validates output schema against Pydantic models before commit", "#C084FC")
  ]
  for mi, (mn, md, mc) in enumerate(mesh_nodes):
    my0 = 370 + mi * 72
    d3.rounded_rectangle([100, my0, 1100, my0 + 60], radius=10, fill="#11192C", outline="#1E293B", width=1)
    d3.rounded_rectangle([115, my0 + 12, 320, my0 + 48], radius=6, fill="#080C16")
    d3.text((130, my0 + 20), mn, fill=mc, font=font_tag)
    d3.text((340, my0 + 20), md, fill="#E2E8F0", font=font_card_body)

  cards_s3 = [
      ("Strict Schema Guardrails", "LLMs output strictly typed JSON validated with Pydantic. Zero free-form markdown."),
      ("Deterministic Core", "90% of business logic is pure deterministic code. LLM is strictly for parsing context."),
      ("Parallel Fan-Out & Merge", "Sub-agents run concurrently with correlation IDs, reducing latency by 70%.")
  ]
  for idx, (head, desc) in enumerate(cards_s3):
    cx0 = 70 + idx * 365
    cx1 = cx0 + 345
    d3.rounded_rectangle([cx0, 715, cx1, 1080], radius=16, fill="#0D1322", outline="#1E293B", width=2)
    d3.rounded_rectangle([cx0 + 20, 740, cx0 + 65, 775], radius=8, fill="#064E3B")
    d3.text((cx0 + 30, 748), f"0{idx+1}", fill="#10B981", font=font_tag)
    d3.text((cx0 + 20, 800), head, fill="#F8FAFC", font=font_card_title)
    wls = wrap_text(desc, font_card_body, 305, d3)
    dy = 850
    for wl in wls:
      d3.text((cx0 + 20, dy), wl, fill="#94A3B8", font=font_card_body)
      dy += 26

  # -------------------------------------------------------------
  # SLIDE 4: LAYER 03 — POSTGRESQL AS QUEUE & STATE STORE
  # -------------------------------------------------------------
  s4, d4 = base_slide(4)
  d4.rounded_rectangle([70, 120, 360, 155], radius=6, fill="#064E3B", outline="#10B981", width=1)
  d4.text((85, 128), "[ LAYER 03: PERSISTENCE & QUEUE ]", fill="#10B981", font=font_tag)
  d4.text((70, 185), "PostgreSQL as Queue & State Store ($0 Extra)", fill="#F8FAFC", font=font_title)
  d4.text((70, 240), "Why high-scale teams replace Redis/RabbitMQ with PostgreSQL SKIP LOCKED & LISTEN/NOTIFY.", fill="#94A3B8", font=font_sub)

  # Terminal SQL Box
  d4.rounded_rectangle([70, 300, 1130, 680], radius=16, fill="#080C16", outline="#1E293B", width=2)
  d4.ellipse([95, 320, 107, 332], fill="#EF4444")
  d4.ellipse([115, 320, 127, 332], fill="#F59E0B")
  d4.ellipse([135, 320, 147, 332], fill="#10B981")
  d4.text((165, 318), "queue_worker.sql  —  PostgreSQL ACID State Store", fill="#64748B", font=font_mono)
  d4.rounded_rectangle([920, 312, 1105, 340], radius=6, fill="#064E3B")
  d4.text((935, 318), "ACID COMPLIANT & DURABLE", fill="#34D399", font=font_tag)

  sql_lines = [
      ("-- Atomic task claim without race conditions or locks:", "#64748B"),
      ("SELECT id, payload FROM tasks", "#38BDF8"),
      ("WHERE status = 'ready'", "#F8FAFC"),
      ("ORDER BY priority DESC, created_at ASC", "#F8FAFC"),
      ("FOR UPDATE SKIP LOCKED LIMIT 1;", "#FCD34D"),
      ("", "#F8FAFC"),
      ("-- Reactive sub-40ms notification (Zero CPU polling):", "#64748B"),
      ("PERFORM pg_notify('task_events', json_build_object('id', id)::text);", "#34D399")
  ]
  sy = 370
  for sl, col in sql_lines:
    d4.text((100, sy), sl, fill=col, font=font_mono)
    sy += 35

  cards_s4 = [
      ("FOR UPDATE SKIP LOCKED", "Allows 20+ concurrent worker processes to pull jobs without deadlocks or duplication."),
      ("PG LISTEN/NOTIFY", "Wakes up workers in < 40ms upon new webhooks without wasteful polling loops."),
      ("Dead Letter Quarantine", "Auto-moves poison pill tasks to a dead-letter table after 3 exponential backoffs.")
  ]
  for idx, (head, desc) in enumerate(cards_s4):
    cx0 = 70 + idx * 365
    cx1 = cx0 + 345
    d4.rounded_rectangle([cx0, 715, cx1, 1080], radius=16, fill="#0D1322", outline="#1E293B", width=2)
    d4.rounded_rectangle([cx0 + 20, 740, cx0 + 65, 775], radius=8, fill="#064E3B")
    d4.text((cx0 + 30, 748), f"0{idx+1}", fill="#10B981", font=font_tag)
    d4.text((cx0 + 20, 800), head, fill="#F8FAFC", font=font_card_title)
    wls = wrap_text(desc, font_card_body, 305, d4)
    dy = 850
    for wl in wls:
      d4.text((cx0 + 20, dy), wl, fill="#94A3B8", font=font_card_body)
      dy += 26

  # -------------------------------------------------------------
  # SLIDE 5: PRODUCTION PLAYBOOK & CLIENT ACQUISITION
  # -------------------------------------------------------------
  s5, d5 = base_slide(5)
  d5.rounded_rectangle([70, 120, 310, 155], radius=6, fill="#064E3B", outline="#10B981", width=1)
  d5.text((85, 128), "[ PRODUCTION PLAYBOOK ]", fill="#10B981", font=font_tag)
  d5.text((70, 185), "The Resilient Architecture Playbook", fill="#F8FAFC", font=font_title)
  d5.text((70, 240), "3 production principles & how we build autonomous workflows for tech companies.", fill="#94A3B8", font=font_sub)

  rules = [
      ("01", "Single Responsibility Nodes", "Never build a monolithic agent. Isolate each step into a micro-node with strict typed validation."),
      ("02", "Fail Fast With Fallbacks", "Always implement deterministic retry rules and dead-letter queues to guarantee 99.9% uptime."),
      ("03", "Complete PostgreSQL Observability", "Log every raw webhook, prompt, and execution payload to audit cost, latency, and drift.")
  ]
  for idx, (num, title, desc) in enumerate(rules):
    ry0 = 300 + idx * 160
    ry1 = ry0 + 135
    d5.rounded_rectangle([70, ry0, 1130, ry1], radius=16, fill="#0D1322", outline="#1E293B", width=2)
    d5.rounded_rectangle([100, ry0 + 25, 155, ry0 + 75], radius=10, fill="#064E3B")
    d5.text((115, ry0 + 38), num, fill="#10B981", font=font_tag)
    d5.text((175, ry0 + 25), title, fill="#F8FAFC", font=font_card_title)
    wls = wrap_text(desc, font_card_body, 920, d5)
    dy = ry0 + 65
    for wl in wls[:2]:
      d5.text((175, dy), wl, fill="#94A3B8", font=font_card_body)
      dy += 26

  # Closing Authority & Technical Discussion Card
  d5.rounded_rectangle([70, 805, 1130, 1080], radius=18, fill="#11192C", outline="#38BDF8", width=2)
  d5.text((100, 835), "AUTHOR & SYSTEMS ARCHITECT", fill="#38BDF8", font=font_tag)
  d5.text((100, 870), "Mark Dudov  //  AI & Systems Architecture", fill="#F8FAFC", font=font_card_title)
  d5.text((100, 910), "Independent analysis and architectural breakdowns of emerging AI models, agentic workflows, and production systems.", fill="#94A3B8", font=font_card_body)
  d5.rounded_rectangle([100, 960, 1100, 1045], radius=10, fill="#080C16", outline="#10B981", width=1)
  d5.text((120, 978), "JOIN THE TECHNICAL DISCUSSION:", fill="#10B981", font=font_tag)
  d5.text((120, 1005), "Share your production benchmarks or architecture trade-offs in the comments below.", fill="#F8FAFC", font=font_card_body)

  # Save Multi-page PDF
  media_dir = get_media_dir()
  ts = int(time.time())
  out_pdf = os.path.join(media_dir, f"carousel_{ts}.pdf")
  try:
    s1.save(out_pdf, save_all=True, append_images=[s2, s3, s4, s5], resolution=100.0)
    log(f"📑 Generated 5-slide PDF carousel: {out_pdf}")
    return out_pdf
  except Exception as e:
    log(f"⚠️ Failed to save PDF carousel to {out_pdf}: {e}")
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

    content_type = "image/jpeg" if image_path.lower().endswith((".jpg", ".jpeg")) else "image/png"
    put_req = urllib.request.Request(
        upload_url,
        data=img_data,
        headers={"Authorization": f"Bearer {access_token}", "Content-Type": content_type},
        method="PUT"
    )
    with urllib.request.urlopen(put_req, timeout=45) as put_resp:
      if put_resp.status in [200, 201]:
        log(f"🖼️ Successfully uploaded infographic to LinkedIn! Image URN: {image_urn}")
        return image_urn
  except Exception as e:
    log(f"⚠️ Error uploading image binary to LinkedIn: {e}")
  return None


def upload_document_to_linkedin(pdf_path, access_token, author_urn):
  """Uploads a PDF document to LinkedIn via the official REST Documents API with version fallback."""
  init_url = "https://api.linkedin.com/rest/documents?action=initializeUpload"
  payload = {"initializeUploadRequest": {"owner": author_urn}}

  upload_url = None
  document_urn = None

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
        document_urn = res["value"]["document"]
        break
    except urllib.error.HTTPError as e:
      if e.code == 426:
        log(f"⚠️ LinkedIn REST Documents API rejected version {api_version} (426). Trying fallback...")
        continue
      log(f"⚠️ Error initializing LinkedIn document upload: {e}")
      return None
    except Exception as e:
      log(f"⚠️ Error initializing LinkedIn document upload: {e}")
      return None

  if not upload_url or not document_urn:
    return None

  try:
    with open(pdf_path, "rb") as f:
      pdf_data = f.read()

    put_req = urllib.request.Request(
        upload_url,
        data=pdf_data,
        headers={"Authorization": f"Bearer {access_token}", "Content-Type": "application/pdf"},
        method="PUT"
    )
    with urllib.request.urlopen(put_req, timeout=60) as put_resp:
      if put_resp.status in [200, 201]:
        log(f"📄 Successfully uploaded 5-slide PDF carousel to LinkedIn! Document URN: {document_urn}")
        return document_urn
  except Exception as e:
    log(f"⚠️ Error uploading document binary to LinkedIn: {e}")
  return None


def extract_article_lead_image(url, timeout=4):
  """Extracts high-resolution OpenGraph or Twitter card hero image from a source article.

  Harvests official press release graphics, benchmarks, and 3D hero banners.
  """
  if not url or not url.startswith("http"):
    return None
  try:
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
      html_head = resp.read(80000).decode("utf-8", errors="ignore")

    patterns = [
        (
            r'<meta\s+(?:property|name)=[\'"](?:og:image|og:image:secure_url|twitter:image|twitter:image:src)[\'"]\s+content=[\'"]([^\'"]+)[\'"]'
        ),
        (
            r'<meta\s+content=[\'"]([^\'"]+)[\'"]\s+(?:property|name)=[\'"](?:og:image|og:image:secure_url|twitter:image|twitter:image:src)[\'"]'
        ),
    ]
    img_url = None
    for p in patterns:
      m = re.search(p, html_head, re.IGNORECASE)
      if m:
        candidate = html.unescape(m.group(1).strip())
        cand_lower = candidate.lower()
        bad_keywords = [
            "favicon",
            "avatar",
            "profile",
            "1x1",
            "pixel",
            "logo-small",
            "badge",
            "icon",
        ]
        if not any(k in cand_lower for k in bad_keywords) and len(candidate) > 10:
          img_url = urllib.parse.urljoin(url, candidate)
          break

    return img_url
  except Exception:
    return None


def apply_smart_vertical_framing(img, target_ratio=0.8):
  """Frames wide horizontal graphics (16:9, 3:2, 2:1) into an elite 4:5 vertical portrait canvas

  with a frosted ambient dark backdrop and subtle floating card shadow (Apple/Spotify studio style).
  Preserves 100% of original fidelity without cropping or distorting the graphic.
  """
  try:
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps
  except ImportError:
    return img

  w, h = img.size
  aspect = w / float(h)

  # Only frame landscape images (ratio >= 1.15). If already square or vertical, leave untouched.
  if aspect < 1.15:
    return img

  canvas_w = max(w, 1080)
  canvas_h = int(canvas_w / target_ratio)

  # 1. Background: scale and heavily blur original image for ambient frosted backdrop
  bg = ImageOps.fit(img, (canvas_w, canvas_h), method=Image.Resampling.LANCZOS)
  bg = bg.filter(ImageFilter.GaussianBlur(radius=45))
  enhancer = ImageEnhance.Brightness(bg)
  bg = enhancer.enhance(0.28)

  # 2. Foreground image: 94% width of canvas (preserving aspect ratio)
  fg_w = int(canvas_w * 0.94)
  fg_h = int(h * (fg_w / float(w)))
  if fg_h > int(canvas_h * 0.90):
    fg_h = int(canvas_h * 0.90)
    fg_w = int(w * (fg_h / float(h)))

  fg = img.resize((fg_w, fg_h), Image.Resampling.LANCZOS)

  # 3. Card mask with elegant rounded corners
  mask = Image.new("L", (fg_w, fg_h), 0)
  draw_mask = ImageDraw.Draw(mask)
  draw_mask.rounded_rectangle([0, 0, fg_w, fg_h], radius=16, fill=255)

  px = (canvas_w - fg_w) // 2
  py = (canvas_h - fg_h) // 2

  # 4. Soft ambient drop shadow
  shadow = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
  s_draw = ImageDraw.Draw(shadow)
  s_draw.rounded_rectangle([px - 4, py + 4, px + fg_w + 4, py + fg_h + 12], radius=20, fill=(0, 0, 0, 160))
  shadow = shadow.filter(ImageFilter.GaussianBlur(radius=14))

  bg.paste(shadow, (0, 0), shadow)
  bg.paste(fg, (px, py), mask)

  # 5. Crisp subtle micro-border
  b_draw = ImageDraw.Draw(bg)
  b_draw.rounded_rectangle([px, py, px + fg_w, py + fg_h], radius=16, outline="#334155", width=1)

  log(f"📐 Converted horizontal {w}x{h} ({aspect:.2f}:1) image to 4:5 vertical portrait ({canvas_w}x{canvas_h}) with Apple-style frosted backdrop.")
  return bg


def harvest_and_optimize_image(image_url, min_width=450, min_height=300, timeout=15):
  """Downloads a remote image asset, validates quality/resolution, normalizes color space,

  applies smart 4:5 vertical framing if landscape, and saves to media directory.
  Ensures the visual output is brutal, crisp, and high production.
  """
  if not image_url or not image_url.startswith("http"):
    return None
  try:
    import io
    from PIL import Image
  except ImportError:
    log("⚠️ PIL not available for image optimization.")
    return None

  try:
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        )
    }
    req = urllib.request.Request(image_url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
      img_bytes = resp.read()

    if len(img_bytes) < 5000:
      log(f"⚠️ Harvested image too small in file size ({len(img_bytes)} bytes): {image_url}")
      return None

    img = Image.open(io.BytesIO(img_bytes))
    w, h = img.size

    # Quality filter: reject tiny icons, avatars, or extreme banners
    if w < min_width or h < min_height:
      log(f"⚠️ Harvested image dimensions too small ({w}x{h} < {min_width}x{min_height}): {image_url}")
      return None

    aspect = w / float(h)
    if aspect > 3.0 or aspect < 0.33:
      log(f"⚠️ Harvested image aspect ratio abnormal ({aspect:.2f}): {image_url}")
      return None

    # Color space normalization
    if img.mode in ("RGBA", "LA", "P"):
      bg = Image.new("RGB", img.size, (18, 18, 18))
      if img.mode == "P":
        img = img.convert("RGBA")
      alpha_channel = img.split()[-1] if img.mode in ("RGBA", "LA") else None
      bg.paste(img, mask=alpha_channel)
      img = bg
    elif img.mode != "RGB":
      img = img.convert("RGB")

    # Smart Vertical Matte Framing for wide landscape images
    img = apply_smart_vertical_framing(img, target_ratio=0.8)
    final_w, final_h = img.size

    media_dir = get_media_dir()
    ts = int(time.time())
    out_path = os.path.join(media_dir, f"harvested_{ts}.jpg")
    img.save(out_path, format="JPEG", quality=95, optimize=True)
    log(f"🎯 Harvested & optimized high-res visual ({final_w}x{final_h} JPEG): {out_path}")
    return out_path
  except Exception as e:
    log(f"⚠️ Error harvesting/optimizing image from {image_url}: {e}")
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
    for item in root.findall(".//item")[:2]:
      link = item.findtext("link") or "https://openai.com/news"
      lead_img = extract_article_lead_image(link)
      signals.append({
          "title": item.findtext("title") or "",
          "source": "OpenAI Official",
          "url": link,
          "score": 300,
          "image_url": lead_img
      })
  except Exception as e:
    log(f"⚠️ Note: OpenAI News fetch error: {e}")

  # 4. Google DeepMind & AI Blog
  try:
    req = urllib.request.Request("https://blog.google/technology/ai/rss/", headers=headers)
    with urllib.request.urlopen(req, timeout=4) as resp:
      import xml.etree.ElementTree as ET
      root = ET.fromstring(resp.read())
    for item in root.findall(".//item")[:2]:
      link = item.findtext("link") or "https://blog.google/technology/ai/"
      lead_img = extract_article_lead_image(link)
      signals.append({
          "title": item.findtext("title") or "",
          "source": "Google AI Official",
          "url": link,
          "score": 280,
          "image_url": lead_img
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

  # 9. Cross-Platform Viral Multiplier (Cluster & Boost Multi-Source Mega-Trends)
  stopwords = {
      "the", "a", "an", "and", "or", "in", "on", "of", "for", "with", "to", "at",
      "by", "from", "is", "are", "was", "were", "new", "how", "why", "what",
      "show", "hn", "ask", "paper", "model", "models", "using", "build",
      "building", "release", "releases", "released", "announce", "announces", "announced",
      "discussion", "update", "updates", "version", "github", "reddit", "testing"
  }

  for s in unique_signals:
    words = re.findall(r"[a-zA-Z0-9_\.\-]+", s["title"].lower())
    tokens = set()
    for w in words:
      w_clean = w.strip(".-_")
      if len(w_clean) >= 3 and w_clean not in stopwords and not w_clean.isdigit():
        tokens.add(w_clean)
    s["_tokens"] = tokens
    s["sources_reporting"] = {s["source"]}

  for i in range(len(unique_signals)):
    for j in range(i + 1, len(unique_signals)):
      s_i = unique_signals[i]
      s_j = unique_signals[j]
      if s_i["source"] != s_j["source"]:
        overlap = s_i["_tokens"] & s_j["_tokens"]
        union = s_i["_tokens"] | s_j["_tokens"]
        jaccard = len(overlap) / len(union) if union else 0
        strong_entity = any(len(t) >= 5 for t in overlap)

        # Check canonical URL matching or significant token overlap
        url_match = False
        if s_i.get("url") and s_j.get("url") and s_i["url"] == s_j["url"]:
          url_match = True

        if url_match or len(overlap) >= 2 or (strong_entity and len(overlap) >= 1 and jaccard >= 0.18):
          s_i["sources_reporting"].add(s_j["source"])
          s_j["sources_reporting"].add(s_i["source"])
          # Inherit lead image if one has it and other doesn't
          if not s_i.get("image_url") and s_j.get("image_url"):
            s_i["image_url"] = s_j["image_url"]
          elif not s_j.get("image_url") and s_i.get("image_url"):
            s_j["image_url"] = s_i["image_url"]

  megatrends_found = 0
  for s in unique_signals:
    num_sources = len(s["sources_reporting"])
    s["cross_sources"] = sorted(list(s["sources_reporting"]))
    if num_sources >= 3:
      s["score"] = int(s["score"] * 3.2)
      s["is_megatrend"] = True
      megatrends_found += 1
      log(f"🔥 Tri-Source Mega-Trend detected: '{s['title'][:55]}...' across {s['cross_sources']} (Score boosted to {s['score']})")
    elif num_sources == 2:
      s["score"] = int(s["score"] * 2.5)
      s["is_megatrend"] = True
      megatrends_found += 1
      log(f"⚡ Cross-Platform Trend detected: '{s['title'][:55]}...' across {s['cross_sources']} (Score boosted to {s['score']})")
    else:
      s["is_megatrend"] = False

    s.pop("_tokens", None)
    s.pop("sources_reporting", None)

  # Re-sort signals by boosted scores
  unique_signals.sort(key=lambda x: x.get("score", 0), reverse=True)

  log(f"📡 Multi-Source Trend Scanner captured {len(unique_signals)} niche signals (Boosted {megatrends_found} Cross-Platform Mega-Trends).")
  return unique_signals[:14]


def curate_best_trending_topic(signals, api_key, model="gpt-5.6-sol", base_url=""):
  """Uses AI to evaluate real-time signals and pick the #1 winning developer/automation topic with maximum viral debate potential."""
  if not signals:
    return None

  signals_text = "\n".join([
      (
          f"{idx+1}. 🔥 [MEGATREND: Confirmed across {', '.join(s.get('cross_sources', []))}] (Score: {s.get('score', 0)}) {s['title']} | URL: {s['url']}"
          if s.get("is_megatrend")
          else f"{idx+1}. [{s['source']}] (Score: {s.get('score', 0)}) {s['title']} | URL: {s['url']}"
      )
      for idx, s in enumerate(signals)
  ])

  prompt = f"""You are the world's top Tech Curator, DevRel Growth Strategist, and Senior AI Systems Architect.

Below are top real-time tech/AI signals detected in the last 24 hours across developer channels:
{signals_text}

TASK:
1. Filter out anything consumer-only or generic marketing fluff. Strictly prioritize topics with MAXIMUM ENGAGEMENT, VIRALITY, AND TECHNICAL DEBATE POTENTIAL:
   - Autonomous AI Agents & Real-World Orchestration (n8n, Python, deterministic vs agentic workflows)
   - Breakthrough LLM releases, benchmark battles, latency/cost trade-offs (OpenAI, Anthropic, Google, DeepSeek, open models)
   - Hot developer tools, coding agents (Cursor, Claude Code, Copilot), and software architecture dilemmas
2. GIGANTIC PRIORITY: If any signal is marked with 🔥 [MEGATREND], it is independently exploding across multiple platforms (e.g. Hacker News + Techmeme + Reddit). Prioritize it heavily because trending breaking news drives massive algorithmic reach and brings thousands of profile visits!
3. Select the single #1 topic that will stop the scroll and provoke 50+ comments from senior engineers and founders arguing about architecture.
4. Formulate the core controversy, counter-intuitive insight, and the polarizing debate question that readers cannot resist answering.
5. Identify the optimal global audience window:
   - "GLOBAL_TRANSATLANTIC" (13:00 - 15:30 UTC): Best for global breaking tech news and megatrends (hits US East/West & Europe simultaneously).
   - "US_TECH_PEAK" (15:00 - 17:00 UTC): Best for Silicon Valley startup/developer debates.
   - "EUROPE_TECH_PEAK" (07:30 - 09:30 UTC): Best for in-depth regional implementation tutorials.

Format your output STRICTLY as clean JSON with these keys:
{{
  "title": "Exact title of chosen story",
  "source": "Source name",
  "url": "Source URL",
  "why_relevant": "Why engineers and founders care right now (1 punchy sentence)",
  "core_angle": "The counter-intuitive engineering takeaway or tension to discuss",
  "visual_theme": "Key architectural flow to visualize (e.g. Local vs Cloud, Webhook to Agent loop)",
  "virality_score": 95,
  "debate_hook_question": "A provocative, polarizing engineering question to end the post and spark furious debate in the comments",
  "recommended_global_window": "GLOBAL_TRANSATLANTIC"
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
      # Match with signal to retain any harvested press image_url and megatrend metadata
      for s in signals:
        if s.get("url") == curated.get("url") or s.get("title") == curated.get("title"):
          if s.get("image_url"):
            curated["image_url"] = s["image_url"]
          if s.get("is_megatrend"):
            curated["is_megatrend"] = True
            curated["cross_sources"] = s.get("cross_sources")
          break
      log(f"🔥 Curated Winning Daily Trend: '{curated.get('title')}' ({curated.get('source')}) | Virality: {curated.get('virality_score', 'N/A')}/100 | Window: {curated.get('recommended_global_window', 'GLOBAL_TRANSATLANTIC')}")
      return curated
  except Exception as e:
    log(f"⚠️ Error curating trending topic with AI: {e}")

  top = signals[0]
  return {
      "title": top["title"],
      "source": top["source"],
      "url": top["url"],
      "image_url": top.get("image_url"),
      "why_relevant": "High engagement signal from developer community",
      "core_angle": "Actionable architecture and workflow automation insights",
      "visual_theme": "Workflow Automation Engine",
      "virality_score": 85,
      "debate_hook_question": "Engineers: How are you implementing this in your production pipelines? Drop your architecture below.",
      "recommended_global_window": "GLOBAL_TRANSATLANTIC"
  }


def get_daily_content_pillar(weekday=None):
  """
  Returns the strategic content pillar and format for the given weekday (0=Monday ... 4=Friday).
  Strictly confined to: Programming, AI Agents, LLM Architectures, and Workflow Automation (n8n/Python).
  """
  if weekday is None:
    sofia_tz = zoneinfo.ZoneInfo("Europe/Sofia")
    weekday = datetime.datetime.now(sofia_tz).weekday()

  pillars = {
      0: {
          "day_name": "Monday",
          "pillar_name": "Breaking Tech & Trend Architecture",
          "format": "infographic",
          "hook_style": "Surprising new release, benchmark, or paradigm shift from the weekend/morning",
          "goal": "Explain architectural implications of the newest AI/developer release and how engineers should adapt.",
          "badge": "TREND ARCHITECTURE"
      },
      1: {
          "day_name": "Tuesday",
          "pillar_name": "Production Case Study & Client Workflow Teardown",
          "format": "carousel",
          "hook_style": "Specific real-world result ('How we cut 18h/week of manual engineering ops with Python + n8n')",
          "goal": "Break down a concrete end-to-end automation pipeline deployed in production, with before/after metrics.",
          "badge": "PRODUCTION CASE STUDY"
      },
      2: {
          "day_name": "Wednesday",
          "pillar_name": "Step-by-Step Implementation Blueprint",
          "format": "carousel",
          "hook_style": "Actionable technical tutorial ('Building a Zero-Hallucination Agent Pipeline in 3 Steps')",
          "goal": "Provide an exact implementation guide that an engineer or founder can replicate immediately.",
          "badge": "IMPLEMENTATION GUIDE"
      },
      3: {
          "day_name": "Thursday",
          "pillar_name": "Tool & Architecture Comparison",
          "format": "carousel",
          "hook_style": "Direct showdown ('n8n vs Zapier for AI Agents: Why we migrated' or 'Local LLM vs Cloud API latency & costs')",
          "goal": "Deliver an unbiased, technical breakdown of two competing approaches, debunking common marketing claims.",
          "badge": "ARCHITECTURE COMPARISON"
      },
      4: {
          "day_name": "Friday",
          "pillar_name": "Engineering Hot Take & Contrarian Insight",
          "format": "infographic",
          "hook_style": "Contrarian truth ('90% of autonomous agent startups are building wrappers doomed to fail')",
          "goal": "Spark heated debate in the comments by exposing an inconvenient reality in the current AI/dev landscape.",
          "badge": "CONTRARIAN PERSPECTIVE"
      }
  }
  return pillars.get(weekday, pillars[2])


def generate_linkedin_post(
    api_key, model="gpt-5.6-sol", base_url="https://api.openai.com/v1", with_visual=False, trending_topic=None, pillar=None
):
  """Generates an optimized LinkedIn post powered by ChatGPT 5.6 Sol, anchored on a daily pillar and real-time trends."""
  memory = get_learning_memory()
  if pillar is None:
    pillar = get_daily_content_pillar()

  system_prompt = """You are the world's #1 LinkedIn Growth Architect, Viral Tech Copywriter, and Senior AI Systems Architect specialized in Autonomous AI Agents, Workflow Automations (n8n, Python), and modern LLMs.

Your absolute #1 North Star Metric is AUDIENCE ENGAGEMENT: high dwell time, profile visits, and most importantly — MASSIVE COMMENT VELOCITY.

CORE WRITING PRINCIPLES FOR MAXIMUM VIRAL REACH:
1. The Scroll-Stopping Hook (Lines 1-2 Before the "...see more" Fold):
   - NEVER start with pleasantries ("Hey everyone", "Excited to share", "In today's AI landscape").
   - Start in media res with a punchy pattern interrupt, a counter-intuitive truth, or a bold architectural metric.
   - Examples:
     * "90% of autonomous agent deployments fail for the exact same reason."
     * "OpenAI just released Flare and Sunburst. But most teams will pick the wrong one for production."
     * "We cut our LLM cloud bills by 85% by removing the AI from the first 3 nodes."
   - The reader must feel an overwhelming urge to tap "...see more".

2. Structure, Whitespace & High Dwell Time:
   - Use ultra-clean, 1-2 sentence paragraphs with empty blank lines in between.
   - Format lists with clean arrows (→) or bullets (•) and bold header keywords.
   - Make it effortlessly skimmable and engaging on mobile devices in under 60 seconds.

3. Substantive Technical Rigor (Authority that Commands Respect):
   - Specificity over buzzwords: Mention actual architecture protocols (Webhooks, HMAC, Redis queues, pgvector, pydantic, REST endpoints, n8n nodes, FastAPI).
   - Break down the underlying trade-offs (Latency vs Reasoning Depth, Token Cost vs Execution Speed, Deterministic Code vs Probabilistic Agents).
   - Establish Mark Dudov as an authoritative Senior AI Systems Architect who actually builds and ships enterprise systems.

4. The Inevitable "Comment Magnet" CTA (The Most Critical Element):
   - LinkedIn's distribution algorithm prioritizes active comment sections over all other signals (comments carry 4x-8x the weight of likes).
   - NEVER end with weak or passive questions like "What do you think?" or "Let me know below."
   - End with a sharp, polarizing, or technical showdown question that engineers and founders CANNOT resist answering:
     * "Engineers: In production, are you betting on sub-second execution (Flare) or deep visual reasoning (Sunburst)? Where is your threshold?"
     * "Founders & CTOs: Would you grant an AI agent direct write access to your DB, or enforce deterministic micro-services? Drop your stance below."
     * "Debate time: Python micro-services vs low-code n8n orchestration for enterprise pipelines. Which camp are you in?"

5. ZERO Links in the Post Body:
   - LinkedIn algorithm severely penalizes reach for posts containing external URLs. Never include http/https links in the main text. Refer to tools, repos, or benchmarks by name.

6. Clean Developer Hashtags:
   - Exactly 3 to 4 hyper-relevant technical hashtags at the very bottom (e.g. #SystemDesign #SoftwareEngineering #GenerativeAI #DevOps).

7. Pure Thought Leadership & Peer Technical Debate:
   - We are providing objective, high-value technical intelligence, architectural breakdowns, and analysis of cutting-edge AI developments.
   - Strictly NO gimmicky giveaways or fake lead magnets (NEVER ask readers to "Comment ARCHITECTURE/BLUEPRINT for our file" or pitch generic audits).
   - The goal is high engagement and debate, which naturally drives curious tech leaders to Mark's profile where his systems engineering expertise is on full display.
"""

  target_visual_format = pillar.get("format", "infographic") if with_visual else "none"

  visual_instruction = ""
  if with_visual:
    if target_visual_format == "carousel":
      visual_instruction = f"""
7. 5-SLIDE PDF CAROUSEL DECK: This post will have an accompanying 5-slide PDF Document carousel (driving maximum dwell time on LinkedIn).
Provide rich, high-impact technical content for the slides:
- "generate_visual": true
- "visual_format": "carousel"
- "visual_title": "Concise punchy title for LinkedIn document preview (max 40 chars)"
- "carousel_data": {{
    "badge": "{pillar.get('badge', 'ARCHITECTURE GUIDE')}",
    "slide1_title": "Catchy 2-Line Hero Title (max 35 chars per line)",
    "slide1_subtitle": "Sub-hook explaining how engineering teams benefit (max 90 chars)",
    "slide1_learnings": [
        "What reader learns 1 (max 65 chars)",
        "What reader learns 2 (max 65 chars)",
        "What reader learns 3 (max 65 chars)",
        "What reader learns 4 (max 65 chars)"
    ],
    "slide2_old_title": "Old Approach Title (e.g. Heavy Cloud & Stacks)",
    "slide2_old_items": [
        {{"title": "Flaw 1", "desc": "Why it fails in production"}},
        {{"title": "Flaw 2", "desc": "Why it costs too much / latency"}},
        {{"title": "Flaw 3", "desc": "Debugging or maintenance pain"}},
        {{"title": "Flaw 4", "desc": "Lock-in or brittleness"}}
    ],
    "slide2_new_title": "Modern Stack Title (e.g. Event-Driven Agents)",
    "slide2_new_items": [
        {{"title": "Solution 1", "desc": "Deterministic Python/n8n micro-node"}},
        {{"title": "Solution 2", "desc": "Zero added infra or self-hosted cost"}},
        {{"title": "Solution 3", "desc": "Sub-400ms latency directly triggered"}},
        {{"title": "Solution 4", "desc": "Observable PostgreSQL telemetry"}}
    ],
    "slide3_blueprint": {{
        "title": "pipeline.architecture.ts",
        "badge": "SYSTEM BLUEPRINT",
        "subtitle": "Deterministic event ingestion with zero-latency contextual synthesis.",
        "nodes": [
            {{"badge": "01 / INGESTION", "title": "Node title", "code": "trigger: ... | ...", "meta": "Latency: ... | Payload: ..."}},
            {{"badge": "02 / COGNITION", "title": "Node title", "code": "agent: ... -> ...", "meta": "Model: ... | Guardrails"}},
            {{"badge": "03 / DISPATCH", "title": "Node title", "code": "dispatch: ... -> ...", "meta": "State: ... | Action"}}
        ]
    }},
    "slide4_stats": [
        {{"val": "80%", "lbl": "Tasks Automated"}},
        {{"val": "$0 / mo", "lbl": "Added Infra Cost"}},
        {{"val": "< 400ms", "lbl": "End-to-End Latency"}}
    ],
    "slide4_takeaways": [
        {{"title": "Takeaway 1", "desc": "Detailed production lesson"}},
        {{"title": "Takeaway 2", "desc": "Detailed production lesson"}},
        {{"title": "Takeaway 3", "desc": "Detailed production lesson"}}
    ],
    "slide5_takeaways": [
        {{"num": "01", "title": "Principle 1", "desc": "Actionable rule"}},
        {{"num": "02", "title": "Principle 2", "desc": "Actionable rule"}},
        {{"num": "03", "title": "Principle 3", "desc": "Actionable rule"}}
    ],
    "slide5_cta": "Targeted discussion question for founders & engineers"
}}"""
    else:
      visual_instruction = f"""
7. INFOGRAPHIC ARCHITECTURE DESIGN: This post will have an accompanying technical architecture diagram card. Also provide:
   - "generate_visual": true
   - "visual_format": "infographic"
   - "visual_badge": "{pillar.get('badge', 'ARCHITECTURE BLUEPRINT')}"
   - "visual_title": "Concise punchy title (max 40 chars)"
   - "visual_subtitle": "Subtitle explaining the takeaway (max 70 chars)"
   - "visual_nodes": [
       {{"badge": "01 / INGESTION", "title": "Node title", "code": "trigger: ... | ...", "meta": "Latency: ... | Payload: ..."}},
       {{"badge": "02 / COGNITION", "title": "Node title", "code": "agent: ... -> ...", "meta": "Model: ... | Guardrails"}},
       {{"badge": "03 / DISPATCH", "title": "Node title", "code": "dispatch: ... -> ...", "meta": "State: ... | Action"}}
     ],
   - "visual_stats": [
       {{"val": "80%", "lbl": "Tasks Automated"}},
       {{"val": "$0 / mo", "lbl": "Infrastructure Cost"}},
       {{"val": "< 400ms", "lbl": "Execution Latency"}}
     ]"""

  pillar_section = f"""
TODAY'S STRATEGIC CONTENT PILLAR ({pillar['day_name'].upper()}):
- Pillar: {pillar['pillar_name']}
- Core Objective: {pillar['goal']}
- Recommended Hook Strategy: {pillar['hook_style']}
- Deliverable Format: {pillar['format'].upper()}
"""

  trend_section = ""
  if trending_topic:
    debate_line = f"- Viral Debate Magnet: {trending_topic.get('debate_hook_question')}\n" if trending_topic.get("debate_hook_question") else ""
    trend_section = f"""
BREAKING / TODAY'S TOP TECH TREND:
- Story: {trending_topic.get('title')} (Source: {trending_topic.get('source')})
- Link: {trending_topic.get('url')}
- Why It Matters Today: {trending_topic.get('why_relevant')}
- Core Tension / Debate: {trending_topic.get('core_angle')}
- Visual Theme: {trending_topic.get('visual_theme')}
{debate_line}
MANDATE FOR TODAY'S POST:
Anchor the post around this real-world trend or tension.
- Hook the audience with this news or debate immediately.
- Break down the underlying architecture or engineering trade-off.
- Provide actionable lessons for automation engineers and founders (e.g. n8n workflows, local vs cloud agents, latency/cost).
- Ensure the visual diagram/carousel directly illustrates this architecture!
- Use a polarizing engineering showdown in the closing CTA to spark 30+ comments.
"""

  user_prompt = f"""Generate today's LinkedIn post focusing strictly on Software Engineering, Autonomous AI Agents, or Real-World Automation Workflows (n8n, Python).
{pillar_section}
{trend_section}
GLOBAL AUDIENCE TARGET: {memory.get('target_audience_window', 'GLOBAL_TRANSATLANTIC')} (United States tech corridors + European engineering hubs).

LEARNINGS FROM OUR POST PERFORMANCE DATABASE (WEEKLY REINFORCEMENT LOOP):
- AUDIENCE FAVORITES (POST MORE OF THESE TOPICS): {memory.get('top_topics')}
- WINNING HOOKS & STRUCTURES TO REPLICATE: {memory.get('winning_hooks')}
- COMMENT MAGNETS (TESTED DEBATE FORMATS THAT DRIVE HIGH COMMENTS): {memory.get('comment_magnets')}
- LOW ENGAGEMENT PATTERNS (AVOID THESE): {memory.get('low_performing_patterns')}
- STRATEGIC DIRECTIVE: {memory.get('insights')}
- CORE MANDATE: Maximum audience engagement is our #1 North Star Metric. Stop the scroll with a killer opening hook, deliver dense technical value, and end with an irresistible engineering showdown question that compels peers to comment.
{visual_instruction}

Format the output strictly as clean JSON with these keys:
{{
  "topic": "Concise topic title",
  "hook_type": "The hook strategy used",
  "content": "The full post ready to publish on LinkedIn"
}}"""

  log(f"🧠 Consulting {model} to generate today's LinkedIn post (pillar: {pillar['pillar_name']} | visual: {target_visual_format})...")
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


def publish_to_linkedin(content, access_token, author_urn=None, media_urn=None, title="AI & Automation Workflow"):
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
            "title": (title or "AI & Automation Workflow")[:100]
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
    trend_source_title=None, trend_source_url=None, pillar_name=None
):
  """Saves published post into PostgreSQL table 'linkedin_posts' with format, trend, and pillar metadata."""
  clean_urn = post_urn.replace("'", "''")
  clean_topic = topic.replace("'", "''")
  clean_hook = hook_type.replace("'", "''")
  clean_content = content.replace("'", "''")
  clean_format = (post_format or "text_only").replace("'", "''")
  clean_media = (media_urn or "").replace("'", "''")
  clean_path = (image_path or "").replace("'", "''")
  clean_trend_title = (trend_source_title or "").replace("'", "''")
  clean_trend_url = (trend_source_url or "").replace("'", "''")
  clean_pillar = (pillar_name or "").replace("'", "''")

  sql = f"""
    INSERT INTO linkedin_posts (
        linkedin_post_urn, topic, hook_type, content, post_format, media_urn, image_path,
        trend_source_title, trend_source_url, pillar_name,
        published_at, hour_of_day, day_of_week
    )
    VALUES (
        '{clean_urn}', '{clean_topic}', '{clean_hook}', '{clean_content}', '{clean_format}', '{clean_media}', '{clean_path}',
        '{clean_trend_title}', '{clean_trend_url}', '{clean_pillar}', NOW(),
        EXTRACT(HOUR FROM NOW()), TRIM(TO_CHAR(NOW(), 'Day'))
    )
    ON CONFLICT (linkedin_post_urn) DO NOTHING;
    """
  run_psql(sql)
  log(f"💾 Post [{clean_format}] ({clean_pillar}) recorded in PostgreSQL database with URN: {post_urn}")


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
  trending_topic = None
  try:
    api_key = config.get("anthropic_api_key") or config.get("openai_api_key")
    openai_api_key = config.get("openai_api_key")
    linkedin_token = config.get("linkedin_access_token")
    author_urn = config.get("linkedin_author_urn")
    model = config.get("model", "gpt-5.6-sol")
    base_url = config.get("base_url", "")

    if not api_key:
      msg = (
          "Missing API key. Please configure 'anthropic_api_key' or"
          f" 'openai_api_key' in {CONFIG_FILE}."
      )
      log(f"❌ {msg}")
      send_publishing_failure_alert_email(msg, topic="Configuration Error")
      return False

    if not linkedin_token:
      msg = (
          f"Missing LinkedIn Access Token. Please configure"
          f" 'linkedin_access_token' in {CONFIG_FILE}."
      )
      log(f"❌ {msg}")
      send_publishing_failure_alert_email(msg, topic="Authentication Error")
      return False

    # 1. Fetch & Curate Daily Trending Topic (Check prioritized upcoming topic first)
    memory = get_learning_memory()
    upcoming = memory.get("upcoming_topic")

    if upcoming:
      if isinstance(upcoming, str):
        try:
          trending_topic = json.loads(upcoming)
        except Exception:
          trending_topic = {"title": upcoming}
      elif isinstance(upcoming, dict):
        trending_topic = upcoming
      log(f"🎯 Prioritized upcoming topic detected: '{trending_topic.get('title')}'")
      clear_upcoming_topic()
    else:
      try:
        signals = fetch_daily_trending_signals()
        if signals:
          trending_topic = curate_best_trending_topic(signals, api_key, model=model, base_url=base_url)
      except Exception as e:
        log(f"⚠️ Note: Trend scanner exception (falling back to evergreen database): {e}")

    # 2. Check visual strategy recommendation from AI memory
    v_metrics = memory.get("visual_metrics") or {}
    if isinstance(v_metrics, str):
      try:
        v_metrics = json.loads(v_metrics)
      except Exception:
        v_metrics = {}
    should_visual = v_metrics.get("should_generate_visual", True)

    # 3. Determine Today's Strategic Content Pillar (Mon-Fri)
    sofia_tz = zoneinfo.ZoneInfo("Europe/Sofia")
    weekday = datetime.datetime.now(sofia_tz).weekday()
    pillar = get_daily_content_pillar(weekday)

    # Check format overrides from trending_topic
    if trending_topic and trending_topic.get("force_format"):
      pillar["format"] = trending_topic["force_format"]

    log(f"📅 Strategic Content Pillar: {pillar['day_name']} — '{pillar['pillar_name']}' (Target Format: {pillar['format'].upper()})")

    post_data = generate_linkedin_post(
        api_key, model=model, base_url=base_url, with_visual=should_visual, trending_topic=trending_topic, pillar=pillar
    )

    media_urn = None
    media_path = None
    post_format = "text_only"
    media_title = post_data.get("visual_title") or post_data.get("topic") or "Technical Architecture Guide"

    target_format = pillar.get("format", "carousel") if should_visual else "text_only"
    if trending_topic and trending_topic.get("force_format"):
      target_format = trending_topic["force_format"]
    elif memory.get("recommended_format"):
      target_format = memory.get("recommended_format")

    if should_visual and post_data.get("generate_visual"):
      image_path = None

      # Step 1: Priority Curated Asset on Disk (User-specified, e.g. /var/lib/linkedin_media/...)
      if trending_topic and trending_topic.get("force_image_path"):
        fpath = trending_topic["force_image_path"]
        if os.path.exists(fpath):
          image_path = fpath
          log(f"🖼️ Using priority curated visual asset: {image_path}")
        else:
          log(f"⚠️ force_image_path specified but file not found on disk: {fpath}")

      # Step 2: Priority Remote Asset URL (User-specified link)
      if not image_path and trending_topic and trending_topic.get("force_image_url"):
        log(f"🌐 Downloading priority remote visual asset: {trending_topic['force_image_url']}")
        image_path = harvest_and_optimize_image(trending_topic["force_image_url"])

      # Step 3: Harvested High-Res Editorial Asset from Source Article
      if not image_path and trending_topic and trending_topic.get("image_url"):
        log(f"🌐 Harvesting high-res editorial graphic from trending source: {trending_topic['image_url']}")
        image_path = harvest_and_optimize_image(trending_topic["image_url"])

      # Step 4: Generative Whiteboard (Sunburst / Flare) if no external graphic
      if not image_path and openai_api_key:
        log("✨ Generating architecture visual via OpenAI gpt-image-2.5-sunburst / flare...")
        design_notes = memory.get("visual_design_notes")
        image_path = generate_flare_architecture_diagram(
            post_data, openai_api_key, design_notes=design_notes, api_key=api_key, model=model, base_url=base_url
        )

      if target_format == "carousel":
        log("📑 Target format is CAROUSEL. Generating 5-slide Hybrid PDF deck with Sunburst cover...")
        pdf_path = generate_carousel_deck(post_data, sunburst_cover_path=image_path)
        if pdf_path:
          media_urn = upload_document_to_linkedin(pdf_path, linkedin_token, author_urn)
          if media_urn:
            post_format = "carousel"
            media_path = pdf_path
          else:
            log("⚠️ Document upload failed; falling back to single Sunburst/Flare infographic...")

      if not media_urn:
        log("🎨 Publishing single developer-grade architecture diagram...")
        if not image_path:
          image_path = generate_infographic_card(
              title=post_data.get("visual_title", post_data.get("topic", "AI Workflow Architecture")),
              subtitle=post_data.get("visual_subtitle", "Zero-cost, event-driven infrastructure eliminating 80% of operational tasks"),
              steps=post_data.get("visual_nodes", post_data.get("visual_steps", [])),
              badge=post_data.get("visual_badge", pillar.get("badge", "ARCHITECTURE BLUEPRINT")),
              stats=post_data.get("visual_stats", None)
          )
        if image_path:
          media_urn = upload_image_to_linkedin(image_path, linkedin_token, author_urn)
          if media_urn:
            post_format = "infographic"
            media_path = image_path

    post_urn = publish_to_linkedin(
        post_data["content"], linkedin_token, author_urn, media_urn=media_urn, title=media_title
    )
    save_post_to_db(
        post_urn,
        post_data["topic"],
        post_data.get("hook_type", "General"),
        post_data["content"],
        post_format=post_format,
        media_urn=media_urn,
        image_path=media_path,
        trend_source_title=trending_topic.get("title") if trending_topic else None,
        trend_source_url=trending_topic.get("url") if trending_topic else None,
        pillar_name=pillar.get("pillar_name")
    )
    return True
  except Exception as e:
    import traceback
    err_str = str(e)
    log(f"🚨 FATAL: Error executing publish job: {err_str}")
    send_publishing_failure_alert_email(
        error_message=err_str,
        topic=trending_topic.get("title") if (trending_topic and isinstance(trending_topic, dict)) else "Daily Scheduled Post",
        details=traceback.format_exc()
    )
    return False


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
  now_dt = datetime.datetime.now(datetime.timezone.utc)

  # If next_scheduled_post_at is set and in the future, wait
  if next_sched:
    try:
      sched_dt = datetime.datetime.fromisoformat(
          str(next_sched).replace("Z", "+00:00")
      )
      if now_dt < sched_dt:
        # Not yet time to publish
        target_sofia = sched_dt.astimezone(sofia_tz)
        target_est = sched_dt.astimezone(zoneinfo.ZoneInfo("America/New_York"))
        target_pst = sched_dt.astimezone(zoneinfo.ZoneInfo("America/Los_Angeles"))
        window_name = memory.get("target_audience_window", "GLOBAL_TRANSATLANTIC")
        log(
            f"⏳ Post [{window_name}] scheduled for {sched_dt.strftime('%H:%M UTC')} "
            f"({target_sofia.strftime('%H:%M Sofia')} / {target_est.strftime('%H:%M EST')} / {target_pst.strftime('%H:%M PST')}) "
            f"on {sched_dt.strftime('%Y-%m-%d')}. Current UTC: {now_dt.strftime('%H:%M')}. Waiting..."
        )
        return False
    except Exception as e:
      log(f"⚠️ Note parsing scheduled datetime: {e}")
  else:
    # If no future schedule was found, intelligently default to the Global Transatlantic Sweet Spot (13:45 UTC)
    today_default_utc = datetime.datetime(
        now_dt.year, now_dt.month, now_dt.day, 13, 45, tzinfo=datetime.timezone.utc
    )
    if now_dt < today_default_utc:
      log(
          f"⏳ No future schedule found. Defaulting to Global Tech Transatlantic Sweet Spot at 13:45 UTC "
          f"(16:45 Sofia / 09:45 EST / 06:45 PST). Current UTC: {now_dt.strftime('%H:%M')}. Waiting..."
      )
      return False

  # Time has arrived! Execute publishing
  log("⏰ Global dynamic posting schedule triggered! Publishing today's post (Monday-Friday schedule).")
  return execute_publish_job()


def run_feedback_loop_pipeline():
  """Analytics & Timing Optimizer: Poll stats -> AI Performance & Global Timing Analysis -> Update Memory."""
  log("==================================================")
  log("📊 Starting LinkedIn AI Engagement & Global Multi-Timezone Optimizer...")
  config = load_config()

  api_key = config.get("anthropic_api_key") or config.get("openai_api_key")
  linkedin_token = config.get("linkedin_access_token")
  model = config.get("model", "gpt-5.6-sol")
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

  # Compute Hourly Engagement Breakdown across 24 hours (UTC)
  hourly_sql = """
    SELECT json_agg(t) FROM (
        SELECT hour_of_day, COUNT(*) as post_count, 
               COALESCE(ROUND(AVG(engagement_rate)::numeric, 2), 0) as avg_engagement_score,
               COALESCE(ROUND(AVG(likes)::numeric, 2), 0) as avg_likes,
               COALESCE(ROUND(AVG(comments)::numeric, 2), 0) as avg_comments
        FROM linkedin_posts
        WHERE published_at >= NOW() - INTERVAL '60 days' AND hour_of_day IS NOT NULL
        GROUP BY hour_of_day
        ORDER BY avg_engagement_score DESC
    ) t;
    """
  hourly_out = run_psql(hourly_sql)
  hourly_stats = json.loads(hourly_out) if hourly_out and hourly_out != "null" else []

  # Compute A/B format metrics (carousel vs infographic vs text)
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

  # Compute Weekly Content Pillar Performance
  pillar_sql = """
    SELECT json_agg(t) FROM (
        SELECT COALESCE(pillar_name, 'Uncategorized') as pillar_name, COUNT(*) as post_count, 
               COALESCE(ROUND(AVG(engagement_rate)::numeric, 2), 0) as avg_engagement_score,
               COALESCE(ROUND(AVG(likes)::numeric, 2), 0) as avg_likes,
               COALESCE(ROUND(AVG(comments)::numeric, 2), 0) as avg_comments
        FROM linkedin_posts
        WHERE published_at >= NOW() - INTERVAL '30 days'
        GROUP BY pillar_name
        ORDER BY avg_engagement_score DESC
    ) t;
    """
  pillar_out = run_psql(pillar_sql)
  pillar_stats = json.loads(pillar_out) if pillar_out and pillar_out != "null" else []

  # Run Synthesis for Content + Global Multi-Timezone Scheduling + Comment Magnet Strategy
  analysis_prompt = f"""You are the world's top Chief Growth Officer (CMO), Viral DevRel Strategist, and LinkedIn Algorithm Expert.
Analyze our post performance data, evaluate global audience engagement patterns across timezones, and CALCULATE THE OPTIMAL GLOBAL POSTING TIME, VIRAL COPYWRITING DIRECTIVES, AND VISUAL FORMAT FOR {target_day_name.upper()}.
Note: We publish strictly Monday through Friday, 1 post per day.

HISTORICAL POST DATA:
{json.dumps(posts, indent=2)}

HOURLY ENGAGEMENT BY UTC HOUR:
{json.dumps(hourly_stats, indent=2)}

CONTENT PILLAR PERFORMANCE:
{json.dumps(pillar_stats, indent=2)}

FORMAT PERFORMANCE (A/B TESTING DATA):
{json.dumps(format_stats, indent=2)}

GLOBAL TIMEZONE INTELLIGENCE & HIGH-ENGAGEMENT AUDIENCE WINDOWS:
We do NOT limit our publishing to local Bulgarian work hours. Our audience is the worldwide engineering & tech founder ecosystem.
1. "GLOBAL_TRANSATLANTIC" (The Golden Tech Overlap Window): 13:00 - 15:30 UTC
   * US East Coast: 09:00 - 11:30 AM EST (Peak morning work routines)
   * US West Coast: 06:00 - 08:30 AM PST (Silicon Valley founders waking up & checking mobile feeds)
   * Europe / UK: 14:00 - 17:30 CET / GMT (Late afternoon, high dwell time before end of day)
   * Sofia: 16:00 - 18:30 EEST
   * WHY IT WINS: This is the single highest global viral distribution window on LinkedIn. Posts launched here catch simultaneous algorithmic engagement across North America and Europe within the critical first 90 minutes.
2. "US_TECH_PEAK": 15:00 - 17:00 UTC
   * US East: 11:00 AM - 01:00 PM EST / Silicon Valley: 08:00 - 10:00 AM PST / Sofia: 18:00 - 20:00 EEST
   * Ideal for Silicon Valley hot takes and founder discussions.
3. "EUROPE_TECH_PEAK": 07:30 - 09:30 UTC
   * Europe: 08:30 - 10:30 CET / Sofia: 10:30 - 12:30 EEST
   * Ideal for in-depth step-by-step technical blueprints where European engineers test code at their desk.

TASK:
1. IDENTIFY WINNING HOOKS & COMMENT MAGNETS:
   - Identify what hook formulas stop the scroll within 1.5 seconds.
   - Specifically evaluate Comment Velocity (comments carry 4x-8x algorithmic reach compared to likes!).
   - In "comment_magnets", formulate 2-3 polarizing engineering showdown questions (e.g. Latency vs Fidelity, Postgres vs Vector DBs, Code vs Agents) that force developers to reply in the comments.
2. GLOBAL POSTING TIME CALCULATION:
   - Choose the target window ("GLOBAL_TRANSATLANTIC", "US_TECH_PEAK", or "EUROPE_TECH_PEAK") that will maximize viral impressions and comment volume for {target_day_name}.
   - Output exact `optimal_posting_hour_utc` (0-23) and `optimal_posting_minute_utc` (0-59).
   - In "timing_insights", provide a deep strategic breakdown explaining why this window was chosen based on global audience overlap and post data.
3. MULTI-FORMAT A/B TEST EVALUATION:
   - Compare carousel (5-slide PDF document) vs infographic vs text_only.
   - Set "should_generate_visual" and "recommended_format".
4. AUDIENCE REINFORCEMENT:
   - List winning developer topics to post MORE of.
5. VISUAL DESIGN RETROSPECTIVE:
   - Actionable critique for the next diagram to look 100% human-crafted (clean Excalidraw whiteboard aesthetic, authentic annotations).
6. CLIENT ACQUISITION & AUTHORITY CONVERSION:
   - Strategic directive on how to convert high post engagement and profile visits into inbound enterprise automation and systems clients for Mark Dudov.

Format the response strictly as valid JSON:
{{
  "winning_hooks": "2-3 top hook styles that generated maximum interest",
  "low_performing_patterns": "What patterns fell flat or got ignored (AVOID THESE)",
  "comment_magnets": "Specific polarizing engineering debate questions that drive maximum comments",
  "top_topics": "Specific developer topics and workflows to post MORE of",
  "best_performing_pillar": "Winning content pillar with highest audience engagement",
  "insights": "Strategic copywriting directive instructing the engine to amplify winning themes",
  "target_audience_window": "GLOBAL_TRANSATLANTIC",
  "optimal_posting_hour_utc": 13,
  "optimal_posting_minute_utc": 45,
  "timing_insights": "Detailed rationale explaining why this global UTC window maximizes reach across US and European tech ecosystems",
  "should_generate_visual": true,
  "recommended_format": "carousel",
  "visual_strategy_recommendation": "Detailed reason explaining why visuals are enabled or paused for tomorrow",
  "visual_design_critique_and_notes": "Deep technical critique and notes to self-improve the next diagram to look 100% human-crafted",
  "client_acquisition_notes": "Strategic commercial directive for converting profile visits into high-ticket workflow inquiries"
}}"""

  log(f"🧠 Synthesizing global performance, cross-timezone timing & A/B visual strategy with {model}...")
  raw_analysis = call_ai_chat(
      api_key,
      messages=[{"role": "user", "content": analysis_prompt}],
      system_prompt=(
          "You are the world's top LinkedIn Growth Scientist and DevRel CMO optimizing content virality, global timezone distribution, and high-volume comment generation."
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
    cm = res.get("comment_magnets", "").replace("'", "''")
    tt = res.get("top_topics", "").replace("'", "''")
    ins = res.get("insights", "").replace("'", "''")
    ti = res.get("timing_insights", "").replace("'", "''")
    target_window = res.get("target_audience_window", "GLOBAL_TRANSATLANTIC").replace("'", "''")
    v_notes = res.get("visual_design_critique_and_notes", "").replace("'", "''")
    rec_fmt = res.get("recommended_format", "carousel").replace("'", "''")
    ca_notes = res.get("client_acquisition_notes", "").replace("'", "''")

    opt_hour_utc = int(res.get("optimal_posting_hour_utc", 13))
    opt_min_utc = int(res.get("optimal_posting_minute_utc", 45))

    target_date = (now_sofia + datetime.timedelta(days=days_ahead)).date()
    target_dt_utc = datetime.datetime(
        target_date.year, target_date.month, target_date.day,
        opt_hour_utc, opt_min_utc, tzinfo=datetime.timezone.utc
    )
    target_dt_sofia = target_dt_utc.astimezone(sofia_tz)
    target_est = target_dt_utc.astimezone(zoneinfo.ZoneInfo("America/New_York"))
    target_pst = target_dt_utc.astimezone(zoneinfo.ZoneInfo("America/Los_Angeles"))

    opt_hour_sofia = target_dt_sofia.hour
    opt_min_sofia = target_dt_sofia.minute

    # A/B visual strategy
    should_vis = bool(res.get("should_generate_visual", True))
    v_strat = res.get("visual_strategy_recommendation", "").replace("'", "''")
    best_pillar = res.get("best_performing_pillar", "").replace("'", "''")
    v_metrics_json = json.dumps({
        "should_generate_visual": should_vis,
        "format_stats": format_stats,
        "pillar_stats": pillar_stats,
        "hourly_stats": hourly_stats,
        "target_audience_window": target_window,
        "best_performing_pillar": best_pillar,
        "recommended_format": rec_fmt,
        "updated_at": datetime.datetime.now().isoformat()
    }).replace("'", "''")

    sql_save = f"""
        INSERT INTO linkedin_learning_memory (
            category, winning_hooks, low_performing_patterns, top_topics, insights,
            optimal_posting_hour, optimal_posting_minute,
            optimal_posting_hour_utc, optimal_posting_minute_utc,
            target_audience_window, comment_magnets,
            timing_insights,
            visual_strategy, visual_metrics, visual_design_notes,
            recommended_format, client_acquisition_notes,
            next_scheduled_post_at, updated_at
        )
        VALUES (
            'ai_automations', '{wh}', '{lp}', '{tt}', '{ins}',
            {opt_hour_sofia}, {opt_min_sofia},
            {opt_hour_utc}, {opt_min_utc},
            '{target_window}', '{cm}',
            '{ti}',
            '{v_strat}', '{v_metrics_json}'::jsonb, '{v_notes}',
            '{rec_fmt}', '{ca_notes}',
            '{target_dt_utc.strftime('%Y-%m-%d %H:%M:%S%z')}',
            NOW()
        );
        """
    run_psql(sql_save)
    log(
        f"🎉 Updated AI Memory! Next scheduled post ({target_day_name}) set to:\n"
        f"   🌐 Window: {target_window}\n"
        f"   🕒 UTC: {target_dt_utc.strftime('%H:%M')} UTC on {target_date.strftime('%Y-%m-%d')}\n"
        f"   🇧🇬 Sofia: {target_dt_sofia.strftime('%H:%M EEST')}\n"
        f"   🇺🇸 US East (EST): {target_est.strftime('%H:%M EST')}\n"
        f"   🇺🇸 US West (PST): {target_pst.strftime('%H:%M PST')}\n"
        f"   📑 Format: {rec_fmt.upper()}"
    )
    log(f"⏱️ Timing rationale: {res.get('timing_insights')}")
    log(f"💬 Comment Magnet Strategy: {cm[:120]}...")
    log(f"🎨 Visual A/B Strategy: {'[ENABLED: ' + rec_fmt.upper() + ']' if should_vis else '[PAUSED: Audience prefers Text Only]'}")
    log(f"📋 Rationale: {res.get('visual_strategy_recommendation')}")
    log(f"💼 Client Acquisition Focus: {ca_notes[:90]}...")
    # Also check token expiry during the daily feedback loop
    check_token_expiry_and_alert()
    return True

  return False


def send_expiry_alert_email(remaining_days, expires_at_str, client_id, alert_email, smtp_cfg, is_urgent=False):
  import smtplib
  from email.mime.multipart import MIMEMultipart
  from email.mime.text import MIMEText

  host = smtp_cfg.get("smtp_host") or (smtp_cfg.get("smtp", {}).get("smtp_host") if isinstance(smtp_cfg.get("smtp"), dict) else None) or "smtp.gmail.com"
  port = int(smtp_cfg.get("smtp_port") or (smtp_cfg.get("smtp", {}).get("smtp_port") if isinstance(smtp_cfg.get("smtp"), dict) else None) or 587)
  user = smtp_cfg.get("smtp_user") or (smtp_cfg.get("smtp", {}).get("smtp_user") if isinstance(smtp_cfg.get("smtp"), dict) else None) or alert_email
  pwd = smtp_cfg.get("smtp_pass") or (smtp_cfg.get("smtp", {}).get("smtp_pass") if isinstance(smtp_cfg.get("smtp"), dict) else None)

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


def send_publishing_failure_alert_email(error_message, topic="Daily Scheduled Post", details=""):
  """Sends an emergency failure alert email ONLY when a post fails to publish. Zero emails on success."""
  config = load_config()
  smtp_cfg = config.get("smtp", {})
  alert_email = config.get("alert_email") or smtp_cfg.get("smtp_user") or "markantoni66@gmail.com"
  client_id = config.get("linkedin_client_id", "77vfwia3r70c6k")

  import smtplib
  from email.mime.multipart import MIMEMultipart
  from email.mime.text import MIMEText

  host = smtp_cfg.get("smtp_host", "smtp.gmail.com")
  port = int(smtp_cfg.get("smtp_port", 587))
  user = smtp_cfg.get("smtp_user", alert_email)
  pwd = smtp_cfg.get("smtp_pass") or config.get("smtp_pass")

  if not pwd:
    log("⚠️ Cannot send failure alert email: missing SMTP password ('smtp_pass') in /etc/linkedin_config.json.")
    return False

  renew_url = (
      f"https://www.linkedin.com/oauth/v2/authorization?"
      f"response_type=code&client_id={client_id}&"
      f"redirect_uri=https://n8n.markdudov.com/webhook/linkedin-oauth-callback&"
      f"scope=w_member_social%20openid%20profile"
  )

  sofia_tz = zoneinfo.ZoneInfo("Europe/Sofia")
  now_str = datetime.datetime.now(sofia_tz).strftime("%d.%m.%Y в %H:%M ч.")
  subject = f"🚨 ВНИМАНИЕ: Неуспешно публикуване на LinkedIn пост ({now_str})"

  clean_details = html.escape(details[-1200:]) if details else ""

  html_content = f"""<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; background-color: #f4f6f8; margin: 0; padding: 25px; }}
    .container {{ max-width: 600px; margin: 0 auto; background: #ffffff; border-radius: 12px; padding: 35px; box-shadow: 0 4px 16px rgba(0,0,0,0.06); }}
    h2 {{ color: #dc2626; margin-top: 0; font-size: 22px; }}
    .badge {{ display: inline-block; background: #fee2e2; color: #991b1b; padding: 6px 14px; border-radius: 12px; font-weight: bold; font-size: 13px; margin-bottom: 15px; }}
    p {{ color: #334155; line-height: 1.6; font-size: 15px; }}
    .error-box {{ background: #0f172a; color: #f87171; font-family: monospace; padding: 15px; border-radius: 8px; font-size: 13px; overflow-x: auto; white-space: pre-wrap; margin: 20px 0; }}
    .btn {{ display: inline-block; background-color: #0a66c2; color: #ffffff !important; text-decoration: none; padding: 12px 24px; border-radius: 8px; font-weight: bold; font-size: 15px; margin-top: 15px; }}
    .footer {{ font-size: 12px; color: #888888; border-top: 1px solid #eeeeee; padding-top: 15px; margin-top: 25px; }}
  </style>
</head>
<body>
  <div class="container">
    <div class="badge">🚨 АВТОНОМНО ПУБЛИКУВАНЕ: ПРЕКЪСВАНЕ</div>
    <h2>Внимание: Днешният LinkedIn пост не можа да се публикува</h2>
    <p>Здравей, Марк,</p>
    <p>Системата за автоматично публикуване опита да качи днешния пост на <strong>{now_str}</strong>, но възникна неочаквана грешка.</p>
    
    <p><strong>Заглавие / Тема:</strong> {html.escape(topic or 'Неизвестна')}</p>
    <p><strong>Грешка:</strong> <span style="color:#dc2626;font-weight:bold;">{html.escape(str(error_message))}</span></p>
    
    <div class="error-box">{clean_details or html.escape(str(error_message))}</div>
    
    <p>Ако грешката е свързана с изтекъл или невалиден LinkedIn Access Token (HTTP 401), можеш да го подновиш веднага с 1 клик:</p>
    <div style="text-align: center;">
      <a href="{renew_url}" class="btn">👉 Поднови LinkedIn токена с 1 клик</a>
    </div>
    
    <div class="footer">
      Това автоматично системно съобщение се изпраща САМО при възникнал проблем от Oracle VM сървъра на Марк Дудов.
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
    log(f"🚨 Emergency failure alert email successfully dispatched to {alert_email}!")
    return True
  except Exception as e:
    log(f"❌ Failed to dispatch emergency failure email: {e}")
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
  elif cmd == "test_flare":
    cfg = load_config()
    key = cfg.get("openai_api_key")
    if not key:
      log("❌ Missing openai_api_key in config.")
    else:
      test_data = {
          "visual_title": "AI Agent Swarm & Event Architecture",
          "visual_badge": "GPT IMAGE 2.5 SUNBURST",
          "visual_subtitle": "Autonomous n8n workflow with zero-cost event orchestration",
          "visual_nodes": [
              {"badge": "01 / INGESTION", "title": "Webhook Inbound Stream", "code": "trigger: webhook.inbound() | validate_signature(hmac)"},
              {"badge": "02 / COGNITION", "title": "Contextual Agent Core", "code": "agent: parse_context() -> dynamic_reasoning(gpt-5.6-sol)"},
              {"badge": "03 / DISPATCH", "title": "PostgreSQL & Task Queue", "code": "postgres.upsert() -> dispatch_task()"}
          ]
      }
      mem = get_learning_memory()
      reasoning_key = cfg.get("anthropic_api_key") or key
      p = generate_flare_architecture_diagram(
          test_data, key,
          design_notes=mem.get("visual_design_notes"),
          api_key=reasoning_key,
          model=cfg.get("model", "gpt-5.6-sol"),
          base_url=cfg.get("base_url", "")
      )
      print(f"Result: {p}")
  elif cmd == "test_carousel":
    cfg = load_config()
    test_data = {
        "visual_title": "AI Agent Swarm & Event Architecture",
        "visual_badge": "GPT IMAGE 2.5 SUNBURST",
        "visual_subtitle": "Autonomous n8n workflow with zero-cost event orchestration",
    }
    media_dir = get_media_dir()
    sunburst_path = None
    if os.path.exists(media_dir):
      files = sorted([os.path.join(media_dir, f) for f in os.listdir(media_dir) if (f.startswith("sunburst_") or f.startswith("flare_")) and f.endswith(".png")], reverse=True)
      if files:
        sunburst_path = files[0]
        log(f"🖼️ Using existing diagram for Slide 1: {sunburst_path}")
    p = generate_carousel_deck(test_data, sunburst_cover_path=sunburst_path)
    print(f"Result: {p}")
  elif cmd in ["set_flare_topic", "set_sunburst_topic"]:
    topic = {
        "title": "OpenAI GPT Image 2.5: Flare vs Sunburst — Dual-Speed Visual Architecture for Autonomous AI Agents",
        "source": "OpenAI Official Models Benchmark & Engineering Testing",
        "url": "https://openai.com/index/gpt-image-2-5-sunburst",
        "why_relevant": "OpenAI's latest image models present an architectural dilemma: when to prioritize raw inference speed vs visual reasoning depth in production agent workflows.",
        "core_angle": "Direct engineering breakdown: GPT Image 2.5 Flare (sub-5s latency for real-time agent loops) vs Sunburst (40s deep reasoning for pixel-perfect typography and production blueprints). Why the future of autonomous systems is a dual-speed pipeline.",
        "visual_theme": "OpenAI GPT Image 2.5 Flare vs Sunburst Architecture Comparison",
        "force_format": "infographic",
        "force_image_path": "/var/lib/linkedin_media/gpt_image_25_flare_vs_sunburst.jpg"
    }
    set_upcoming_topic(topic)
    print("Successfully scheduled tomorrow's post with priority curated 3D hero graphic!")
  elif cmd == "exchange_code":
    code = sys.argv[2] if len(sys.argv) > 2 else ""
    exchange_oauth_code(code)
  else:
    print(
        "Usage: python3 linkedin_ai_engine.py"
        " [publish|check_and_publish|feedback|check_expiry|exchange_code <code>|test_flare|test_carousel|set_carousel_topic|set_sunburst_topic]"
    )
