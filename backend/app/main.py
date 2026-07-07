"""
FlowDoctor backend entrypoint.

Run from the `backend/` directory:
    uvicorn app.main:app --reload
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse

from app.api.routes import router as api_router

# docs_url=None disables the default /docs route so we can serve our own
# lightly-styled version below instead.
app = FastAPI(
    title="FlowDoctor API",
    description=(
        "Ingests GitHub Actions CI/CD run data and serves workflow run "
        "history, job details, and failure logs. Failure classification "
        "(flaky test / dependency issue / infra / code bug) is added in "
        "a later phase."
    ),
    version="0.1.0",
    docs_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix="/api")


@app.get("/health", tags=["System"], summary="Health check")
def health():
    return {"status": "ok"}


# Small, targeted style: just gives the title/description block at the
# top of the docs page a colored background. Everything else (endpoint
# list, schemas, etc.) stays in Swagger's normal default light theme.
_CUSTOM_SWAGGER_CSS = """
<style>
  .swagger-ui .info {
    background: linear-gradient(135deg, #1e3a5f 0%, #2c6e7f 100%);
    padding: 28px 32px;
    border-radius: 10px;
    margin: 20px 0 30px 0;
  }
  .swagger-ui .info .title {
    color: #ffffff;
  }
  .swagger-ui .info .title small {
    background: rgba(255, 255, 255, 0.15);
  }
  .swagger-ui .info .description,
  .swagger-ui .info p,
  .swagger-ui .info li {
    color: #dce8ee;
  }
  .swagger-ui .info a {
    color: #9fd4e8;
  }
  .swagger-ui .info .link {
    color: #9fd4e8;
  }
  .swagger-ui .wrapper {
    max-width: 1100px;
    margin: 0 auto;
    padding-left: 20px;
    padding-right: 20px;
  }
</style>
"""


@app.get("/docs", include_in_schema=False)
async def custom_swagger_ui_html():
    response = get_swagger_ui_html(
        openapi_url=app.openapi_url,
        title=f"{app.title} - Docs",
    )
    html = response.body.decode("utf-8")
    html = html.replace("</head>", _CUSTOM_SWAGGER_CSS + "</head>")
    return HTMLResponse(content=html)