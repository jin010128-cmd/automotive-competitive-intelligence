"""Optional interactive launch; secrets only in current process environment."""
import getpass,os,sys,runpy
from urllib.parse import urlsplit
print("Optional model access. Use only an authorized HTTPS chat-completions endpoint.")
url=input("Endpoint (full HTTPS URL): ").strip()
u=urlsplit(url)
if u.scheme!='https' or not u.hostname or u.username or u.password or u.fragment:
    sys.exit('Invalid HTTPS URL')
model=input("Model name: ").strip();key=getpass.getpass("API key (not stored): ")
if not model or not key:sys.exit('Missing model or key')
os.environ.update(CI_MODEL_URL=url,CI_MODEL_NAME=model,CI_MODEL_KEY=key)
runpy.run_path('run_workbench.py',run_name='__main__')
