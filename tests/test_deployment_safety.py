import csv
import json

from support import OfflineTest, ROOT
import yaml


class TemplateLoader(yaml.SafeLoader):
    pass


def intrinsic(loader, tag, node):
    if isinstance(node, yaml.ScalarNode):
        value = loader.construct_scalar(node)
    elif isinstance(node, yaml.SequenceNode):
        value = loader.construct_sequence(node)
    else:
        value = loader.construct_mapping(node)
    return {tag: value}


TemplateLoader.add_multi_constructor("!", intrinsic)


class DeploymentSafetyTests(OfflineTest):
    def setUp(self):
        super().setUp()
        self.api = yaml.load((ROOT / "infra/aws/api.yaml").read_text(), Loader=TemplateLoader)
        self.community = yaml.load((ROOT / "infra/aws/community-reports.yaml").read_text(), Loader=TemplateLoader)
        self.ingestion = yaml.load((ROOT / "infra/aws/ingestion-pipeline.yaml").read_text(), Loader=TemplateLoader)

    def test_default_deployment_is_readonly_and_has_no_public_write_mode(self):
        self.assertEqual(self.api["Parameters"]["WriteAccessMode"]["Default"], "disabled")
        self.assertEqual(self.api["Parameters"]["WriteAccessMode"]["AllowedValues"], ["disabled", "isolated-staging"])
        environment = self.api["Resources"]["VaayaApiFunction"]["Properties"]["Environment"]["Variables"]
        self.assertEqual(environment["VAAYA_API_ID"], {"Ref": "ExpectedHttpApiId"})
        self.assertEqual(environment["VAAYA_WRITE_ACCESS_MODE"], {"Ref": "WriteAccessMode"})

    def test_optional_ai_policies_are_conditional_and_default_disabled(self):
        for parameter in ("EnableRekognitionModeration", "EnableBedrockTripExplanations"):
            self.assertEqual(self.api["Parameters"][parameter]["Default"], "false")
        policies = self.api["Resources"]["ApiExecutionRole"]["Properties"]["ManagedPolicyArns"]
        self.assertIn({"If": ["RekognitionModerationEnabled", {"Ref": "RekognitionAccessPolicyArn"}, {"Ref": "AWS::NoValue"}]}, policies)
        self.assertIn({"If": ["BedrockTripExplanationsEnabled", {"Ref": "BedrockAccessPolicyArn"}, {"Ref": "AWS::NoValue"}]}, policies)

    def test_private_media_preserved_and_cors_parameters_aligned(self):
        bucket = self.community["Resources"]["CommunityMediaBucket"]
        self.assertEqual(bucket["DeletionPolicy"], "Retain")
        self.assertTrue(all(bucket["Properties"]["PublicAccessBlockConfiguration"].values()))
        rules = {rule["Id"]: rule for rule in bucket["Properties"]["LifecycleConfiguration"]["Rules"]}
        self.assertEqual(rules["ExpireUnfinishedCommunityUploads"]["Prefix"], "community-reports/incoming/")
        self.assertEqual(rules["ExpireUnfinishedCommunityUploads"]["ExpirationInDays"], 1)
        self.assertEqual(rules["ExpireUnfinishedMissionEvidenceUploads"]["Prefix"], "mission-evidence/incoming/")
        self.assertEqual(rules["ExpireUnfinishedMissionEvidenceUploads"]["ExpirationInDays"], 1)
        self.assertEqual(rules["ExpireRejectedCommunityMedia"]["Prefix"], "community-reports/records/")
        self.assertEqual(rules["ExpireRejectedCommunityMedia"]["TagFilters"], [{"Key": "vaaya_moderation_status", "Value": "rejected"}])
        self.assertEqual(rules["ExpireAgedApprovedCommunityMedia"]["Prefix"], "community-reports/records/")
        self.assertEqual(rules["ExpireAgedMissionEvidence"]["Prefix"], "mission-evidence/records/")
        self.assertIn("RateLimitsTable", self.community["Resources"])
        rate_limits = self.community["Resources"]["RateLimitsTable"]["Properties"]
        self.assertEqual(rate_limits["KeySchema"], [{"AttributeName": "bucket_key", "KeyType": "HASH"}])
        self.assertEqual(rate_limits["TimeToLiveSpecification"], {"AttributeName": "expires_at", "Enabled": True})
        self.assertEqual(rate_limits["PointInTimeRecoverySpecification"], {"PointInTimeRecoveryEnabled": True})
        weather_cache = self.community["Resources"]["WeatherCacheTable"]["Properties"]
        self.assertEqual(weather_cache["KeySchema"], [{"AttributeName": "entity_key", "KeyType": "HASH"}])
        self.assertEqual(weather_cache["TimeToLiveSpecification"], {"AttributeName": "expires_at", "Enabled": True})
        self.assertEqual(weather_cache["PointInTimeRecoverySpecification"], {"PointInTimeRecoveryEnabled": True})
        community_policy = self.community["Resources"]["CommunityReportsAccessPolicy"]["Properties"]["PolicyDocument"]["Statement"]
        weather_cache_stmt = next(item for item in community_policy if item.get("Sid") == "SharedWeatherCache")
        self.assertEqual(set(weather_cache_stmt["Action"]), {"dynamodb:GetItem", "dynamodb:PutItem"})
        api_environment = self.api["Resources"]["VaayaApiFunction"]["Properties"]["Environment"]["Variables"]
        self.assertEqual(api_environment["VAAYA_RATE_LIMITS_TABLE"], {"Ref": "RateLimitsTableName"})
        self.assertEqual(api_environment["VAAYA_WEATHER_CACHE_TABLE"], {"Ref": "WeatherCacheTableName"})
        for worker_only in ("VAAYA_SOURCE_MONITOR_STATE_TABLE", "VAAYA_INGESTION_QUEUE_URL", "VAAYA_STATUS_ALERTS_TOPIC_ARN"):
            self.assertNotIn(worker_only, api_environment)
        self.assertEqual(self.api["Parameters"]["EnableStatusIngestion"]["Default"], "false")
        self.assertEqual(self.api["Resources"]["StatusPollerFunction"]["Condition"], "IngestionWorkersEnabled")
        self.assertEqual(self.api["Resources"]["StatusWorkerFunction"]["Condition"], "IngestionWorkersEnabled")
        poller_environment = self.api["Resources"]["StatusPollerFunction"]["Properties"]["Environment"]["Variables"]
        self.assertEqual(poller_environment["VAAYA_SOURCE_MONITOR_STATE_TABLE"], {"Ref": "SourceMonitorStateTableName"})
        worker_environment = self.api["Resources"]["StatusWorkerFunction"]["Properties"]["Environment"]["Variables"]
        self.assertEqual(worker_environment["VAAYA_DESTINATION_STATUS_TABLE"], {"Ref": "DestinationStatusTableName"})
        self.assertEqual(self.ingestion["Outputs"]["StatusApiAccessPolicyArn"]["Value"], {"Ref": "StatusApiAccessPolicy"})
        api_role_policies = self.api["Resources"]["ApiExecutionRole"]["Properties"]["ManagedPolicyArns"]
        self.assertIn({"If": ["StatusApiConfigured", {"Ref": "StatusApiAccessPolicyArn"}, {"Ref": "AWS::NoValue"}]}, api_role_policies)
        self.assertNotIn({"Ref": "IngestionAccessPolicyArn"}, api_role_policies)
        worker_role_policies = self.api["Resources"]["IngestionWorkerRole"]["Properties"]["ManagedPolicyArns"]
        self.assertIn({"Ref": "IngestionAccessPolicyArn"}, worker_role_policies)
        self.assertNotIn("arn:aws:iam::aws:policy/service-role/AWSLambdaSQSQueueExecutionRole", worker_role_policies)
        ingestion_policy = self.ingestion["Resources"]["IngestionPipelineAccessPolicy"]["Properties"]["PolicyDocument"]["Statement"]
        sqs_stmt = next(item for item in ingestion_policy if item.get("Sid") == "IngestionSQS")
        self.assertIn("sqs:ChangeMessageVisibility", sqs_stmt["Action"])
        status_api_policy = self.ingestion["Resources"]["StatusApiAccessPolicy"]["Properties"]["PolicyDocument"]["Statement"]
        status_actions = {action for statement in status_api_policy for action in (statement["Action"] if isinstance(statement["Action"], list) else [statement["Action"]])}
        self.assertEqual(status_actions, {"s3:GetObject", "dynamodb:GetItem", "dynamodb:Query", "dynamodb:PutItem"})
        status_read = next(item for item in status_api_policy if item.get("Sid") == "DestinationStatusRead")
        self.assertEqual(status_read["Action"], ["dynamodb:GetItem"])
        alert_stmt = next(item for item in status_api_policy if item.get("Sid") == "AlertSubscriptions")
        self.assertEqual(set(alert_stmt["Action"]), {"dynamodb:GetItem", "dynamodb:PutItem"})
        api_origin = self.api["Parameters"]["AllowedOrigins"]["Default"]
        s3_origin = self.community["Parameters"]["AllowedFrontendOrigin"]["Default"]
        self.assertEqual(api_origin, s3_origin)
        self.assertEqual(bucket["Properties"]["CorsConfiguration"]["CorsRules"][0]["AllowedOrigins"], [{"Ref": "AllowedFrontendOrigin"}])
        allow_headers = self.api["Resources"]["VaayaHttpApi"]["Properties"]["CorsConfiguration"]["AllowHeaders"]
        self.assertNotIn("*", allow_headers)
        self.assertIn("X-VAAYA-Reviewer-Token", allow_headers)

    def test_deploy_helper_wires_weather_cache_rate_limits_and_optional_ingestion(self):
        script = (ROOT / "scripts/aws-deploy-phase1.ps1").read_text(encoding="utf-8")
        self.assertIn("[switch]$EnableStatusIngestion", script)
        self.assertIn("\"RateLimitsTableName=$($out['RateLimitsTableName'])\"", script)
        self.assertIn("\"WeatherCacheTableName=$($out['WeatherCacheTableName'])\"", script)
        self.assertIn("\"EnableStatusIngestion=true\"", script)
        self.assertIn("\"StatusApiAccessPolicyArn=$($ing['StatusApiAccessPolicyArn'])\"", script)
        self.assertIn("\"IngestionAccessPolicyArn=$($ing['IngestionAccessPolicyArn'])\"", script)
        self.assertNotIn("\"StatusApiAccessPolicyArn=$($out", script)
        ingestion_block = script.index("if ($EnableStatusIngestion)")
        step_three_b = script.index('Write-Host "3b. Deploying')
        step_four = script.index('Write-Host "4. Deploying')
        self.assertLess(ingestion_block, step_three_b)
        self.assertLess(step_three_b, step_four)

    def test_log_retention_is_optin_new_group_and_retained_on_removal(self):
        self.assertEqual(self.api["Parameters"]["ManageNewLogGroup"]["Default"], "false")
        group = self.api["Resources"]["ApiLogGroup"]
        self.assertEqual(group["Condition"], "NewLogGroupEnabled")
        self.assertEqual(group["DeletionPolicy"], "Retain")
        self.assertEqual(group["UpdateReplacePolicy"], "Retain")
        self.assertEqual(group["Properties"]["LogGroupName"], {"Sub": "/vaaya/${AWS::StackName}/api"})

    def test_osm_worksheet_covers_catalog_without_claiming_verification(self):
        places = {place["id"]: place for place in json.loads((ROOT / "data/places.json").read_text())}
        with (ROOT / "docs/OSM_REVIEW_WORKSHEET.csv").open() as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), 40)
        self.assertEqual({row["vaaya_id"] for row in rows}, set(places))
        self.assertEqual(sum(row["match_status"] == "unmatched" for row in rows), 39)
        for row in rows:
            place = places[row["vaaya_id"]]
            self.assertEqual(row["candidate_osm_objects"].split(" | ") if row["candidate_osm_objects"] else [], place.get("osm_feature_ids", []))
            self.assertFalse(row["review_date"])
            self.assertFalse(row["reviewer"])
            self.assertTrue(row["geometry_extent_reviewed"].startswith("NO"))
