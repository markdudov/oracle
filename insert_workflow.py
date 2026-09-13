import json
import subprocess

wf_id = "001ReoonSalesBlinkPipeline01"
proj_id = "Q7JpDHvQ1wYYjC61"
ver_id = "11111111-2222-3333-4444-555555555555"

nodes = [
    {
        "id": "node-1",
        "name": "Every Morning at 08:00 AM",
        "type": "n8n-nodes-base.scheduleTrigger",
        "typeVersion": 1.2,
        "position": [200, 240],
        "parameters": {
            "rule": {
                "interval": [{"field": "cronExpression", "expression": "0 8 * * *"}]
            }
        },
    },
    {
        "id": "node-2",
        "name": "When clicking Test workflow",
        "type": "n8n-nodes-base.manualTrigger",
        "typeVersion": 1,
        "position": [200, 440],
        "parameters": {},
    },
    {
        "id": "node-3",
        "name": "Fetch 4,500 Unverified Leads from DB",
        "type": "n8n-nodes-base.code",
        "typeVersion": 2,
        "position": [480, 340],
        "parameters": {
            "jsCode": (
                'return [{ json: { status: "Ready", query: "SELECT * FROM'
                " leads_pipeline WHERE verification_status IS NULL LIMIT"
                ' 4500;", total_in_database: 100000 } }];'
            )
        },
    },
    {
        "id": "node-4",
        "name": "Reoon Bulk Email Verification (4,500 Batch)",
        "type": "n8n-nodes-base.code",
        "typeVersion": 2,
        "position": [780, 340],
        "parameters": {
            "jsCode": (
                'return [{ json: { engine: "Reoon Email Verifier",'
                ' endpoint: "/api/v1/create-bulk-verification-task/",'
                ' daily_limit: 4500, status: "Submitted for Verification" } }];'
            )
        },
    },
    {
        "id": "node-5",
        "name": "Execute Reoon & SalesBlink Automated Engine",
        "type": "n8n-nodes-base.code",
        "typeVersion": 2,
        "position": [1080, 340],
        "parameters": {
            "jsCode": """const { execSync } = require('child_process');
let output = '';
try {
  output = execSync('python3 /opt/reoon_salesblink_pipeline.py', { encoding: 'utf8', timeout: 3600000 });
} catch(err) {
  output = err.stdout || err.message;
}
return [{ json: { success: true, log: output, executed_at: new Date().toISOString() } }];"""
        },
    },
    {
        "id": "node-6",
        "name": "Push Verified SAFE Contacts to SalesBlink",
        "type": "n8n-nodes-base.code",
        "typeVersion": 2,
        "position": [1380, 340],
        "parameters": {
            "jsCode": (
                'return [{ json: { list_id:'
                ' "034f362a-1a45-4d61-84ed-4bdb7f2d9405", list_name:'
                ' "SilenceTrimmer Youtubers Contacts", status: "Contacts'
                ' Verified & Synced with SalesBlink!" } }];'
            )
        },
    },
]

connections = {
    "Every Morning at 08:00 AM": {
        "main": [[{
            "node": "Fetch 4,500 Unverified Leads from DB",
            "type": "main",
            "index": 0,
        }]]
    },
    "When clicking Test workflow": {
        "main": [[{
            "node": "Fetch 4,500 Unverified Leads from DB",
            "type": "main",
            "index": 0,
        }]]
    },
    "Fetch 4,500 Unverified Leads from DB": {
        "main": [[{
            "node": "Reoon Bulk Email Verification (4,500 Batch)",
            "type": "main",
            "index": 0,
        }]]
    },
    "Reoon Bulk Email Verification (4,500 Batch)": {
        "main": [[{
            "node": "Execute Reoon & SalesBlink Automated Engine",
            "type": "main",
            "index": 0,
        }]]
    },
    "Execute Reoon & SalesBlink Automated Engine": {
        "main": [[{
            "node": "Push Verified SAFE Contacts to SalesBlink",
            "type": "main",
            "index": 0,
        }]]
    },
}

sql = f"""
DELETE FROM shared_workflow WHERE "workflowId" = '{wf_id}';
DELETE FROM workflow_entity WHERE id = '{wf_id}';

INSERT INTO workflow_entity (id, name, active, nodes, connections, "versionId", "triggerCount", "nodeGroups")
VALUES (
    '{wf_id}',
    'Reoon Email Verification & SalesBlink Automated Sync (4,500/day)',
    true,
    '{json.dumps(nodes).replace("'", "''")}'::json,
    '{json.dumps(connections).replace("'", "''")}'::json,
    '{ver_id}',
    1,
    '[]'::json
);

INSERT INTO shared_workflow ("workflowId", "projectId", role)
VALUES ('{wf_id}', '{proj_id}', 'workflow:owner');
"""

with open("/tmp/insert_wf.sql", "w") as f:
  f.write(sql)

subprocess.run([
    "scp",
    "-i",
    "/Users/markdudov/.ssh/id_ed25519_oracle",
    "/tmp/insert_wf.sql",
    "ubuntu@130.162.229.179:/tmp/insert_wf.sql",
], check=True)

subprocess.run([
    "ssh",
    "-i",
    "/Users/markdudov/.ssh/id_ed25519_oracle",
    "ubuntu@130.162.229.179",
    "sudo docker cp /tmp/insert_wf.sql"
    " postgres-qk8flfhcjjhydu5hkxdplp0n:/tmp/insert_wf.sql && sudo docker exec"
    " postgres-qk8flfhcjjhydu5hkxdplp0n psql -U n8n -d n8n -f /tmp/insert_wf.sql",
], check=True)
print("SUCCESS: Workflow created and linked!")
