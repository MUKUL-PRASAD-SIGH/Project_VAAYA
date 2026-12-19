param(
    [string]$Region = "ap-south-1",
    [string]$AllowedFrontendOrigin = "http://localhost:5173",
    [string]$CoreStackName = "vaaya-community-reports",
    [string]$IngestionStackName = "vaaya-ingestion-pipeline"
)

$ErrorActionPreference = "Stop"

Write-Host "Checking AWS CLI identity..." -ForegroundColor Cyan
aws sts get-caller-identity | Out-Null

Write-Host "Deploying core VAAYA stack ($CoreStackName)..." -ForegroundColor Cyan
aws cloudformation deploy `
    --template-file infra/aws/community-reports.yaml `
    --stack-name $CoreStackName `
    --capabilities CAPABILITY_IAM `
    --region $Region `
    --parameter-overrides AllowedFrontendOrigin=$AllowedFrontendOrigin

Write-Host "Deploying operational-status ingestion stack ($IngestionStackName)..." -ForegroundColor Cyan
aws cloudformation deploy `
    --template-file infra/aws/ingestion-pipeline.yaml `
    --stack-name $IngestionStackName `
    --capabilities CAPABILITY_IAM `
    --region $Region

Write-Host "`nCore Stack Outputs:" -ForegroundColor Green
aws cloudformation describe-stacks `
    --stack-name $CoreStackName `
    --region $Region `
    --query "Stacks[0].Outputs" `
    --output table

Write-Host "`nIngestion Stack Outputs:" -ForegroundColor Green
aws cloudformation describe-stacks `
    --stack-name $IngestionStackName `
    --region $Region `
    --query "Stacks[0].Outputs" `
    --output table

Write-Host "`nNext: copy the output values into your backend environment (see docs/aws-deployment.md)." -ForegroundColor Yellow
