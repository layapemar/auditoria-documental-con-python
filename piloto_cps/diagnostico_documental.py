import collections as C,csv,datetime as D,html,json,logging,os,re,sys,unicodedata as U,zipfile
from pathlib import Path
from xml.etree import ElementTree as X
from pypdf import PdfReader
P=Path(__file__).resolve().parents[1]
R=P/'data/brutos/CONSOLIDADO_CRUDO'; Q=P/'data/preparados/CPS_2025'
O=P/'data/salidas/02_diagnostico_cps'; N=P/'notebooks/02_DIAGNOSTICO_DOCUMENTAL_CPS.ipynb'
logging.getLogger('pypdf').setLevel(logging.ERROR)
def long(p):return '\\\\?\\'+str(p.absolute())
def norm(s):return re.sub(r'\s+',' ',''.join(x for x in U.normalize('NFKD',s.lower()) if not U.combining(x)).replace('_',' ').replace('-',' '))
def key(s):
 m=re.fullmatch(r'\s*(?:CPS[- _]*)?0*(\d+)\s*[-_/]\s*(?:20)?(\d{2})\s*',s,re.I)
 return '-'.join(m.groups()) if m else ''
def signals(s):return {'-'.join(x) for x in re.findall(r'(?<!\d)0*(\d{2,5})\s*[-_]\s*(?:20)?(25)(?!\d)',s)}
doc={'.pdf','.docx','.doc','.rtf','.odt','.docm'}
archive={'.zip','.rar','.7z','.tar','.gz'}
img=set('.jpg .jpeg .jpe .png .jfif .heic .tif .tiff .bmp .gif .webp'.split())
rules=[
 ('Supervisión',r'\bsupervision\b|informe.{0,18}supervisor'),
 ('Informe de actividades',r'\binformes?\b.{0,25}\b(?:activ(?:idad(?:es)?)?|gestion|ejecucion|contratista|mensual)\b'),
 ('Cuenta de cobro',r'cuentas?\s+(?:de\s+)?cobro'),
 ('Pago o egreso',r'orden.{0,12}\bpago\b|comprobante.{0,12}egreso'),
 ('Seguridad social',r'planilla|seguridad social|\bpila\b'),
 ('Estudio previo / contrato',r'estudios?\s+previos?|\bminuta\b|\bcontrato\b'),
 ('Acta',r'\bactas?\b'),
 ('Soporte / evidencia',r'\bevidencias?\b|\bsoportes?\b|registro fotografico'),
 ('Informe genérico',r'\binformes?\b')]
def cat(n,e):
 if e in img:return 'Imagen'
 if e in archive:return 'Comprimido'
 if e in {'.mp4','.avi','.mov'}:return 'Video'
 for k,r in rules:
  if re.search(r,norm(Path(n).stem)):return k
 return 'Otro documento' if e in doc|{'.xlsx','.xls','.csv'} else 'Otro formato'
def yr(s):
 if not s:return None
 s=s.strip()
 m=re.fullmatch(r'(?:D:)?(\d{4})(\d{2})?(\d{2})?(\d{2})?(\d{2})?(\d{2})?(?:Z|[+-](?:[01]\d|2[0-3])(?:\x27?[0-5]\d\x27?)?)?',s)
 try:
  if m:
   a,b,c,d,e,f=m.groups();return D.datetime(int(a),int(b or 1),int(c or 1),int(d or 0),int(e or 0),int(f or 0)).year
  if re.fullmatch(r'\d{4}-\d{2}',s):return D.date.fromisoformat(s+'-01').year
  return D.datetime.fromisoformat(s.replace('Z','+00:00')).year
 except ValueError:return None
assert yr('D:2025')==2025 and yr('D:20261301') is None and yr('2026-01-01T00:00:00Z')==2026
XMP='{http://ns.adobe.com/xap/1.0/}CreateDate'
def xml(data):
 if len(data)>2_000_000 or re.search(br'<!DOCTYPE|<!ENTITY',data,re.I):raise ValueError('XML fuera de límites')
 return X.fromstring(data)
def titulo(s):
 s=norm(s[:3000])
 x=re.search(r'\binforme\b.{0,35}\b(?:de actividades|de gestion|del contratista|de ejecucion contractual)\b',s[:850])
 y=re.search(r'\binforme\b.{0,22}\b(?:de supervision|del supervisor)\b',s[:850])
 if x and (not y or x.start()<y.start()):return 'Encabezado compatible'
 if y:return 'Supervisión'
 return 'Tipo sin confirmar' if len(s.strip())>=25 else 'Sin texto suficiente'
def readmeta(p,e,sz):
 a=''; b=[]; title=''; xs='No aplica'
 if sz==0:return ['','','Archivo vacío',None,'No legible','']
 if e not in {'.pdf','.docx'}:return ['','','Formato legado o sin lector',None,'Pendiente de lector','']
 try:
  if e=='.pdf':
   with open(long(p),'rb') as f:
    r=PdfReader(f,strict=False)
    if r.is_encrypted and not r.decrypt(''):return ['','','PDF protegido',None,'No legible','']
    m=r.metadata
    if m and '/CreationDate' in m:a=str(m.get('/CreationDate'))
    xs='Leído'
    try:
     ref=r.root_object.get('/Metadata')
     if ref:
      t=xml(ref.get_object().get_data())
      b=list(dict.fromkeys([n.text.strip() for n in t.iter(XMP) if n.text and n.text.strip()]+[n.attrib[XMP] for n in t.iter() if XMP in n.attrib]))
     else:xs='Sin XMP'
    except Exception:xs='XMP no legible'
    try:title=titulo(r.pages[0].extract_text() or '') if sz<80*1024**2 and len(r.pages) else 'Primera página pendiente'
    except Exception:title='Primera página no legible'
  else:
   with zipfile.ZipFile(long(p)) as z:
    if 'docProps/core.xml' in z.namelist():
     if z.getinfo('docProps/core.xml').file_size>2_000_000:raise ValueError('XML fuera de límites')
     a=xml(z.read('docProps/core.xml')).findtext('{http://purl.org/dc/terms/}created') or ''
    with z.open('word/document.xml') as f:s=f.read(100000).decode('utf-8','ignore')
    title=titulo(' '.join(re.findall(r'<w:t(?:\s[^>]*)?>([^<]*)</w:t>',s)))
 except Exception as ex:return [a,' | '.join(b),type(ex).__name__,None,'No legible',xs]
 yy={yr(v) for v in [a]+b if v}; good=yy-{None}; y=None
 if len(good)>1:st='Discordancia interna'
 elif xs=='XMP no legible':st='XMP no verificable'
 elif None in yy:st='Fecha no utilizable'
 elif not good:st='Sin fecha interna'
 else:y=next(iter(good));st='2025' if y==2025 else 'Fuera de 2025'
 return [a,' | '.join(b),title,y,st,xs]
def dump(n,rr,fields):
 t=O/(n+'.tmp')
 with t.open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader()
  for r in rr:w.writerow({k:("'"+v if isinstance(v,str) and v and v[0] in '=+-@' else v) for k,v in r.items()})
 os.replace(t,O/(n+'.csv'))
def rows(f):
 if not f.exists() or not f.stat().st_size:return []
 with f.open(encoding='utf-8-sig',newline='') as x:return list(csv.DictReader(x))
sections=[
 ('corte','Corte del inventario','Distingo archivos entregados, documentos extraídos y el estado de la descompresión.'),
 ('contratos','1. Universo contractual y carpetas','Cruzo las llaves normalizadas del universo SECOP II con las carpetas. Las coincidencias en nombres o rutas se dejan pendientes de confirmación. Detalle: cobertura_contratos.csv.'),
 ('documentos','2. Documentos de la entrega','Clasificación inicial por nombre y formato. Los 18.091 archivos entregados no son 18.091 informes. Detalle por carpeta: carpetas.csv.'),
 ('informes','3. Informes de actividades','Separo nombres compatibles, encabezados compatibles, informes genéricos, supervisión y documentos con un vínculo pendiente. Un encabezado no sustituye la revisión integral. Detalle: informes_candidatos.csv.'),
 ('fechas','4. Fecha interna de creación','Uso el año indicado en PDF Info o XMP, y por separado en Word DOCX la propiedad interna de creación. No sustituyo por fechas de Windows, descarga, modificación ni por el periodo escrito en el informe. Fuera de 2025 es una alerta de revisión, no prueba de alteración. Detalle: fechas_fuera_2025.csv.'),
 ('excepciones','5. Vacíos y limitaciones','No ver un documento en esta entrega no implica que no exista. Los faltantes por periodo requieren un índice de informes esperados, no una aproximación por meses de contrato. Detalle: pendientes_cobertura.csv e informes_sin_vinculo.csv.')
]
setup="""from pathlib import Path
import html, json
p = next((x for x in [Path.cwd(), *Path.cwd().parents] if (x / 'data/brutos/CONSOLIDADO_CRUDO').is_dir()), None)
if p is None:
    raise RuntimeError('Abre la carpeta del proyecto auditoria_informes_cps.')
s = json.loads((p/'data/salidas/02_diagnostico_cps/resumen.json').read_text(encoding='utf-8'))
def tabla(d):
    tr = ''.join(f'<tr><td>{html.escape(str(k))}</td><td>{html.escape(str(v))}</td></tr>' for k,v in d.items())
    return '<table style="font-family:Arial"><thead><tr><th>Indicador</th><th>Resultado</th></tr></thead><tbody>'+tr+'</tbody></table>'
from IPython.display import display, HTML
"""
def note(res=None):
 cells=[]
 def add(typ,txt,output=None):
  i=len(cells)+1; z=dict(cell_type=typ,id=f'c{i:02}',metadata={},source=txt.splitlines(keepends=True))
  if typ=='code':z.update(execution_count=i if output is not None else None,outputs=[dict(output_type='display_data',metadata={},data={'text/html':output})] if output is not None else [])
  cells.append(z)
 add('markdown','# CPS | diagnóstico documental inicial\n\nPrimero confronto el universo del periodo con la entrega recibida. Después identifico los informes que servirán de base al análisis y separo lo que todavía no puedo verificar. Este corte no contiene hallazgos electorales.')
 add('code',setup)
 for k,title,d in sections:
  add('markdown','## '+title+'\n\n'+d)
  view=None
  if res:
   view='<table style="font-family:Arial"><thead><tr><th>Indicador</th><th>Resultado</th></tr></thead><tbody>'+''.join(f'<tr><td>{html.escape(str(a))}</td><td>{html.escape(str(b))}</td></tr>' for a,b in res[k].items())+'</tbody></table>'
  add('code',f'display(HTML(tabla(s["{k}"])))',view)
 add('markdown','## Actualizar el corte\n\nDesde la raíz del proyecto, ejecutar piloto_cps/diagnostico_documental.py con el intérprete local que tiene pypdf. Volver a ejecutar las celdas de lectura. Los originales no se modifican.')
 obj=dict(cells=cells,metadata=dict(kernelspec=dict(display_name='Python 3',name='python3',language='python'),language_info=dict(name='python')),nbformat=4,nbformat_minor=5)
 t=N.with_suffix('.tmp');t.write_text(json.dumps(obj,ensure_ascii=False,indent=1),encoding='utf-8');os.replace(t,N)
if '--plantilla' in sys.argv:note();sys.exit()
O.mkdir(parents=True,exist_ok=True)
B={key(x['numero_contrato']) or key(x['referencia_contrato']):x for x in rows(P/'data/salidas/01_universo_cps/base_cps_periodo.csv')}
assert "" not in B and len(B)==1127,len(B)
F={x.name:C.Counter() for x in os.scandir(long(R)) if x.is_dir(follow_symlinks=False)}
FM=C.defaultdict(list)
for n in F:
 if key(n):FM[key(n)].append(n)
direct=set(FM)&set(B); hint=C.defaultdict(set)
M=rows(Q/'manifiesto.csv'); exts=C.Counter(); xm=C.Counter(); shapes=C.Counter(); count_member=C.Counter(); errs=[]
rawsha={v['ruta_original']:v['sha256'] for v in M if v.get('estado')=='suelto' and v.get('sha256')}
def item(rel,member,e,sz,copia='',sha='',ordinal=''):
 pp=Path(rel).parts; top=pp[0] if len(pp)>1 else '(raíz)'
 name=re.split(r'[\\/]',member.rsplit(' :: ',1)[-1] if member else rel)[-1]
 k=key(top)
 ss=signals(rel+' '+member)&B.keys()
 if k in B:link='Carpeta nominal' if not(ss-{k}) else 'Código en conflicto'
 elif k: k='';link='Carpeta fuera del universo'
 elif len(ss)==1:k=next(iter(ss));link='Código inferido en ruta';hint[k].add(top)
 else: k='';link='Ambiguo' if ss else 'Sin código'
 return dict(carpeta=top,ruta_original=rel,miembro=member,extension=e,bytes=sz,categoria=cat(name,e),contrato=k,vinculo=link,copia=copia,sha256=sha,ordinal=ordinal)
records=[]
for d,ds,fs in os.walk(long(R),onerror=lambda e:errs.append(type(e).__name__)):
 ds[:]=[x for x in ds if not (os.lstat(os.path.join(d,x)).st_file_attributes&1024)]
 for n in fs:
  a=Path(d)/n; rel=os.path.relpath(str(a),long(R)); e=a.suffix.lower()
  try:sz=a.stat().st_size
  except OSError:sz=-1;errs.append('stat')
  v=item(rel,'',e,sz,sha=rawsha.get(rel,''));records.append(v);exts[e or '(sin extensión)']+=1;shapes[v['categoria']]+=1
  if v['carpeta'] in F:F[v['carpeta']][v['categoria']]+=1
nraw=len(records)
for x in M:
 if x.get('estado')!='miembro' or not x.get('sha256') or not x.get('ruta_preparada'):continue
 e=x['extension_final'];v=item(x['ruta_original'],x['cadena_de_paquetes_y_miembro'],e,int(x['bytes']),x['ruta_preparada'],x['sha256'],x.get('orden',''));records.append(v);xm[e or '(sin extensión)']+=1;count_member[v['carpeta']]+=1
ready=(Q/'resumen.json').exists()
scan=[]
for v in records:
 if v['extension'] in doc and v['categoria'] in {'Informe de actividades','Informe genérico'}:scan.append(v)
print('CORTE_PREVIO',nraw,len(records)-nraw,len(direct),len(scan),flush=True)
cached={}
for i,v in enumerate(scan):
 k=(v['extension'],v['sha256']);p=Q/v['copia'] if v['miembro'] else R/v['ruta_original']
 if k[1] and k in cached:z=cached[k]
 else:
  z=readmeta(p,k[0],v['bytes'])
  if k[1]:cached[k]=z
 v.update(dict(zip(('fecha_info_o_word','fecha_xmp','lectura_encabezado','anio','estado_fecha','estado_xmp'),z)))
 h=v['lectura_encabezado']
 v['estado_informe']=h if h in {'Encabezado compatible','Supervisión'} else ('Candidato por nombre' if v['categoria']=='Informe de actividades' else 'Genérico pendiente')
 if i and i%150==0:print('LECTURAS',i,flush=True)
af=[x for x in scan if x['estado_informe'] in {'Encabezado compatible','Candidato por nombre'}]
linked={x['contrato'] for x in af if x['vinculo']=='Carpeta nominal'}
confirmed={x['contrato'] for x in af if x['vinculo']=='Carpeta nominal' and x['estado_informe']=='Encabezado compatible'}
nonempty={k for k in direct if any(sum(F[n].values()) for n in FM[k])}
def state(k):
 if k in confirmed:return 'Encabezado compatible'
 if k in linked:return 'Candidato por nombre'
 if k in nonempty:return 'Carpeta con archivos; informe no identificado'
 if k in direct:return 'Carpeta nominal vacía'
 if k in hint:return 'Código en otra ruta, por verificar'
 return 'Sin carpeta nominal ni señal de código'
cov=[dict(contrato=k,id_contrato=B[k]['id_contrato'],fuente=B[k]['fuente_registro'],carpetas=' | '.join(FM[k]),otras_rutas=' | '.join(sorted(hint[k])),estado=state(k)) for k in sorted(B)]
frows=[dict(carpeta=n,contrato_nominal=key(n),en_base='sí' if key(n) in B else 'no',archivos_originales=sum(F[n].values()),miembros_leidos=count_member[n],**{x:F[n][x] for x in shapes}) for n in sorted(F)]
fields=list(dict.fromkeys(k for r in records for k in r))
sfecha=[x for x in af if x['estado_fecha']=='Fuera de 2025']
dump('inventario_archivos',records,fields);dump('informes_candidatos',scan,fields)
dump('informes_sin_vinculo',[x for x in af if x['vinculo']!='Carpeta nominal'],fields)
dump('fechas_fuera_2025',sfecha,fields);dump('cobertura_contratos',cov,list(cov[0]))
dump('pendientes_cobertura',[x for x in cov if x['contrato'] not in linked],list(cov[0]));dump('carpetas',frows,list(frows[0]))
dump('formatos',[dict(origen=o,extension=e,cantidad=n) for o,c in [('original',exts),('miembro',xm)] for e,n in c.most_common()],['origen','extension','cantidad'])
I=C.Counter(z['estado'] for z in rows(Q/'incidencias.csv') if z.get('estado'))
ds={}
for lab,e in [('PDF','.pdf'),('DOCX','.docx')]:
 cc=C.Counter(x['estado_fecha'] for x in af if x['extension']==e)
 ds[lab+' · candidatos']=sum(cc.values())
 for k in ('2025','Fuera de 2025','Sin fecha interna','Fecha no utilizable','Discordancia interna','XMP no verificable','No legible'):
  ds[lab+' · '+k]=cc[k]
ds['Años fuera de 2025']=', '.join(f'{k}: {n}' for k,n in sorted(C.Counter(x['anio'] for x in sfecha).items())) or 'Ninguno en este corte'
rep={
'corte':{'Hora UTC':D.datetime.now(D.timezone.utc).isoformat(timespec='seconds'),'Paquetes':'Cierre disponible' if ready else 'Parcial: no hay cierre de la descompresión','Originales inventariados':nraw,'Miembros de paquetes incluidos':len(records)-nraw,'Errores de enumeración':len(errs)},
'contratos':{'Contrato único en base SECOP II':len(B),'Coincidencia nominal de carpeta':len(direct),'Con carpeta nominal y archivos':len(nonempty),'Con carpeta nominal vacía':len(direct-nonempty),'Sin carpeta nominal':len(set(B)-direct),'De estos últimos, código en otra ruta por verificar':len((set(B)-direct)&hint.keys()),'Carpetas de primer nivel':len(F),'Carpetas sin archivos en su árbol':sum(not sum(t.values()) for t in F.values())},
'documentos':{**dict(shapes.most_common()),'Formatos originales más frecuentes':', '.join(f'{e}: {n:,}' for e,n in exts.most_common(10)),'Formatos de miembros disponibles':', '.join(f'{e}: {n:,}' for e,n in xm.most_common(8))},
'informes':{'Candidatos a actividades':len(af),'Encabezados compatibles':sum(x['estado_informe']=='Encabezado compatible' for x in af),'Candidatos solo por nombre':sum(x['estado_informe']=='Candidato por nombre' for x in af),'Contratos con candidato o encabezado en carpeta nominal':len(linked),'Contratos con encabezado compatible en carpeta nominal':len(confirmed),'Candidatos sin vínculo nominal seguro':sum(x['vinculo']!='Carpeta nominal' for x in af),'Informes genéricos por verificar':sum(x['estado_informe']=='Genérico pendiente' for x in scan),'Supervisión separada por encabezado':sum(x['estado_informe']=='Supervisión' for x in scan)},
'fechas':ds,
'excepciones':{'Carpeta nominal con archivos pero sin informe identificado':len(nonempty-linked),'Candidatos en formato legado o sin lector':sum(x['estado_fecha']=='Pendiente de lector' for x in af),'Candidatos no legibles o protegidos':sum(x['estado_fecha']=='No legible' for x in af),'Candidatos sin texto suficiente en encabezado':sum(x['lectura_encabezado']=='Sin texto suficiente' for x in af),'Candidatos con primera página no legible':sum(x['lectura_encabezado']=='Primera página no legible' for x in af),'Incidencias de descompresión al corte':', '.join(f'{k}: {n}' for k,n in I.items()) or 'Ninguna registrada al corte','Faltantes por periodo':'No cuantificados: falta índice de informes esperados y conciliar la entrega'}
}
t=O/'resumen.tmp';t.write_text(json.dumps(rep,ensure_ascii=False,indent=2),encoding='utf-8');os.replace(t,O/'resumen.json');note(rep)
print(json.dumps(rep,ensure_ascii=True),flush=True)

