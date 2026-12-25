import os, json
from pathlib import Path
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from sqlmodel import SQLModel, Session, create_engine
from pydantic import BaseModel
from .models import Project
from .engine import calculate
from .drawing import analyze
from .excel import build_excel

load_dotenv()
db=os.getenv("DATABASE_URL","sqlite:///./qs_takeoff.db")
engine=create_engine(db,connect_args={"check_same_thread":False} if db.startswith("sqlite") else {})
SQLModel.metadata.create_all(engine)
app=FastAPI(title="QS Drawing Takeoff API",version="1.0")
Path("uploads").mkdir(exist_ok=True)
app.mount("/static",StaticFiles(directory="app/static"),name="static")
class ProjectIn(BaseModel):
    name:str; client:str=""; location:str=""; floors:int=0
@app.get("/",response_class=HTMLResponse)
def home(): return Path("app/static/index.html").read_text()
@app.get("/api/health")
def health(): return {"status":"ok"}
@app.post("/api/projects")
def create_project(x:ProjectIn):
    if x.floors not in range(4): raise HTTPException(400,"Floors above ground must be 0–3")
    with Session(engine) as s:
        p=Project(**x.model_dump()); s.add(p); s.commit(); s.refresh(p); return p
@app.get("/api/projects")
def projects():
    with Session(engine) as s: return s.query(Project).all()
@app.get("/api/projects/{pid}")
def get_project(pid:int):
    with Session(engine) as s:
        p=s.get(Project,pid)
        if not p: raise HTTPException(404,"Project not found")
        return p
@app.post("/api/projects/{pid}/drawings")
async def upload(pid:int,category:str=Form(...),file:UploadFile=File(...)):
    with Session(engine) as s:
        p=s.get(Project,pid)
        if not p: raise HTTPException(404,"Project not found")
        ext=Path(file.filename or "").suffix.lower()
        if ext not in [".pdf",".png",".jpg",".jpeg",".dxf"]: raise HTTPException(400,"Supported: PDF, PNG, JPG, DXF")
        raw=await file.read()
        if len(raw)>25*1024*1024: raise HTTPException(413,"File limit is 25 MB")
        dest=Path("uploads")/f"p{pid}_{category}_{Path(file.filename).name}"
        dest.write_bytes(raw)
        result=analyze(dest,category)
        drawings=p.drawings or []
        drawings.append({"filename":file.filename,"category":category,"stored_as":str(dest),
                         "analysis":result})
        p.drawings=drawings; s.add(p); s.commit()
        return result
@app.post("/api/projects/{pid}/takeoff")
def takeoff(pid:int,data:dict):
    result=calculate(data)
    with Session(engine) as s:
        p=s.get(Project,pid)
        if not p: raise HTTPException(404,"Project not found")
        p.takeoff_input=data; p.results=result; s.add(p); s.commit()
    return result
@app.get("/api/projects/{pid}/excel")
def excel(pid:int):
    with Session(engine) as s:
        p=s.get(Project,pid)
        if not p: raise HTTPException(404,"Project not found")
        if not p.results: raise HTTPException(400,"Calculate takeoff first")
        bio=build_excel(p,p.results)
    return StreamingResponse(bio,media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition":f'attachment; filename="QS_Project_{pid}_Quantity_Report.xlsx"'})
