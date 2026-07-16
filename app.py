from pathlib import Path
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from database import init_db
from api import router

app = FastAPI(title="豆瓣电影 Top 250 · AI 分析")

# Init DB on startup
@app.on_event("startup")
def startup():
    init_db()

# Mount API routes
app.include_router(router)

# Serve static files
static_dir = Path(__file__).parent / "static"
static_dir.mkdir(exist_ok=True)
app.mount("/", StaticFiles(directory=str(static_dir), html=True), name="static")
