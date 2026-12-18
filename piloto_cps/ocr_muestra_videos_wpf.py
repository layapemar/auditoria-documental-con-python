import csv,base64,io,json,re,subprocess,sys,collections
from pathlib import Path
from PIL import Image
p=Path.cwd();sys.path.insert(0,str(p/'piloto_cps'))
from piloto import matches
from lectura_local import Motor
q=p/'data/preparados/CPS_2025';o=p/'data/salidas/05_analisis_textual_cps'
d=json.loads((p/'piloto_cps/diccionario.json').read_text(encoding='utf-8'))
with (q/'manifiesto.csv').open(encoding='utf-8-sig',newline='') as f:rows=list(csv.DictReader(f))
seen=set();t=collections.Counter()
proc=subprocess.Popen(['powershell.exe','-NoProfile','-NonInteractive','-STA','-File',str(p/'piloto_cps/ocr_video_wpf.ps1')],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,encoding='utf-8',creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
m=Motor(p/'piloto_cps/ocr_windows.ps1','es-MX',o/'tmp_ocr')
def esc(s):return "'"+s if isinstance(s,str) and s.lstrip().startswith(('=','+','-','@')) else s
with (o/'ocr_muestra_videos_wpf.csv').open('x',encoding='utf-8-sig',newline='') as f:
 w=csv.writer(f);w.writerow(['sha256','ruta_original','miembro','copia','duracion_s','fotograma_s','estado','categoria','fragmento','error'])
 try:
  for r in rows:
   if r['extension_final'].lower() not in {'.mp4','.mov','.avi','.m4v','.wmv','.mkv'} or not r['ruta_preparada'] or not r['sha256'] or r['sha256'] in seen:continue
   h=r['sha256'];seen.add(h)
   x=[h,r['ruta_original'],r['cadena_de_paquetes_y_miembro'],r['ruta_preparada']]
   proc.stdin.write(json.dumps({'ruta':str((q/r['ruta_preparada']).absolute())})+'\n');proc.stdin.flush()
   line=proc.stdout.readline()
   if not line:raise RuntimeError('Motor WPF no devolvio respuesta')
   v=json.loads(line)
   if 'error' in v:
    t['Error video']+=1;w.writerow(list(map(esc,x+['','','Error de video','','',v['error']])))
   else:
    ok=0
    for frame in v.get('frames',[]):
     err=frame.get('error','');s=''
     try:
      if err:raise ValueError(err)
      with Image.open(io.BytesIO(base64.b64decode(frame['png']))) as im:
       if max(hi-lo for lo,hi in im.convert('RGB').getextrema())<4:raise ValueError('Fotograma sin imagen utilizable')
       ok+=1;s=' '.join(m.read(im))
      state='OCR con texto' if s else 'Fotograma valido sin texto'
     except Exception as exc:state='Error fotograma';err=str(exc)
     match=matches(s,d) if s else None
     cat=match[0] if match and match[0]!='termino_generico' else ''
     t[state]+=1;t['Coincidencias']+=bool(cat)
     frag=re.sub(r'(?<!\w)\+?\d[\d .-]{7,}\d(?!\w)','[numero omitido]',s) if cat else ''
     w.writerow(list(map(esc,x+[v['dur'],frame['s'],state,cat,frag,err])))
    t['Videos con muestra valida']+=bool(ok)
   f.flush();print(len(seen),dict(t),flush=True)
   if len(seen)>=4 and not t['Videos con muestra valida']:break
 finally:
  m.close()
  if proc.poll() is None:proc.kill()
  proc.wait()
(o/'resumen_ocr_muestra_videos_wpf.json').write_text(json.dumps(dict(t),indent=2),encoding='utf-8')

