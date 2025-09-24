from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from .processing.pipeline import process_image

app = FastAPI(title="Floorplan 3D Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/healthz")
def healthz():
    return {"status": "ok"}

@app.post("/api/process")
async def process(file: UploadFile = File(...)):
    content = await file.read()
    try:
        result = process_image(content)
        return result
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

