"""Local-only HTTP workspace. The browser calls a typed API; no external LLM."""
from __future__ import annotations
import os, sqlite3
from pathlib import Path
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from .store import Store, Conflict, Missing

HERE=Path(__file__).resolve().parent
def default_home():
    return Path(os.environ.get('CI_WORKBENCH_HOME') or Path.home()/'.automotive-ci-workbench')

def create_app(store=None,test=False):
    s=store if store is not None else Store(default_home())
    app=FastAPI(title='Local competitive intelligence workspace', docs_url=None, redoc_url=None, openapi_url=None)
    @app.middleware('http')
    async def local_only(request:Request,call_next):
        # Host/Origin checks plus a non-simple header prevent ordinary cross-origin
        # browser writes. This is not authentication or a general network security boundary.
        host=request.headers.get('host','')
        allowed={'127.0.0.1','localhost'}|({'testserver'} if test else set())
        if host.split(':',1)[0] not in allowed:
            return JSONResponse({'detail':'Local host required'},status_code=403)
        if request.method not in ('GET','HEAD','OPTIONS'):
            origin=request.headers.get('origin')
            if (origin is not None and origin!='http://'+host) or request.headers.get('x-workbench-client')!='local-ui':
                return JSONResponse({'detail':'Cross-origin or unexpected write blocked'},status_code=403)
        response=await call_next(request)
        response.headers['Cache-Control']='no-store'
        response.headers['X-Content-Type-Options']='nosniff'
        response.headers['X-Frame-Options']='DENY'
        response.headers['Content-Security-Policy']="default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        return response

    @app.exception_handler(Conflict)
    async def conflict(_r,exc):return JSONResponse({'detail':str(exc)},status_code=409)
    @app.exception_handler(Missing)
    async def missing(_r,exc):return JSONResponse({'detail':str(exc)},status_code=404)
    @app.exception_handler(ValueError)
    async def invalid(_r,exc):return JSONResponse({'detail':str(exc)},status_code=400)
    @app.exception_handler(sqlite3.Error)
    async def sqlite_error(_r,exc):return JSONResponse({'detail':'Database operation failed; check storage or backup before retrying'},status_code=503)
    @app.exception_handler(OSError)
    async def disk_error(_r,exc):return JSONResponse({'detail':'Local file operation failed; check disk permissions and storage'},status_code=503)
    def epoch(r):return r.headers.get('x-workspace-epoch','')
    @app.get('/')
    def index():return FileResponse(HERE/'static'/'index.html')
    app.mount('/static',StaticFiles(directory=HERE/'static'),name='static')
    @app.get('/api/info')
    def info():return s.info()
    @app.get('/api/tasks')
    def tasks(deleted:bool=False):return s.list_tasks(deleted)
    @app.post('/api/tasks')
    def create(data:dict,request:Request):return s.create_task(data,epoch(request))
    @app.get('/api/tasks/{tid}')
    def get(tid:str):return s.task(tid)
    @app.put('/api/tasks/{tid}')
    def edit(tid:str,data:dict,request:Request):return s.update_task(tid,data,data.get('revision'),epoch(request))
    @app.post('/api/tasks/{tid}/recycle')
    def recycle(tid:str,data:dict,request:Request):
        if not isinstance(data.get('deleted'),bool):raise ValueError('deleted must be boolean')
        return s.recycle(tid,data['deleted'],data.get('revision'),epoch(request))
    @app.get('/api/tasks/{tid}/history')
    def history(tid:str):return s.history(tid)
    @app.get('/api/tasks/{tid}/activity')
    def activity(tid:str):return s.activity(tid)
    @app.post('/api/tasks/{tid}/history/{version}/restore')
    def restore_version(tid:str,version:int,data:dict,request:Request):
        return s.restore_version(tid,version,data.get('revision'),epoch(request))
    @app.get('/api/sources')
    def library():return s.library()
    @app.post('/api/sources')
    def add_source(data:dict,request:Request):return {'id':s.add_source(data,epoch(request))}
    @app.get('/api/tasks/{tid}/sources')
    def links(tid:str):return s.links(tid)
    @app.post('/api/tasks/{tid}/sources')
    def attach(tid:str,data:dict,request:Request):return s.attach(tid,data.get('source_id'),epoch(request))
    @app.put('/api/tasks/{tid}/source')
    def review(tid:str,data:dict,request:Request):return s.review(tid,data.get('source_id'),data,data.get('revision'),epoch(request))
    @app.get('/api/tasks/{tid}/export.csv')
    def export_csv(tid:str):return Response(s.export_csv(tid),media_type='text/csv; charset=utf-8',headers={'Content-Disposition':'attachment; filename="evidence.csv"'})
    @app.get('/api/tasks/{tid}/export.md')
    def export_md(tid:str):return Response(s.export_markdown(tid),media_type='text/markdown; charset=utf-8',headers={'Content-Disposition':'attachment; filename="research.md"'})
    @app.get('/api/backups')
    def backups():return s.backups_list()
    @app.post('/api/backups')
    def backup(request:Request):
        # Bind even backup operations to current workspace state.
        with s.lock:
            with s.db() as c:s.check_epoch(c,epoch(request))
            return s.backup()
    @app.post('/api/backups/{key}/restore')
    def restore(key:str,data:dict,request:Request):return s.restore_backup(key,data.get('confirm'),epoch(request))
    return app
