import csv,json,re,subprocess,sys,collections
from pathlib import Path
p=Path.cwd();sys.path.insert(0,str(p/'piloto_cps'))
from piloto import matches
q=p/'data/preparados/CPS_2025';o=p/'data/salidas/05_analisis_textual_cps'
d=json.loads((p/'piloto_cps/diccionario.json').read_text(encoding='utf-8'))
with (q/'manifiesto.csv').open(encoding='utf-8-sig',newline='') as f: rows=list(csv.DictReader(f))
seen=set(); tally=collections.Counter()
proc=subprocess.Popen(['powershell.exe','-NoProfile','-NonInteractive','-File',str(p/'piloto_cps/ocr_video_windows_v2.ps1')],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,encoding='utf-8',creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
def esc(s):return "'"+s if isinstance(s,str) and s.lstrip().startswith(('=','+','-','@')) else s
with (o/'ocr_muestra_videos_v2.csv').open('x',encoding='utf-8-sig',newline='') as f:
 w=csv.writer(f);w.writerow(['sha256','ruta_original','miembro','copia','duracion_s','fotograma_s','estado','categoria','fragmento','error'])
 try:
  for r in rows:
   if r['extension_final'].lower() not in {'.mp4','.mov','.avi','.m4v','.wmv','.mkv'} or not r['ruta_preparada'] or not r['sha256'] or r['sha256'] in seen:continue
   h=r['sha256'];seen.add(h)
   x=[h,r['ruta_original'],r['cadena_de_paquetes_y_miembro'],r['ruta_preparada']]
   proc.stdin.write(json.dumps({'ruta':str((q/r['ruta_preparada']).absolute())})+'\n');proc.stdin.flush()
   line=proc.stdout.readline()
   if not line:raise RuntimeError('Motor de video no devolvio respuesta')
   val=json.loads(line)
   if val.get('error'):
    w.writerow(list(map(esc,x+['','','Error de video','','',val['error']])));tally['Error de video']+=1
    if tally['Error de video']>=3 and tally['Videos con fotogramas']==0:
     print('Primeros errores:',val['error'],flush=True);break
   else:
    tally['Videos con fotogramas']+=1
    for v in val.get('frames',[]):
     ls=v.get('lineas',[])
     if isinstance(ls,str):ls=[ls]
     s=' '.join(ls)
     m=matches(s,d) if s else None
     cat=m[0] if m and m[0]!='termino_generico' else ''
     status='Error de fotograma' if v.get('error') else 'OCR con texto' if ls else 'Fotograma sin texto'
     tally[status]+=1;tally['Coincidencias']+=bool(cat)
     frag=re.sub(r'(?<!\w)\+?\d[\d .-]{7,}\d(?!\w)','[numero omitido]',s) if cat else ''
     w.writerow(list(map(esc,x+[val['dur'],v['s'],status,cat,frag,v.get('error','')])))
   f.flush()
   print(len(seen),dict(tally),flush=True)
 finally:
  proc.kill();proc.wait()
(o/'resumen_ocr_muestra_videos_v2.json').write_text(json.dumps(dict(tally),indent=2),encoding='utf-8')

