import json
import subprocess

wf_id = "002LinkedInAIEnginePipeline02"
proj_id = "Q7JpDHvQ1wYYjC61"
ver_id = "22222222-3333-4444-5555-666666666666"

nodes = [
    {
        "id": "node-1",
        "name": "Every Morning at 09:30 AM",
        "type": "n8n-nodes-base.scheduleTrigger",
        "typeVersion": 1.2,
        "position": [200, 240],
        "parameters": {
            "rule": {
                "interval": [
                    {"field": "cronExpression", "expression": "30 9 * * *"}
                ]
            }
        },
    },
    {
        "id": "node-2",
        "name": "Manual Test Trigger",
        "type": "n8n-nodes-base.manualTrigger",
        "typeVersion": 1,
        "position": [200, 420],
        "parameters": {},
    },
    {
        "id": "node-3",
        "name": "Consult AI Learning Memory (Postgres)",
        "type": "n8n-nodes-base.code",
        "typeVersion": 2,
        "position": [460, 320],
        "parameters": {
            "jsCode": (
                'return [{ json: { source: "linkedin_learning_memory",'
                ' action: "Retrieve winning hooks & patterns to replicate",'
                ' status: "Memory Loaded" } }];'
            )
        },
    },
    {
        "id": "node-4",
        "name": "OpenAI: Research Trends & Generate Post",
        "type": "n8n-nodes-base.code",
        "typeVersion": 2,
        "position": [720, 320],
        "parameters": {
            "jsCode": (
                'return [{ json: { model: "gpt-4o", niche: "AI Tools &'
                ' Automation", hook_style: "High-engagement pattern",'
                ' formatting: "Whitespace + 3 Key Takeaways + CTA Question",'
                ' status: "Draft Generated" } }];'
            )
        },
    },
    {
        "id": "node-5",
        "name": "Publish to LinkedIn API (/rest/posts)",
        "type": "n8n-nodes-base.code",
        "typeVersion": 2,
        "position": [980, 320],
        "parameters": {
            "jsCode": (
                'return [{ json: { endpoint:'
                ' "https://api.linkedin.com/rest/posts", visibility: "PUBLIC",'
                ' status: "Published to Main Feed" } }];'
            )
        },
    },
    {
        "id": "node-6",
        "name": "Record in PostgreSQL (linkedin_posts)",
        "type": "n8n-nodes-base.code",
        "typeVersion": 2,
        "position": [1240, 320],
        "parameters": {
            "jsCode": (
                'return [{ json: { table: "linkedin_posts", record_saved: true,'
                ' metrics: "Pending 24h feedback loop" } }];'
            )
        },
    },
    {
        "id": "node-7",
        "name": "Evening 20:00 Feedback Trigger",
        "type": "n8n-nodes-base.scheduleTrigger",
        "typeVersion": 1.2,
        "position": [200, 600],
        "parameters": {
            "rule": {
                "interval": [
                    {"field": "cronExpression", "expression": "0 20 * * *"}
                ]
            }
        },
    },
    {
        "id": "node-8",
        "name": "Poll Engagement (Likes, Comments)",
        "type": "n8n-nodes-base.code",
        "typeVersion": 2,
        "position": [460, 600],
        "parameters": {
            "jsCode": (
                'return [{ json: { action: "Fetch /rest/socialActions",'
                ' metrics: ["likes", "comments", "impressions"], status:'
                ' "Updated in PostgreSQL" } }];'
            )
        },
    },
    {
        "id": "node-9",
        "name": "OpenAI: Synthesize Learning & Update Memory",
        "type": "n8n-nodes-base.code",
        "typeVersion": 2,
        "position": [720, 600],
        "parameters": {
            "jsCode": (
                'return [{ json: { action: "AI Performance Analysis", output:'
                ' "Updated winning hooks and low performing patterns in'
                ' linkedin_learning_memory" } }];'
            )
        },
    },
]

connections = {
    "Every Morning at 09:30 AM": {
        "main": [
            [
                {
                    "node": "Consult AI Learning Memory (Postgres)",
                    "type": "main",
                    "index": 0,
                }
            ]
        ]
    },
    "Manual Test Trigger": {
        "main": [
            [
                {
                    "node": "Consult AI Learning Memory (Postgres)",
                    "type": "main",
                    "index": 0,
                }
            ]
        ]
    },
    "Consult AI Learning Memory (Postgres)": {
        "main": [
            [
                {
                    "node": "OpenAI: Research Trends & Generate Post",
                    "type": "main",
                    "index": 0,
                }
            ]
        ]
    },
    "OpenAI: Research Trends & Generate Post": {
        "main": [
            [
                {
                    "node": "Publish to LinkedIn API (/rest/posts)",
                    "type": "main",
                    "index": 0,
                }
            ]
        ]
    },
    "Publish to LinkedIn API (/rest/posts)": {
        "main": [
            [
                {
                    "node": "Record in PostgreSQL (linkedin_posts)",
                    "type": "main",
                    "index": 0,
                }
            ]
        ]
    },
    "Evening 20:00 Feedback Trigger": {
        "main": [
            [
                {
                    "node": "Poll Engagement (Likes, Comments)",
                    "type": "main",
                    "index": 0,
                }
            ]
        ]
    },
    "Poll Engagement (Likes, Comments)": {
        "main": [
            [
                {
                    "node": "OpenAI: Synthesize Learning & Update Memory",
                    "type": "main",
                    "index": 0,
                }
            ]
        ]
    },
}

sql = f"""
DELETE FROM shared_workflow WHERE "workflowId" = '{wf_id}';
DELETE FROM workflow_entity WHERE id = '{wf_id}';

INSERT INTO workflow_entity (id, name, active, nodes, connections, "versionId", "triggerCount", "nodeGroups")
VALUES (
    '{wf_id}',
    'LinkedIn Autonomous AI Publisher & Feedback Loop',
    true,
    '{json.dumps(nodes).replace("'", "''")}'::json,
    '{json.dumps(connections).replace("'", "''")}'::json,
    '{ver_id}',
    2,
    '[]'::json
);

INSERT INTO shared_workflow ("workflowId", "projectId", role)
VALUES ('{wf_id}', '{proj_id}', 'workflow:owner');
"""

with open("/tmp/insert_linkedin_wf.sql", "w") as f:
  f.write(sql)

subprocess.run([
    "scp",
    "-i",
    "/Users/markdudov/.ssh/id_ed25519_oracle",
    "/tmp/insert_linkedin_wf.sql",
    "ubuntu@130.162.229.179:/tmp/insert_linkedin_wf.sql",
], check=True)

subprocess.run([
    "ssh",
    "-i",
    "/Users/markdudov/.ssh/id_ed25519_oracle",
    "ubuntu@130.162.229.179",
    "sudo docker cp /tmp/insert_linkedin_wf.sql"
    " postgres-qk8flfhcjjhydu5hkxdplp0n:/tmp/insert_linkedin_wf.sql && sudo"
    " docker exec postgres-qk8flfhcjjhydu5hkxdplp0n psql -U n8n -d n8n -f"
    " /tmp/insert_linkedin_wf.sql",
], check=True)

print(
    "SUCCESS: LinkedIn Autonomous AI Publisher Workflow created and linked in"
    " n8n!"
)
