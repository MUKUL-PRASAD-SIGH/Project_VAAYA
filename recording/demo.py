"""Disposable loopback rehearsal. Run from the project root."""
import os, sys, logging, uuid, itertools, subprocess
from pathlib import Path
from unittest.mock import patch

import boto3, yaml, requests, uvicorn
from moto.server import ThreadedMotoServer
from fastapi.testclient import TestClient

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "backend"), str(root / "scripts")]
endpoint = "http://127.0.0.1:5019"
origin = "http://127.0.0.1:5180"
for key in list(os.environ):
    if key.startswith(("AWS_", "VAAYA_", "VITE_")):
        del os.environ[key]
os.environ.update(AWS_ENDPOINT_URL=endpoint, AWS_ACCESS_KEY_ID="local",
    AWS_SECRET_ACCESS_KEY="local", AWS_DEFAULT_REGION="us-east-1", AWS_REGION="us-east-1",
    AWS_EC2_METADATA_DISABLED="true", AWS_CONFIG_FILE=os.devnull, AWS_SHARED_CREDENTIALS_FILE=os.devnull,
    NO_PROXY="127.0.0.1,localhost", VAAYA_MEDIA_BUCKET="vaaya-rehearsal",
    VAAYA_ALLOWED_ORIGINS=origin, VITE_API_BASE_URL="", VITE_REHEARSAL="yes")
for role in ("reviewer", "steward", "source_curator", "demo_partner"):
    os.environ[f"VAAYA_{role.upper()}_TOKEN"] = "practice-" + role
    os.environ[f"VAAYA_{role.upper()}_ID"] = "practice-" + role

def storage():
    tables = yaml.load((root / "infra/aws/community-reports.yaml").read_text(encoding="utf8"), Loader=yaml.BaseLoader)["Resources"]
    db = boto3.client("dynamodb")
    s3 = boto3.client("s3")
    assert db.meta.endpoint_url == s3.meta.endpoint_url == endpoint
    for name, item in tables.items():
        if item["Type"] != "AWS::DynamoDB::Table":
            continue
        key = dict(CommunityReports="REPORTS", UploadSessions="UPLOADS", ParticipantProfiles="PARTICIPANTS",
                   MissionMembers="MISSION_MEMBERS", RewardLedger="REWARD_LEDGER", RewardMonthlyCaps="REWARD_MONTHLY_CAPS",
                   DemoVoucherRecords="DEMO_VOUCHER_RECORDS", MissionRecords="MISSION_RECORDS", SourceNotes="SOURCE_NOTES",
                   Missions="MISSIONS")[name[:-5]]
        os.environ[f"VAAYA_{key}_TABLE"] = name
        db.create_table(TableName=name, **{k:v for k,v in item["Properties"].items()
            if k in ("BillingMode","KeySchema","AttributeDefinitions","GlobalSecondaryIndexes")})
    s3.create_bucket(Bucket="vaaya-rehearsal")
    s3.put_bucket_cors(Bucket="vaaya-rehearsal", CORSConfiguration={"CORSRules":[
        {"AllowedOrigins":[origin],"AllowedMethods":["GET","PUT"],"AllowedHeaders":["*"]}]})

class Local:
    def __init__(self, client):
        self.client = client

    def preflight(self):
        assert self.client.options("/api/v1/reports", headers={"Origin":origin,"Access-Control-Request-Method":"GET"}).status_code == 200

    def request(self, method, route, values=None, body=None, status=200, **kwargs):
        path = route.format(**(values or {}))
        if path == "/api/v1/media/upload-url" and status == 201:
            from staging_workflow import checksum
            self.cover = (root / "frontend/src/images/goa.jpg").read_bytes()
            body = dict(body, content_type="image/jpeg", size_bytes=len(self.cover), checksum_sha256=checksum(self.cover))
        if path == "/api/v1/reports" and method == "POST":
            body = dict(body, headline="North shore field note · Demo", description="A practice observation for the beach team. Illustrative Goa cover photo.")
        response = self.client.request(method,path,json=body,**kwargs)
        assert response.status_code == status, (path,response.status_code,response.text[:240])
        result = response.json()
        if method == "POST" and status == 201:
            if path.endswith("/profile"):
                self.profile = dict(participantId=result["participant_id"],participantProfileToken=result["participant_profile_token"])
            if path.endswith("/missions"):
                self.proposal = body
        return result

def send(api, config, intent, data, prefix):
    if prefix.startswith("/community-reports/"):
        data = api.cover
    assert intent["put_url"].startswith(endpoint + "/vaaya-rehearsal" + prefix)
    response = requests.put(intent["put_url"], data=data, headers=intent["required_headers"],timeout=5,allow_redirects=False)
    assert response.status_code == 200

def main():
    from reel import render
    render()
    logging.getLogger("werkzeug").disabled = True
    server = ThreadedMotoServer(ip_address="127.0.0.1", port=5019)
    server.start()
    storage()
    from app.main import app
    import staging_workflow as workflow
    from contextlib import ExitStack
    counter = itertools.count()
    def next_id():
        return uuid.UUID(int=next(counter)+1,version=4)
    with TestClient(app) as client, ExitStack() as stack:
        for module in list(sys.modules.values()):
            if getattr(module,"__name__","").startswith("app.") and hasattr(module,"uuid4"):
                stack.enter_context(patch.object(module,"uuid4",next_id))
        api = Local(client)
        workflow.run_workflow(api, dict(mission_template_id="goa-public-space-cleanup",
            test_permission_reference="https://example.invalid/demo",test_handover_partner="Demo collection desk"),
            sender=send,delay=3,title="North shore sweep · Demo")
        proposal = dict(api.proposal,title="Baga beach circle · Demo", starts_at=(workflow.datetime.now(workflow.timezone.utc)+workflow.timedelta(hours=1)).isoformat(),
                        ends_at=(workflow.datetime.now(workflow.timezone.utc)+workflow.timedelta(hours=3)).isoformat())
        headers = {"X-VAAYA-Steward-Token":"practice-steward"}
        mid = api.request("POST","/api/v1/missions",body=proposal,headers=headers,status=201)["mission_id"]
        api.request("POST",f"/api/v1/missions/{mid}/submit",headers=headers)
        api.request("POST",f"/api/v1/review/missions/{mid}",headers={"X-VAAYA-Reviewer-Token":"practice-reviewer"},body={"decision":"approve"})
    @app.get("/api/rehearsal")
    def identity():
        return api.profile
    web = subprocess.Popen(["node","node_modules/vite/bin/vite.js","--mode","rehearsal","--host","127.0.0.1","--port","5180","--strictPort"],cwd=root/"frontend")
    try:
        uvicorn.run(app,host="127.0.0.1",port=8019,access_log=False)
    finally:
        web.terminate()
        server.stop()

if __name__ == "__main__":
    main()
