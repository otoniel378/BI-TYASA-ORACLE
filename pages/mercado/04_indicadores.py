"""
04_indicadores.py — Dashboard INEGI interactivo con alertas Z-score.
Cards compactas de overview + expanders con gráfica Plotly + análisis IA por indicador.
"""

import os, sys
_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _root not in sys.path:
    sys.path.insert(0, _root)

import streamlit as st
import pandas as pd
import plotly.graph_objects as go

from mercado.inegi.loaders import (
    GRUPOS_INEGI,
    GRUPOS_MENSUALES,
    GRUPOS_ANUALES,
    GRUPOS_TOOLTIP,
    INDICADORES_LABEL,
    calcular_alertas,
    load_sparklines,
    load_serie,
    load_comparacion_anual,
)
from mercado.inegi.mapa_estatal import render as render_mapa_estatal
from mercado.inegi.noticias_inegi import buscar_noticias_indicador
from mercado.inegi.reportes import (
    generar_word_indicador,
    generar_pdf_indicador,
    generar_word_grupo,
    generar_pdf_grupo,
)
from mercado_noticias.analytics.ai_analysis import analizar_indicador_inegi

# ── API key ──────────────────────────────────────────────────────────────────
try:
    _GEMINI_KEY = st.secrets["GEMINI_API_KEY"]
except Exception:
    _GEMINI_KEY = ""

_MESES_CORTOS = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]
_RANGOS = {"12M": 12, "24M": 24, "36M": 36, "5A": 60, "Todo": 999}

# ── Paleta clara (consistente con config.py / assets/style.css) ─────────────
_SURFACE     = "#FFFFFF"
_BORDER      = "#DDE3EC"
_CHART_BG    = "#FFFFFF"
_GRID        = "#E2E8F0"
_TEXT_DARK   = "#0F172A"
_TEXT_BODY   = "#1E293B"
_TEXT_MUTED  = "#64748B"
_POS         = "#2E7D32"   # verde — variación positiva
_NEG         = "#C62828"   # rojo — variación negativa (se deja rojo, solo un tono legible en blanco)

# ── Paleta de alertas ────────────────────────────────────────────────────────
_ALERT = {
    "Critico":  {"color": "#C62828", "bg": "rgba(198,40,40,0.10)"},
    "Alto":     {"color": "#E65100", "bg": "rgba(230,81,0,0.10)"},
    "Moderado": {"color": "#B45309", "bg": "rgba(180,83,9,0.10)"},
    "Normal":   {"color": "#2E7D32", "bg": "rgba(46,125,50,0.10)"},
}
_ORDER   = {"Critico": 0, "Alto": 1, "Moderado": 2, "Normal": 3}




# ── Utilidades ───────────────────────────────────────────────────────────────
def _fmt(v) -> str:
    try:
        f = float(v)
        if abs(f) >= 1_000_000:
            return f"{f/1_000_000:.2f}M"
        if abs(f) >= 10_000:
            return f"{f:,.0f}"
        return f"{f:,.1f}"
    except Exception:
        return "—"


def _hex_rgba(hex_color: str, alpha: float = 0.15) -> str:
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"rgba({r},{g},{b},{alpha})"


def _calc_yoy(df_serie: pd.DataFrame):
    if df_serie.empty or len(df_serie) < 13:
        return None
    try:
        df_s = df_serie.sort_values("fecha")
        v_now = float(df_s.iloc[-1]["valor"])
        v_ago = float(df_s.iloc[-13]["valor"])
        return (v_now - v_ago) / abs(v_ago) * 100 if v_ago != 0 else None
    except Exception:
        return None


def _serie_to_list(df_serie: pd.DataFrame) -> list:
    if df_serie.empty:
        return []
    df_s = df_serie.sort_values("fecha").tail(12)
    result = []
    for _, r in df_s.iterrows():
        try:
            result.append((str(r["fecha"])[:7], float(r["valor"])))
        except Exception:
            pass
    return result


# ── SVG Sparkline ────────────────────────────────────────────────────────────
def _sparkline(values: list, color: str, uid: str, h: int = 40) -> str:
    try:
        vals = [float(v) for v in values if v is not None]
    except Exception:
        return ""
    if len(vals) < 2:
        return ""
    mn, mx = min(vals), max(vals)
    rng = mx - mn or 1e-9
    W = 200
    pts = " ".join(
        f"{i/(len(vals)-1)*W:.1f},{h-4-(v-mn)/rng*(h-8):.1f}"
        for i, v in enumerate(vals)
    )
    area = f"0,{h} {pts} {W},{h}"
    return (
        f'<svg viewBox="0 0 {W} {h}" width="100%" height="{h}" '
        f'preserveAspectRatio="none" style="display:block;">'
        f'<defs><linearGradient id="{uid}" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0%" stop-color="{color}" stop-opacity="0.35"/>'
        f'<stop offset="100%" stop-color="{color}" stop-opacity="0.02"/>'
        f'</linearGradient></defs>'
        f'<polygon points="{area}" fill="url(#{uid})"/>'
        f'<polyline points="{pts}" fill="none" stroke="{color}" '
        f'stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>'
        f'</svg>'
    )


# ── Tarjeta compacta (overview) ──────────────────────────────────────────────
def _card(clave: str, label: str, valor, var_mom, alerta: str,
          spk_vals: list, group_color: str, ant_valor=None) -> str:
    am = _ALERT.get(alerta, _ALERT["Normal"])
    badge = (
        f'<span style="font-size:9px;font-weight:700;padding:2px 7px;border-radius:20px;'
        f'background:{am["bg"]};color:{am["color"]};white-space:nowrap;">'
        f'{alerta.upper()}</span>'
    )
    # Series que ya son variación anual (var%): un "% sobre %" no significa nada
    # (2.7 vs 1.6 daba "62% MoM"); se muestra el cambio en puntos.
    es_var = "(var%)" in label
    try:
        if es_var:
            v = float(valor) - float(ant_valor)
            txt = f"{abs(v):.1f} pts vs. mes anterior"
        else:
            v = float(var_mom)
            txt = f"{abs(v):.1f}% MoM"
        if v != v:
            raise ValueError
        arrow = "▲" if v >= 0 else "▼"
        vc    = _POS if v >= 0 else _NEG
        var_html = f'<span style="color:{vc};font-size:11px;font-weight:500;">{arrow} {txt}</span>'
    except Exception:
        var_html = f'<span style="color:{_TEXT_MUTED};font-size:11px;">— MoM</span>'
    svg = _sparkline(spk_vals, group_color, f"sg_{clave}", h=36)
    return (
        f'<div style="background:{_SURFACE};border:1px solid {_BORDER};border-radius:12px;'
        f'padding:14px 15px 10px;border-left:4px solid {group_color};'
        f'box-shadow:0 1px 3px rgba(15,23,42,0.05);">'
        f'<div style="display:flex;justify-content:space-between;align-items:flex-start;gap:6px;">'
        f'<div style="font-size:10px;color:{_TEXT_MUTED};font-weight:600;text-transform:uppercase;'
        f'letter-spacing:0.06em;line-height:1.35;flex:1;min-width:0;">{label}</div>'
        f'{badge}</div>'
        f'<div style="margin-top:8px;font-size:22px;font-weight:700;color:{_TEXT_DARK};'
        f'font-family:\'Courier New\',monospace;">{_fmt(valor)}</div>'
        f'<div style="margin-top:3px;">{var_html}</div>'
        f'<div style="margin-top:8px;opacity:0.85;">{svg}</div>'
        f'</div>'
    )


def _group_grid(gkey, g, alerts_idx, sparklines) -> str:
    claves      = g["claves"]
    group_color = g["color"]
    tooltip     = GRUPOS_TOOLTIP.get(gkey, "")
    titulo = (
        f'<p style="margin:2px 0 4px;">'
        f'<abbr title="{tooltip}" style="text-decoration:none;border-bottom:1.5px dotted {_TEXT_MUTED};'
        f'cursor:help;font-weight:800;font-size:14px;color:{_TEXT_DARK};">{gkey}</abbr>'
        f'<span style="color:{_TEXT_MUTED};font-size:12.5px;"> · {g["label"]}</span></p>'
    ) if tooltip else ""
    header = (
        f'{titulo}'
        f'<p style="color:{_TEXT_MUTED};font-size:12.5px;margin:4px 0 14px;line-height:1.5;">{g["desc"]}</p>'
    )
    cards_html = ""
    for clave in claves:
        label = INDICADORES_LABEL.get(clave, clave)
        if clave in alerts_idx.index:
            row    = alerts_idx.loc[clave]
            valor  = row.get("ult_valor")
            var_m  = row.get("var_mom")
            ant    = row.get("ant_valor")
            alerta = row.get("alerta", "Normal")
        else:
            valor, var_m, ant, alerta = None, None, None, "Normal"
        spk = sparklines.get(clave, [])
        cards_html += _card(clave, label, valor, var_m, alerta, spk, group_color, ant)
    grid = (
        f'<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));'
        f'gap:12px;">{cards_html}</div>'
    )
    return header + grid


def _alert_summary(df: pd.DataFrame) -> str:
    counts = df["alerta"].value_counts().to_dict() if not df.empty else {}
    items = ""
    for nivel in ["Critico", "Alto", "Moderado", "Normal"]:
        c  = counts.get(nivel, 0)
        am = _ALERT[nivel]
        items += (
            f'<div style="display:flex;flex-direction:column;align-items:center;'
            f'padding:10px 22px;background:{am["bg"]};border-radius:10px;'
            f'border:1px solid {am["color"]}33;">'
            f'<span style="font-size:28px;font-weight:800;color:{am["color"]};line-height:1;">{c}</span>'
            f'<span style="font-size:10px;color:{_TEXT_MUTED};margin-top:3px;white-space:nowrap;">'
            f'{nivel}</span></div>'
        )
    note = (
        f'<div style="flex:1;display:flex;align-items:center;padding-left:16px;">'
        f'<span style="font-size:11.5px;color:{_TEXT_MUTED};line-height:1.6;">'
        f'Sistema de alertas Z-score · ventana 24 meses<br>'
        f'<span style="color:{_TEXT_BODY};">Crítico |z|&gt;2.5 · Alto |z|&gt;1.5 · Moderado |z|&gt;1.0</span>'
        f'</span></div>'
    )
    return (
        f'<div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;'
        f'padding:14px 16px;background:{_SURFACE};border:1px solid {_BORDER};border-radius:14px;'
        f'margin-bottom:2px;box-shadow:0 1px 3px rgba(15,23,42,0.05);">'
        f'{items}{note}</div>'
    )


# ── Gráfica Plotly ───────────────────────────────────────────────────────────
def _make_chart(df_serie: pd.DataFrame, label: str, color: str) -> go.Figure:
    df_s = df_serie.sort_values("fecha")
    fig  = go.Figure()
    fig.add_trace(go.Scatter(
        x=df_s["fecha"], y=df_s["valor"],
        mode="lines+markers", name=label,
        line=dict(color=color, width=2.5),
        fill="tozeroy", fillcolor=_hex_rgba(color, 0.12),
        marker=dict(size=5, color=color),
        hovertemplate="%{x|%Y-%m}: %{y:,.2f}<extra></extra>",
    ))
    fig.update_layout(
        paper_bgcolor=_CHART_BG, plot_bgcolor=_CHART_BG,
        font=dict(color=_TEXT_MUTED, size=11),
        xaxis=dict(
            gridcolor=_GRID, showgrid=True, title=None, tickformat="%b %Y",
            rangeslider=dict(visible=True, bgcolor="#F8FAFC", bordercolor=_GRID, thickness=0.06),
        ),
        yaxis=dict(gridcolor=_GRID, showgrid=True, title=None),
        margin=dict(l=50, r=20, t=20, b=20),
        height=320, showlegend=False, hovermode="x unified",
    )
    return fig


# ── Gráfica de comparación anual (YoY overlay, Ene-Dic) ─────────────────────
def _make_yoy_chart(comp: dict, label: str, color: str) -> go.Figure:
    anio_actual, anio_anterior = comp["anio_actual"], comp["anio_anterior"]
    series = comp["series"]
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=_MESES_CORTOS, y=[series[anio_anterior].get(m) for m in range(1, 13)],
        mode="lines+markers", name=str(anio_anterior),
        line=dict(color="#5B6B85", width=2, dash="dot"),
        marker=dict(size=6, color="#5B6B85"),
        hovertemplate="%{x} " + str(anio_anterior) + ": %{y:,.2f}<extra></extra>",
    ))
    fig.add_trace(go.Scatter(
        x=_MESES_CORTOS, y=[series[anio_actual].get(m) for m in range(1, 13)],
        mode="lines+markers", name=str(anio_actual),
        line=dict(color=color, width=3),
        marker=dict(size=7, color=color),
        hovertemplate="%{x} " + str(anio_actual) + ": %{y:,.2f}<extra></extra>",
    ))
    fig.update_layout(
        paper_bgcolor=_CHART_BG, plot_bgcolor=_CHART_BG,
        font=dict(color=_TEXT_MUTED, size=11),
        xaxis=dict(gridcolor=_GRID, showgrid=False, title=None),
        yaxis=dict(gridcolor=_GRID, showgrid=True, title=None),
        margin=dict(l=50, r=20, t=10, b=30),
        height=300, hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.01, x=0, bgcolor="rgba(0,0,0,0)"),
    )
    return fig


def _tendencia_reciente(comp: dict) -> str:
    """Describe la tendencia de los últimos meses del año en curso (racha al alza/baja)."""
    if not comp or not comp.get("anio_actual"):
        return ""
    serie = comp["series"].get(comp["anio_actual"], {})
    meses = sorted(serie.keys())
    if len(meses) < 3:
        return ""
    vals = [serie[m] for m in meses[-4:]]
    deltas = [vals[i] - vals[i - 1] for i in range(1, len(vals))]
    if all(d > 0 for d in deltas):
        return f"{len(deltas)} meses consecutivos al alza"
    if all(d < 0 for d in deltas):
        return f"{len(deltas)} meses consecutivos a la baja"
    return "Sin racha definida en meses recientes"


# ── Lenguaje ejecutivo (sin jerga estadística) ───────────────────────────────
_ALERTA_FRASE = {
    "Critico":  "Movimiento muy atípico — fuera de su comportamiento habitual",
    "Alto":     "Fuera de lo habitual — vale la pena dar seguimiento",
    "Moderado": "Ligera desviación de lo habitual",
    "Normal":   "Dentro de su comportamiento habitual",
}


def _frase_resumen(var_mom, var_yoy, alerta: str) -> str:
    def _desc(v):
        try:
            f = float(v)
            return ("subió" if f >= 0 else "bajó", abs(f))
        except Exception:
            return None

    m, y = _desc(var_mom), _desc(var_yoy)
    partes = []
    if m:
        partes.append(f"{m[0]} {m[1]:.1f}% respecto al mes anterior")
    if y:
        partes.append(f"{y[0]} {y[1]:.1f}% respecto al mismo mes del año pasado")
    if not partes:
        return "Historial insuficiente para comparar este indicador todavía."

    cola = {
        "Critico":  " — un movimiento fuera de lo común que conviene revisar.",
        "Alto":     " — un movimiento notorio, vale la pena seguirlo de cerca.",
        "Moderado": " — una variación algo mayor a la usual.",
        "Normal":   " — dentro de lo esperado para este indicador.",
    }.get(alerta, "")
    return f"Este indicador {' y '.join(partes)}{cola}"


# ── Panel de estadísticas ────────────────────────────────────────────────────
def _stats_card(row, df_serie: pd.DataFrame, color: str, comp: dict | None = None) -> str:
    if row is None:
        return '<div style="color:#64748B;padding:8px;font-size:12px;">Sin estadísticas disponibles.</div>'

    alerta  = row.get("alerta", "Normal")
    am      = _ALERT.get(alerta, _ALERT["Normal"])
    var_yoy = _calc_yoy(df_serie)

    def arrow(v):
        try:
            f = float(v)
            c = _POS if f >= 0 else _NEG
            return c, f"{'▲' if f >= 0 else '▼'} {abs(f):.1f}%"
        except Exception:
            return _TEXT_MUTED, "—"

    mom_c, mom_s = arrow(row.get("var_mom"))
    yoy_c, yoy_s = arrow(var_yoy) if var_yoy is not None else (_TEXT_MUTED, "—")

    def row_html(lbl, val, vc=_TEXT_DARK):
        return (
            f'<div style="display:flex;justify-content:space-between;'
            f'padding:7px 0;border-bottom:1px solid {_GRID};">'
            f'<span style="color:{_TEXT_MUTED};font-size:11.5px;">{lbl}</span>'
            f'<span style="color:{vc};font-size:12px;font-weight:600;">{val}</span></div>'
        )

    ult_fecha = str(row.get("ult_fecha", ""))[:7]
    badge = (
        f'<div style="display:inline-flex;align-items:center;gap:6px;padding:5px 12px;'
        f'background:{am["bg"]};border-radius:20px;font-size:11.5px;font-weight:700;'
        f'color:{am["color"]};">{_ALERTA_FRASE.get(alerta, _ALERTA_FRASE["Normal"])}</div>'
    )
    resumen_html = (
        f'<div style="margin:10px 0 14px;font-size:12.5px;color:{_TEXT_BODY};line-height:1.55;">'
        f'{_frase_resumen(row.get("var_mom"), var_yoy, alerta)}</div>'
    )
    rows = (
        row_html("Dato más reciente", ult_fecha) +
        row_html("Valor actual", _fmt(row.get("ult_valor"))) +
        row_html("Vs. mes anterior", mom_s, mom_c) +
        row_html("Vs. mismo mes del año pasado", yoy_s, yoy_c) +
        row_html("Promedio últimos 24 meses", _fmt(row.get("media")))
    )

    ytd_html = ""
    if comp and comp.get("yoy_ytd") is not None:
        ytd_c, ytd_s = arrow(comp["yoy_ytd"])
        rows += row_html(
            f"Acumulado {comp['meses_ytd']} meses de {comp['anio_actual']} vs. {comp['anio_anterior']}",
            ytd_s, ytd_c,
        )
        tendencia = _tendencia_reciente(comp)
        if tendencia:
            ytd_html = (
                f'<div style="margin-top:10px;padding:8px 10px;background:#F8FAFC;border:1px solid {_GRID};'
                f'border-radius:8px;font-size:11px;color:{_TEXT_MUTED};">{tendencia}</div>'
            )

    return (
        f'<div style="background:{_SURFACE};border:1px solid {_BORDER};border-radius:12px;padding:16px 18px;'
        f'border-left:4px solid {color};box-shadow:0 1px 3px rgba(15,23,42,0.05);">'
        f'<div>{badge}</div>'
        f'{resumen_html}'
        f'{rows}{ytd_html}</div>'
    )


# ── Resultado del análisis IA ────────────────────────────────────────────────
def _render_ai_result(result: dict | None) -> str:
    if not result:
        return (
            f'<div style="color:{_TEXT_MUTED};font-size:12px;padding:12px;text-align:center;'
            f'background:{_SURFACE};border:1px solid {_BORDER};border-radius:10px;">'
            f'Haz clic en "Analizar" para generar el análisis de impacto en TYASA.</div>'
        )
    error   = result.get("_error")
    analisis = result.get("analisis", "")
    if error and not analisis:
        return (
            f'<div style="color:{_NEG};padding:12px;font-size:12px;border-radius:8px;'
            f'background:rgba(198,40,40,0.08);">{error}</div>'
        )
    cached_badge = (
        f' <span style="font-size:9px;color:{_TEXT_MUTED};">caché</span>'
        if result.get("_cached") else ""
    )
    p_html = "".join(
        f'<p style="margin:0 0 12px;color:{_TEXT_BODY};font-size:13px;line-height:1.7;">{p}</p>'
        for p in analisis.strip().split("\n\n") if p.strip()
    ) or f'<p style="color:{_TEXT_BODY};font-size:13px;">{analisis.strip()}</p>'

    return (
        f'<div style="background:{_SURFACE};border:1px solid {_BORDER};border-radius:12px;padding:18px 20px;'
        f'border-left:4px solid #4A7BA7;margin-top:4px;box-shadow:0 1px 3px rgba(15,23,42,0.05);">'
        f'<div style="font-size:10px;color:{_TEXT_MUTED};font-weight:700;text-transform:uppercase;'
        f'letter-spacing:0.06em;margin-bottom:12px;">ANÁLISIS IA · IMPACTO TYASA{cached_badge}</div>'
        f'{p_html}</div>'
    )


# ── Noticias relacionadas ────────────────────────────────────────────────────
@st.cache_data(ttl=1800, show_spinner=False)
def _noticias_indicador_cached(clave: str, grupo: str, max_r: int = 8) -> list:
    return buscar_noticias_indicador(clave, grupo, max_resultados=max_r)


def _noticias_html(noticias: list) -> str:
    if not noticias:
        return (
            f'<div style="color:{_TEXT_MUTED};font-size:12px;padding:12px;text-align:center;'
            f'background:{_SURFACE};border:1px solid {_BORDER};border-radius:10px;">Sin noticias relacionadas recientes.</div>'
        )
    items = ""
    for n in noticias[:8]:
        titulo  = n.get("titulo", "")
        url     = n.get("url", "#")
        fuente  = n.get("fuente", "")
        fecha   = n.get("fecha_pub", "")
        meta = "  ·  ".join(x for x in [fuente, fecha] if x)
        items += (
            f'<a href="{url}" target="_blank" style="text-decoration:none;">'
            f'<div style="padding:10px 12px;border-bottom:1px solid {_GRID};">'
            f'<div style="color:{_TEXT_BODY};font-size:12.5px;font-weight:500;line-height:1.4;">{titulo}</div>'
            f'<div style="color:{_TEXT_MUTED};font-size:10.5px;margin-top:3px;">{meta}</div>'
            f'</div></a>'
        )
    return f'<div style="background:{_SURFACE};border:1px solid {_BORDER};border-radius:12px;overflow:hidden;">{items}</div>'


# ── Sección de generación de reportes ────────────────────────────────────────
def _render_reporte_section(clave: str, tab_key: str, g: dict, periodos: int,
                             incluir_noticias: bool, api_key: str) -> None:
    label = INDICADORES_LABEL.get(clave, clave)
    nota_ia = (
        "Incluye gráfica, estadísticas en lenguaje ejecutivo, comparación anual, noticias y un "
        "análisis con proyección e implicaciones para TYASA generado por IA."
        if api_key else
        "Incluye gráfica, estadísticas en lenguaje ejecutivo, comparación anual y noticias. "
        "Configura GEMINI_API_KEY para agregar el análisis con proyección e implicaciones para TYASA."
    )
    st.markdown(
        f"<p style='color:{_TEXT_MUTED};font-size:12px;margin:8px 0 10px;'>{nota_ia}</p>",
        unsafe_allow_html=True,
    )
    col_w, col_p = st.columns(2)
    fname_base = f"INEGI_{clave}_{label}".replace(" ", "_").replace("/", "-")
    with col_w:
        if st.button("Generar Word", key=f"genw_{clave}_{tab_key}", width="stretch"):
            with st.spinner("Generando documento Word (con análisis IA)..." if api_key else "Generando documento Word..."):
                data = generar_word_indicador(clave, periodos=periodos, incluir_noticias=incluir_noticias,
                                               api_key=api_key)
            st.session_state[f"docx_{clave}_{tab_key}"] = data
        if st.session_state.get(f"docx_{clave}_{tab_key}"):
            st.download_button(
                "Descargar .docx", data=st.session_state[f"docx_{clave}_{tab_key}"],
                file_name=f"{fname_base}.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                key=f"dlw_{clave}_{tab_key}", width="stretch",
            )
    with col_p:
        if st.button("Generar PDF", key=f"genp_{clave}_{tab_key}", width="stretch"):
            with st.spinner("Generando documento PDF (con análisis IA)..." if api_key else "Generando documento PDF..."):
                data = generar_pdf_indicador(clave, periodos=periodos, incluir_noticias=incluir_noticias,
                                              api_key=api_key)
            st.session_state[f"pdf_{clave}_{tab_key}"] = data
        if st.session_state.get(f"pdf_{clave}_{tab_key}"):
            st.download_button(
                "Descargar .pdf", data=st.session_state[f"pdf_{clave}_{tab_key}"],
                file_name=f"{fname_base}.pdf", mime="application/pdf",
                key=f"dlp_{clave}_{tab_key}", width="stretch",
            )


# ── Contenido del expander (chart + stats + AI) ──────────────────────────────
def _render_detail(clave: str, tab_key: str, g: dict,
                   alerts_idx: pd.DataFrame, gemini_key: str) -> None:
    label = INDICADORES_LABEL.get(clave, clave)
    row   = alerts_idx.loc[clave] if clave in alerts_idx.index else None
    es_mensual = g.get("freq") == "mensual"

    # ── Filtros de la gráfica ────────────────────────────────────────────────
    col_rango, col_vista = st.columns([2, 1.3])
    with col_rango:
        rango_key = f"rango_{clave}_{tab_key}"
        rango_lbl = st.segmented_control(
            "Rango", options=list(_RANGOS.keys()), default="24M",
            key=rango_key, label_visibility="collapsed",
        ) or "24M"
    with col_vista:
        vista = "Serie histórica"
        if es_mensual:
            vista_key = f"vista_{clave}_{tab_key}"
            vista = st.segmented_control(
                "Vista", options=["Serie histórica", "Comparación anual"], default="Serie histórica",
                key=vista_key, label_visibility="collapsed",
            ) or "Serie histórica"

    periodos = _RANGOS[rango_lbl]
    with st.spinner(f"Cargando {label}..."):
        df_serie = load_serie(clave, periodos=periodos)
    comp = load_comparacion_anual(clave) if es_mensual else {}

    # Chart + stats
    col_chart, col_stats = st.columns([3, 2])
    with col_chart:
        if vista == "Comparación anual" and comp and comp.get("anio_actual"):
            st.plotly_chart(
                _make_yoy_chart(comp, label, g["color"]),
                width="stretch",
                key=f"pltyoy_{clave}_{tab_key}",
            )
        elif not df_serie.empty:
            st.plotly_chart(
                _make_chart(df_serie, label, g["color"]),
                width="stretch",
                key=f"plt_{clave}_{tab_key}",
            )
        else:
            st.info("Sin datos históricos para este indicador.")
    with col_stats:
        st.html(_stats_card(row, df_serie, g["color"], comp))

    # AI analysis
    st.divider()
    skey = f"inegi_ai_{clave}"
    col_lbl, col_btn, col_frz = st.columns([4, 1.5, 1])
    with col_lbl:
        st.markdown(
            f"<p style='color:{_TEXT_MUTED};font-size:12px;margin:8px 0 0;'>"
            "Análisis de impacto con Gemini · contexto TYASA y la industria siderúrgica mexicana</p>",
            unsafe_allow_html=True,
        )
    with col_btn:
        st.markdown("<div style='height:6px'></div>", unsafe_allow_html=True)
        run_ai = st.button(
            "Analizar", key=f"runai_{clave}_{tab_key}", width="stretch"
        )
    with col_frz:
        st.markdown("<div style='height:6px'></div>", unsafe_allow_html=True)
        frz = st.checkbox("Regenerar", value=False, key=f"frz_{clave}_{tab_key}")

    if run_ai and gemini_key:
        st.session_state[skey] = analizar_indicador_inegi(
            clave       = clave,
            label       = label,
            group_label = g["label"],
            group_desc  = g["desc"],
            alerta      = row.get("alerta", "Normal") if row is not None else "Normal",
            z_score     = float(row.get("z_score", 0)) if row is not None else 0.0,
            ult_valor   = row.get("ult_valor") if row is not None else None,
            var_mom     = row.get("var_mom") if row is not None else None,
            var_yoy     = _calc_yoy(df_serie),
            media       = row.get("media") if row is not None else None,
            valores_recientes = _serie_to_list(df_serie),
            api_key     = gemini_key,
            force_refresh = frz,
        )
    elif run_ai:
        st.session_state[skey] = {
            "analisis": "",
            "_cached": False,
            "_error": "Configura GEMINI_API_KEY en .streamlit/secrets.toml",
        }

    st.html(_render_ai_result(st.session_state.get(skey)))

    # Noticias relacionadas
    st.divider()
    st.markdown(
        f"<p style='color:{_TEXT_MUTED};font-size:12px;font-weight:600;text-transform:uppercase;"
        "letter-spacing:0.06em;margin:0 0 8px;'>Noticias relacionadas</p>",
        unsafe_allow_html=True,
    )
    gkey_for_news = next((k for k, v in GRUPOS_INEGI.items() if v is g), "")
    with st.spinner("Buscando noticias..."):
        noticias = _noticias_indicador_cached(clave, gkey_for_news)
    st.html(_noticias_html(noticias))

    # Generación de reporte
    st.divider()
    st.markdown(
        f"<p style='color:{_TEXT_MUTED};font-size:12px;font-weight:600;text-transform:uppercase;"
        "letter-spacing:0.06em;margin:0 0 4px;'>Generar reporte de este indicador</p>",
        unsafe_allow_html=True,
    )
    _render_reporte_section(
        clave, tab_key, g, periodos,
        incluir_noticias=True,
        api_key=gemini_key,
    )


# ── Página principal ─────────────────────────────────────────────────────────
def main():
    render()


def render():
    col_title, col_btn = st.columns([6, 1])
    with col_title:
        st.markdown(
            f"<h2 style='color:{_TEXT_DARK};margin-bottom:2px;'>Indicadores INEGI</h2>"
            f"<p style='color:{_TEXT_MUTED};margin:0;'>52 series macroeconómicas · 12 grupos · "
            "alertas Z-score · comparación anual · noticias · reportes descargables</p>",
            unsafe_allow_html=True,
        )
    with col_btn:
        st.markdown("<div style='padding-top:14px;'></div>", unsafe_allow_html=True)
        if st.button("Refrescar", width="stretch", key="inegi_refresh"):
            calcular_alertas.clear()
            load_sparklines.clear()
            load_serie.clear()
            st.rerun()

    st.divider()

    # ── Carga de datos ───────────────────────────────────────────────────────
    try:
        with st.spinner("Calculando alertas Z-score..."):
            df_alerts  = calcular_alertas()
            sparklines = load_sparklines(12)
    except Exception as exc:
        st.error(f"Error al conectar con Oracle ADW: {exc}")
        st.info("Verifica que `GOLD_INDICADORES_INEGI` exista y que las credenciales de Oracle (secrets.toml / .env) estén activas.")
        return

    if df_alerts.empty:
        st.info("Sin datos en `GOLD_INDICADORES_INEGI`. Ejecuta `scripts/update_inegi_data.py` para cargar datos.")
        return

    df_alerts["clave"] = df_alerts["clave"].astype(str)
    alerts_idx = df_alerts.drop_duplicates("clave").set_index("clave")

    # ── Banner de alertas ────────────────────────────────────────────────────
    st.html(_alert_summary(df_alerts))
    st.markdown("<div style='margin-bottom:6px;'></div>", unsafe_allow_html=True)

    # ── Segmentación Mensual / Anual (mensual prioritario) ──────────────────
    freq_sel = st.segmented_control(
        "Frecuencia", options=["Mensual", "Anual"], default="Mensual",
        key="inegi_freq_sel",
    ) or "Mensual"
    st.markdown("<div style='margin-bottom:4px;'></div>", unsafe_allow_html=True)

    # ── Glosario de siglas ───────────────────────────────────────────────────
    with st.expander("¿Qué significa cada sigla?"):
        cols_gloss = st.columns(3)
        for idx, (sigla, significado) in enumerate(GRUPOS_TOOLTIP.items()):
            with cols_gloss[idx % 3]:
                st.markdown(f"**{sigla}** — {significado}")

    # ── Tabs (botones con tooltip nativo de Streamlit — hover muestra el
    # significado de la sigla; st.tabs() no soporta esto) ───────────────────
    group_keys  = GRUPOS_MENSUALES if freq_sel == "Mensual" else GRUPOS_ANUALES
    non_normal  = df_alerts[df_alerts["alerta"] != "Normal"]
    alert_count = len(non_normal)
    alert_label = f"Alertas ({alert_count})" if alert_count else "Alertas"
    mapa_label  = "Mapa por Estado"
    tab_keys    = list(group_keys) + [mapa_label, alert_label]

    if st.session_state.get("inegi_tab_sel") not in tab_keys:
        st.session_state.inegi_tab_sel = tab_keys[0]

    st.markdown(
        """
        <style>
        [data-testid="stVerticalBlock"]:has(#inegi-tabs-marker) + [data-testid="stHorizontalBlock"] button {
            border: none !important; border-bottom: 3px solid transparent !important;
            border-radius: 0 !important; background: transparent !important;
            color: #64748B !important; font-weight: 600 !important; box-shadow: none !important;
        }
        [data-testid="stVerticalBlock"]:has(#inegi-tabs-marker) + [data-testid="stHorizontalBlock"] button[kind="primary"] {
            border-bottom: 3px solid #1B3A5C !important; color: #1B3A5C !important;
            background: transparent !important;
        }
        </style>
        <div id="inegi-tabs-marker" style="display:none"></div>
        """,
        unsafe_allow_html=True,
    )
    tab_cols = st.columns(len(tab_keys))
    for i, key in enumerate(tab_keys):
        with tab_cols[i]:
            if st.button(
                key, key=f"inegi_tab_btn_{key}", width="stretch",
                type="primary" if st.session_state.inegi_tab_sel == key else "secondary",
                help=GRUPOS_TOOLTIP.get(key),
            ):
                st.session_state.inegi_tab_sel = key
                st.rerun()
    st.markdown("<div style='margin-bottom:10px;'></div>", unsafe_allow_html=True)

    tab_sel = st.session_state.inegi_tab_sel

    # ── Group tabs ───────────────────────────────────────────────────────────
    for gkey in group_keys:
        if tab_sel != gkey:
            continue
        g      = GRUPOS_INEGI[gkey]
        claves = g["claves"]

        # Overview compacto
        st.html(_group_grid(gkey, g, alerts_idx, sparklines))

        with st.expander("Generar reporte de todo el grupo", expanded=False):
            nota_grp = (
                f"Un análisis con proyección e implicaciones para TYASA por cada uno de los "
                f"{len(claves)} indicadores del grupo — puede tardar un poco más por las llamadas a IA."
                if _GEMINI_KEY else
                "Configura GEMINI_API_KEY para incluir el análisis con proyección por indicador."
            )
            st.caption(nota_grp)
            col_w, col_p = st.columns(2)
            with col_w:
                if st.button("Generar Word (grupo)", key=f"genw_grp_{gkey}", width="stretch"):
                    with st.spinner("Generando documento Word del grupo..."):
                        st.session_state[f"docx_grp_{gkey}"] = generar_word_grupo(
                            gkey, periodos=24, api_key=_GEMINI_KEY
                        )
                if st.session_state.get(f"docx_grp_{gkey}"):
                    st.download_button(
                        "Descargar .docx", data=st.session_state[f"docx_grp_{gkey}"],
                        file_name=f"INEGI_Grupo_{gkey}.docx",
                        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        key=f"dlw_grp_{gkey}", width="stretch",
                    )
            with col_p:
                if st.button("Generar PDF (grupo)", key=f"genp_grp_{gkey}", width="stretch"):
                    with st.spinner("Generando documento PDF del grupo..."):
                        st.session_state[f"pdf_grp_{gkey}"] = generar_pdf_grupo(
                            gkey, periodos=24, api_key=_GEMINI_KEY
                        )
                if st.session_state.get(f"pdf_grp_{gkey}"):
                    st.download_button(
                        "Descargar .pdf", data=st.session_state[f"pdf_grp_{gkey}"],
                        file_name=f"INEGI_Grupo_{gkey}.pdf", mime="application/pdf",
                        key=f"dlp_grp_{gkey}", width="stretch",
                    )

        st.markdown(
            "<p style='color:#64748B;font-size:11px;margin:16px 0 8px;'>"
            "▼  Haz clic en un indicador para ver su gráfica completa y análisis IA</p>",
            unsafe_allow_html=True,
        )

        # Expander por indicador
        for clave in claves:
            label  = INDICADORES_LABEL.get(clave, clave)
            alerta = alerts_idx.loc[clave]["alerta"] if clave in alerts_idx.index else "Normal"
            am     = _ALERT[alerta]
            try:
                z_val  = float(alerts_idx.loc[clave]["z_score"]) if clave in alerts_idx.index else 0.0
                z_str  = f"  z={z_val:+.2f}" if alerta != "Normal" else ""
            except Exception:
                z_str = ""
            exp_label = f"{label}  ·  {alerta.upper()}{z_str}"
            with st.expander(exp_label, expanded=False):
                _render_detail(clave, gkey, g, alerts_idx, _GEMINI_KEY)

    # ── Mapa por Estado tab ──────────────────────────────────────────────────
    if tab_sel == mapa_label:
        render_mapa_estatal()

    # ── Alerts tab ───────────────────────────────────────────────────────────
    if tab_sel == alert_label:
        if non_normal.empty:
            st.success("Todos los indicadores están en rango normal.")
        else:
            df_sorted = non_normal.copy()
            df_sorted["_ord"] = df_sorted["alerta"].map(_ORDER).fillna(3)
            df_sorted = df_sorted.sort_values("_ord")

            st.html(
                f"<p style='color:{_TEXT_MUTED};font-size:13px;margin:4px 0 12px;'>"
                f"{len(df_sorted)} indicadores fuera de rango normal — ordenados por severidad.</p>"
            )

            clave_to_group = {}
            for gk, gv in GRUPOS_INEGI.items():
                for c in gv["claves"]:
                    clave_to_group[c] = gk

            for _, arow in df_sorted.iterrows():
                clave_a  = str(arow["clave"])
                label_a  = INDICADORES_LABEL.get(clave_a, clave_a)
                alerta_a = arow.get("alerta", "Normal")
                am_a     = _ALERT[alerta_a]
                gkey_a   = clave_to_group.get(clave_a, "?")
                g_a      = GRUPOS_INEGI.get(gkey_a, GRUPOS_INEGI["IMAI"])
                try:
                    z_val = float(arow["z_score"])
                    z_str = f"  z={z_val:+.2f}"
                except Exception:
                    z_str = ""
                exp_label = (
                    f"{label_a}  ·  {alerta_a.upper()}{z_str}  "
                    f"[{gkey_a}]"
                )
                with st.expander(exp_label, expanded=(alerta_a == "Critico")):
                    _render_detail(clave_a, f"alerta_{clave_a}", g_a, alerts_idx, _GEMINI_KEY)

    # ── Footer ───────────────────────────────────────────────────────────────
    ult = ""
    if "ult_fecha" in df_alerts.columns:
        try:
            ult = f" · último dato: {str(df_alerts['ult_fecha'].dropna().max())[:7]}"
        except Exception:
            pass
    st.caption(
        f"Fuente: INEGI BIE · tabla gold_indicadores_inegi · "
        f"{len(df_alerts)} indicadores activos{ult}"
    )


if __name__ == "__main__":
    main()
