"""Local HTTP interface for the chart service."""

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .charts import ChartUnavailable, get_chart


class TickerImageRequest(BaseModel):
    ticker: str
    img_type: str


app = FastAPI(version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def root():
    return {"Services": "Healthy", "Version": app.version}


@app.get("/ticker-image-path")
def get_ticker_image_path(request: TickerImageRequest) -> str:
    try:
        return str(get_chart(request.ticker).path)
    except ChartUnavailable as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
