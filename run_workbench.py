"""Run on loopback only. One server process; use Ctrl+C to stop."""
import argparse
import threading
import webbrowser
import uvicorn
from workbench.app import default_home
from workbench.hub import Hub
from workbench.lock import workspace_lock
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--port',type=int,default=8765);p.add_argument('--no-browser',action='store_true');a=p.parse_args()
    with workspace_lock(default_home()):
        app=Hub(default_home());worker=app.start()
        if not a.no_browser:threading.Timer(1.2,lambda:webbrowser.open(f'http://127.0.0.1:{a.port}/')).start()
        try:uvicorn.run(app,host='127.0.0.1',port=a.port,access_log=False)
        finally:app.stop.set();worker.join(timeout=3);app.close()
