"""Local-only HTTP workspace. The browser calls a typed API; no external LLM."""
from __future__ import annotations
import os, sqlite3, io, zipfile
from pathlib import Path
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from .store import Store, Conflict, Missing, uid, now, text, digest
from .agent import Agent, configured
from .profiles import profile, update_profile
from .collection import Collector
from .grounding import packet,request_answer,validate_answer
from .word import word_bytes
from .excel import evidence_excel, installations_excel

HERE=Path(__file__).resolve().parent
def default_home():
    return Path(os.environ.get('CI_WORKBENCH_HOME') or Path.home()/'.automotive-ci-workbench')

def create_app(store=None,test=False,collector=None):
    s=store if store is not None else Store(default_home())
    agent=Agent(s); collection=collector or Collector(s)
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
    def info():return {**s.info(),'model_planner_configured':configured()}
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
    @app.get('/api/source-stage/history')
    def history_stage(source_id:str):return s.stage_history(source_id)
    @app.put('/api/source-stage')
    def update_stage(data:dict,request:Request):return s.update_stage(data.get('source_id'),data.get('stage'),data.get('reason'),data.get('quote'),data.get('revision'),epoch(request))
    @app.post('/api/source-stage/undo')
    def undo_stage(data:dict,request:Request):return s.undo_stage(data.get('source_id'),data.get('revision'),epoch(request))
    @app.put('/api/source-relationship')
    def relationship(data:dict,request:Request):return s.set_relationship(data.get('source_id'),data,epoch(request))
    @app.get('/api/installations')
    def installations():return s.installations()
    @app.post('/api/installations')
    def add_installation(data:dict,request:Request):return s.add_installation(data,epoch(request))
    @app.post('/api/installations/compare')
    def compare_installations(data:dict,request:Request):return s.compare_installations(data.get('ids'))
    def excel_response(data,name):
        return Response(data,media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',headers={'Content-Disposition':f'attachment; filename="{name}.xlsx"'})
    @app.get('/api/sources/export.xlsx')
    def export_library_excel():return excel_response(evidence_excel(s),'evidence')
    @app.get('/api/installations/export.xlsx')
    def export_installations_excel():return excel_response(installations_excel(s),'installations')
    @app.get('/api/tasks/{tid}/export.xlsx')
    def export_task_excel(tid:str):return excel_response(evidence_excel(s,tid),'task-evidence')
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
    @app.get('/api/tasks/{tid}/agent-runs')
    def agent_runs(tid:str):return agent.list(tid)
    @app.post('/api/tasks/{tid}/agent-runs')
    def start_agent(tid:str,data:dict,request:Request):return agent.start(tid,data,epoch(request))
    @app.get('/api/agent-runs/{rid}')
    def agent_detail(rid:str):return agent.detail(rid)
    @app.post('/api/agent-runs/{rid}/resume')
    def agent_resume(rid:str,data:dict,request:Request):return agent.execute(rid,epoch(request),data.get('consent') is True)
    @app.post('/api/agent-runs/{rid}/save')
    def agent_save(rid:str,data:dict,request:Request):return agent.save_to_task(rid,data.get('revision'),epoch(request),data.get('confirm'))
    @app.get('/api/agent-runs/{rid}/export.md')
    def agent_export(rid:str):
        r=agent.detail(rid)
        if r['status']!='completed':raise Conflict('Draft not completed')
        return Response(r['report'],media_type='text/markdown; charset=utf-8',headers={'Content-Disposition':'attachment; filename="agent-draft.md"'})
    @app.get('/api/agent-runs/{rid}/export.docx')
    def agent_word(rid:str):
        r=agent.detail(rid)
        if r['status']!='completed':raise Conflict('Draft not completed')
        return Response(word_bytes(r['report']),media_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document',headers={'Content-Disposition':'attachment; filename="research-draft.docx"'})
    @app.get('/api/agent-runs/{rid}/answers')
    def answers(rid:str):
        agent.detail(rid)
        import json
        with s.db() as c:return [{**dict(r),'result':json.loads(r['result'])} for r in c.execute('SELECT * FROM grounded_answers WHERE run_id=? ORDER BY created DESC,id DESC LIMIT 20',(rid,))]
    @app.post('/api/agent-runs/{rid}/answers')
    def compose(rid:str,data:dict,request:Request):
        if data.get('consent') is not True:raise ValueError('Confirm external transmission of public excerpts')
        if not configured():raise ValueError('Model not configured')
        with s.db() as c:s.check_epoch(c,epoch(request))
        r=agent.detail(rid)
        if r['status']!='completed':raise Conflict('Complete retrieval first')
        rows=packet(r['steps'][0]['result'])
        if not rows:raise ValueError('No evidence excerpts available')
        try:result=validate_answer(request_answer(r['question'],rows,True),rows)
        except Exception:return JSONResponse({'detail':'Model request failed or citations did not match; no draft saved. Check configuration and retry.'},422)
        import json
        item={'id':uid(),'run_id':rid,'created':now(),'model':os.environ.get('CI_MODEL_NAME',''),'result':result}
        with s.db(True) as c:
            s.check_epoch(c,epoch(request))
            c.execute('INSERT INTO grounded_answers VALUES(?,?,?,?,?)',(item['id'],rid,item['created'],item['model'],json.dumps(result,ensure_ascii=False)))
        s.daily_backup();return item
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
    @app.get('/api/profile')
    def get_profile():return profile(s)
    @app.put('/api/profile')
    def set_profile(data:dict,request:Request):return update_profile(s,data,epoch(request))
    @app.get('/api/monitors')
    def get_monitors():return collection.monitors()
    @app.post('/api/monitors')
    def add_monitor(data:dict,request:Request):return {'id':collection.register(data,epoch(request))}
    @app.put('/api/monitors/{mid}')
    def edit_monitor(mid:str,data:dict,request:Request):return {'id':collection.register(data,epoch(request),mid)}
    @app.post('/api/monitors/presets/{key}')
    def monitor_presets(key:str,request:Request):
        collection.install_presets(key,epoch(request));return collection.monitors()
    @app.post('/api/collect')
    def collect(data:dict,request:Request):return collection.scan(epoch(request),data.get('monitor_id'),data.get('consent') is True)
    @app.get('/api/candidates')
    def candidates():return collection.candidates()
    @app.get('/api/collection-runs')
    def collection_runs():return collection.history()
    @app.post('/api/candidates/{cid}/preview')
    def candidate_preview(cid:str,data:dict,request:Request):return collection.preview(cid,epoch(request),data.get('consent') is True)
    @app.post('/api/candidates/{cid}/review')
    def candidate_review(cid:str,data:dict,request:Request):return collection.decide(cid,data,epoch(request))
    @app.get('/api/feedback')
    def feedback():
        with s.db() as c:return [dict(r) for r in c.execute('SELECT * FROM feedback ORDER BY created DESC LIMIT 100')]
    @app.post('/api/feedback')
    def record_feedback(data:dict,request:Request):
        kind=data.get('kind','feedback')
        if kind not in ('feedback','comparison','bad_case'):raise ValueError('Unknown feedback type')
        def minutes(k):
            x=data.get(k)
            if x is None:return None
            if type(x) not in (int,float) or not 0<=x<=1440:raise ValueError('Minutes must be between 0 and 1440')
            return x
        tid=data.get('task_id') or None
        row=(uid(),tid,now(),kind,minutes('manual_minutes'),minutes('agent_minutes'),text(data.get('quality',''),500,'quality'),text(data.get('note',''),4000,'note',True))
        with s.db(True) as c:
            s.check_epoch(c,epoch(request))
            if tid:s._task(c,tid)
            c.execute('INSERT INTO feedback VALUES(?,?,?,?,?,?,?,?)',row)
        s.daily_backup();return {'id':row[0]}
    @app.get('/api/backups/{key}/download')
    def backup_download(key:str):
        with s.lock:
            item=next((x for x in s.backups_list() if x['id']==key),None)
            if not item:raise Missing('Backup missing')
            p=s.backups/(key+'.sqlite3');m=s.backups/(key+'.json')
            if digest(p)!=item['sha256']:raise ValueError('Backup checksum mismatch')
            if p.stat().st_size>100*1024*1024:raise ValueError('Backup exceeds download limit; copy verified files locally')
            out=io.BytesIO()
            with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:z.write(p,p.name);z.write(m,m.name)
            return Response(out.getvalue(),media_type='application/zip',headers={'Content-Disposition':'attachment; filename="research-backup.zip"'})
    return app
