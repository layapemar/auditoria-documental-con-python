"""Utilidades del proyecto de auditoría de informes de CPS (Alcaldía Distrital de Barrancabermeja).

Varias funciones se toman, sin cambios de lógica, de funciones/secop_utils.py del proyecto
PROYECT_SECOP_Bca (normalización de texto y documento, URL, CSV determinista, controles) y del
clasificador de subtipo de su cuaderno 03_CPS_PERSONAS, para que los dos proyectos cuenten igual.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
import unicodedata
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

VERSION_UTILS = "1.0.0"


# ---------- rutas ----------
def ruta_proyecto() -> Path:
    """Sube desde el directorio actual hasta la carpeta que contiene funciones/auditoria_utils.py."""
    actual = Path.cwd().resolve()
    for candidata in [actual, *actual.parents][:6]:
        if (candidata / "funciones" / "auditoria_utils.py").exists():
            return candidata
    raise FileNotFoundError("Abra el cuaderno dentro de la carpeta auditoria_informes_cps.")


# ---------- hashes y json ----------
def sha256_archivo(ruta: Path, bloque: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with Path(ruta).open("rb") as f:
        for trozo in iter(lambda: f.read(bloque), b""):
            h.update(trozo)
    return h.hexdigest()


def escribir_json(ruta: Path, contenido) -> None:
    Path(ruta).parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(ruta).with_suffix(".tmp")
    tmp.write_text(json.dumps(contenido, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    tmp.replace(ruta)


def guardar_csv(df: pd.DataFrame, ruta: Path) -> Path:
    """CSV determinista (UTF-8 con BOM para que Excel muestre bien las tildes)."""
    Path(ruta).parent.mkdir(parents=True, exist_ok=True)
    salida = df.copy()
    for c in salida.columns:
        if pd.api.types.is_datetime64_any_dtype(salida[c]):
            salida[c] = salida[c].dt.strftime("%Y-%m-%d")
    salida.to_csv(ruta, index=False, encoding="utf-8-sig", float_format="%.2f", lineterminator="\n")
    return Path(ruta)


# ---------- descarga Socrata (datos.gov.co) ----------
def descargar_socrata(url_api: str, where: str, campos: list[str], orden: str = "id_contrato",
                      limite: int = 5000, reintentos: int = 4, pausa: float = 2.0) -> list[dict]:
    """Descarga paginada y ordenada (determinista) desde la API SODA de datos.gov.co."""
    filas, offset = [], 0
    while True:
        params = {"$select": ",".join(campos), "$where": where, "$order": f"{orden} ASC",
                  "$limit": limite, "$offset": offset}
        url = url_api + "?" + urllib.parse.urlencode(params)
        for intento in range(reintentos):
            try:
                with urllib.request.urlopen(url, timeout=180) as r:
                    pagina = json.load(r)
                break
            except Exception as e:  # red inestable: reintento con espera creciente
                if intento == reintentos - 1:
                    raise RuntimeError(f"Falló la descarga en offset {offset}: {e}") from e
                time.sleep(pausa * 2 ** intento)
        filas.extend(pagina)
        if len(pagina) < limite:
            return filas
        offset += limite


def contar_socrata(url_api: str, where: str) -> int:
    url = url_api + "?" + urllib.parse.urlencode({"$select": "count(*) as n", "$where": where})
    with urllib.request.urlopen(url, timeout=180) as r:
        return int(json.load(r)[0]["n"])


# ---------- texto e identidad (de secop_utils) ----------
def normalizar_texto(serie: pd.Series) -> pd.Series:
    def _n(v):
        if pd.isna(v):
            return pd.NA
        t = unicodedata.normalize("NFKD", str(v).strip().lower())
        t = "".join(ch for ch in t if not unicodedata.combining(ch))
        t = re.sub(r"\s+", " ", t)
        return t or pd.NA
    return serie.map(_n).astype("string")


def normalizar_documento(serie: pd.Series) -> pd.Series:
    t = serie.astype("string").str.upper().str.strip().str.replace(r"[^A-Z0-9]", "", regex=True)
    return t.mask(t.eq(""), pd.NA)


def extraer_url(valor):
    if valor is None or (not isinstance(valor, (dict, list)) and pd.isna(valor)):
        return pd.NA
    if isinstance(valor, dict):
        valor = valor.get("url") or ""
    m = re.search(r"https?://[^\s'\"}>,]+", str(valor))
    return m.group(0) if m else pd.NA


def nombre_propio(serie: pd.Series) -> pd.Series:
    """'PEDRO  manuel serrano' -> 'Pedro Manuel Serrano' (solo presentación; la llave es el documento)."""
    t = serie.astype("string").str.strip().str.replace(r"\s+", " ", regex=True)
    return t.str.title()


TIPO_DOC_CORTO = {"cedula de ciudadania": "CC", "cedula de extranjeria": "CE", "nit": "NIT", "pasaporte": "PA",
                  "permiso por proteccion temporal": "PPT", "permiso especial de permanencia": "PEP"}


def numero_contrato(serie: pd.Series) -> pd.DataFrame:
    """Extrae el número corto del contrato y marca lo atípico."""
    t = serie.astype("string").str.upper()
    x = t.str.extract(r"(\d{1,5})\s*[-–.]\s*(?:20)?(\d{2})(\d*)")
    num = x[0].str.lstrip("0").str.zfill(4) + "-" + x[1]
    return pd.DataFrame({"numero_contrato": num,
                         "flag_referencia_atipica": x[0].isna() | x[2].fillna("").ne("")})


# ---------- clasificador de subtipo (del cuaderno 03_CPS_PERSONAS, versión 03.v2.1) ----------
P_PROF = r"\bservicios? profesionales?\b"
P_APOYO = r"\bapoyo a la gestion\b|\bservicios? de apoyo\b"
ROL_APOYO = re.compile(
    r"\b(?:tecnic[oa]s?|tecnolog[oa]s?|auxiliar(?:es)?|monitor(?:a|es)?|formador(?:a|es)?|instructor(?:a|es)?|tallerista|"
    r"promotor(?:a|es)?|operari[oa]s?|conductor(?:a|es)?|mensajer[oa]s?|secretari[oa]|digitador(?:a|es)?|"
    r"gestor(?:a|es)? (?:musical|cultural|comunitari[oa]|social|deportiv[oa])|mentor(?:a|es)?|bachiller(?:es)?|vigia|celador(?:a)?|"
    r"oficios varios|servicios tecnicos|tecnico laboral)\b")
ROL_PROF = re.compile(
    r"\b(?:ingenier[oa]s?|arquitect[oa]s?|abogad[oa]s?|contador(?:a|es)?|comunicador(?:a|es)? social(?:es)?|psicolog[oa]s?|"
    r"trabajador(?:a|es)? social(?:es)?|medic[oa]s?|odontolog[oa]s?|enfermer[oa]s? (?:profesional|jefe)|nutricionista|fisioterapeuta|"
    r"economista|administrador(?:a|es)? (?:de empresas|public[oa]|financier[oa]|ambiental|de negocios)|licenciad[oa]s?|"
    r"(?<!servicios )(?<!servicio )profesional(?:es)? (?:en|universitari[oa]|especializad[oa])|especialista|magister|zootecnista|"
    r"veterinari[oa]|geolog[oa]|biolog[oa]|quimic[oa]|antropolog[oa]|sociolog[oa]|politolog[oa]|historiador(?:a)?|bacteriolog[oa]|"
    r"fonoaudiolog[oa]|terapeuta|periodista|disenador(?:a)? grafic[oa]|internacionalista)\b")


def _rol_en_objeto(texto) -> str:
    if pd.isna(texto):
        return "Sin rol"
    tramo = re.split(r"\bpara\b|\bcon el fin\b|\bque\b|;", texto, maxsplit=1)[0][:160]
    a, p = ROL_APOYO.search(tramo), ROL_PROF.search(tramo)
    if a and (not p or a.start() < p.start()):
        return "Apoyo a la gestión"
    return "Profesional" if p else "Sin rol"


def clasificar_subtipo(descripcion: pd.Series, justificacion: pd.Series) -> pd.DataFrame:
    """Profesional / Apoyo a la gestión / Ambiguo / Sin evidencia, con la fuente de la decisión."""
    desc = normalizar_texto(descripcion).fillna("")
    just = normalizar_texto(justificacion).fillna("")
    prof_d, apoyo_d = desc.str.contains(P_PROF, regex=True), desc.str.contains(P_APOYO, regex=True)
    prof_j, apoyo_j = just.str.contains(P_PROF, regex=True), just.str.contains(P_APOYO, regex=True)
    hay_desc = prof_d | apoyo_d
    prof = prof_d | (~hay_desc & prof_j)
    apoyo = apoyo_d | (~hay_desc & apoyo_j)
    subtipo = pd.Series(np.select([prof & ~apoyo, apoyo & ~prof, prof & apoyo],
                                  ["Profesional", "Apoyo a la gestión", "Ambiguo"], default="Sin evidencia"),
                        index=desc.index)
    fuente = pd.Series(np.select([hay_desc, prof | apoyo], ["Descripción", "Justificación"], default="Ninguna"),
                       index=desc.index)
    rol = desc.map(_rol_en_objeto)
    resuelve = subtipo.eq("Ambiguo") & rol.ne("Sin rol")
    subtipo_literal = subtipo.copy()
    subtipo[resuelve] = rol[resuelve]
    fuente[resuelve] = "Profesión u oficio en el objeto"
    return pd.DataFrame({"subtipo_cps": subtipo, "fuente_subtipo": fuente,
                         "subtipo_literal": subtipo_literal, "rol_en_objeto": rol})


# Señales de que el contrato, aunque registrado como Prestación de servicios, es de otra familia
# (mismas expresiones del cuaderno 03 del proyecto SECOP, aplicadas al objeto).
FAMILIAS = {
    "obra": r"\bcontrato de obra\b|\bejecucion de obras?\b|\bconstruccion de\b",
    "bienes": r"\bsuministro de\b|\bcompraventa de\b|\badquisicion de (?:bienes|equipos|elementos|materiales)\b",
    "seguros": r"\bpolizas? de seguros?\b",
    "arrendamiento": r"\barrendamiento de\b",
    "convenio": r"\bconvenio\b|interadministrativo",
}


def senales_familia(descripcion: pd.Series) -> pd.Series:
    d = normalizar_texto(descripcion).fillna("")
    marcas = pd.DataFrame({k: d.str.contains(v, regex=True) for k, v in FAMILIAS.items()})
    return marcas.apply(lambda f: "|".join(k for k in FAMILIAS if f[k]), axis=1)


# ---------- controles ----------
class Controles:
    """Acumula controles; los críticos fallidos bloquean la etapa."""

    def __init__(self):
        self.filas = []

    def agregar(self, prueba, resultado, esperado, severidad="Crítica", pasa=None, nota=""):
        if pasa is None:
            pasa = resultado == esperado
        self.filas.append({"prueba": prueba, "resultado": str(resultado), "esperado": str(esperado),
                           "severidad": severidad, "pasa": bool(pasa), "nota": nota})

    def tabla(self) -> pd.DataFrame:
        return pd.DataFrame(self.filas)

    def bloqueos(self) -> list:
        t = self.tabla()
        return t.loc[(~t["pasa"]) & t["severidad"].eq("Crítica"), "prueba"].tolist()


def ahora_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
