import csv, datetime as dt, collections as C, html, json, os, re, unicodedata as ud, zipfile, sqlite3, warnings, logging
from pathlib import Path, PureWindowsPath
import pypdfium2 as pdfium
from pypdf import PdfReader
from xml.etree import ElementTree as X

P=Path(__file__).resolve().parents[1]
Q=P/'data/preparados/CPS_2025'; R=P/'data/brutos/CONSOLIDADO_CRUDO'
O=P/'data/salidas/03_conciliacion_documental_cps'
N=P/'notebooks/03_CONCILIACION_DOCUMENTAL_CPS.ipynb'
logging.getLogger('pypdf').setLevel(logging.CRITICAL)
def long(p):return '\\\\?\\'+str(p.absolute())
def norm(s):
 return re.sub(r'\s+',' ',''.join(c for c in ud.normalize('NFKD',s.casefold()) if not ud.combining(c)).replace('_',' ')).strip()
def k(s):
 m=re.fullmatch(r'\s*(?:cps\s*[-_ ]\s*)?0*(\d+)\s*[-_/]\s*(?:20)?(\d{2})\s*',s,re.I)
 return '-'.join(m.groups()) if m else ''
def codehits(s):
 return {'-'.join(x) for x in re.findall(r'(?<!\d)0*(\d{2,5})\s*[-_]\s*(?:20)?(25)(?!\d)',s)}
def rows(p):
 if not p.is_file() or not p.stat().st_size:return []
 with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def write(n,data,fields=None):
 dst=O/(n+'.csv'); tmp=dst.with_suffix('.tmp')
 if fields is None:fields=list(data[0])
 with tmp.open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader()
  for x in data:w.writerow({a:("'"+b if isinstance(b,str) and b and b[0] in '=+-@' else b) for a,b in x.items()})
 os.replace(tmp,dst)
cats={
 'Estudios previos':r'\bestudios?\s+(?:y documentos\s+)?previ[oa]s?\b',
 'Minuta del contrato':r'\bminuta\b|\bcontrato\s+(?:electronico|de prestacion de servicios|cps)\b',
 'Designación de supervisor':r'\b(?:designacion|nombramiento|asignacion|comunicacion)\b.{0,55}\bsupervis(?:or|ora|ion)\b|\bmemorando\s+de\s+supervision\b',
 'Informe de actividades':r'\binformes?\b.{0,38}\b(?:de\s+activ(?:idad(?:es)?)?|de\s+gestion|del\s+contratista|de\s+ejecucion)\b',
 'Entregables o evidencias':r'\b(?:entregables?|registro\s+fotografico|evidencia(?:s)?|anexos?\s+(?:de\s+)?(?:evidencia|actividades))\b',
 'Informe de supervisión':r'\binformes?\b.{0,24}\b(?:de\s+supervision|del\s+supervisor|de\s+seguimiento\s+y\s+supervision)\b',
 'Cuenta de cobro':r'\bcuentas?\s+(?:de\s+)?cobro\b',
 'Orden de pago':r'\b(?:orden(?:es)?\s+(?:de\s+)?pago|orden(?:es)?\s+de\s+desembolso)\b',
 'Comprobante de egreso':r'\b(?:comprobantes?\s+(?:de\s+)?egresos?|comprobantes?\s+(?:de\s+)?pagos?)\b',
}
def identify(s):
 t=norm(s); return [a for a,b in cats.items() if re.search(b,t)]
def heading(s):
 lines=[norm(v) for v in s[:2800].splitlines() if v.strip()]
 hits=[]
 for line in lines[:16]:
  if len(line)>160:continue
  for c in identify(line):
   if c not in hits:hits.append(c)
 return hits
def yr(v):
 if not v:return None
 v=v.strip()
 m=re.fullmatch(r'(?:D:)?(\d{4})(\d{2})?(\d{2})?(\d{2})?(\d{2})?(\d{2})?(?:Z|[+-](?:[01]\d|2[0-3])(?:\x27?[0-5]\d\x27?)?)?',v)
 try:
  if m:
   a,b,c,d,e,f=m.groups();return dt.datetime(int(a),int(b or 1),int(c or 1),int(d or 0),int(e or 0),int(f or 0)).year
  if re.fullmatch(r'\d{4}-\d{2}',v):return dt.date.fromisoformat(v+'-01').year
  return dt.datetime.fromisoformat(v.replace('Z','+00:00')).year
 except ValueError:return None
assert yr('D:2025')==2025 and yr('D:20261301') is None and yr('D:20251231233000-05\x2700\x27')==2025
assert identify('Informe de supervisión')==['Informe de supervisión']
assert identify('Designación del supervisor')==['Designación de supervisor']
assert identify('Cuenta de cobro')==['Cuenta de cobro']
XMP='{http://ns.adobe.com/xap/1.0/}CreateDate'
def xml(b):
 if len(b)>2_000_000 or re.search(br'<!DOCTYPE|<!ENTITY',b,re.I):raise ValueError('XML no evaluable')
 return X.fromstring(b)
def docx(p):
 with zipfile.ZipFile(long(p)) as z:
  with z.open('word/document.xml') as f:s=f.read(140000).decode('utf-8','ignore')
  text='\n'.join(' '.join(re.findall(r'<w:t(?:\s[^>]*)?>([^<]*)</w:t>',v)) for v in s.split('</w:p>')[:30])
  a=''
  if 'docProps/core.xml' in z.namelist():
   if z.getinfo('docProps/core.xml').file_size>2_000_000:raise ValueError('XML no evaluable')
   a=xml(z.read('docProps/core.xml')).findtext('{http://purl.org/dc/terms/}created') or ''
 return text,a
def first(p,e,n):
 if n==0:return [],'Archivo vacío',''
 if e not in {'.pdf','.docx'}:return [],'Formato sin lector en este corte',''
 try:
  if e=='.pdf':
   with open(long(p),'rb') as f:
    with pdfium.PdfDocument(f,autoclose=False) as d:
     if not len(d):return [],'Sin páginas',''
     page=d[0]
     try:
      tp=page.get_textpage()
      try:s=tp.get_text_bounded()
      finally:tp.close()
     finally:page.close()
   a=''
  else:s,a=docx(p)
  return heading(s),'Leído' if len(s.strip())>=25 else 'Sin texto suficiente',a
 except Exception:return [],'No se pudo abrir',''
def dates(p,e,st,a=''):
 b=[]; source='PDF /CreationDate y XMP' if e=='.pdf' else 'Word dcterms:created'
 if e not in {'.pdf','.docx'}:return '','','','Formato sin lector',''
 if st in {'Archivo vacío','No se pudo abrir','Sin páginas'}:return a,'','','No legible',source
 xmperr=False
 if e=='.pdf':
  try:
   with open(long(p),'rb') as f:
    d=PdfReader(f,strict=False)
    if d.is_encrypted and not d.decrypt(''):return '','','','PDF protegido',source
    md=d.metadata
    a=str(md.get('/CreationDate')) if md and '/CreationDate' in md else ''
    try:
     ref=d.root_object.get('/Metadata')
     if ref:
      t=xml(ref.get_object().get_data())
      b=list(dict.fromkeys([n.text.strip() for n in t.iter(XMP) if n.text and n.text.strip()]+[n.attrib[XMP] for n in t.iter() if XMP in n.attrib]))
    except Exception:xmperr=True
  except Exception:return a,'','','Metadatos no legibles',source
 yy={yr(v) for v in [a]+b if v}; good=yy-{None}
 if len(good)>1:st='Discordancia interna'; y=''
 elif xmperr:st='XMP no verificable'; y=''
 elif None in yy:st='Fecha no utilizable'; y=''
 elif not good:st='Sin fecha interna'; y=''
 else:y=next(iter(good));st='2025' if y==2025 else 'Fuera de 2025'
 return a,' | '.join(b),y,st,source

def grid(records,fields=None):
 if fields is None:fields=list(records[0]) if records else []
 if not records:return '<p>No se encontraron filas en esta categoría.</p>'
 esc=lambda s:html.escape(str(s if s is not None else ''))
 return '<div style="overflow:auto;max-height:520px"><table style="font-family:Arial;font-size:12px;text-align:left"><thead><tr>'+''.join('<th>'+esc(a)+'</th>' for a in fields)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+esc(x.get(a,''))+'</td>' for a in fields)+'</tr>' for x in records)+'</tbody></table></div>'
def bars(d,den):
 z='<div style="font-family:Arial;max-width:820px;margin:10px 0">'
 for j,(a,b) in enumerate(d.items()):
  z+=f'<div style="margin:10px 0"><b>{html.escape(a)}: {b:,}</b><div style="width:100%;background:#edf2f5"><div style="width:{min(100,100*b/max(1,den)):.1f}%;height:12px;background:{"#007c83" if j%2==0 else "#215284"}"></div></div></div>'
 return z+'</div>'
def detail(title,r,fields=None):
 return f'<details style="margin:12px 0"><summary><b>{html.escape(title)} ({len(r):,})</b></summary>{grid(r,fields)}</details>'
def notebook(summary,section_html):
 cells=[]
 def add(typ,txt,output=None):
  i=len(cells)+1;c=dict(cell_type=typ,id=f'c{i:02}',metadata={},source=txt.splitlines(keepends=True))
  if typ=='code':
   c.update(execution_count=i,outputs=[dict(output_type='display_data',metadata={},data={'text/html':output})])
  cells.append(c)
 add('markdown','# Auditoría CPS: conciliación de SECOP II y diagnóstico documental\n\n**Alcaldía Distrital de Barrancabermeja | contratos firmados entre el 1 de septiembre y el 15 de octubre de 2025.**\n\nEl análisis parte de la fuente oficial, contrasta el material entregado e identifica qué documentación existe y qué requiere revisión. No califica conductas ni convierte un vacío documental en prueba de incumplimiento. Fuente: [SECOP II, Contratos Electrónicos, Datos Abiertos del Gobierno de Colombia](https://www.datos.gov.co/Estad-sticas-Nacionales/SECOP-II-Contratos-Electr-nicos/jbjy-vk9h/about_data).')
 headings=[
  ('1. ¿Cuáles contratos están en Datos Abiertos y cuáles no coinciden?', 'Comparo por identificador oficial de contrato, no por nombre del contratista. La presencia en SECOP II y la presencia en el material entregado son preguntas distintas. Los listados desplegables incluyen número, nombre y motivo.'),
  ('2. ¿Qué carpetas están vacías y qué documentos se identificaron?', 'Cada carpeta tiene una fila y nueve verificaciones: las ocho familias solicitadas, con entregables y evidencias en una columna aparte. La presencia se distingue por encabezado o por nombre. «No identificado» significa que la revisión de texto inicial y nombres no lo encontró; no equivale a ausencia definitiva. Una carpeta con un paquete problemático o un escaneo puede contener soportes aún no verificables.'),
  ('3. ¿Qué informes tienen fecha interna de creación fuera de 2025?', 'El año procede de metadatos internos del archivo, no de la fecha de descarga, modificación o del periodo que figura en el informe. Registro por separado PDF y Word, y distingo encabezado compatible de candidato por nombre. Una fecha atípica no demuestra cuándo se redactó por primera vez ni que se alterara el documento.'),
  ('4. ¿Qué inconsistencias y limitaciones merecen atención primero?', 'Separo paquetes no legibles, vínculos ambiguos, copias idénticas y escaneos pendientes. No calculo informes faltantes por periodo sin un índice confiable de cuentas o radicados esperados.')]
 for i,(title,desc) in enumerate(headings,1):
  add('markdown','## '+title+'\n\n'+desc)
  add('code',f"""from pathlib import Path
from IPython.display import display, HTML
proyecto = next((p for p in [Path.cwd(), *Path.cwd().parents] if (p/'data/salidas/03_conciliacion_documental_cps').is_dir()), None)
if proyecto is None:
    raise RuntimeError('Abre la carpeta del proyecto en VS Code.')
display(HTML((proyecto/'data/salidas/03_conciliacion_documental_cps/seccion_{i}.html').read_text(encoding='utf-8')))
""",section_html[i-1])
 add('markdown','## Reproducir y consultar el detalle\n\nLos archivos CSV, la consulta oficial y las tablas HTML se guardan en data/salidas/03_conciliacion_documental_cps. Se puede consultar el cuaderno con el entorno .venv del proyecto. La generación se ejecuta con el intérprete local que dispone de pypdf y pypdfium2. No modifica la carpeta de originales.')
 doc=dict(cells=cells,metadata=dict(kernelspec=dict(display_name='Python 3',language='python',name='python3'),language_info=dict(name='python')),nbformat=4,nbformat_minor=5)
 t=N.with_suffix('.tmp');t.write_text(json.dumps(doc,ensure_ascii=False,indent=1),encoding='utf-8');os.replace(t,N)

assert (Q/'resumen.json').is_file(), 'La extracción todavía no cerró'
O.mkdir(parents=True,exist_ok=True)
S=json.loads((Q/'resumen.json').read_text(encoding='utf-8'))
M=rows(Q/'manifiesto.csv'); I=rows(Q/'incidencias.csv')
assert S['counts']['originales_encontrados']==18091
assert len(M)==S['counts']['suelto']+S['counts']['miembro']
for group,n in C.Counter(Path(r['ruta_preparada']).parts[0] for r in M).items():
 expected=sum(e['cantidad'] for e in S['ext'] if e['grupo']==group)
 found=sum(len(fs) for _,__,fs in os.walk(long(Q/group),onerror=lambda e: (_ for _ in ()).throw(e)))
 assert n==expected==found,(group,n,expected,found)
B=rows(P/'data/salidas/01_universo_cps/base_cps_periodo.csv')
assert len(B)==len({x['id_contrato'] for x in B})==1127
bykey={k(x['numero_contrato']) or k(x['referencia_contrato']):x for x in B}
assert len(bykey)==1127 and '' not in bykey
baseids={x['id_contrato'] for x in B}
of=O/'secop_consulta_actual.json'
if of.is_file():
 js=json.loads(of.read_text(encoding='utf-8-sig')); official=js['datos']; source='Consulta directa · '+js['fecha_utc']; assert len(official)==js['filas']
else:
 f=P/'data/brutos/secop_ii/jbjy-vk9h_20261212T154404Z/contratos_cps_periodo.jsonl'
 official=[json.loads(x) for x in f.read_text(encoding='utf-8-sig').splitlines() if x.strip()]
 source='Última descarga oficial local · 12 dic. 2026, 10:44 Colombia (consulta nueva no disponible)'
off={x['id_contrato']:x for x in official if x.get('id_contrato')}
assert len(off)==len(official)
names={a:x['contratista'] for a,x in bykey.items()}
F={x.name for x in os.scandir(long(R)) if x.is_dir(follow_symlinks=False)}
raw=C.Counter()
for d,ds,fs in os.walk(long(R),onerror=lambda e: (_ for _ in ()).throw(e)):
 parts=Path(os.path.relpath(d,long(R))).parts
 if parts and parts[0] in F:raw[parts[0]]+=len(fs)
def carpeta(rel):
 t=PureWindowsPath(rel).parts;return t[0] if len(t)>1 else '(archivos sueltos)'
FM=C.defaultdict(list)
for n in sorted(F):
 if k(n):FM[k(n)].append(n)
direct=set(FM)&bykey.keys()
hints=C.defaultdict(set); foldercats=C.defaultdict(lambda:C.defaultdict(C.Counter)); issues=C.Counter(carpeta(x['ruta_original']) for x in I)
formats=C.Counter(x['extension_final'] or '(sin extensión)' for x in M)
states=C.Counter(); reports=[]; evidence=[]; folreports=C.Counter(); good_reports=C.Counter(); tried=C.Counter(); files=C.Counter(); formats_by=C.defaultdict(C.Counter)
focus=set('.pdf .docx .doc .rtf .odt .docm'.split())
L=sqlite3.connect(O/'lectura_encabezados.sqlite')
L.execute('CREATE TABLE IF NOT EXISTS cache (id TEXT PRIMARY KEY, valor TEXT NOT NULL)')
prior=rows(P/'data/salidas/02_diagnostico_cps/informes_candidatos.csv')
# Reuse dates by physical provenance only; no timestamp from Windows is substituted.
prior_dates={(x['ruta_original'],x['miembro'],x['ordinal'],x['extension']):x for x in prior if x.get('estado_fecha')}
for j,x in enumerate(M,1):
 rel=x['ruta_original']; member=x['cadena_de_paquetes_y_miembro'];f=carpeta(rel); e=x['extension_final']; name=re.split(r'[\\/]',member.rsplit(' :: ',1)[-1] if member else rel)[-1]
 h=k(f); sig=codehits(name)
 for s in sig & bykey.keys():
  if s not in direct:hints[s].add(f+' / '+name)
 files[f]+=1; formats_by[f][e or '(sin extensión)']+=1
 if e not in focus and e not in {'.xls','.xlsx','.pdf','.jpg','.jpeg','.png','.mp4','.docx','.jfif','.tif','.tiff'}:continue
 if e in {'.jpg','.jpeg','.png','.mp4','.jfif','.tif','.tiff'}:
  tag=['Entregables o evidencias'] if (identify(name) or identify(member.rsplit(' :: ',1)[0] if member else str(PureWindowsPath(rel).parent))) else []
 else:tag=identify(name)
 ph=Q/x['ruta_preparada']; sz=int(x['bytes'])
 heads=[]; st='No aplica al formato'; created=''
 if e in focus:
  cid='h2|'+e+'|'+x['sha256']
  cached=L.execute('SELECT valor FROM cache WHERE id=?',(cid,)).fetchone()
  if cached:heads,st,created=json.loads(cached[0])
  else:
   heads,st,created=first(ph,e,sz)
   L.execute('INSERT OR REPLACE INTO cache VALUES (?,?)',(cid,json.dumps([heads,st,created],ensure_ascii=False)))
  tried[f]+=1;states[st]+=1
  if st!='Leído':good_reports[f]+=1
 if 'Informe de supervisión' in heads and 'Informe de actividades' not in heads and 'Informe de actividades' in tag:tag.remove('Informe de actividades')
 for group in set(tag+heads):
  seen='Por encabezado' if group in heads else 'Por nombre'
  foldercats[f][group][seen]+=1
  evidence.append(dict(carpeta=f,contrato=h if h in bykey else '',familia=group,evidencia=seen,archivo=name,ruta_original=rel,miembro=member,copia=x['ruta_preparada'],sha256=x['sha256'],estado_lectura=st))
 if 'Informe de actividades' in heads or 'Informe de actividades' in tag or (e in focus and re.search(r'\binforme',norm(name)) and not set(tag+heads)&{'Informe de supervisión','Informe de actividades'}):
  conf='Encabezado compatible' if 'Informe de actividades' in heads else 'Candidato por nombre' if 'Informe de actividades' in tag else 'Informe genérico sin clasificar'
  link='Carpeta nominal' if h in bykey and not(sig&bykey.keys()-{h}) else 'Vínculo por confirmar'
  a=b=y=ds=src=''
  if conf!='Informe genérico sin clasificar':
   folreports[f]+=1
   old=prior_dates.get((rel,member,x['orden'] if member else '',e)) or prior_dates.get((rel,member,'',e))
   if old and old['estado_fecha'] not in {'No legible','XMP no verificable'}:
    a,b,y,ds=old['fecha_info_o_word'],old['fecha_xmp'],old['anio'],old['estado_fecha'];src='PDF /CreationDate o XMP' if e=='.pdf' else 'Word dcterms:created' if e=='.docx' else ''
   else:
    did='d2|'+e+'|'+x['sha256']
    saved=L.execute('SELECT valor FROM cache WHERE id=?',(did,)).fetchone()
    if saved:a,b,y,ds,src=json.loads(saved[0])
    else:
     a,b,y,ds,src=dates(ph,e,st,created);L.execute('INSERT OR REPLACE INTO cache VALUES (?,?)',(did,json.dumps([a,b,y,ds,src],ensure_ascii=False)))
  reports.append(dict(contrato=h if h in bykey else '',contratista=names.get(h,'') if link=='Carpeta nominal' else '',carpeta=f,archivo=name,formato=e,año=y,estado_fecha=ds,fecha_literal=a,xmp_literal=b,fuente_fecha=src,tipo_informe=conf,vinculo=link,estado_lectura=st,ruta_original=rel,miembro=member,copia=x['ruta_preparada'],sha256=x['sha256']))
 if j%750==0:
  L.commit();print('AVANCE',j,'de',len(M),flush=True)
L.commit();L.close()
focusreports=[x for x in reports if x['tipo_informe']!='Informe genérico sin clasificar']
linked_confirm={x['contrato'] for x in focusreports if x['vinculo']=='Carpeta nominal' and x['tipo_informe']=='Encabezado compatible'}
years_by_folder=C.defaultdict(C.Counter)
for row in focusreports:years_by_folder[row['carpeta']][row['estado_fecha']]+=1
matrix=[]
for f in sorted(F):
 h=k(f);z=dict(carpeta=f,contrato=h if h in bykey else '',contratista=names.get(h,''),archivos_originales=raw[f],archivos_preparados=files[f],incidencias_paquetes=issues[f],estados_de_lectura_pendientes=good_reports[f],informes_actividades=folreports[f],informes_fecha_2025=years_by_folder[f]['2025'],informes_fecha_otro_año=years_by_folder[f]['Fuera de 2025'],informes_fecha_pendiente=sum(years_by_folder[f].values())-years_by_folder[f]['2025']-years_by_folder[f]['Fuera de 2025'])
 for a in cats:
  c=foldercats[f][a];z[a]=f"Encabezado: {c['Por encabezado']}"+(f"; nombre: {c['Por nombre']}" if c['Por nombre'] else '') if c['Por encabezado'] else (f"Por nombre: {c['Por nombre']}" if c['Por nombre'] else 'No identificado')
 z['familias_no_identificadas']='; '.join(a for a in cats if z[a]=='No identificado')
 matrix.append(z)
registry=[]
def cleanref(s):
 return k(s) or norm(s)
for c,x in sorted(bykey.items()):
 i=x['id_contrato']; q=off.get(i);fs=FM[c]; refs=(q or {}).get('referencia_del_contrato','')
 if not q:
  same=[y['id_contrato'] for y in official if k(y.get('referencia_del_contrato',''))==c]
  s='Referencia coincide con otro ID vigente' if same else 'No devuelto por la consulta oficial'
 else:
  same=[]; sr=x['referencia_contrato']
  s='ID vigente; referencia difiere' if refs and sr and cleanref(refs)!=cleanref(sr) and k(refs)!=c else 'Coincide por ID en la consulta oficial'
 cf='Carpeta nominal con archivos' if any(raw[f] for f in fs) else 'Carpeta nominal vacía' if fs else 'Sin carpeta nominal'
 registry.append(dict(contrato=c,contratista=x['contratista'],id_contrato=i,fuente_base=x['fuente_registro'],estado_secop=s,referencia_base=x['referencia_contrato'],referencia_consulta=refs,otro_id_para_revisar=' | '.join(same),estado_entrega=cf,carpetas=' | '.join(fs),archivos_originales=sum(raw[f] for f in fs),informes_en_carpetas_nominales=sum(folreports[f] for f in fs),otras_rutas_por_verificar=' | '.join(sorted(hints[c])[:10]),cantidad_otras_rutas=len(hints[c])))
new=[]
for i,x in off.items():
 if i in baseids:continue
 new.append(dict(contrato=x.get('referencia_del_contrato',''),contratista=x.get('proveedor_adjudicado',''),id_contrato=i,tipo_documento=x.get('tipodocproveedor',''),alcance='Revisar inclusión como persona natural' if not re.search(r'\bnit\b',norm(x.get('tipodocproveedor',''))) else 'NIT; fuera de la base de personas naturales'))
sec_ex=[x for x in registry if x['estado_secop']!='Coincide por ID en la consulta oficial']
missing=[x for x in registry if x['estado_entrega']!='Carpeta nominal con archivos']
empty=[x for x in matrix if not x['archivos_originales']]
without=[x for x in matrix if x['archivos_originales'] and not x['informes_actividades']]
nonnom=[dict(carpeta=f,archivos=raw[f],codigo=k(f),estado='Código fuera de universo' if k(f) else 'Nombre no normalizado como contrato') for f in sorted(F) if k(f) not in bykey]
outside=[x for x in focusreports if x['estado_fecha']=='Fuera de 2025']
inside=[x for x in focusreports if x['estado_fecha']=='2025']
unlinked=[x for x in focusreports if x['vinculo']!='Carpeta nominal']
unread=[x for x in reports if x['estado_lectura'] not in {'Leído'}]
bysha=C.Counter(x['sha256'] for x in focusreports if x['sha256'])
dups=[x for x in focusreports if bysha[x['sha256']]>1]
rdual=C.defaultdict(set)
for x in focusreports:
 if x['contrato']:rdual[x['sha256']].add(x['contrato'])
cross=[x for x in focusreports if len(rdual[x['sha256']])>1]
for name,data,field in [
 ('cruce_secop_y_entrega',registry,list(registry[0])),('secop_no_devuelto_o_discrepante',sec_ex,list(registry[0])),
 ('secop_ids_fuera_base',new,['contrato','contratista','id_contrato','tipo_documento','alcance']),
 ('contratos_sin_carpeta_o_vacios',missing,list(registry[0])),('carpetas_no_nominales',nonnom,['carpeta','archivos','codigo','estado']),
 ('matriz_documental_por_carpeta',matrix,list(matrix[0])),('carpetas_vacias',empty,list(matrix[0])),('carpetas_sin_informe_identificado',without,list(matrix[0])),
 ('evidencia_clasificacion',evidence,list(evidence[0])),('informes_y_candidatos',reports,list(reports[0])),
 ('informes_2025',inside,list(reports[0])),('informes_fuera_2025',outside,list(reports[0])),('informes_sin_vinculo',unlinked,list(reports[0])),
 ('informes_apertura_pendiente',unread,list(reports[0])),('informes_duplicados_por_huella',dups,list(reports[0])),
 ('misma_huella_distintos_contratos',cross,list(reports[0])),('incidencias_descompresion',I,['ruta_original','cadena','estado','detalle'])]:
 write(name,data,field)
def metric(x):return grid([{'Indicador':k,'Resultado':v} for k,v in x.items()])
sec_metrics={'Fuente y corte':source,'Filas devueltas por la fuente antes del filtro de persona natural':len(official),'Contratos del universo consolidado':len(B),'IDs de la base presentes en la consulta':len(baseids&off.keys()),'IDs de la base no devueltos':len(baseids-off.keys()),'IDs de la consulta no incluidos en la base':len(off.keys()-baseids),'Base con carpeta que coincide por código':len(direct),'Sin carpeta nominal':len(bykey)-len(direct),'Con carpeta nominal vacía':sum(x['estado_entrega']=='Carpeta nominal vacía' for x in registry)}
fam=[]
for a in cats:
 cc=C.Counter('No identificado' if m[a]=='No identificado' else 'Por nombre' if m[a].startswith('Por nombre') else 'Por encabezado' for m in matrix)
 fam.append({'Familia documental':a,'Por encabezado':cc['Por encabezado'],'Solo por nombre':cc['Por nombre'],'No identificada':cc['No identificado']})
sec1=metric(sec_metrics)+bars({'Con carpeta nominal':len(direct),'Sin carpeta nominal':len(bykey)-len(direct)},len(B))+detail('No devueltos o discrepancias de referencia en SECOP II',sec_ex,['contrato','contratista','id_contrato','fuente_base','estado_secop','referencia_consulta','otro_id_para_revisar'])+detail('Filas de la consulta no incluidas en el universo',new)+detail('Contratos sin carpeta nominal o con carpeta nominal vacía',missing,['contrato','contratista','estado_entrega','carpetas','cantidad_otras_rutas','otras_rutas_por_verificar'])+detail('Carpetas no conciliadas por código',nonnom)
sec2=metric({'Carpetas de primer nivel':len(F),'Carpetas sin archivos en su árbol':len(empty),'Carpetas con archivos pero sin informe de actividades identificado':len(without),'Originales revisados por inventario':S['counts']['originales_encontrados'],'Archivos recuperados de paquetes':S['counts']['miembro']})+grid(fam)+bars({x['Familia documental']:x['Por encabezado']+x['Solo por nombre'] for x in fam},len(F))+detail('Carpetas vacías',empty,['carpeta','contrato','contratista','archivos_originales'])+detail('Carpetas con archivos sin informe de actividades identificado',without,['carpeta','contrato','contratista','archivos_originales','incidencias_paquetes','estados_de_lectura_pendientes'])+detail('Matriz por carpeta',matrix,['carpeta','contrato','archivos_originales','informes_actividades',*cats])
fd=C.Counter((x['formato'],x['estado_fecha']) for x in focusreports); counts_y=C.Counter(str(x['año']) for x in outside)
fdrows=[{'Formato':a,'Estado':b,'Archivos':v} for (a,b),v in sorted(fd.items())]
sec3=metric({'Carpetas con informes/candidatos que registran 2025':len({x['carpeta'] for x in inside}),'Carpetas con informes/candidatos que registran otro año':len({x['carpeta'] for x in outside}),'Informes identificados por encabezado':sum(x['tipo_informe']=='Encabezado compatible' for x in focusreports),'Candidatos por nombre':sum(x['tipo_informe']=='Candidato por nombre' for x in focusreports),'Contratos vinculados con encabezado de informe':len(linked_confirm),'Archivos con creación interna de 2025':len(inside),'Archivos con año interno distinto de 2025':len(outside),'Candidatos sin vínculo nominal seguro':len(unlinked),'Archivos sin lectura suficiente o sin lector (incluye genéricos)':len(unread)})+grid(fdrows)+bars(counts_y,max(counts_y.values(),default=1))+detail('Año interno de los informes por carpeta',[m for m in matrix if m['informes_actividades']],['carpeta','contrato','contratista','informes_actividades','informes_fecha_2025','informes_fecha_otro_año','informes_fecha_pendiente'])+detail('Fecha fuera de 2025: listado completo',outside,['contrato','contratista','carpeta','archivo','formato','año','fecha_literal','xmp_literal','tipo_informe','vinculo','ruta_original','miembro'])+detail('Fecha de 2025: listado completo',inside,['contrato','contratista','carpeta','archivo','formato','año','tipo_informe','vinculo'])+detail('Informes sin vínculo confirmado',unlinked,['carpeta','archivo','formato','año','tipo_informe','vinculo','ruta_original'])+detail('Lectura pendiente o no posible',unread,['contrato','carpeta','archivo','formato','estado_lectura','ruta_original','miembro'])
sec4=metric({'Paquetes procesados, incluidos anidados':S['counts']['paquetes_intentados'],'Paquetes leídos en su totalidad':S['counts']['paquetes_leidos_completos'],'Paquetes parciales':S['counts'].get('paquete_parcial',0),'Paquetes que no abrieron':S['counts'].get('paquete_no_legible',0),'Miembros no extraídos':S['counts'].get('miembro_no_extraido',0),'Filas de informes con contenido repetido':len(dups),'Huellas de informe presentes bajo más de un código':sum(len(v)>1 for v in rdual.values()),'Formato técnico frecuente excluido del análisis documental':f"{formats['.php']:,} archivos PHP",'Límite':'El encabezado de primera página no cubre anexos lejanos ni imágenes sin OCR.'})+detail('Incidencias de paquetes y miembros',I,['ruta_original','cadena','estado','detalle'])+detail('Misma huella bajo contratos distintos (cotejar, no imputar)',cross,['contrato','carpeta','archivo','tipo_informe','sha256'])
summary=dict(secop=sec_metrics,carpetas=len(matrix),vacias=len(empty),sin_informe=len(without),encabezados=sum(x['tipo_informe']=='Encabezado compatible' for x in focusreports),candidatos_por_nombre=sum(x['tipo_informe']=='Candidato por nombre' for x in focusreports),fuera=len(outside),dentro=len(inside),años=dict(counts_y),fuera_por_formato=dict(C.Counter(x['formato'] for x in outside)),no_vinculados=len(unlinked),incidencias=len(I),manifestados=len(M),familias=fam,corte_utc=dt.datetime.now(dt.timezone.utc).isoformat())
assert len(registry)==1127 and len(matrix)==len(F)==1082
assert len(inside)+len(outside)<=len(focusreports)
assert len(sec_ex)==sum(x['estado_secop']!='Coincide por ID en la consulta oficial' for x in registry)
sec=[sec1,sec2,sec3,sec4]
for i,t in enumerate(sec,1):
 n=O/f'seccion_{i}.html'; tmp=n.with_suffix('.tmp');tmp.write_text(t,encoding='utf-8');os.replace(tmp,n)
tmp=O/'resumen.tmp';tmp.write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8');os.replace(tmp,O/'resumen.json')
notebook(summary,sec)
print('CIERRE',json.dumps(summary,ensure_ascii=True),flush=True)

