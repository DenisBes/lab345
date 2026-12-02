"""Four lightweight HTTP services used by the lab demo. Each service owns a separate SQLite file."""
from __future__ import annotations
import os, sqlite3, uuid
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, Field

DATA_DIR = Path(os.getenv("DATA_DIR", "data")); DATA_DIR.mkdir(parents=True, exist_ok=True)

def db(name: str):
    conn = sqlite3.connect(DATA_DIR / f"{name}.sqlite3", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init_db(name: str, sql: str):
    with db(name) as c: c.execute(sql)

# Separate stores: one database file per business service.
init_db("transcription", "CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, text TEXT, status TEXT)")
init_db("detection", "CREATE TABLE IF NOT EXISTS detections(id TEXT PRIMARY KEY, text TEXT, terms TEXT)")
init_db("dictionary", "CREATE TABLE IF NOT EXISTS entries(term TEXT PRIMARY KEY, meaning TEXT)")
init_db("context", "CREATE TABLE IF NOT EXISTS checks(id TEXT PRIMARY KEY, term TEXT, sentence TEXT, suitable INTEGER)")

class TextIn(BaseModel): text: str = Field(min_length=1, max_length=5000)
class AudioIn(BaseModel): audio_name: str = Field(min_length=1)
class DetectIn(BaseModel): text: str
class EnrichIn(BaseModel): terms: list[str]
class ContextIn(BaseModel): term: str; sentence: str

transcription_app = FastAPI(title="Transcription service")
detection_app = FastAPI(title="Slang detection service")
dictionary_app = FastAPI(title="Dictionary service")
context_app = FastAPI(title="Context check service")

async def problem_http_handler(request: Request, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code, content={"type":"about:blank", "title":"Request failed", "status":exc.status_code, "detail":str(exc.detail)})

async def problem_validation_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(status_code=422, content={"type":"about:blank", "title":"Validation failed", "status":422, "detail":"Некорректные входные данные"})

for service_app in (transcription_app, detection_app, dictionary_app, context_app):
    service_app.add_exception_handler(HTTPException, problem_http_handler)
    service_app.add_exception_handler(RequestValidationError, problem_validation_handler)

@transcription_app.post("/internal/v1/transcriptions", status_code=201)
def transcribe(body: AudioIn):
    # Lab mock: a provided sample audio name maps to a deterministic transcript.
    transcript = "That outfit is fire, no cap!" if "sample" in body.audio_name.lower() else "Audio transcription mock result."
    job_id = str(uuid.uuid4())
    with db("transcription") as c: c.execute("INSERT INTO jobs VALUES(?,?,?)", (job_id, transcript, "completed"))
    return {"jobId": job_id, "status": "completed", "text": transcript}

@transcription_app.get("/internal/v1/transcriptions/{job_id}")
def get_transcription(job_id: str):
    with db("transcription") as c: row = c.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    if not row: raise HTTPException(404, "Transcription not found")
    return dict(row)

@detection_app.post("/internal/v1/detections")
def detect(body: DetectIn):
    vocab = ["fire", "no cap", "lit", "bet", "slay", "sus", "lowkey", "highkey", "rizz", "bro"]
    low = body.text.lower()
    terms = [term for term in vocab if term in low]
    detection_id = str(uuid.uuid4())
    with db("detection") as c: c.execute("INSERT INTO detections VALUES(?,?,?)", (detection_id, body.text, ",".join(terms)))
    return {"detectionId": detection_id, "text": body.text, "terms": terms}

@detection_app.get("/internal/v1/models/active")
def active_model(): return {"model": "mock-youth-slang-v1", "status": "active"}

@dictionary_app.on_event("startup")
def seed_dictionary():
    words = {"fire":"крутой, отличный", "no cap":"честно, без преувеличения", "lit":"классный, захватывающий", "bet":"договорились", "slay":"потрясающе справиться", "sus":"подозрительный", "lowkey":"слегка, втайне", "highkey":"открыто, сильно", "rizz":"харизма при флирте", "bro":"друг, приятель"}
    with db("dictionary") as c: c.executemany("INSERT OR IGNORE INTO entries VALUES(?,?)", words.items())

@dictionary_app.get("/api/v1/entries/{term}")
def entry(term: str):
    with db("dictionary") as c: row = c.execute("SELECT * FROM entries WHERE term=?", (term.lower(),)).fetchone()
    if not row: raise HTTPException(404, "Entry not found")
    return dict(row)

@dictionary_app.post("/internal/v1/enrichments")
def enrich(body: EnrichIn):
    with db("dictionary") as c:
        result=[]
        for term in body.terms:
            row=c.execute("SELECT * FROM entries WHERE term=?", (term.lower(),)).fetchone()
            if row: result.append(dict(row))
    return {"entries": result}

@context_app.post("/api/v1/context-checks")
def context_check(body: ContextIn):
    # Deliberately simple demo heuristic, not an ML classifier.
    suitable = body.term.lower() in body.sentence.lower()
    check_id = str(uuid.uuid4())
    with db("context") as c: c.execute("INSERT INTO checks VALUES(?,?,?,?)", (check_id, body.term, body.sentence, int(suitable)))
    return {"checkId": check_id, "term": body.term, "suitable": suitable,
            "explanation": "Слово найдено в предложении." if suitable else "Слово не найдено в предложении."}
