import collections, csv, ctypes as C, hashlib, json, os, re, shutil, stat, sys, uuid, zipfile
from pathlib import Path
P=Path(__file__).resolve().parent.parent
raw=P/'data'/'brutos'/'CONSOLIDADO_CRUDO'
out=P/'data'/'preparados'/'CPS_2025'
if not raw.is_dir() or out.exists(): raise SystemExit("Origen ausente o destino ya existente; no se sobrescribe")
out.mkdir(parents=True)
ext_ok=set(".pdf .doc .docx .rtf .odt .xlsx .xls .xlsb .csv .ppt .pptx .txt .jpg .jpeg .jpe .jfif .png .heic .bmp .tif .tiff .gif .mp4 .mov .webp".split())
pack={'.zip','.rar','.7z','.tar','.gz','.tgz'}
G=1024**3; max_item=12*G; max_total=95*G
L=C.CDLL(str(Path(os.environ['SystemRoot'])/'System32'/'archiveint.dll'))
def bind(n,args,res):
    f=getattr(L,n);f.argtypes=args;f.restype=res;return f
V=C.c_void_p; I=C.c_int; S=C.c_size_t
new=bind('archive_read_new',[],V); free=bind('archive_read_free',[V],I)
filters=bind('archive_read_support_filter_all',[V],I); formats=bind('archive_read_support_format_all',[V],I)
op=bind('archive_read_open_filename_w',[V,C.c_wchar_p,S],I); nxt=bind('archive_read_next_header',[V,C.POINTER(V)],I)
nm=bind('archive_entry_pathname_w',[V],C.c_wchar_p); typ=bind('archive_entry_filetype',[V],I)
size=bind('archive_entry_size',[V],C.c_int64)
hard=bind('archive_entry_hardlink',[V],C.c_char_p); sym=bind('archive_entry_symlink',[V],C.c_char_p)
read=bind('archive_read_data',[V,V,S],C.c_ssize_t); er=bind('archive_error_string',[V],C.c_char_p)
def reason(a):
    return (er(a) or b'error de lectura').decode('utf-8','replace')
def safe(n):
    # Member paths are never used as paths on disk: only a sanitized basename.
    n=re.split(r'[/\\]',n)[-1]
    n=re.sub(r'[<>:"/\\|?*\x00-\x1f]','_',n).strip(' .') or 'sin_nombre'
    s=Path(n).suffix
    if len(s)>12: return n[:90]
    return (n[:-len(s)] if s else n)[:85]+s
def win(p): return '\\\\?\\'+str(p.absolute())
def detected(f,e):
    with open(f,'rb') as g: h=g.read(1024)
    if not h: return e,'vacio'
    if h.startswith(b'PK\x03\x04') or h.startswith(b'PK\x05\x06'):
        if e in pack|{'.doc','.docx','.docm','.xlsx','.xlsm','.xls','.ppt','.pptx',''}:
            try:
                with zipfile.ZipFile(f) as z:
                    types=set(z.namelist())
                    if 'word/document.xml' in types:
                        return ('.docm','macros_no_abrir') if 'word/vbaProject.bin' in types else ('.docx','firma')
                    if 'xl/workbook.xml' in types:
                        return ('.xlsm','macros_no_abrir') if 'xl/vbaProject.bin' in types else ('.xlsx','firma')
                    if 'ppt/presentation.xml' in types:
                        return ('.pptm','macros_no_abrir') if 'ppt/vbaProject.bin' in types else ('.pptx','firma')
                    if e in {'.docx','.xlsx','.pptx'}: return '.zip','contenedor_sin_estructura_ofimatica'
            except (OSError,zipfile.BadZipFile,ValueError):return e,'contenedor_no_legible'
        if e in {'.odt','.xlsb','.docm','.xlsm','.pptm'}:return e,'formato_contenedor'
        return '.zip','firma'
    if h.startswith(b'Rar!\x1a\x07'):return '.rar','firma'
    if h.startswith(b"7z\xbc\xaf\x27\x1c"):return '.7z','firma'
    if b'%PDF-' in h and (e=='.pdf' or h.lstrip().startswith(b'%PDF-')):return '.pdf','firma'
    if h.startswith(b'\xff\xd8\xff'):return (e if e in {'.jpeg','.jpg','.jfif','.jpe'} else '.jpg'),'firma'
    if h.startswith(b'\x89PNG\r\n\x1a\n'):return '.png','firma'
    if h.lstrip().startswith(b'{\\rtf'):return '.rtf','firma'
    if e in {'.doc','.xls','.ppt'} and h.startswith(b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'):return e,'office_heredado'
    if e in {'.pdf','.doc','.docx','.xlsx','.pptx'}:return e,'firma_no_confirmada'
    return e,'extension'
fmt=collections.Counter(); counts=collections.Counter(); total=0; number=0
records=open(out/'manifiesto.csv','x',encoding='utf-8-sig',newline='')
inc=open(out/'incidencias.csv','x',encoding='utf-8-sig',newline='')
w=csv.writer(records); w.writerow(['ruta_original','cadena_de_paquetes_y_miembro','orden','ruta_preparada','bytes','sha256','extension_original','extension_final','validacion','estado'])
j=csv.writer(inc);j.writerow(['ruta_original','cadena','estado','detalle'])
def issue(rel,chain,status,msg):
    counts[status]+=1;j.writerow([rel,chain,status,str(msg)[:500]]);inc.flush()
def emit(read_block,rel,chain,name,ix,declared,level,top):
    global number,total
    if declared < 0 or declared > max_item: raise ValueError('tamano declarado fuera del limite')
    number+=1
    e=Path(name).suffix.lower()
    tmp=out/'_temporal'/f'{number:07d}.part'; tmp.parent.mkdir(exist_ok=True)
    h=hashlib.sha256(); sz=0
    try:
        with open(tmp,'xb') as f:
            while True:
                b=read_block()
                if not b:break
                sz+=len(b);total+=len(b)
                if sz>max_item or total>max_total:raise ValueError('limite de volumen alcanzado')
                f.write(b);h.update(b)
        if sz!=declared:raise ValueError(f'tamano extraido {sz} no coincide con declarado {declared}')
        actual,val=detected(tmp,e)
        cat=('paquetes' if actual in pack else 'analisis' if actual in ext_ok and val not in {'vacio','firma_no_confirmada','contenedor_no_legible','macros_no_abrir'} else 'separados')
        base=safe(name)
        if actual!=e and actual:base=(base[:-len(Path(base).suffix)] if Path(base).suffix else base)+actual
        dest=out/cat/(top or '_raiz')/f'{number:07d}_{base}'
        dest.parent.mkdir(exist_ok=True,parents=True)
        if dest.exists():raise FileExistsError(dest)
        tmp.rename(dest)
        fmt[cat,actual or '(sin extension)']+=1
        state='miembro' if chain else 'suelto'
        counts[state]+=1
        w.writerow([rel,chain,ix,str(dest.relative_to(out)),sz,h.hexdigest(),e,actual,val,state])
        if number%100==0:records.flush()
        if actual in pack:
            if level<5: unpack(dest,rel,chain,level+1,top)
            else:issue(rel,chain,'anidamiento_pendiente','limite de cinco niveles')
    finally:
        if tmp.exists():tmp.unlink()
def unpack(path,rel,chain,level,top):
    counts['paquetes_intentados']+=1
    a=new()
    label=chain or rel
    ok=True
    try:
        filters(a);formats(a)
        if op(a,win(path),1024*1024)!=0:
            issue(rel,label,'paquete_no_legible',reason(a));return
        entry=V(); ii=0
        while True:
            r=nxt(a,C.byref(entry))
            if r==1:break
            if r!=0:
                issue(rel,label,'paquete_parcial',reason(a));ok=False;break
            ii+=1
            if ii>150000:issue(rel,label,'paquete_parcial','limite de entradas');ok=False;break
            t=typ(entry);name=nm(entry) or 'sin_nombre'
            member=(chain+' :: ' if chain else '')+name
            if t==stat.S_IFDIR:continue
            if t!=stat.S_IFREG or hard(entry) or sym(entry):
                issue(rel,member,'entrada_no_regular','enlace o tipo especial no materializado');continue
            buf=C.create_string_buffer(1024*1024)
            def get():
                n=read(a,buf,len(buf))
                if n<0:raise OSError(reason(a))
                return buf.raw[:n] if n else b''
            try:emit(get,rel,member,name,ii,size(entry),level,top)
            except (OSError,ValueError,UnicodeError) as ex:
                issue(rel,member,'miembro_no_extraido',ex);ok=False
        counts['paquetes_leidos_completos' if ok else 'paquetes_con_limite_o_error']+=1
    finally:free(a)
def walk_error(e):issue(str(e.filename or ''),'','error_inventario',e)
for folder,dirs,files in os.walk(win(raw),onerror=walk_error):
    dirs[:]=sorted(d for d in dirs if not (os.lstat(os.path.join(folder,d)).st_file_attributes&1024))
    for n in sorted(files):
        f=Path(folder)/n
        rel=os.path.relpath(str(f),win(raw))
        parts=Path(rel).parts
        top=safe(parts[0]) if len(parts)>1 else '_raiz'
        counts['originales_encontrados']+=1
        if os.lstat(f).st_file_attributes&1024:
            issue(rel,'','entrada_no_regular','punto de reanalisis');continue
        try:
            if Path(n).suffix.lower() in pack:
                unpack(Path(str(f)[4:]),rel,'',1,top)
                continue
            with open(f,'rb') as g: emit(lambda:g.read(1024*1024),rel,'',n,0,f.stat().st_size,0,top)
        except (OSError,ValueError,UnicodeError) as ex:issue(rel,'','original_no_copiado',ex)
        if counts['originales_encontrados']%2000==0:
            print('PROGRESO',dict(counts),flush=True)
records.close();inc.close()
summary=dict(counts=dict(counts),ext=[{'grupo':g,'extension':e,'cantidad':v} for (g,e),v in fmt.most_common()],bytes_escritos=total)
(out/'resumen.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
print('RESUMEN',json.dumps(summary,ensure_ascii=True),flush=True)

