from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel

API_VERSION = "0.1.0"

app = FastAPI(title="Garden Builder API", version=API_VERSION)


class Health(BaseModel):
    status: Literal["ok"]
    version: str


@app.get("/api/health")
def health() -> Health:
    return Health(status="ok", version=API_VERSION)
