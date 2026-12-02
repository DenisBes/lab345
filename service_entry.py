import os
import uvicorn
from services.apps import transcription_app, detection_app, dictionary_app, context_app
from gateway import app as gateway_app

APPS = {
    "transcription": transcription_app,
    "detection": detection_app,
    "dictionary": dictionary_app,
    "context": context_app,
    "gateway": gateway_app,
}
if __name__ == "__main__":
    name = os.getenv("SERVICE", "gateway")
    if name not in APPS:
        raise SystemExit(f"Unknown SERVICE={name}")
    uvicorn.run(APPS[name], host="0.0.0.0", port=int(os.getenv("PORT", "8000")))
