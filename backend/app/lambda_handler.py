from mangum import Mangum

from app.main import app

# AWS Lambda + API Gateway HTTP API / REST API entrypoint
handler = Mangum(app, lifespan="off")
