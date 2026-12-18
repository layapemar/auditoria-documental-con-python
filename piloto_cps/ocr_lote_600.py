
import collections as C,csv,json,re,sys,zipfile
from pathlib import Path
import pypdfium2 as pdf
p=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(p/'piloto_cps'))
from piloto import matches
from lectura_local import Motor
o=p/'data/salidas/05_analisis_textual_cps'
q=p/'data/preparados/CPS_2025'
dic=json.loads((p/'piloto_cps/diccionario.json').read_text(encoding='utf-8'))
with (o/'pendientes_lectura_visual.csv').open(encoding='utf-8-sig',newline='') as f:
 rr=[r for r in csv.DictReader(f) if r.get('copia') and (r.get('ubicación','').startswith('Pág. ') or r.get('ubicación','').startswith('word/media/'))]
assert rr
first={}
for r in rr:first.setdefault(r['sha256'],r)
done=set()
for fname in ('piloto_ocr_30.csv','ocr_ampliado_240.csv'):
 with (o/fname).open(encoding='utf-8-sig',newline='') as f:
  done.update(r['sha256'] for r in csv.DictReader(f))
allrows=[r for h,r in first.items() if h not in done]
limit=min(600,len(allrows))
chosen=[allrows[i*len(allrows)//limit] for i in range(limit)]

m=Motor(p/'piloto_cps/ocr_windows.ps1','es-MX',o/'tmp_ocr')
counts=C.Counter()
with (o/'ocr_lote_600_unidades_nuevas.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.writer(f);w.writerow(['sha256','carpeta','archivo','ubicación','estado OCR','categorías','fragmento para cotejo'])
 try:
  for r in chosen:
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
   counts[state]+=1;counts['Unidades con alerta OCR']+=bool(hits)
   raw=' | '.join(hits.values())
   raw=re.sub(r'(?<!\w)\+?\d[\d .-]{7,}\d(?!\w)','[número omitido]',raw)
   w.writerow(["'"+x if x.lstrip().startswith(('=','+','-','@')) else x for x in [r['sha256'],r['carpeta'],r['archivo'],v,state,', '.join(hits),raw]])
   f.flush()
   if sum(counts[k] for k in ('OCR con texto','Sin texto OCR','Error pendiente'))%30==0:print('OCR',dict(counts),flush=True)
 finally:m.close()
print(json.dumps({'unidades':len(chosen),'conteo':counts},ensure_ascii=False))
