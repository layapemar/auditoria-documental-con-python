
import collections as C,csv,json,re,sys,zipfile,datetime
from pathlib import Path
import pypdfium2 as pdf
p=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(p/'piloto_cps'))
from piloto import matches
from lectura_local import Motor
o=p/'data/salidas/05_analisis_textual_cps'
q=p/'data/preparados/CPS_2025'
dic=json.loads((p/'piloto_cps/diccionario.json').read_text(encoding='utf-8'))
def rows(name):
 with (o/name).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def eligible(r):
 k=r['ubicaci\u00f3n']
 return r['copia'] and (k.startswith('P\u00e1g. ') or k.startswith('word/media/'))
key=lambda r:(r['sha256'],r['ubicaci\u00f3n'])
history=['piloto_ocr_30.csv','ocr_ampliado_240.csv','ocr_lote_600_unidades_nuevas.csv','ocr_soportes_900_02.csv','ocr_pendientes_1800_03.csv','ocr_pendientes_1600_04.csv','ocr_pendientes_2400_05.csv','ocr_pendientes_3200_06.csv','ocr_ruta_cobro_reservado.csv']
history.extend(x.name for x in o.glob('ocr_cadena_cps_*.csv'))
done={key(r) for name in history if (o/name).exists() for r in rows(name) if r.get('sha256') and r.get('ubicaci\u00f3n')}
outname='ocr_cadena_cps_'+sys.argv[1]+'.csv'
cut=datetime.datetime.fromisoformat(sys.argv[2])
unique={}
for name in ('soportes_pendientes_lectura_visual.csv','pendientes_lectura_visual.csv','resto_soportes_pendientes_lectura_visual.csv'):
 for r in rows(name):
  if eligible(r) and key(r) not in done:unique.setdefault(key(r),r)
from piloto import norm
from pistas_ocr_cps import clues
def priority(r):
 name=norm(r['archivo'])
 return (('imagen' in norm(r['motivo']) or not r['ubicaci\u00f3n'].startswith('P')),bool(re.search(r'evidencia|actividades|entregable|soporte|octubre',name)),bool(r['ubicaci\u00f3n']=='P\u00e1g. 1'))
ordered=sorted(unique.values(),key=priority,reverse=True)
first={}
for r in ordered:first.setdefault(r['sha256'],r)
head=list(first.values())
limit=min(2500,len(head))
chosen=[head[i*len(head)//limit] for i in range(limit)] if limit else []
print('UNIDADES ADICIONALES',len(chosen),flush=True)
m=Motor(p/'piloto_cps/ocr_windows.ps1','es-MX',o/'tmp_ocr', png_level=1)
print('PNG nivel 1 (sin perdida)',flush=True)
counts=C.Counter()
with (o/outname).open('x',encoding='utf-8-sig',newline='') as f:
 w=csv.writer(f);w.writerow(['sha256','carpeta','archivo','ubicación','estado OCR','categorías','fragmento para cotejo'])
 try:
  for r in chosen:
   if datetime.datetime.now()>=cut:break
   lines=None; v=r['ubicación']; loc='\\\\?\\'+str((q/r['copia']).absolute())
   try:
    if v.startswith('Pág. '):
     j=int(v.split()[-1])
     with open(loc,'rb') as src:
      with pdf.PdfDocument(src,autoclose=False) as d:
       pg=d[j-1]
       try:
        wi,he=pg.get_size()
        bm=pg.render(scale=min(2.6,2300/max(wi,he)))
        try:lines=m.read(bm.to_pil())
        finally:bm.close()
       finally:pg.close()
    else:
     with zipfile.ZipFile(loc) as z:
      if z.getinfo(v).file_size<=30*1024*1024: lines=m.word(z.read(v))
   except Exception:pass
   state='Error pendiente' if lines is None else 'Sin texto OCR' if not lines else 'OCR con texto'
   hits={}; s=' '.join(lines or [])
   for k in range(0,len(s),600):
    excerpt=s[max(0,k-100):k+740]
    item=matches(excerpt,dic)
    if item and item[0]!='termino_generico':hits.setdefault(item[0],excerpt)
    for pista in clues(excerpt):hits.setdefault('Candidato: '+pista,excerpt)
   counts[state]+=1;counts['Unidades con alerta OCR']+=bool(hits)
   raw=' | '.join(hits.values())
   raw=re.sub(r'(?<!\w)\+?\d[\d .-]{7,}\d(?!\w)','[número omitido]',raw)
   w.writerow(["'"+x if x.lstrip().startswith(('=','+','-','@')) else x for x in [r['sha256'],r['carpeta'],r['archivo'],v,state,', '.join(hits),raw]])
   f.flush()
   if sum(counts[k] for k in ('OCR con texto','Sin texto OCR','Error pendiente'))%30==0:print('OCR',dict(counts),flush=True)
 finally:m.close()
print(json.dumps({'unidades':len(chosen),'conteo':counts},ensure_ascii=False))
