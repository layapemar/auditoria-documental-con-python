import csv,time,subprocess,sys,datetime
from pathlib import Path
p=Path.cwd();o=p/'data/salidas/05_analisis_textual_cps'
def mark(log,msg):
 print(msg,flush=True);log.write(datetime.datetime.now().isoformat()+' '+msg+'\n');log.flush()
def nr(path):
 if not path.exists():return 0
 with path.open(encoding='utf-8-sig',newline='') as f:return max(0,sum(1 for _ in csv.reader(f))-1)
now=datetime.datetime.now()
end=now.replace(hour=20,minute=30,second=0,microsecond=0)
previous=o/'ocr_pendientes_3200_06.csv'
with (o/'bitacora_cadena_ocr_cps.txt').open('x',encoding='utf-8') as log:
 mark(log,'En cola: esperar lote de 3200. Cierre de ejecucion '+end.isoformat())
 while datetime.datetime.now()<end:
  n=nr(previous)
  if n>=3200:
   mark(log,'Lote previo completo: '+str(n));break
  if previous.exists() and time.time()-previous.stat().st_mtime>600:
   mark(log,'Lote previo sin avanzar por diez minutos. Se conserva corte '+str(n));break
  time.sleep(25)
 for i in range(1,5):
  if datetime.datetime.now()>=end:break
  tag='tramo_'+str(i).zfill(2)
  out=o/('ocr_cadena_cps_'+tag+'.csv')
  mark(log,'Inicia '+out.name)
  r=subprocess.run([sys.executable,'-B',str(p/'piloto_cps/ocr_cadena_cps_lote.py'),tag,end.isoformat()])
  count=nr(out);mark(log,'Termina '+out.name+' con '+str(count)+' filas; codigo '+str(r.returncode))
  if r.returncode or not count:break
 mark(log,'Cadena detenida; conservar los cortes y revisar pendientes.')

