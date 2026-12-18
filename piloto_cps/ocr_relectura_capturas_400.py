import csv,sys,re,json,collections,io
from pathlib import Path
from PIL import Image,ImageOps,ImageEnhance
p=Path.cwd();sys.path.insert(0,str(p/'piloto_cps'))
from piloto import matches,norm
from pistas_ocr_cps import clues
from lectura_local import Motor
o=p/'data/salidas/05_analisis_textual_cps';q=p/'data/preparados/CPS_2025'
dic=json.loads((p/'piloto_cps/diccionario.json').read_text(encoding='utf-8'))
def read(n):
 with (o/n).open(encoding='utf-8-sig',newline='') as f:yield from csv.DictReader(f)
a={}
for file in ('ocr_fotos_sueltas_01.csv','ocr_fotos_sueltas_resto.csv','ocr_fotos_sueltas_reanudacion.csv'):
 for r in read(file):
  h=r['sha256']
  if h and (h not in a or r['estado']=='OCR con texto'):a[h]=r
def priority(r):
 s=norm(r['origen']+' '+r['miembro'])
 return (bool(re.search(r'captura|pantallazo|afiche|volante|publicacion|cartel|whatsapp|convocatoria|certificado|planilla',s)),r['estado']=='Error OCR',bool(re.search(r'reunion|octubre|septiembre|actividad',s)))
rows=sorted((r for r in a.values() if r['estado']!='OCR con texto'),key=priority,reverse=True)[:400]
m=Motor(p/'piloto_cps/ocr_windows.ps1','es-MX',o/'tmp_ocr')
cnt=collections.Counter()
def esc(x):return "'"+x if x.lstrip().startswith(('=','+','-','@')) else x
with (o/'ocr_relectura_capturas_400.csv').open('x',encoding='utf-8-sig',newline='') as f:
 w=csv.writer(f);w.writerow(['sha256','contrato','carpeta','origen','miembro','copia','estado','transformacion','categoria','fragmento'])
 try:
  for r in rows:
   best=[]; hits={}; labels=set()
   try:
    loc='\\\\?\\'+str((q/r['copia']).absolute())
    with Image.open(loc) as raw:
     if raw.width*raw.height>70_000_000:raise ValueError('limite pixeles')
     rgb=ImageOps.exif_transpose(raw).convert('RGB')
    rgb.thumbnail((2500,2500))
    gr=ImageOps.autocontrast(ImageOps.grayscale(rgb),cutoff=1)
    gr=ImageEnhance.Sharpness(gr).enhance(1.4)
    w0,h0=gr.size
    box=(int(w0*0.05),int(h0*0.03),int(w0*0.95),int(h0*0.60))
    for name,img in (('contraste',gr),('recorte superior',gr.crop(box))):
     if max(img.size)<1700:
      z=min(2,1700/max(img.size))
      img=img.resize(tuple(max(1,round(x*z)) for x in img.size))
     ls=m.read(img); labels.add(name);best.extend(ls)
     s=' '.join(ls)
     for i in range(0,len(s),500):
      seg=s[max(0,i-100):i+600]
      hit=matches(seg,dic)
      if hit and hit[0]!='termino_generico':hits[(hit[0],name)]=seg
      for clue in clues(seg):hits[('Candidato: '+clue,name)]=seg
    state='OCR con texto' if best else 'Sin texto OCR'
   except Exception:state='OCR con texto' if best else 'Error OCR'
   cnt[state]+=1;cnt['Candidatos']+=bool(hits)
   frag=re.sub(r'(?<!\w)\+?\d[\d .-]{7,}\d(?!\w)','[numero omitido]',' | '.join(dict.fromkeys(hits.values())))
   w.writerow(list(map(esc,[r['sha256'],r['contrato'],r['carpeta'],r['origen'],r['miembro'],r['copia'],state,', '.join(sorted(labels)),', '.join(sorted({k[0] for k in hits})),frag])))
   f.flush()
 finally:m.close()
(o/'resumen_ocr_relectura_capturas_400.json').write_text(json.dumps(dict(cnt),indent=2),encoding='utf-8')
print(dict(cnt))

