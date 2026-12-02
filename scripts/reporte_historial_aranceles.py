"""
scripts/reporte_historial_aranceles.py — Reporte personal (NO forma parte del
dashboard ni se programa) que arma un historial de todo lo relacionado con
aranceles/comercio exterior que puede afectar a TYASA, segmentado por división
(Aceros Planos / Aceros Largos / Aceros SBQ), jalando de dos fuentes que ya
existen en el sistema:

  - ADMIN.GOLD_SENTIMIENTO_NOTICIAS (categoria = 'Comercio y Aranceles')
  - ADMIN.GOLD_ALERTAS_DOF (monitor del Diario Oficial, ver dof_monitor.py)

La división se infiere así, de más a menos confiable:
  1. Fracción arancelaria explícita -> scripts/fracciones_tyasa.linea_tyasa()
     (catálogo confirmado a mano por el usuario 2026-11-24 + capítulo TIGIE
     como respaldo para lo no confirmado — ver ese módulo).
  2. Palabras clave en título/resumen (noticias y DOF sin fracción explícita)
     — lista ampliada 2026-11-24 a partir de industrias cliente de SBQ
     (automotriz, autopartes, maquinaria, forjado).
Dentro de cada división, las publicaciones del DOF van primero (son la fuente
oficial) y luego las noticias, ambas de más reciente a más antigua.

Uso:
  python scripts/reporte_historial_aranceles.py

Genera: exports/historial_aranceles_tyasa.xlsx (exports/ y *.xlsx están en
.gitignore — este reporte es solo para uso personal, no se versiona).
"""

import os
import re
import sys
from pathlib import Path

_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_root))

from dotenv import load_dotenv
load_dotenv()

import pandas as pd
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

from scripts.monitor_dof import get_conn
from scripts.fracciones_tyasa import linea_tyasa

OUT_DIR = _root / "exports"
OUT_PATH = OUT_DIR / "historial_aranceles_tyasa.xlsx"

# ── Clasificación por división ───────────────────────────────────────────────

# Palabras clave para noticias/DOF SIN fracción arancelaria explícita.
# Ampliado 2026-11-24: SBQ casi nunca se menciona por su nombre en noticias
# generales — se infiere por la industria cliente (automotriz, autopartes,
# maquinaria, forjado) o por descripción del producto (barra redonda, acero
# al carbono especial). Como ya se filtró por categoria='Comercio y Aranceles'
# antes de llegar aquí, estas palabras más genéricas (automotriz, maquinaria)
# no deberían generar muchos falsos positivos.
_KEYWORDS_LINEA = (
    ("Aceros SBQ", (
        "sbq", "barra de calidad especial", "acero aleado", "bolas de molienda",
        "barra especial", "acero especial", "aceros especiales", "molino sbq",
        "barra redonda", "acero al carbono especial", "forjado", "forjas", "forja",
        "automotriz", "autopartes", "maquinaria",
    )),
    ("Aceros Planos", (
        "lamina", "lámina", "hrc", "crc", "galvanizad", "rolado en frio",
        "rolado en caliente", "laminado en frio", "laminado en caliente",
        "acero plano", "acero laminado",
    )),
    ("Aceros Largos", (
        "perfil", "viga", "angulo", "ángulo", "alambron", "alambrón",
        "varilla", "alambre", "acero largo", "estructural",
    )),
)


# Orden de prioridad cuando un mismo decreto cita fracciones de varias
# divisiones a la vez (ej. un acuerdo de Regla 8a que lista 7209 y 7228
# juntos): se prioriza la división más específica/menos común, porque suele
# ser el motivo real del decreto (ej. el caso SBQ/bolas de molienda del
# 30-oct-2026, donde 7228 -alloy steel- era el producto afectado y 7209 solo
# aparecía de paso).
_PRIORIDAD_LINEA = ["Aceros SBQ", "Aceros Largos", "Aceros Planos",
                    "Derivados (ej. bolas de molienda)", "Semiterminados (insumo)"]


def _linea_por_fraccion(fracciones: str) -> str:
    if not fracciones:
        return ""
    lineas_encontradas = {linea_tyasa(f) for f in fracciones.split(",") if f.strip()}
    lineas_encontradas.discard("")
    if not lineas_encontradas:
        return ""
    for candidata in _PRIORIDAD_LINEA:
        if candidata in lineas_encontradas:
            return candidata
    return sorted(lineas_encontradas)[0]


def _linea_por_keywords(*textos: str) -> str:
    junto = " ".join(t or "" for t in textos).lower()
    for linea, kws in _KEYWORDS_LINEA:
        if any(kw in junto for kw in kws):
            return linea
    return "General / Sin clasificar"


def _clasificar_dof(row: dict) -> str:
    linea = _linea_por_fraccion(row.get("fracciones_tyasa") or "")
    if linea:
        return linea
    return _linea_por_keywords(row.get("dependencia"), row.get("descripcion"), row.get("resumen"))


def _clasificar_noticia(row: dict) -> str:
    return _linea_por_keywords(row.get("titulo"), row.get("razon"))


# ── Carga de datos ────────────────────────────────────────────────────────────

def _cargar_noticias(conn) -> pd.DataFrame:
    cursor = conn.cursor()
    try:
        cursor.execute("""
            SELECT TITULO, FECHA_PUB, FUENTE, URL, SENTIMIENTO, SCORE, RAZON
            FROM ADMIN.GOLD_SENTIMIENTO_NOTICIAS
            WHERE CATEGORIA = 'Comercio y Aranceles'
            ORDER BY FECHA_PUB DESC
        """)
        rows = cursor.fetchall()
    finally:
        cursor.close()
    df = pd.DataFrame(rows, columns=[
        "titulo", "fecha_pub", "fuente", "url", "sentimiento", "score", "razon",
    ])
    df["linea_producto"] = df.apply(lambda r: _clasificar_noticia(r), axis=1)
    return df


# El decreto que originó este monitor (Regla 8va / SBQ, DOF 30/10/2026) es
# anterior a que monitor_dof.py empezara a correr (2026-11-02), así que no
# quedó en ADMIN.GOLD_ALERTAS_DOF. Se agrega aquí a mano (NO se escribe en
# Oracle — las escrituras las corre Otoniel, ver CLAUDE.md regla 8) para que
# el historial no empiece justo después del caso que lo motivó.
_CASO_HISTORICO_PREVIO_AL_MONITOR = {
    "codigo": "5802604", "fecha_dof": "30/10/2026",
    "dependencia": "PODER EJECUTIVO SECRETARIA DE ECONOMIA",
    "descripcion": "ACUERDO que modifica el diverso por el que la Secretaria de Economia "
                    "emite reglas y criterios de caracter general en materia de comercio exterior.",
    "url": "https://dof.gob.mx/nota_detalle.php?codigo=5802604&fecha=30/10/2026",
    "relevante": 1, "impacto": "Alto", "direccion": "Negativo",
    "resumen": "Autoriza importar via Regla 8a (exenta o con arancel preferencial) barras de "
               "acero aleado (7228.30.01/99) para fabricar bolas de molienda para mineria.",
    "fracciones_tyasa": "72091601, 72091701, 72091801, 72283001, 72283099, 73261103",
    "correo_enviado": 0,
}


def _cargar_dof(conn) -> pd.DataFrame:
    cursor = conn.cursor()
    try:
        cursor.execute("""
            SELECT CODIGO, FECHA_DOF, DEPENDENCIA, DESCRIPCION, URL, RELEVANTE,
                   IMPACTO, DIRECCION, RESUMEN, FRACCIONES_TYASA, CORREO_ENVIADO
            FROM ADMIN.GOLD_ALERTAS_DOF
            ORDER BY FECHA_DOF DESC
        """)
        rows = cursor.fetchall()
    finally:
        cursor.close()
    df = pd.DataFrame(rows, columns=[
        "codigo", "fecha_dof", "dependencia", "descripcion", "url", "relevante",
        "impacto", "direccion", "resumen", "fracciones_tyasa", "correo_enviado",
    ])
    # fecha_dof viene como texto DD/MM/YYYY (tal cual lo publica el DOF) —
    # se normaliza a datetime para poder ordenar/combinar junto con fecha_pub
    # de noticias (que sí es DATE nativo de Oracle).
    df["fecha_dof"] = pd.to_datetime(df["fecha_dof"], format="%d/%m/%Y", errors="coerce")

    caso_previo = pd.DataFrame([_CASO_HISTORICO_PREVIO_AL_MONITOR])
    caso_previo["fecha_dof"] = pd.to_datetime(caso_previo["fecha_dof"], format="%d/%m/%Y")
    df = pd.concat([caso_previo, df], ignore_index=True)

    df["linea_producto"] = df.apply(lambda r: _clasificar_dof(r), axis=1)
    return df


# ── Excel ─────────────────────────────────────────────────────────────────────

_HEADER_FILL = PatternFill("solid", fgColor="1B3A5C")
_HEADER_FONT = Font(color="FFFFFF", bold=True)


def _autoajustar_y_formatear(ws):
    for col_cells in ws.columns:
        length = max((len(str(c.value)) if c.value is not None else 0) for c in col_cells)
        col_letter = get_column_letter(col_cells[0].column)
        ws.column_dimensions[col_letter].width = min(max(length + 2, 10), 70)
    for cell in ws[1]:
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT
        cell.alignment = Alignment(vertical="center")
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions


def _escribir_resumen(writer, df_noticias: pd.DataFrame, df_dof: pd.DataFrame):
    resumen_lineas = pd.concat([
        df_noticias["linea_producto"].value_counts().rename("noticias"),
        df_dof[df_dof["relevante"] == 1]["linea_producto"].value_counts().rename("dof_relevantes"),
    ], axis=1).fillna(0).astype(int).reset_index().rename(columns={"index": "linea_producto"})

    resumen_general = pd.DataFrame([
        {"concepto": "Noticias en 'Comercio y Aranceles'", "total": len(df_noticias)},
        {"concepto": "Publicaciones DOF revisadas (monitor automático)", "total": len(df_dof)},
        {"concepto": "Publicaciones DOF relevantes para TYASA", "total": int((df_dof["relevante"] == 1).sum())},
    ])

    resumen_general.to_excel(writer, sheet_name="Resumen", index=False, startrow=0)
    resumen_lineas.to_excel(writer, sheet_name="Resumen", index=False, startrow=len(resumen_general) + 3)


def generar_reporte():
    print("Conectando a Oracle ADW...")
    conn = get_conn()
    try:
        print("Cargando noticias de comercio exterior/aranceles...")
        df_noticias = _cargar_noticias(conn)
        print(f"  {len(df_noticias)} noticias")

        print("Cargando historial del monitor DOF...")
        df_dof = _cargar_dof(conn)
        print(f"  {len(df_dof)} publicaciones revisadas ({(df_dof['relevante'] == 1).sum()} relevantes)")
    finally:
        conn.close()

    OUT_DIR.mkdir(exist_ok=True)
    with pd.ExcelWriter(OUT_PATH, engine="openpyxl") as writer:
        _escribir_resumen(writer, df_noticias, df_dof)

        for linea in ["Aceros Planos", "Aceros Largos", "Aceros SBQ"]:
            sub_noticias = df_noticias[df_noticias["linea_producto"] == linea]
            sub_dof = df_dof[(df_dof["linea_producto"] == linea) & (df_dof["relevante"] == 1)]
            combinado = pd.concat([
                sub_dof.assign(fuente_tipo="DOF", _prioridad=0)[
                    ["fecha_dof", "fuente_tipo", "resumen", "direccion", "impacto", "dependencia", "url", "_prioridad"]
                ].rename(columns={
                    "fecha_dof": "fecha", "resumen": "titulo_o_resumen",
                    "direccion": "sentimiento", "impacto": "score", "dependencia": "detalle",
                }),
                sub_noticias.assign(fuente_tipo="Noticia", _prioridad=1)[
                    ["fecha_pub", "fuente_tipo", "titulo", "sentimiento", "score", "razon", "fuente", "url", "_prioridad"]
                ].rename(columns={"fecha_pub": "fecha", "titulo": "titulo_o_resumen", "razon": "detalle"}),
            ], ignore_index=True)
            if not combinado.empty:
                # DOF primero (fuente oficial, _prioridad=0) y dentro de cada
                # fuente de más reciente a más antigua.
                combinado = combinado.sort_values(["_prioridad", "fecha"], ascending=[True, False])
                combinado = combinado.drop(columns="_prioridad")
            hoja = linea.replace("Aceros ", "")[:31]
            combinado.to_excel(writer, sheet_name=hoja, index=False)

        general = df_noticias[df_noticias["linea_producto"] == "General / Sin clasificar"]
        general.to_excel(writer, sheet_name="General sin clasificar", index=False)

        df_dof.to_excel(writer, sheet_name="DOF - todo lo revisado", index=False)

        for hoja in writer.sheets.values():
            if hoja.max_row >= 1 and hoja.max_column >= 1:
                _autoajustar_y_formatear(hoja)

    print(f"\nListo: {OUT_PATH}")


if __name__ == "__main__":
    generar_reporte()
