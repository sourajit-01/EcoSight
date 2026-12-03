"""FastAPI service for catalog search and authenticated raster jobs."""
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import date
import logging
import os
from pathlib import Path
import re
import shutil
from threading import Lock
from time import monotonic
from typing import Annotated

from fastapi import Cookie, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest
import requests
from shapely.geometry import Polygon, box

from backend import store
from backend.analysis import analyze
from geospatial.catalog import SENTINEL, scene_metadata, search
from ml.preprocessing.raster import make_grid

log=logging.getLogger(__name__)
COOKIE="ecosight_session"
MODEL=Path(os.getenv("ECOSIGHT_CHECKPOINT","artifacts/unet.pt"))
SECURE=os.getenv("ECOSIGHT_SECURE_COOKIE","0")=="1"
POOL=ThreadPoolExecutor(max_workers=2,thread_name_prefix="ecosight")
LIMITS=defaultdict(deque)
LIMIT_LOCK=Lock()
JOBS=Counter("ecosight_analysis_jobs","Analysis jobs by final state",["state"])


@asynccontextmanager
async def lifespan(app):
    store.initialize()
    if not os.getenv("ECOSIGHT_REDIS_URL"):
        with store.connection() as db:
            db.execute("UPDATE jobs SET state='failed',message='The service restarted. Submit the analysis again.' "
                       "WHERE state IN ('queued','running')")
    yield


app=FastAPI(title="EcoSight API",version="0.1.0",lifespan=lifespan)


@app.middleware("http")
async def restrict_origin(request,call_next):
    if request.method not in ("GET","HEAD","OPTIONS") and request.headers.get("sec-fetch-site")=="cross-site":
        return Response(status_code=403)
    response=await call_next(request)
    response.headers["X-Content-Type-Options"]="nosniff"
    if request.url.path.startswith(("/api/jobs", "/api/account")):
        response.headers["Cache-Control"]="private, no-store"
    return response


def limit(request,category,count):
    now=monotonic()
    client=request.client.host if request.client else "local"
    with LIMIT_LOCK:
        if len(LIMITS)>=4096:
            for key in [key for key,events in LIMITS.items() if not events or events[-1]<now-60]:
                LIMITS.pop(key,None)
        key=(client,category) if len(LIMITS)<4096 or (client,category) in LIMITS else ("overflow",category)
        current=LIMITS[key]
        while current and current[0]<now-60:
            current.popleft()
        if len(current)>=count:
            raise HTTPException(429,"Too many requests. Try again in a minute.")
        current.append(now)


class Login(BaseModel):
    email:str=Field(max_length=254)
    password:str=Field(max_length=128)


class Search(BaseModel):
    bounds:tuple[float,float,float,float]
    start:date
    end:date
    cloud:int=Field(default=35,ge=0,le=100)
    collection:str=SENTINEL


class Analysis(BaseModel):
    bounds:tuple[float,float,float,float]
    resolution:int=Field(default=35,ge=10,le=240)
    collection:str=SENTINEL
    id:str=Field(pattern=r"^[A-Za-z0-9_-]{1,180}$")
    compare_id:str|None=Field(default=None,pattern=r"^[A-Za-z0-9_-]{1,180}$")
    points:list[tuple[float,float]]=Field(default_factory=list,max_length=100)


def current_user(ecosight_session:Annotated[str|None,Cookie()]=None):
    row=store.read_session(ecosight_session)
    if not row:
        raise HTTPException(401,"Sign in to use this workspace")
    return row


def authenticate(form,request,response,register):
    limit(request,"auth",7)
    try:
        user=store.account(form.email,form.password,register)
    except ValueError as error:
        raise HTTPException(400,str(error)) from error
    if not user:
        raise HTTPException(401,"Email or password is incorrect")
    token,email=user
    response.set_cookie(COOKIE,token,max_age=store.SESSION_TTL,httponly=True,secure=SECURE,samesite="strict")
    return {"email":email}


@app.get("/api/health")
def health():
    return {"status":"ok","modelReady":MODEL.is_file()}


@app.get("/api/metrics",include_in_schema=False)
def metrics():
    return Response(generate_latest(),media_type=CONTENT_TYPE_LATEST)


@app.post("/api/register",status_code=201)
def register(form:Login,request:Request,response:Response):
    return authenticate(form,request,response,True)


@app.post("/api/login")
def login(form:Login,request:Request,response:Response):
    return authenticate(form,request,response,False)


@app.get("/api/account")
def account(user=Depends(current_user)):
    return {"email":user["email"]}


@app.post("/api/logout")
def logout(response:Response,ecosight_session:Annotated[str|None,Cookie()]=None):
    store.revoke(ecosight_session)
    response.delete_cookie(COOKIE,httponly=True,secure=SECURE,samesite="strict")
    return {"signedOut":True}


@app.post("/api/catalog/search")
def catalog(form:Search,request:Request):
    limit(request,"catalog",24)
    if not 0<=(form.end-form.start).days<=370:
        raise HTTPException(400,"Search a range of 370 days or fewer")
    try:
        features=search(form.bounds,form.start.isoformat(),form.end.isoformat(),form.cloud,form.collection)
    except ValueError as error:
        raise HTTPException(400,str(error)) from error
    except requests.RequestException as error:
        raise HTTPException(502,"The imagery catalog did not respond") from error
    return [scene_metadata(feature) for feature in features]


def process_job(job,payload):
    store.update_job(job,"running")
    output=store.RUNTIME/"jobs"/job
    try:
        result=analyze(payload,output,MODEL)
        result["base"]=f"/api/jobs/{job}/assets"
        if result.get("previous"):
            result["previous"]["base"]=result["base"]
        store.update_job(job,"done",result=result)
        JOBS.labels("done").inc()
    except Exception as error:
        log.warning("Analysis %s failed with %s",job,type(error).__name__)
        shutil.rmtree(output,ignore_errors=True)
        message=str(error) if isinstance(error,ValueError) else "Analysis failed while reading or processing the selected scene."
        store.update_job(job,"failed",message=message)
        JOBS.labels("failed").inc()


@app.post("/api/jobs",status_code=202)
def enqueue(form:Analysis,user=Depends(current_user)):
    from geospatial.catalog import COLLECTIONS
    try:
        if form.collection not in COLLECTIONS:
            raise ValueError("Unsupported collection")
        if form.id==form.compare_id:
            raise ValueError("Choose two distinct acquisitions for comparison")
        make_grid(form.bounds,form.resolution)
        if form.points:
            polygon=Polygon(form.points)
            if not polygon.is_valid or not box(*form.bounds).covers(polygon):
                raise ValueError("Draw a valid polygon within the requested bounds")
    except (ValueError,TypeError) as error:
        raise HTTPException(400,str(error)) from error
    try:
        job=store.create_job(user["id"])
    except ValueError as error:
        raise HTTPException(429,str(error)) from error
    try:
        if os.getenv("ECOSIGHT_REDIS_URL"):
            from backend.worker import celery_app
            celery_app.send_task("ecosight.process",args=[job,form.model_dump(mode="json")])
        else:
            POOL.submit(process_job,job,form.model_dump(mode="json"))
    except Exception as error:
        store.update_job(job,"failed",message="The job queue is unavailable.")
        raise HTTPException(503,"The job queue is unavailable") from error
    return {"id":job,"state":"queued"}


@app.get("/api/jobs/{job}")
def job_status(job:str,user=Depends(current_user)):
    row=store.get_job(job,user["id"])
    if not row:
        raise HTTPException(404,"Analysis not found")
    return row


@app.get("/api/jobs")
def previous_jobs(user=Depends(current_user)):
    return store.list_jobs(user["id"])


@app.delete("/api/jobs/{job}")
def remove_job(job:str,user=Depends(current_user)):
    if not re.fullmatch(r"[a-f0-9]{32}",job) or not store.delete_job(job,user["id"]):
        raise HTTPException(404,"Finished analysis not found")
    shutil.rmtree(store.RUNTIME/"jobs"/job,ignore_errors=True)
    return {"deleted":True}


@app.get("/api/jobs/{job}/assets/{filename}")
def asset(job:str,filename:str,user=Depends(current_user)):
    row=store.get_job(job,user["id"])
    if not row or row["state"]!="done" or not re.fullmatch(r"[A-Za-z0-9-]+\.(webp|tif|geojson)",filename):
        raise HTTPException(404,"Asset not found")
    result=store.RUNTIME/"jobs"/job/filename
    if not result.is_file():
        raise HTTPException(404,"Asset not found")
    return FileResponse(result)
