import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import models
from database import engine
from routers import issues, users, analytics

os.makedirs("local_uploads", exist_ok=True)
models.Base.metadata.create_all(bind=engine)

app = FastAPI(title="CivicLens API", version="1.0.0")
app.mount("/local-uploads", StaticFiles(directory="local_uploads"), name="local-uploads")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_origin_regex=r"https://.*\.(vercel|amplify)\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(users.router)
app.include_router(issues.router)
app.include_router(analytics.router)

@app.get("/")
def read_root():
    return {"status": "success", "message": "Welcome to the CivicLens API"}
