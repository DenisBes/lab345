"""API Gateway and demo saga. Clients call only this service."""
import asyncio, os, uuid
from collections import defaultdict
from typing import Optional
import httpx
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

URLS={"transcription":os.getenv("TRANSCRIPTION_URL","http://127.0.0.1:8001"),
      "detection":os.getenv("DETECTION_URL","http://127.0.0.1:8002"),
      "dictionary":os.getenv("DICTIONARY_URL","http://127.0.0.1:8003"),
      "context":os.getenv("CONTEXT_URL","http://127.0.0.1:8004")}
app=FastAPI(title="Slang analysis API Gateway", version="1.0.0")
# In-process broker mock: publish() queues events; worker records delivery.
EVENTS=[]; IDEMPOTENCY={}; ANALYSES={}; FAIL_NEXT=False

async def publish(event_type: str, payload: dict):
    event={"eventId":str(uuid.uuid4()),"type":event_type,"payload":payload}
    EVENTS.append(event)
    # async delivery simulation; separate task lets caller continue
    asyncio.create_task(_deliver(event))
async def _deliver(event):
    await asyncio.sleep(0)
    event["delivered"]=True

class AnalysisIn(BaseModel):
    text: Optional[str]=None
    audio_name: Optional[str]=None
    check_context: bool=False
    sentence: Optional[str]=None
    fail_after_detection: bool=False

@app.exception_handler(HTTPException)
async def http_error(_, exc):
    return JSONResponse(status_code=exc.status_code, content={"type":"about:blank","title":"Request failed","status":exc.status_code,"detail":str(exc.detail)})

@app.get("/health")
def health(): return {"status":"ok","service":"api-gateway"}

@app.post("/api/v1/analyses", status_code=201)
async def create_analysis(body: AnalysisIn, idempotency_key: str=Header(..., alias="Idempotency-Key")):
    global FAIL_NEXT
    if idempotency_key in IDEMPOTENCY: return IDEMPOTENCY[idempotency_key]
    if not body.text and not body.audio_name: raise HTTPException(400,"Передайте text или audio_name")
    analysis_id=str(uuid.uuid4()); completed=[]
    ANALYSES[analysis_id]={"analysisId":analysis_id,"status":"processing"}
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            text=body.text
            if body.audio_name:
                r=await client.post(URLS["transcription"]+"/internal/v1/transcriptions",json={"audio_name":body.audio_name}); r.raise_for_status()
                text=r.json()["text"]; completed.append("transcription")
            r=await client.post(URLS["detection"]+"/internal/v1/detections",json={"text":text}); r.raise_for_status()
            detection=r.json(); completed.append("detection")
            await publish("slang.detected",{"analysisId":analysis_id,"terms":detection["terms"]})
            if body.fail_after_detection:
                # Demonstration failure; compensate by removing staged analysis state.
                ANALYSES.pop(analysis_id,None)
                await publish("analysis.compensated",{"analysisId":analysis_id,"reason":"forced demo failure"})
                raise HTTPException(503,"Демонстрационный сбой после детекции; компенсация выполнена")
            r=await client.post(URLS["dictionary"]+"/internal/v1/enrichments",json={"terms":detection["terms"]}); r.raise_for_status()
            enriched=r.json()["entries"]; completed.append("dictionary")
            context=None
            if body.check_context and detection["terms"]:
                term=detection["terms"][0]
                sentence=body.sentence or text
                r=await client.post(URLS["context"]+"/api/v1/context-checks",json={"term":term,"sentence":sentence}); r.raise_for_status()
                context=r.json(); completed.append("context")
        result={"analysisId":analysis_id,"status":"completed","text":text,"detectedTerms":detection["terms"],"dictionary":enriched,"contextCheck":context,"servicesCalled":completed}
        ANALYSES[analysis_id]=result
        IDEMPOTENCY[idempotency_key]=result
        await publish("analysis.completed",{"analysisId":analysis_id,"terms":detection["terms"]})
        return result
    except HTTPException: raise
    except Exception as exc:
        ANALYSES.pop(analysis_id,None)
        await publish("analysis.compensated",{"analysisId":analysis_id,"reason":"downstream failure"})
        raise HTTPException(502,f"Ошибка взаимодействия сервисов: {type(exc).__name__}")

@app.get("/api/v1/analyses/{analysis_id}")
def get_analysis(analysis_id: str):
    if analysis_id not in ANALYSES: raise HTTPException(404,"Анализ не найден")
    return ANALYSES[analysis_id]

@app.get("/internal/demo/events")
def events(): return {"events":EVENTS}
