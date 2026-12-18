"""OCR en Windows, sin red. Temporales y cache quedan en data/."""
import io
import json
import os
import queue
import subprocess
import tempfile
import threading
from pathlib import Path

class Motor:
    def __init__(self, script, language, workspace, *, png_level=6):
        self.script = str(Path(script).resolve(strict=True))
        self.language = language
        self.png_level = png_level
        self.workspace = Path(workspace)
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.proc = None
        self.q = None

    def close(self):
        if self.proc is None:
            return
        self.proc.kill()
        self.proc.wait(timeout=5)
        for stream in (self.proc.stdin, self.proc.stdout):
            stream.close()
        self.proc = None

    def _start(self):
        self.q = queue.Queue()
        self.proc = subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-File", self.script, "-Idioma", self.language],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            encoding="utf-8", text=True, bufsize=1,
            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        def reader(stream, q):
            try:
                for line in stream:
                    q.put(line)
            finally:
                q.put(None)
        threading.Thread(target=reader, args=(self.proc.stdout, self.q), daemon=True).start()

    def read(self, img):
        if self.proc is None:
            self._start()
        img.thumbnail((2400, 2400))
        with tempfile.NamedTemporaryFile(dir=self.workspace, prefix="cps_", suffix=".png", delete=False) as f:
            tmp = Path(f.name)
            try:
                img.convert("RGB").save(f, format="PNG", compress_level=self.png_level)
            except Exception:
                f.close()
                tmp.unlink(missing_ok=True)
                raise
        try:
            self.proc.stdin.write(json.dumps({"ruta":str(tmp)})+"\n")
            self.proc.stdin.flush()
            line=self.q.get(timeout=30)
            if line is None:
                raise RuntimeError("OCR de Windows no inició o no tiene el idioma")
            result=json.loads(line)
            if result.get("error"):
                raise RuntimeError("OCR no pudo leer la imagen")
            return [x for x in (result.get("lineas") or []) if x.strip()]
        except (BrokenPipeError, queue.Empty, ValueError):
            self.close()
            raise RuntimeError("OCR local sin respuesta") from None
        finally:
            tmp.unlink(missing_ok=True)

    def word(self, data):
        from PIL import Image, ImageOps
        with Image.open(io.BytesIO(data)) as im:
            if im.width * im.height > 30_000_000:
                raise ValueError("Imagen demasiado grande para el piloto")
            return self.read(ImageOps.exif_transpose(im))

    def pdf(self, data, pages):
        import pypdfium2 as pdf
        out={}
        with pdf.PdfDocument(data) as doc:
            for page_num in pages:
                page=doc[page_num-1]
                try:
                    w,h=page.get_size()
                    if min(w,h)<=0:
                        raise ValueError("Dimensiones PDF negativas")
                    bitmap=page.render(scale=min(2.6, 2300/max(w,h)))
                    try:
                        out[page_num]=self.read(bitmap.to_pil())
                    finally:
                        bitmap.close()
                except Exception:
                    out[page_num]=None
                finally:
                    page.close()
        return out

def extra(ext, content, motor):
    """Obtiene dominios sin navegar y hace OCR selectivo cuando se habilita."""
    import re
    import zipfile
    from urllib.parse import urlsplit
    from xml.etree import ElementTree as ET
    units, gaps = [], []
    def link(place, value):
        try:
            u = urlsplit(str(value))
            host = u.hostname or ""
            if u.scheme.lower() in {"http", "https"} and re.fullmatch(r"[a-zA-Z0-9.-]{1,253}", host):
                units.append((place + " · solo dominio", host))
        except ValueError:
            pass
    if ext == ".docx":
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            members=z.infolist()
            if len(members)>2000 or sum(a.file_size for a in members)>150*1024*1024:
                raise ValueError("Contenedor supera límite")
            for entry in members:
                name=entry.filename
                if name.startswith("word/_rels/") and name.endswith(".rels"):
                    for i, rel in enumerate(ET.fromstring(z.read(entry)),1):
                        if rel.get("Type","").endswith("/hyperlink") and rel.get("TargetMode")=="External":
                            link(f"{name} · vínculo {i}",rel.get("Target",""))
                if not name.startswith(("word/media/", "word/embeddings/")) or name.endswith("/"):
                    continue
                if name.startswith("word/embeddings/"):
                    gaps.append(f"{name}: adjunto incrustado no abierto")
                elif motor is None:
                    gaps.append(f"{name}: OCR pendiente")
                else:
                    try:
                        lines=motor.word(z.read(entry))
                        if not lines:
                            gaps.append(f"{name}: OCR sin texto legible")
                        units.extend((f"{name} · OCR línea {i}", line) for i,line in enumerate(lines,1))
                    except Exception:
                        gaps.append(f"{name}: error de OCR o formato no admitido")
    elif ext == ".pdf":
        from pypdf import PdfReader
        doc=PdfReader(io.BytesIO(content),strict=False)
        needs=[]
        for i,page in enumerate(doc.pages,1):
            try:
                for j, ref in enumerate(page.get("/Annots") or [],1):
                    annot=ref.get_object()
                    action=annot.get("/A")
                    if action is not None:
                        action=action.get_object()
                        if action.get("/S")=="/URI":
                            link(f"página {i} · vínculo {j}", action.get("/URI",""))
                text=page.extract_text() or ""
                if not text.strip() or len(page.images):
                    needs.append(i)
            except Exception:
                needs.append(i)
        if motor is None:
            gaps.extend(f"página {i}: OCR pendiente" for i in needs)
        else:
            for i,lines in motor.pdf(content, needs).items() if needs else ():
                if lines is None:
                    gaps.append(f"página {i}: error de OCR")
                elif not lines:
                    gaps.append(f"página {i}: OCR sin texto legible")
                else:
                    units.extend((f"página {i} · OCR línea {j}", line) for j,line in enumerate(lines,1))
    return units,gaps

