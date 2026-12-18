import csv,sys,re,json,io,hashlib,collections
from pathlib import Path
from PIL import Image,ImageOps
p=Path.cwd();sys.path.insert(0,str(p/'piloto_cps'))
from piloto import matches,norm
from lectura_local import Motor
q=p/'data/preparados/CPS_2025';o=p/'data/salidas/05_analisis_textual_cps'
d=json.loads((p/'piloto_cps/diccionario.json').read_text(encoding='utf-8'))
def read(f):
 if f.exists():
  with f.open(encoding='utf-8-sig',newline='') as h:yield from csv.DictReader(h)
manifest=list(read(q/'manifiesto.csv'))
seen={r['sha256'] for n in ('ocr_fotos_sueltas_01.csv','ocr_fotos_sueltas_resto.csv','ocr_fotos_sueltas_reanudacion.csv') for r in read(o/n) if r.get('sha256') and r.get('estado') in ('OCR con texto','Sin texto OCR')}
base=o/'ocr_imagenes_office_legado_01.csv'
seen.update(r['sha256_imagen'] for r in read(base) if r.get('sha256_imagen') and r['estado']!='Error OCR')
seen_docs=set();t=collections.Counter()
signatures=[(b'\xff\xd8\xff',b'\xff\xd9',2),(b'\x89PNG\r\n\x1a\n',b'IEND\xaeB\x60\x82',8)]
def salvage(b):
 for start,end,span in signatures:
  pos=0
  while True:
   i=b.find(start,pos)
   if i<0:break
   j=b.find(end,i+len(start),min(len(b),i+15_000_000))
   pos=i+len(start)
   if j<0 or j-i<3000:continue
   yield i,b[i:j+span]
def esc(x):return "'"+x if isinstance(x,str) and x.lstrip().startswith(('=','+','-','@')) else x
motor=Motor(p/'piloto_cps/ocr_windows.ps1','es-MX',o/'tmp_ocr')
with (o/'ocr_imagenes_office_legado_02.csv').open('x',encoding='utf-8-sig',newline='') as f:
 w=csv.writer(f)
 w.writerow(['sha256_documento','sha256_imagen','ruta_original','miembro','copia','ubicacion','estado','categoria','fragmento'])
 try:
  for r in manifest:
   h=r['sha256'];local=r['ruta_preparada']
   if not h or not local or h in seen_docs or r['extension_final'].lower() not in ('.doc','.xls','.ppt'):continue
   seen_docs.add(h)
   if t['OCR con texto']+t['Sin texto OCR']>=1800:break
   try:
    with open('\\\\?\\'+str((q/local).absolute()),'rb') as src:b=src.read(25_000_001)
    if len(b)>25_000_000:t['Archivo excede limite']+=1;continue
   except OSError:t['No se pudo abrir']+=1;continue
   t['Archivos inspeccionados']+=1
   for pos,data in salvage(b):
    if t['OCR con texto']+t['Sin texto OCR']>=1800:break
    s=hashlib.sha256(data).hexdigest()
    if s in seen:t['Imagen repetida']+=1;continue
    try:
     with Image.open(io.BytesIO(data)) as im:
      if min(im.size)<130 or im.width*im.height>30_000_000:continue
      im.load()
      img=ImageOps.exif_transpose(im)
    except Exception:continue
    seen.add(s)
    try:ls=motor.read(img)
    except Exception:ls=None
    state='Error OCR' if ls is None else 'OCR con texto' if ls else 'Sin texto OCR'
    t[state]+=1
    raw=' '.join(ls or []);hits={}
    for i in range(0,len(raw),500):
     seg=raw[max(0,i-100):i+650];a=matches(seg,d)
     if a and a[0]!='termino_generico':hits.setdefault(a[0],seg)
    t['Coincidencias']+=bool(hits)
    frag=re.sub(r'(?<!\w)\+?\d[\d .-]{7,}\d(?!\w)','[numero omitido]',' | '.join(hits.values()))
    w.writerow(list(map(esc,[h,s,r['ruta_original'],r['cadena_de_paquetes_y_miembro'],local,'Imagen incrustada; byte '+str(pos),state,', '.join(hits),frag])))
    f.flush()
    if sum(t[x] for x in ('OCR con texto','Sin texto OCR','Error OCR'))%50==0:print(dict(t),flush=True)
 finally:motor.close()
(o/'resumen_ocr_imagenes_office_legado_02.json').write_text(json.dumps(dict(t),indent=2),encoding='utf-8')
print(dict(t),flush=True)

