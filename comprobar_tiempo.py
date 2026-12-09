import tempfile,os,time,sys,socket,subprocess,json
from pathlib import Path
import bee
with tempfile.TemporaryDirectory() as base:
 env=dict(os.environ,INBEEBOX_HOME=str(Path(base)/'datos'))
 key=json.loads(subprocess.check_output([sys.executable,'bee.py','--json','init','--admin','ADMIN','--title','Prueba'],env=env))['key']
 with socket.socket() as s:
  s.bind(('127.0.0.1',0));port=s.getsockname()[1]
 server=subprocess.Popen([sys.executable,'bee.py','gui','--port',str(port)],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 try:
  url='http://127.0.0.1:'+str(port)
  for _ in range(100):
   try:bee.request(url);break
   except OSError:time.sleep(.05)
  def call(op,**kw):return bee.request(url,'ADMIN',key,dict(op=op,**kw))
  call('pulse',node='equipo-a')
  start=time.monotonic()
  for t in (0,89,90,100):
   time.sleep(max(0,start+t-time.monotonic()))
   row=call('status')['nodes'][0]
   print(json.dumps(row,ensure_ascii=False),flush=True)
   assert row['state']==('reciente' if t<90 else 'sin señal reciente')
 finally:
  server.terminate();server.wait(timeout=5)
