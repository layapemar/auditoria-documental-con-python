"""Piloto local CPS: inventario, extracción textual y alertas reproducibles."""
import argparse
import csv
import hashlib
import io
import json
import re
import sqlite3
import time
from contextlib import ExitStack
from lectura_local import Motor, extra
import unicodedata
import zipfile
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET

HERE = Path(__file__).resolve().parent
EXT = {".pdf", ".docx", ".doc", ".txt", ".gdoc"}
CONTRACT = re.compile(r"(?<!\d)(\d{1,5})\s*[-_/]\s*(20\d\d|\d\d)(?!\d)")
ID = re.compile(r"\bCO1\.PCCNTR\.\d+\b", re.I)
NEGATION = re.compile(r"\b(?:no\s+(?:se\s+)?(?:asisti[oó]|asist[ií]|particip[oó]|apoy[oó]|prest[oó]|realiz[oó])|se abstuvo de|se prohibe|prohibido)\b", re.I)
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
MAX_BYTES = 100 * 1024 * 1024

def norm(value):
    return " ".join("".join(x for x in unicodedata.normalize("NFKD", value.lower())
                           if not unicodedata.combining(x)).split())

def short_keys(value):
    value = re.sub(r"(?<!\d)(?:20\d{2}[-_]\d{1,2}[-_]\d{1,2}|\d{1,2}[-_]\d{1,2}[-_]20\d{2})(?!\d)", " ", value)
    return {f"{int(m[1]):04d}-{m[2][-2:]}" for m in CONTRACT.finditer(value)}

def universe(path):
    short, ids = {}, {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            key = r["id_contrato"].upper()
            nums = short_keys(r["numero_contrato"])
            if not key or key in ids or len(nums) != 1:
                raise ValueError("Llave del universo ausente, repetida o ambigua")
            num, = nums
            if num in short:
                raise ValueError("Número contractual no unívoco")
            ids[key] = num
            short[num] = key
    return short, ids

def pick(path, short, ids):
    nums = short_keys(str(path))
    exact = {m[0].upper() for m in ID.finditer(str(path))}
    known = {short[n] for n in nums if n in short} | (exact & ids.keys())
    if len(known) == 1 and not (exact - ids.keys()) and not (nums - short.keys()):
        return next(iter(known)), "candidato_por_ruta"
    return "", "identidad_ambigua" if len(known) > 1 or (known and exact) else "sin_cruce_por_ruta"

def category(path):
    n = norm("_".join(path.parts)).replace("_", " ").replace("-", " ")
    name = norm(path.stem).replace("_", " ").replace("-", " ")
    if re.search(r"\binforme (?:de )?(?:supervision|supervisor)\b|\bcomprobante (?:de )?egreso\b|\borden (?:de )?pago\b|\bminuta\b|\bestudios? previos?\b", name):
        return "otro_documento"
    if re.search(r"\binforme\b|\bcuenta(?:s)? (?:de )?cobro\b|\bentregable\b|\bactividades\b|\bevidencias\b", n):
        return "candidato"
    return "tipo_pendiente"

def extract(path, content):
    ext = path.suffix.lower()
    if ext == ".txt":
        return [(f"línea {i}", line) for i, line in enumerate(content.decode("utf-8-sig").splitlines(), 1) if line.strip()], []
    if ext == ".docx":
        units, gaps = [], []
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            items = z.infolist()
            if len(items) > 2000 or sum(x.file_size for x in items) > 150 * 1024 * 1024:
                raise ValueError("Contenedor supera límite de lectura")
            for item in items:
                name = item.filename
                if name.startswith(("word/media/", "word/embeddings/")) and not name.endswith("/"):
                    gaps.append(name)
                if name == "word/document.xml" or re.fullmatch(r"word/(header|footer|footnotes|endnotes)\d*\.xml", name):
                    tree = ET.fromstring(z.read(item))
                    for i, para in enumerate(tree.iter(W + "p"), 1):
                        literal = "".join(t.text or "" for t in para.iter(W + "t"))
                        if literal.strip():
                            units.append((f"{name} · párrafo {i}", literal))
        return units, gaps
    if ext == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(content), strict=False)
        units, gaps = [], []
        for i, page in enumerate(reader.pages, 1):
            try:
                text = page.extract_text() or ""
                for j, line in enumerate(text.splitlines(), 1):
                    if line.strip():
                        units.append((f"página {i} · línea extraída {j}", line))
                if not text.strip():
                    gaps.append(f"página {i}: sin texto; requiere OCR")
                else:
                    gaps.append(f"página {i}: imágenes y lectura visual no verificadas")
            except Exception:
                gaps.append(f"página {i}: error; requiere lectura alternativa")
        return units, gaps
    return [], ["formato requiere exportación o conversión autorizada"]

def matches(text, dic):
    s = norm(text)
    found = {}
    for group, entries in dic["terminos"].items():
        found[group] = [entry for entry in entries if re.search(r"(?<!\w)" + re.escape(norm(entry)) + r"(?!\w)", s)]
    target, context, action, ambiguous = (found[k] for k in ("nombre", "electoral", "accion", "ambiguas"))
    wati = found.get("plataforma_wati", [])
    channel = found.get("canal_whatsapp", [])
    registration = found.get("captacion", [])
    if NEGATION.search(s):
        found["contexto_negacion"] = ["posible negación; revisar el literal"]
    if target:
        found["identidad_por_cotejar"] = ["validar variantes y homónimos"]
        return "alta_mencion_nombre", found
    # Solo dominio visible: "whatidea.io.ejemplo.test" no coincide.
    exact_domain = bool(re.search(r"(?<![\w.-])(?:[a-z0-9-]+\.)*whatidea\.io(?![\w-]|\.[a-z0-9-])", s))
    brand = bool(re.search(r"(?<![\w./-])whatidea(?![\w-]|\.[a-z0-9-])", s))
    variant = found.get("variante_whatidea", [])
    referral = found.get("red_referidos", [])
    leadership = found.get("liderazgo_red", [])
    if exact_domain:
        return "alta_enlace_whatidea", found
    if brand or (variant and (context or registration or referral)):
        return "alta_mencion_whatidea", found
    if registration and referral and (leadership or context):
        return ("alta_red_referidos_electoral" if context else "media_red_referidos_sin_vinculo"), found
    if wati and context and (registration or action):
        return "alta_vinculo_wati_electoral", found
    if wati:
        return "media_wati_sin_vinculo_electoral", found
    if channel and registration:
        return ("alta_canal_inscripcion_electoral" if context else "media_canal_inscripcion_sin_vinculo"), found
    if not (context or ambiguous):
        return None
    if "contexto_negacion" in found:
        return "contexto_negacion", found
    if action and context:
        return "actividad_reportada_por_cotejar", found
    if context or target:
        return "mencion_por_contextualizar", found
    return "termino_generico", found

def write_csv(path, fields, records):
    def safe(val):
        return "'" + val if isinstance(val, str) and val.lstrip().startswith(("=", "+", "-", "@")) else val
    with path.open("x", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fields)
        w.writeheader()
        for r in records:
            w.writerow({k: safe(v) for k, v in r.items()})

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("modo", choices=["inventario", "piloto"])
    ap.add_argument("--origen", required=True, type=Path)
    ap.add_argument("--universo", required=True, type=Path)
    ap.add_argument("--salida", required=True, type=Path)
    ap.add_argument("--max-archivos", type=int, default=30)
    ap.add_argument("--incluir-tipo-pendiente", action="store_true")
    ap.add_argument("--ocr", action="store_true", help="Leer localmente imágenes y páginas escaneadas con Windows")
    ap.add_argument("--idioma", default="es-MX")
    ap.add_argument("--cache", type=Path, help="SQLite local para guardar extracción por huella")
    ap.add_argument("--desde", type=int, default=1, help="Posición inicial entre candidatos, sobre el mismo inventario")
    args = ap.parse_args()
    source, dest = args.origen.resolve(strict=True), args.salida.resolve()
    if not source.is_dir() or dest.is_relative_to(source):
        ap.error("El origen debe ser carpeta y la salida debe quedar fuera del origen.")
    if dest.exists():
        ap.error("La salida debe ser una carpeta nueva.")
    if args.desde < 1:
        ap.error("--desde debe ser positivo.")
    if args.cache and (args.cache.resolve().is_relative_to(source) or args.cache.resolve().is_relative_to(dest)):
        ap.error("La base SQLite debe estar fuera del origen y de la salida de esta corrida.")
    if args.max_archivos < 1:
        ap.error("--max-archivos debe ser positivo.")
    short, ids = universe(args.universo)
    dic = json.loads((HERE / "diccionario.json").read_bytes())
    state, hits, ocr = [], [], []
    n = pos = cache_hits = 0
    start = time.perf_counter()
    stack = ExitStack()
    db = None
    motor = None
    version = hashlib.sha256(Path(__file__).read_bytes() + (HERE/"lectura_local.py").read_bytes()
                             + (HERE/"ocr_windows.ps1").read_bytes()).hexdigest()
    engine_key = version + (":" + args.idioma if args.ocr else ":texto")
    if args.modo == "piloto" and args.cache:
        args.cache.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(args.cache, timeout=25)
        stack.callback(db.close)
        db.execute("CREATE TABLE IF NOT EXISTS extraccion (sha TEXT, ext TEXT, version TEXT, resultado TEXT, PRIMARY KEY(sha,ext,version))")
    if args.modo == "piloto" and args.ocr:
        motor = Motor(HERE/"ocr_windows.ps1", args.idioma, dest.parent/"tmp_ocr_cps")
        stack.callback(motor.close)
    cache = {}
    for p in sorted(source.rglob("*")):
        if not p.is_file() or p.is_symlink() or not p.resolve().is_relative_to(source):
            continue
        rel = p.relative_to(source)
        ext = p.suffix.lower()
        contract, identity = pick(rel, short, ids)
        tipo = category(rel) if ext in EXT else "formato_fuera_del_piloto"
        rec = dict(ruta=str(rel), formato=ext, id_contrato_candidato=contract, cruce=identity, tipo=tipo,
                   estado="solo_inventariado", sha256="", segmentos=0, imagenes_o_brechas=0)
        state.append(rec)
        if args.modo != "piloto" or not (tipo == "candidato" or (args.incluir_tipo_pendiente and tipo == "tipo_pendiente")):
            continue
        pos += 1
        if pos < args.desde:
            rec["estado"] = "fuera_del_tramo_anterior"
            continue
        if n >= args.max_archivos:
            rec["estado"] = "pendiente_por_limite"
            continue
        n += 1
        try:
            if p.stat().st_size > MAX_BYTES:
                rec["estado"] = "excede_limite_piloto"
                continue
            with p.open("rb") as f:
                content = f.read(MAX_BYTES + 1)
            if len(content) > MAX_BYTES or not content:
                rec["estado"] = "vacio_o_fuera_de_limite"
                continue
            sha = hashlib.sha256(content).hexdigest()
            rec["sha256"] = sha
            cache_key = (sha, ext)
            if cache_key in cache:
                cache_hits += 1
            else:
                saved=db.execute("SELECT resultado FROM extraccion WHERE sha=? AND ext=? AND version=?",(sha,ext,engine_key)).fetchone() if db else None
                if saved:
                    cache[cache_key]=json.loads(saved[0])
                    cache_hits += 1
                else:
                    units, gaps = extract(p, content)
                    if ext in {".docx", ".pdf"}:
                        other, pending = extra(ext, content, motor)
                        units += other
                        # Sustituir el diagnóstico conservador del piloto anterior por páginas/imágenes concretas.
                        gaps = pending + [g for g in gaps if "error; requiere" in g]
                    cache[cache_key]=(units,gaps)
                    if db and not any("error" in g.lower()  for g in gaps):
                        with db:
                            db.execute("INSERT OR REPLACE INTO extraccion VALUES (?,?,?,?)",
                                       (sha,ext,engine_key,json.dumps([units,gaps],ensure_ascii=False)))
            units, gaps = cache[cache_key]
            rec.update(estado=("texto_leido_con_brechas" if gaps else "texto_leido") if units else "sin_texto_util",
                       segmentos=len(units), imagenes_o_brechas=len(gaps))
            for place in gaps:
                ocr.append(dict(ruta=str(rel), sha256=sha, ubicacion=place, estado="pendiente"))
            for place, sentence in units:
                m = matches(sentence, dic)
                if m:
                    label, found = m
                    hits.append(dict(ruta=str(rel), id_contrato_candidato=contract, sha256=sha, ubicacion=place,
                                     cita_literal=sentence, regla=label, terminos=json.dumps(found, ensure_ascii=False),
                                     diccionario=dic["version"], cotejo="pendiente"))
        except Exception as e:
            rec["estado"] = "error_" + type(e).__name__
    stack.close()
    dest.mkdir(parents=True, exist_ok=False)
    write_csv(dest/"inventario.csv", ["ruta","formato","id_contrato_candidato","cruce","tipo","estado","sha256","segmentos","imagenes_o_brechas"], state)
    write_csv(dest/"alertas.csv", ["ruta","id_contrato_candidato","sha256","ubicacion","cita_literal","regla","terminos","diccionario","cotejo"], hits)
    write_csv(dest/"cola_ocr.csv", ["ruta","sha256","ubicacion","estado"], ocr)
    mapping = {}
    for row in state:
        key = row["id_contrato_candidato"]
        if not key:
            continue
        counts = mapping.setdefault(key, Counter())
        counts["archivos_vinculados_por_ruta"] += 1
        counts["candidatos_por_nombre"] += row["tipo"] == "candidato"
        counts["archivos_con_texto"] += row["segmentos"] > 0
        counts["archivos_con_brechas"] += row["imagenes_o_brechas"] > 0 or row["estado"].startswith("error")
    alert_counts = Counter(h["id_contrato_candidato"] for h in hits)
    coverage_fields = ["id_contrato","numero_contrato","archivos_vinculados_por_ruta","candidatos_por_nombre",
                       "archivos_con_texto","archivos_con_brechas","fragmentos_alertados","estado"]
    coverage = []
    for key, short_num in ids.items():
        counts = mapping.get(key, Counter())
        coverage.append(dict(id_contrato=key, numero_contrato=short_num,
                             **{field:counts[field] for field in coverage_fields[2:6]},
                             fragmentos_alertados=alert_counts[key],
                             estado="cruce por ruta sin cotejar" if key in mapping else "sin archivo vinculado por ruta"))
    write_csv(dest/"cobertura_contratos.csv", coverage_fields, coverage)
    summary = dict(universo=len(ids), archivos=len(state), estados=dict(Counter(r["estado"] for r in state)), alertas=len(hits), brechas=len(ocr), candidatos=pos, procesados_tramo=n, reutilizados=cache_hits, segundos=round(time.perf_counter()-start,3))
    (dest/"resumen.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))

if __name__ == "__main__":
    main()

