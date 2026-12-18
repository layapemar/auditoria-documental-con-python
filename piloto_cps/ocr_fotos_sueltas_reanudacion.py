import csv,hashlib,json,re,sys,collections
from pathlib import Path
p=Path.cwd()
sys.path.insert(0,str(p/'piloto_cps'))
from piloto import matches
from lectura_local import Motor
o=p/'data/salidas/05_analisis_textual_cps'
q=p/'data/preparados/CPS_2025'
d=json.loads((p/'piloto_cps/diccionario.json').read_text(encoding='utf-8'))
with (p/'data/salidas/06_periodos_y_evidencias_cps/inventario_imagenes_y_rotulos.csv').open(encoding='utf-8-sig',newline='') as f:
    rows=list(csv.DictReader(f))
def label(r):
    return ' '.join(r[k] for k in ('Ruta original','Miembro en paquete'))
def score(r):
    s=label(r)
    hit=matches(s,d)
    return (bool(hit and hit[0]!='termino_generico'),bool(re.search('captura|pantallazo|afiche|volante|WhatsApp|convocatoria|reuni.n|evento|lista',s,re.I)),bool(r['Contrato']))
groups=collections.defaultdict(list)
for r in sorted(rows,key=score,reverse=True):
    groups[r['Carpeta']].append(r)
ordered=[g[i] for i in range(max(map(len,groups.values()))) for g in groups.values() if i<len(g)]
ordered.sort(key=lambda r: score(r)[0],reverse=True)
with (o/'ocr_fotos_sueltas_01.csv').open(encoding='utf-8-sig',newline='') as f:
    previous={r['sha256'] for r in csv.DictReader(f) if r['sha256'] and r['estado']!='Error OCR'}
with (o/'ocr_fotos_sueltas_resto.csv').open(encoding='utf-8-sig',newline='') as f:
    previous.update(r['sha256'] for r in csv.DictReader(f) if r['sha256'] and r['estado']!='Error OCR')
target=o/'ocr_fotos_sueltas_reanudacion.csv'
m=Motor(p/'piloto_cps/ocr_windows.ps1','es-MX',o/'tmp_ocr')
out=[]
seen=set()
counts=collections.Counter()
candidates=0
def esc(x):return "'"+x if x.lstrip().startswith(('=','+','-','@')) else x
with target.open('x',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f)
    w.writerow(['sha256','contrato','carpeta','origen','miembro','copia','estado','alerta rotulo','alerta OCR','fragmento'])
    try:
        for r in ordered:
            
            candidates+=1
            loc='\\\\?\\'+str((q/r['Copia de trabajo']).absolute())
            try:
                with open(loc,'rb') as src: data=src.read(30*1024*1024+1)
                if len(data)>30*1024*1024:raise ValueError()
                h=hashlib.sha256(data).hexdigest()
            except Exception:
                counts['No abierta']+=1
                w.writerow(list(map(esc,['',r['Contrato'],r['Carpeta'],r['Ruta original'],r['Miembro en paquete'],r['Copia de trabajo'],'No abierta','','',''])))
                continue
            if h in previous:continue
            if h in seen:
                counts['Copia identica']+=1
                continue
            seen.add(h)
            try: lines=m.word(data)
            except Exception: lines=None
            state='Error OCR' if lines is None else 'Sin texto OCR' if not lines else 'OCR con texto'
            s=' '.join(lines or [])
            hits={}
            for k in range(0,len(s),600):
                piece=s[max(0,k-100):k+740]
                hit=matches(piece,d)
                if hit and hit[0]!='termino_generico':hits.setdefault(hit[0],piece)
            lh=matches(label(r),d)
            labelhit=lh[0] if lh and lh[0]!='termino_generico' else ''
            counts[state]+=1
            counts['Alerta OCR']+=bool(hits)
            counts['Alerta rotulo']+=bool(labelhit)
            counts['Con contrato por rotulo']+=bool(r['Contrato'])
            raw=re.sub(r'(?<!\w)\+?\d[\d .-]{7,}\d(?!\w)','[numero omitido]',' | '.join(hits.values()))
            w.writerow(list(map(esc,[h,r['Contrato'],r['Carpeta'],r['Ruta original'],r['Miembro en paquete'],r['Copia de trabajo'],state,labelhit,', '.join(hits),raw])))
            f.flush()
            if len(seen)%50==0:print(len(seen),dict(counts),flush=True)
    finally:m.close()
summary={'unicos':len(seen),'rutas_consideradas':candidates,'inventario_rutas':len(rows),'conteos':dict(counts)}
(o/'resumen_ocr_fotos_sueltas_reanudacion.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
print(summary)

