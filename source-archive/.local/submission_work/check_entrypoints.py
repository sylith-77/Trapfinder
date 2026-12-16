"""새 제출 폴더의 일반 import·시작 화면·CLI만 확인합니다. 사진/검색/생성은 실행하지 않습니다."""
import ast
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.request import urlopen
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
WORK=Path(__file__).resolve().parent
SUB=ROOT/'submission/Trapfinder_Submission'
sys.path.insert(0,str(SUB))
sys.dont_write_bytecode=True
os.environ['PYTHONDONTWRITEBYTECODE']='1'
os.environ['PYTHONIOENCODING']='utf-8'
os.environ['STREAMLIT_BROWSER_GATHER_USAGE_STATS']='false'

# 새 프로세스에서 클라이언트 생성/프로세스 실행/SQLite 접근까지 막고 import만 확인합니다.
probe='''import sys,pathlib,socket,sqlite3,subprocess,httpx
sys.dont_write_bytecode=True
sys.path.insert(0,sys.argv[1])
def forbidden(*a,**k):raise AssertionError('import side effect')
socket.create_connection=forbidden
socket.socket.connect=forbidden
sqlite3.connect=forbidden
subprocess.run=forbidden
subprocess.Popen=forbidden
httpx.Client.__init__=forbidden
from src import app, pipeline
from src import config
assert config.PROJECT_ROOT==pathlib.Path(sys.argv[1])
assert config.work_path()==pathlib.Path(sys.argv[1])/'.local/trapfinder-gemini'
assert 'transformers' not in sys.modules
print('12개 모듈 일반 import: 외부 호출/SQLite/하위 프로세스/다운로드 없음')
'''
env=os.environ.copy()
env.pop('TRAPFINDER_GEMINI_STATE',None)
result=subprocess.run([sys.executable,'-c',probe,str(SUB)],cwd=WORK,env=env,capture_output=True,text=True,encoding='utf-8',check=True)

from streamlit.testing.v1 import AppTest
with patch('httpx.Client.send',side_effect=AssertionError('실제 HTTP 금지')), \
     patch('socket.socket.connect',side_effect=AssertionError('실제 소켓 연결 금지')):
    app=AppTest.from_file(str(SUB/'src/app.py')).run(timeout=30)
    assert not app.exception
    assert any(x.value=='Trapfinder' for x in app.title)
    assert any('청킹 C · dense' in x.value for x in app.caption)

with socket.socket() as listener:
    listener.bind(('127.0.0.1',0));port=listener.getsockname()[1]
command=[sys.executable,'-m','streamlit','run','src/app.py','--server.address','127.0.0.1',
         '--server.port',str(port),'--server.headless','true','--browser.gatherUsageStats','false']
with (WORK/'entrypoint.log').open('w',encoding='utf-8') as log:
    process=subprocess.Popen(command,cwd=SUB,env=env,stdout=log,stderr=subprocess.STDOUT,
                             creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    try:
        status=None
        for _ in range(60):
            if process.poll() is not None:raise RuntimeError('Streamlit 시작 실패')
            try:
                with urlopen(f'http://127.0.0.1:{port}/_stcore/health',timeout=1) as response:
                    status=response.status
                if status==200:break
            except OSError:time.sleep(.2)
        assert status==200
    finally:
        process.terminate();process.wait(timeout=15)
summary_path=WORK/'VALIDATION_SUMMARY.json'
summary=json.loads(summary_path.read_text('utf-8'))
summary.update({'import_side_effect_guard_passed':True,'different_cwd_project_paths_passed':True,
 'startup_app_test_passed':True,'startup_default':'C384 / dense','entry_command':'python -m streamlit run src/app.py',
 'entry_cli_health_http':status,'entry_owned_temporary_server_stopped':True,'colab_execution_verified':False})

# 이미 있던 임베딩 백엔드의 모의 검증을 새 클래스 import에만 연결합니다.
code=(ROOT/'evaluation/gemini_run/validation/test_gemini_backend.py').read_text('utf-8')
tree=ast.parse(code)
function=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='verify')
fixture='''import json,math,os,tempfile
from pathlib import Path
from unittest.mock import patch
import httpx
from src.embedding import GeminiAPIEncoder,GeminiAPIError,normalized_vector
root=Path(__file__).resolve().parent
'''+ast.unparse(function)+'''\nif __name__=='__main__':verify()\n'''
(WORK/'embedding_mock_checks.py').write_text(fixture,'utf-8')
(WORK/'.local').mkdir(exist_ok=True)
mock_env=env|{'TRAPFINDER_GEMINI_CACHE_ONLY':'0','PYTHONPATH':str(SUB),'PYTHONIOENCODING':'utf-8'}
mock=subprocess.run([sys.executable,str(WORK/'embedding_mock_checks.py')],cwd=SUB,env=mock_env,
                    capture_output=True,text=True,encoding='utf-8',check=True)
(WORK/'embedding_mock_checks.log').write_text(mock.stdout+mock.stderr,'utf-8')
summary['existing_embedding_mock_suite_passed']=True
summary_path.write_text(json.dumps(summary,ensure_ascii=False,indent=2),'utf-8')
sys.stdout.reconfigure(encoding='utf-8')
print(result.stdout.strip())
print(json.dumps(summary,ensure_ascii=False))
