"""Starts Gateway + four HTTP business services locally. Ctrl+C stops all."""
import threading, time
import uvicorn
from services.apps import transcription_app,detection_app,dictionary_app,context_app
from gateway import app as gateway_app

SERVERS=[(transcription_app,8001),(detection_app,8002),(dictionary_app,8003),(context_app,8004),(gateway_app,8000)]
def serve(application,port):
    uvicorn.run(application,host="127.0.0.1",port=port,log_level="warning")
if __name__=="__main__":
    for application,port in SERVERS:
        threading.Thread(target=serve,args=(application,port),daemon=True).start()
    print("Demo started: http://127.0.0.1:8000/docs (Ctrl+C to stop)")
    try:
        while True: time.sleep(1)
    except KeyboardInterrupt: print("Stopping demo...")
