param(
    [Parameter(Mandatory = $true)]
    [string]$FrontendOrigin,
    [string]$Region = "ap-south-1",
    [string]$OperatorSecretsArn = "",
    [string]$CommunityStackName = "vaaya-community-reports",
    [string]$ApiStackName = "vaaya-api",
    [ValidateSet("disabled", "isolated-staging")]
    [string]$WriteAccessMode = "disabled",
    [string]$ExpectedHttpApiId = "",
    [string]$StagingWriteSourceIps = "",
    [string]$StagingWriteApprovedAt = "",
    [switch]$EnableStatusIngestion,
    [string]$IngestionStackName = "vaaya-ingestion-pipeline"
)

$ErrorActionPreference = "Stop"

Write-Host "1. Verifying AWS CLI & SAM CLI..." -ForegroundColor Cyan
aws sts get-caller-identity | Out-Null
sam --version | Out-Null

Write-Host "2. Packaging and checking Lambda artifact..." -ForegroundColor Cyan
python scripts/package_lambda.py
python scripts/check_release_artifact.py dist/vaaya-api.zip

$originTrimmed = $FrontendOrigin.TrimEnd("/")

Write-Host "3. Deploying $CommunityStackName ($Region)..." -ForegroundColor Cyan
aws cloudformation deploy `
    --template-file infra/aws/community-reports.yaml `
    --stack-name $CommunityStackName `
    --capabilities CAPABILITY_IAM `
    --region $Region `
    --parameter-overrides AllowedFrontendOrigin=$originTrimmed

$rawOutputs = aws cloudformation describe-stacks `
    --stack-name $CommunityStackName `
    --region $Region `
    --query "Stacks[0].Outputs" `
    --output json | ConvertFrom-Json

$out = @{}
foreach ($item in $rawOutputs) {
    $out[$item.OutputKey] = $item.OutputValue
}

$samParams = @(
    "AllowedOrigins=$originTrimmed",
    "WriteAccessMode=$WriteAccessMode",
    "ExpectedHttpApiId=$ExpectedHttpApiId",
    "StagingWriteSourceIps=$StagingWriteSourceIps",
    "StagingWriteApprovedAt=$StagingWriteApprovedAt",
    "ManageNewLogGroup=false",
    "EnableRekognitionModeration=false",
    "EnableBedrockTripExplanations=false",
    "ApiAccessPolicyArn=$($out['ApiAccessPolicyArn'])",
    "OperatorSecretsArn=$OperatorSecretsArn",
    "MediaBucketName=$($out['MediaBucketName'])",
    "ReportsTableName=$($out['ReportsTableName'])",
    "UploadSessionsTableName=$($out['UploadSessionsTableName'])",
    "SourceNotesTableName=$($out['SourceNotesTableName'])",
    "MissionsTableName=$($out['MissionsTableName'])",
    "MissionMembersTableName=$($out['MissionMembersTableName'])",
    "MissionRecordsTableName=$($out['MissionRecordsTableName'])",
    "ParticipantProfilesTableName=$($out['ParticipantProfilesTableName'])",
    "RewardLedgerTableName=$($out['RewardLedgerTableName'])",
    "RewardMonthlyCapsTableName=$($out['RewardMonthlyCapsTableName'])",
    "DemoVoucherRecordsTableName=$($out['DemoVoucherRecordsTableName'])",
    "RateLimitsTableName=$($out['RateLimitsTableName'])",
    "WeatherCacheTableName=$($out['WeatherCacheTableName'])"
)

if ($EnableStatusIngestion) {
    Write-Host "3b. Deploying $IngestionStackName ($Region)..." -ForegroundColor Cyan
    aws cloudformation deploy `
        --template-file infra/aws/ingestion-pipeline.yaml `
        --stack-name $IngestionStackName `
        --capabilities CAPABILITY_IAM `
        --region $Region

    $rawIngestionOutputs = aws cloudformation describe-stacks `
        --stack-name $IngestionStackName `
        --region $Region `
        --query "Stacks[0].Outputs" `
        --output json | ConvertFrom-Json
    $ing = @{}
    foreach ($item in $rawIngestionOutputs) {
        $ing[$item.OutputKey] = $item.OutputValue
    }

    $samParams += @(
        "EnableStatusIngestion=true",
        "RawEvidenceBucketName=$($ing['RawEvidenceBucketName'])",
        "DestinationStatusTableName=$($ing['DestinationStatusTableName'])",
        "StatusEventsTableName=$($ing['StatusEventsTableName'])",
        "AlertSubscriptionsTableName=$($ing['AlertSubscriptionsTableName'])",
        "SourceMonitorStateTableName=$($ing['SourceMonitorStateTableName'])",
        "IngestionQueueUrl=$($ing['IngestionQueueUrl'])",
        "IngestionQueueArn=$($ing['IngestionQueueArn'])",
        "StatusAlertsTopicArn=$($ing['StatusAlertsTopicArn'])",
        "IngestionAccessPolicyArn=$($ing['IngestionAccessPolicyArn'])",
        "StatusApiAccessPolicyArn=$($ing['StatusApiAccessPolicyArn'])"
    )
}

Write-Host "4. Deploying $ApiStackName via SAM (WriteAccessMode=$WriteAccessMode)..." -ForegroundColor Cyan
sam deploy `
    --template-file infra/aws/api.yaml `
    --stack-name $ApiStackName `
    --capabilities CAPABILITY_IAM `
    --region $Region `
    --resolve-s3 `
    --parameter-overrides $samParams

$apiOutputs = aws cloudformation describe-stacks `
    --stack-name $ApiStackName `
    --region $Region `
    --query "Stacks[0].Outputs" `
    --output json | ConvertFrom-Json

$apiBaseUrl = ($apiOutputs | Where-Object { $_.OutputKey -eq "ApiBaseUrl" }).OutputValue
Write-Host "`nDeployed ApiBaseUrl: $apiBaseUrl" -ForegroundColor Green

Write-Host "5. Running Phase 2 hosted smoke test..." -ForegroundColor Cyan
python scripts/smoke_api.py --base-url $apiBaseUrl --origin $originTrimmed
