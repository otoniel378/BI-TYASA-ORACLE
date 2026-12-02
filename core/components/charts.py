"""
charts.py - Graficos Plotly compactos estilo Power BI para TYASA BI.
"""

import plotly.express as px
import plotly.graph_objects as go
import pandas as pd
from config import COLORS, HEATMAP_COLORSCALE

_COLOR_SEQ = [
    "#1B3A5C", "#3B82F6", "#06B6D4", "#10B981", "#F59E0B",
    "#8B5CF6", "#EF4444", "#EC4899", "#14B8A6", "#F97316",
]

_FONT      = dict(family="Segoe UI, -apple-system, Inter, Arial", color="#334155", size=11)
_AX_FONT   = dict(color="#64748B", size=10)
_GRID      = "#EEF2F7"
_LINE      = "#DDE3EC"
_H = 240

_LAYOUT_BASE = dict(
    paper_bgcolor="#FFFFFF",
    plot_bgcolor="#FFFFFF",
    font=_FONT,
    margin=dict(l=42, r=12, t=36, b=32),
    # Streamlit reutiliza el mismo componente Plotly entre reruns (Plotly.react
    # por debajo) cuando el gráfico no cambia de posición/key, así que esta
    # transición sí anima cambios de datos (ej. cambiar un filtro) en vez de
    # solo redibujar de golpe.
    transition=dict(duration=400, easing="cubic-in-out"),
    legend=dict(
        orientation="h", yanchor="bottom", y=-0.32,
        xanchor="center", x=0.5,
        font=dict(size=10, color="#64748B"),
        bgcolor="rgba(0,0,0,0)",
    ),
)

_XAX = dict(showgrid=False, zeroline=False, linecolor=_LINE, tickfont=_AX_FONT, title_font=_AX_FONT, ticklen=3)
_YAX = dict(showgrid=True, gridcolor=_GRID, gridwidth=1, zeroline=False, linecolor=_LINE, tickfont=_AX_FONT, title_font=_AX_FONT, ticklen=0)


def _title(text):
    return dict(text=text, font=dict(size=12, color="#1E293B", family="Segoe UI, sans-serif"), x=0, xanchor="left", pad=dict(b=4))


def linea_temporal(df, x, y, color=None, titulo="", y_label="Ton", show_area=False, height=None):
    if df.empty:
        return _empty_fig(titulo)
    es_multi_serie = bool(color and color in df.columns)
    if es_multi_serie:
        fig = px.line(df, x=x, y=y, color=color, color_discrete_sequence=_COLOR_SEQ)
    else:
        if show_area:
            fig = px.area(df, x=x, y=y)
            fig.update_traces(line=dict(color=COLORS["primary"], width=2), fillcolor="rgba(27,58,92,0.07)")
        else:
            fig = px.line(df, x=x, y=y)
            fig.update_traces(line=dict(color=COLORS["primary"], width=2))
    fig.update_traces(mode="lines+markers", marker=dict(size=3.5, symbol="circle"))
    xax = dict(_XAX, title="")
    yax = dict(_YAX, title=y_label)
    layout = dict(_LAYOUT_BASE)
    if es_multi_serie:
        # Con leyenda de varias series el renglón de abajo necesita más aire, si
        # no el texto de la leyenda se encima con las etiquetas del eje X.
        layout["margin"] = dict(_LAYOUT_BASE["margin"], b=80)
        layout["legend"] = dict(_LAYOUT_BASE["legend"], y=-0.32)
    fig.update_layout(
        **layout, height=height or (_H + (130 if es_multi_serie else 20)),
        title=_title(titulo), xaxis=xax, yaxis=yax, hovermode="x unified",
    )
    return fig


def barras_horizontales(df, x, y, titulo="", x_label="Ton", max_items=12, height=None):
    if df.empty:
        return _empty_fig(titulo)
    df_plot = df.nlargest(max_items, x).sort_values(x, ascending=True)
    fig = px.bar(df_plot, x=x, y=y, orientation="h", color_discrete_sequence=[COLORS["primary"]], text=x)
    fig.update_traces(texttemplate="%{text:,.0f}", textposition="outside", textfont=dict(size=9, color="#64748B"), marker_line_width=0, marker_opacity=0.88, cliponaxis=False)
    xax = dict(_XAX, title=x_label, showgrid=True, gridcolor=_GRID)
    # automargin: las etiquetas de fracción ahora llevan línea + descripción y
    # no caben en el margen fijo de _LAYOUT_BASE — sin esto Plotly las corta
    # con "...". max_items filas visibles: la altura crece con la lista.
    yax = dict(_YAX, title="", showgrid=False, tickfont=dict(size=10, color="#334155"), automargin=True)
    fig.update_layout(
        **_LAYOUT_BASE, height=height or max(280, 28 * len(df_plot) + 70),
        title=_title(titulo), xaxis=xax, yaxis=yax, showlegend=False,
    )
    return fig


def donut(df, names, values, titulo="", hole=0.55):
    if df.empty:
        return _empty_fig(titulo)
    fig = px.pie(df, names=names, values=values, hole=hole, color_discrete_sequence=_COLOR_SEQ)
    fig.update_traces(
        textposition="outside",
        textinfo="percent+label",
        textfont=dict(size=10, family="Segoe UI, sans-serif"),
        hovertemplate="%{label}<br>%{value:,.1f} ton - %{percent}",
        marker=dict(line=dict(color="#FFFFFF", width=2.5)),
        pull=[0.05] + [0]*20
    )
    # Avoid duplicate legend from _LAYOUT_BASE
    layout = dict(_LAYOUT_BASE)
    layout.pop("legend", None)
    fig.update_layout(
        **layout,
        title=_title(titulo),
        showlegend=True,
        legend=dict(
            orientation="v",
            yanchor="middle",
            y=0.5,
            xanchor="right",
            x=1.3,
            font=dict(size=9, color="#334155"),
            bgcolor="rgba(0,0,0,0)",
        ),
    )
    return fig


def barras_verticales(df, x, y, titulo="", y_label="Ton", x_label="", max_items=12):
    if df.empty:
        return _empty_fig(titulo)
    df_plot = df.nlargest(max_items, y) if y in df.columns else df.head(max_items)
    fig = px.bar(df_plot, x=x, y=y, color_discrete_sequence=[COLORS["primary"]], text=y)
    fig.update_traces(
        texttemplate="%{text:,.0f}", textposition="outside",
        textfont=dict(size=9, color="#64748B"),
        marker_line_width=0, marker_opacity=0.88,
    )
    xax = dict(_XAX, title=x_label, tickangle=-30, tickfont=dict(size=9, color="#334155"))
    yax = dict(_YAX, title=y_label)
    fig.update_layout(**_LAYOUT_BASE, title=_title(titulo), xaxis=xax, yaxis=yax, showlegend=False)
    return fig


def treemap(df, path, values, titulo=""):
    if df.empty:
        return _empty_fig(titulo)
    fig = px.treemap(df, path=path, values=values, color=values, color_continuous_scale=HEATMAP_COLORSCALE)
    fig.update_traces(textfont=dict(size=11, family="Segoe UI, sans-serif"), marker=dict(line=dict(width=2, color="#FFFFFF")), hovertemplate="%{label}<br>%{value:,.1f} ton<extra></extra>")
    fig.update_layout(**_LAYOUT_BASE, title=_title(titulo), coloraxis_showscale=False)
    return fig


def heatmap(pivot_df, titulo="", x_label="Ano", y_label="Mes", fmt=".0f"):
    if pivot_df.empty:
        return _empty_fig(titulo)
    fig = go.Figure(data=go.Heatmap(z=pivot_df.values, x=[str(c) for c in pivot_df.columns], y=pivot_df.index.tolist(), colorscale=HEATMAP_COLORSCALE, hoverongaps=False, hovertemplate=f"<b>%{{y}} - %{{x}}</b><br>%{{z:{fmt}}} ton<extra></extra>", showscale=True))
    xax = dict(_XAX, title=x_label)
    yax = dict(_YAX, title=y_label, showgrid=False)
    fig.update_layout(**_LAYOUT_BASE, title=_title(titulo), xaxis=xax, yaxis=yax, coloraxis_colorbar=dict(thickness=10, tickfont=dict(size=9, color="#64748B"), outlinewidth=0))
    return fig


def pareto(df, x, y, y_acum="PCT_ACUM", titulo="Analisis Pareto", max_items=25):
    if df.empty:
        return _empty_fig(titulo)
    df_plot = df.head(max_items).copy()
    fig = go.Figure()
    fig.add_trace(go.Bar(x=df_plot[x], y=df_plot[y], name="Toneladas", marker_color=COLORS["primary"], marker_opacity=0.88, marker_line_width=0, hovertemplate="%{x}<br>%{y:,.1f} ton<extra></extra>"))
    if y_acum in df_plot.columns:
        fig.add_trace(go.Scatter(x=df_plot[x], y=df_plot[y_acum], name="% Acum.", yaxis="y2", line=dict(color="#F59E0B", width=1.8, dash="dot"), mode="lines+markers", marker=dict(size=3.5, color="#F59E0B"), hovertemplate="%{x}<br>%{y:.1f}%<extra></extra>"))
        fig.add_hline(y=80, yref="y2", line=dict(color="#EF4444", width=1, dash="dash"), annotation_text="80%", annotation_position="right", annotation_font=dict(size=9, color="#EF4444"))
    layout = {k: v for k, v in _LAYOUT_BASE.items() if k != "legend"}
    xax = dict(_XAX, tickangle=-38, tickfont=dict(size=8, color="#64748B"))
    yax = dict(_YAX, title="Ton")
    fig.update_layout(**layout, height=_H+20, title=_title(titulo), xaxis=xax, yaxis=yax, yaxis2=dict(title="% Acum.", overlaying="y", side="right", range=[0, 108], showgrid=False, ticksuffix="%", tickfont=_AX_FONT, title_font=_AX_FONT), legend=dict(orientation="h", y=-0.35, x=0.5, xanchor="center", font=dict(size=9, color="#64748B")), barmode="overlay")
    return fig


# Paleta categórica para composiciones apiladas — validada (separación entre
# vecinos con y sin daltonismo) sobre fondo blanco. "Otros" va siempre en gris.
_CAT_ESTRUCTURA = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300"]
_TEXTO_OSCURO_EN = {"#1baf7a", "#eda100", "#e87ba4", "#B8BCC4"}
_OTROS = "#B8BCC4"
# Par divergente (sube / baja) — neutro a propósito: que suban las importaciones
# no es "bueno" ni "malo" por sí solo, así que no se usa verde/rojo.
_SUBE, _BAJA = "#2a78d6", "#eb6834"


def estructura_100(df, fila, categoria, valor, titulo="", orden_filas=None, height=240):
    """Barras horizontales 100% apiladas: una barra por <fila> (ej. periodo) con
    la composición por <categoria>. El color sigue a la categoría, no a su
    posición, así que la misma categoría tiene el mismo color en cada barra.
    Más de 6 categorías se juntan en "Otros"."""
    if df.empty:
        return _empty_fig(titulo)
    d = df.copy()
    cats = [c for c in d[categoria].drop_duplicates() if c != "Otros"]
    if len(cats) > len(_CAT_ESTRUCTURA):
        d.loc[d[categoria].isin(cats[len(_CAT_ESTRUCTURA):]), categoria] = "Otros"
        cats = cats[:len(_CAT_ESTRUCTURA)]
    d = d.groupby([fila, categoria], as_index=False)[valor].sum()
    d["pct"] = d[valor] / d.groupby(fila)[valor].transform("sum") * 100
    if "Otros" in set(d[categoria]):
        cats.append("Otros")
    filas = orden_filas or list(d[fila].drop_duplicates())

    fig = go.Figure()
    for i, cat in enumerate(cats):
        color = _OTROS if cat == "Otros" else _CAT_ESTRUCTURA[i]
        sub = d[d[categoria] == cat].set_index(fila).reindex(filas)
        pct = sub["pct"].fillna(0)
        fig.add_trace(go.Bar(
            y=filas, x=pct, name=cat, orientation="h",
            marker=dict(color=color, line=dict(color="#FFFFFF", width=2)),
            text=[f"{p:.0f}%" if p >= 6 else "" for p in pct],
            textposition="inside", insidetextanchor="middle",
            textfont=dict(size=10, color="#1F2937" if color in _TEXTO_OSCURO_EN else "#FFFFFF"),
            customdata=sub[valor].fillna(0),
            hovertemplate=f"<b>{cat}</b><br>%{{y}}: %{{x:.1f}}% · %{{customdata:,.0f}} t<extra></extra>",
        ))
    layout = dict(_LAYOUT_BASE)
    layout["legend"] = dict(_LAYOUT_BASE["legend"], y=-0.25, traceorder="normal")
    layout["margin"] = dict(_LAYOUT_BASE["margin"], l=64, b=60)
    fig.update_layout(
        **layout, height=height, title=_title(titulo), barmode="stack",
        xaxis=dict(_XAX, range=[0, 100], ticksuffix="%", showgrid=False),
        yaxis=dict(_YAX, title="", showgrid=False, autorange="reversed", type="category",
                   tickfont=dict(size=11, color="#334155")),
    )
    return fig


def barras_con_tendencia(df, x, y_barras, y_linea, titulo="", y_label="", nombre_barras="Mensual",
                         nombre_linea="Tendencia", hover_extra=None, sufijo="", height=None, decimales=1):
    """Barras tenues para el dato mensual (que puede brincar mucho) + una línea
    para la tendencia suavizada (ej. 12 meses móviles), en el MISMO eje y la
    misma unidad. <hover_extra>: columna con texto ya formateado para el tooltip."""
    if df.empty:
        return _empty_fig(titulo)
    extra = df[hover_extra] if hover_extra else [""] * len(df)
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=df[x], y=df[y_barras], name=nombre_barras,
        marker=dict(color="rgba(74,123,167,0.35)", line=dict(width=0)),
        customdata=extra,
        hovertemplate=f"{nombre_barras}: <b>%{{y:,.{decimales}f}}{sufijo}</b> %{{customdata}}<extra></extra>",
    ))
    fig.add_trace(go.Scatter(
        x=df[x], y=df[y_linea], name=nombre_linea, mode="lines",
        line=dict(color=COLORS["primary"], width=2.5),
        hovertemplate=f"{nombre_linea}: <b>%{{y:,.{decimales}f}}{sufijo}</b><extra></extra>",
    ))
    ultimo = df.dropna(subset=[y_linea]).iloc[-1] if df[y_linea].notna().any() else None
    if ultimo is not None:
        fig.add_annotation(
            x=ultimo[x], y=ultimo[y_linea], text=f"<b>{ultimo[y_linea]:,.{decimales}f}{sufijo}</b>",
            showarrow=False, xanchor="left", xshift=6, font=dict(size=11, color=COLORS["primary"]),
        )
    layout = dict(_LAYOUT_BASE)
    layout["margin"] = dict(_LAYOUT_BASE["margin"], r=44, b=70)
    fig.update_layout(
        **layout, height=height or 380, title=_title(titulo), hovermode="x unified", bargap=0.25,
        xaxis=dict(_XAX, title=""),
        yaxis=dict(_YAX, title=y_label, ticksuffix=sufijo, rangemode="tozero"),
    )
    return fig


def barras_divergentes(df, x, y, titulo="", x_label="Ton", resaltar=None, height=None, sufijo=" t"):
    """Barras horizontales que crecen a la derecha si <x> es positivo y a la
    izquierda si es negativo (ganadores/perdedores). Si <df> trae columnas
    "anterior" y "actual", se muestran en el tooltip. <resaltar>: texto que, si
    aparece en la etiqueta, la pone en negritas (ej. la propia TYASA)."""
    if df.empty:
        return _empty_fig(titulo)
    d = df.sort_values(x, ascending=True)
    colores = [_SUBE if v > 0 else _BAJA for v in d[x]]
    textos = [f"{'▲' if v > 0 else '▼'} {abs(v):,.0f}" for v in d[x]]
    tiene_detalle = {"anterior", "actual"} <= set(d.columns)
    fig = go.Figure(go.Bar(
        y=d[y], x=d[x], orientation="h",
        marker=dict(color=colores, line=dict(width=0)),
        text=textos, textposition="outside", textfont=dict(size=10, color="#475569"),
        cliponaxis=False,
        customdata=d[["anterior", "actual"]].to_numpy() if tiene_detalle else None,
        hovertemplate=(
            f"<b>%{{y}}</b><br>Cambio: %{{x:+,.0f}}{sufijo}<br>"
            f"Antes %{{customdata[0]:,.0f}}{sufijo} → ahora %{{customdata[1]:,.0f}}{sufijo}<extra></extra>"
            if tiene_detalle else f"<b>%{{y}}</b><br>Cambio: %{{x:+,.0f}}{sufijo}<extra></extra>"
        ),
    ))
    etiquetas = list(d[y])
    ticktext = [f"<b>{e}</b>" if resaltar and resaltar in e else e for e in etiquetas]
    # Rango ajustado a los datos (con aire para el texto de afuera), no simétrico:
    # si casi todo bajó, la mitad derecha quedaría vacía.
    lo, hi = min(d[x].min(), 0), max(d[x].max(), 0)
    aire = (hi - lo) * 0.22 or 1
    layout = dict(_LAYOUT_BASE)
    layout["margin"] = dict(_LAYOUT_BASE["margin"], l=12, r=24)
    fig.update_layout(
        **layout, height=height or max(260, 26 * len(d) + 90), title=_title(titulo), showlegend=False,
        xaxis=dict(_XAX, title=x_label, range=[lo - aire, hi + aire], zeroline=True, zerolinecolor="#94A3B8",
                   zerolinewidth=1, showgrid=True, gridcolor=_GRID),
        yaxis=dict(_YAX, title="", showgrid=False, tickmode="array", tickvals=etiquetas, ticktext=ticktext,
                   tickfont=dict(size=10, color="#334155"), automargin=True, type="category"),
    )
    return fig


_ENTRA, _SALE, _NETO = "#2a78d6", "#eb6834", "#1E293B"


def espejo_flujos(df, x, entra, sale, neto, titulo="", nombre_entra="Importación",
                  nombre_sale="Exportación", nombre_neto="Consumo aparente", height=None):
    """Lo que entra como barras hacia arriba, lo que sale hacia abajo (espejo) y el
    neto como línea encima — todo en toneladas, un solo eje."""
    if df.empty:
        return _empty_fig(titulo)
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=df[x], y=df[entra], name=nombre_entra, marker=dict(color=_ENTRA, line=dict(width=0)),
        hovertemplate=f"{nombre_entra}: <b>%{{y:,.0f}} t</b><extra></extra>",
    ))
    fig.add_trace(go.Bar(
        x=df[x], y=-df[sale], name=nombre_sale, marker=dict(color=_SALE, line=dict(width=0)),
        customdata=df[sale], hovertemplate=f"{nombre_sale}: <b>%{{customdata:,.0f}} t</b><extra></extra>",
    ))
    fig.add_trace(go.Scatter(
        x=df[x], y=df[neto], name=nombre_neto, mode="lines+markers",
        line=dict(color=_NETO, width=2), marker=dict(size=5, color=_NETO, line=dict(color="#FFFFFF", width=1.5)),
        hovertemplate=f"{nombre_neto}: <b>%{{y:,.0f}} t</b><extra></extra>",
    ))
    ultimo = df.iloc[-1]
    fig.add_annotation(
        x=ultimo[x], y=ultimo[neto], text=f"<b>{ultimo[neto]:,.0f} t</b>", showarrow=False,
        xanchor="left", xshift=8, font=dict(size=11, color=_NETO),
    )
    layout = dict(_LAYOUT_BASE)
    layout["margin"] = dict(_LAYOUT_BASE["margin"], r=70, b=70)
    fig.update_layout(
        **layout, height=height or 420, title=_title(titulo), barmode="relative", bargap=0.2,
        hovermode="x unified",
        xaxis=dict(_XAX, title=""),
        yaxis=dict(_YAX, title="Ton", zeroline=True, zerolinecolor="#94A3B8", zerolinewidth=1),
    )
    return fig


def barras_resaltada(df, x, y, resaltar, titulo="", y_label="Ton", sufijo=" t", height=None):
    """Barras verticales en un tono tenue, con la barra <resaltar> (valor de <x>)
    en el color principal — para ubicar el mes elegido dentro de la serie."""
    if df.empty:
        return _empty_fig(titulo)
    colores = [COLORS["primary"] if v == resaltar else "rgba(74,123,167,0.35)" for v in df[x]]
    fig = go.Figure(go.Bar(
        x=df[x], y=df[y], marker=dict(color=colores, line=dict(width=0)),
        hovertemplate=f"%{{x}}: <b>%{{y:,.0f}}{sufijo}</b><extra></extra>",
    ))
    sel = df[df[x] == resaltar]
    if not sel.empty:
        fig.add_annotation(
            x=resaltar, y=sel[y].iloc[0], text=f"<b>{sel[y].iloc[0]:,.0f}{sufijo}</b>", showarrow=False,
            yanchor="bottom", yshift=4, font=dict(size=11, color=COLORS["primary"]),
        )
    fig.update_layout(
        **_LAYOUT_BASE, height=height or 280, title=_title(titulo), showlegend=False, bargap=0.25,
        xaxis=dict(_XAX, title="", type="category"),
        yaxis=dict(_YAX, title=y_label, rangemode="tozero"),
    )
    return fig


def linea_vigencias(df, inicio, fin, etiqueta, valor, mes, titulo="", height=None):
    """Una barra por aviso, de su inicio a su fin de vigencia; el mes <mes>
    (YYYY-MM) va sombreado para ver qué avisos lo cubren y cuánto les queda."""
    if df.empty:
        return _empty_fig(titulo)
    d = df.copy()
    d[inicio] = pd.to_datetime(d[inicio])
    d[fin] = pd.to_datetime(d[fin])
    d = d.sort_values(valor, ascending=False)
    fig = go.Figure(go.Bar(
        y=d[etiqueta], base=d[inicio], x=(d[fin] - d[inicio]).dt.total_seconds() * 1000,
        orientation="h", marker=dict(color=COLORS["primary"], opacity=0.8, line=dict(width=0)),
        text=[f"{v:,.0f} t" for v in d[valor]], textposition="inside", insidetextanchor="start",
        textfont=dict(size=10, color="#FFFFFF"),
        customdata=list(zip(d[inicio].dt.strftime("%d/%m/%Y"), d[fin].dt.strftime("%d/%m/%Y"), d[valor])),
        hovertemplate="<b>%{y}</b><br>%{customdata[0]} → %{customdata[1]}<br>%{customdata[2]:,.1f} t<extra></extra>",
    ))
    ini_mes = pd.Timestamp(f"{mes}-01")
    fig.add_vrect(
        x0=ini_mes, x1=ini_mes + pd.offsets.MonthBegin(1), fillcolor="#eda100", opacity=0.15, line_width=0,
        annotation_text=mes, annotation_position="top left", annotation_font=dict(size=10, color="#92400E"),
    )
    layout = dict(_LAYOUT_BASE)
    layout["margin"] = dict(_LAYOUT_BASE["margin"], l=12)
    fig.update_layout(
        **layout, height=height or max(300, 24 * len(d) + 90), title=_title(titulo), showlegend=False,
        xaxis=dict(_XAX, type="date", title="", showgrid=True, gridcolor=_GRID, tickformat="%b %Y"),
        yaxis=dict(_YAX, title="", showgrid=False, autorange="reversed", type="category", automargin=True,
                   tickfont=dict(size=10, color="#334155")),
    )
    return fig


def cambio_puntos(df, y, antes, despues, titulo="", nombre_antes="Antes", nombre_despues="Ahora",
                  prefijo="$", sufijo="", height=None):
    """Gráfica de mancuerna: un punto gris para <antes>, uno de color para
    <despues> y la línea entre ambos. Muestra el nivel Y el cambio a la vez
    (ej. precio de un cuatrimestre contra el anterior)."""
    if df.empty:
        return _empty_fig(titulo)
    d = df.copy()
    d["_var"] = (d[despues] - d[antes]) / d[antes] * 100
    d = d.sort_values("_var", ascending=True)
    fig = go.Figure()
    for _, r in d.iterrows():
        fig.add_trace(go.Scatter(
            x=[r[antes], r[despues]], y=[r[y], r[y]], mode="lines", showlegend=False, hoverinfo="skip",
            line=dict(color="#CBD5E1", width=3),
        ))
    fig.add_trace(go.Scatter(
        x=d[antes], y=d[y], mode="markers", name=nombre_antes,
        marker=dict(size=10, color="#94A3B8", line=dict(color="#FFFFFF", width=2)),
        hovertemplate=f"{nombre_antes}: <b>{prefijo}%{{x:,.0f}}{sufijo}</b><extra></extra>",
    ))
    colores = [_SUBE if v >= 0 else _BAJA for v in d["_var"]]
    fig.add_trace(go.Scatter(
        x=d[despues], y=d[y], mode="markers+text", name=nombre_despues,
        marker=dict(size=11, color=colores, line=dict(color="#FFFFFF", width=2)),
        text=[f"{'▲' if v >= 0 else '▼'} {abs(v):.0f}%" for v in d["_var"]],
        textposition=["middle right" if v >= 0 else "middle left" for v in d["_var"]],
        textfont=dict(size=10, color="#475569"),
        customdata=d["_var"],
        hovertemplate=f"{nombre_despues}: <b>{prefijo}%{{x:,.0f}}{sufijo}</b> (%{{customdata:+.1f}}%)<extra></extra>",
    ))
    layout = dict(_LAYOUT_BASE)
    layout["margin"] = dict(_LAYOUT_BASE["margin"], l=12, r=40)
    fig.update_layout(
        **layout, height=height or max(280, 30 * len(d) + 80), title=_title(titulo),
        hovermode="y unified", showlegend=False,
        xaxis=dict(_XAX, title="", tickprefix=prefijo, ticksuffix=sufijo, showgrid=True, gridcolor=_GRID),
        yaxis=dict(_YAX, title="", showgrid=False, type="category", automargin=True,
                   tickfont=dict(size=10, color="#334155")),
    )
    return fig


def linea_con_promedio(df, x, y, ventana=12, titulo="", y_label="", prefijo="", sufijo="", height=None):
    """Serie mensual + su promedio móvil de <ventana> meses (punteado), con el
    último valor rotulado. El eje no arranca en cero: sirve para precios."""
    if df.empty:
        return _empty_fig(titulo)
    d = df.sort_values(x).copy()
    d["_prom"] = d[y].rolling(ventana, min_periods=max(3, ventana // 2)).mean()
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=d[x], y=d["_prom"], name=f"Promedio {ventana} meses", mode="lines",
        line=dict(color="#94A3B8", width=2, dash="dot"),
        hovertemplate=f"Promedio {ventana}m: {prefijo}%{{y:,.0f}}{sufijo}<extra></extra>",
    ))
    fig.add_trace(go.Scatter(
        x=d[x], y=d[y], name="Mensual", mode="lines+markers",
        line=dict(color=COLORS["primary"], width=2), marker=dict(size=4, color=COLORS["primary"]),
        hovertemplate=f"Mensual: <b>{prefijo}%{{y:,.0f}}{sufijo}</b><extra></extra>",
    ))
    ultimo = d.iloc[-1]
    fig.add_annotation(
        x=ultimo[x], y=ultimo[y], text=f"<b>{prefijo}{ultimo[y]:,.0f}{sufijo}</b>", showarrow=False,
        xanchor="left", xshift=6, font=dict(size=11, color=COLORS["primary"]),
    )
    layout = dict(_LAYOUT_BASE)
    layout["margin"] = dict(_LAYOUT_BASE["margin"], r=60, b=70)
    fig.update_layout(
        **layout, height=height or 360, title=_title(titulo), hovermode="x unified",
        xaxis=dict(_XAX, title=""),
        yaxis=dict(_YAX, title=y_label, tickprefix=prefijo, ticksuffix=sufijo),
    )
    return fig


def scatter_cuadrantes(df, x, y, etiqueta, titulo="", x_label="", y_label="", log_x=True, height=None,
                       color_col=None, color_map=None, size_col=None):
    """Dispersión con líneas en la mediana de cada eje, para leerla por
    cuadrantes. Eje X logarítmico por defecto: los volúmenes van de decenas a
    cientos de miles de toneladas.
    <color_col>: columna categórica opcional (ej. línea de negocio) para
    colorear por grupo, con leyenda — sin ella, un solo color como antes.
    <color_map>: color fijo por categoría de <color_col>; las que falten usan
    la paleta por defecto. <size_col>: columna numérica opcional para el
    tamaño de la burbuja (ej. el propio volumen, para reforzar el eje X y que
    los puntos no se vean todos iguales cuando hay muchos encimados)."""
    if df.empty:
        return _empty_fig(titulo)
    d = df[df[x] > 0] if log_x else df

    def _tamanos(sub):
        if size_col and size_col in sub.columns and sub[size_col].max():
            return 8 + (sub[size_col] / d[size_col].max() * 24)
        return 10

    fig = go.Figure()
    con_color = bool(color_col and color_col in d.columns)
    if con_color:
        categorias = [c for c in d[color_col].drop_duplicates() if pd.notna(c) and c != ""]
        paleta = dict(color_map or {})
        resto = [c for c in _COLOR_SEQ if c not in paleta.values()]
        for cat in categorias + ([None] if (d[color_col].isna() | (d[color_col] == "")).any() else []):
            sub = d[d[color_col] == cat] if cat is not None else d[d[color_col].isna() | (d[color_col] == "")]
            nombre = str(cat) if cat is not None else "Sin clasificar"
            color = paleta.get(cat) if cat is not None else "#CBD5E1"
            if color is None:
                color = resto.pop(0) if resto else COLORS["primary"]
            fig.add_trace(go.Scatter(
                x=sub[x], y=sub[y], mode="markers", name=nombre,
                marker=dict(size=_tamanos(sub), color=color, opacity=0.8, line=dict(color="#FFFFFF", width=1.2)),
                customdata=sub[etiqueta],
                hovertemplate=f"<b>%{{customdata}}</b> · {nombre}<br>%{{x:,.0f}} t · $%{{y:,.0f}}/t<extra></extra>",
            ))
    else:
        fig.add_trace(go.Scatter(
            x=d[x], y=d[y], mode="markers",
            marker=dict(size=_tamanos(d), color=COLORS["primary"], opacity=0.75, line=dict(color="#FFFFFF", width=1.5)),
            customdata=d[etiqueta],
            hovertemplate="<b>%{customdata}</b><br>%{x:,.0f} t · $%{y:,.0f}/t<extra></extra>",
        ))
    med_x, med_y = d[x].median(), d[y].median()
    fig.add_vline(x=med_x, line=dict(color="#94A3B8", width=1, dash="dot"))
    fig.add_hline(y=med_y, line=dict(color="#94A3B8", width=1, dash="dot"),
                  annotation_text=f"mediana ${med_y:,.0f}", annotation_position="top left",
                  annotation_font=dict(size=9, color="#64748B"))
    for texto, xp, yp, xa, ya in (
        ("Mucho volumen,<br>precio bajo", 0.99, 0.1, "right", "bottom"),
        ("Poco volumen,<br>precio alto", 0.01, 0.98, "left", "top"),
    ):
        fig.add_annotation(text=texto, xref="paper", yref="paper", x=xp, y=yp, xanchor=xa, yanchor=ya,
                           showarrow=False, align=xa, font=dict(size=9, color="#94A3B8"))
    layout = dict(_LAYOUT_BASE)
    if con_color:
        layout["margin"] = dict(_LAYOUT_BASE["margin"], b=76)
        layout["legend"] = dict(_LAYOUT_BASE["legend"], y=-0.3)
    fig.update_layout(
        **layout, height=height or (400 if con_color else 360), title=_title(titulo), showlegend=con_color,
        xaxis=dict(_XAX, title=x_label, type="log" if log_x else "linear", showgrid=True, gridcolor=_GRID),
        yaxis=dict(_YAX, title=y_label, tickprefix="$"),
    )
    return fig


def trayectoria_ranking(df, x, entidad, rank, resaltar=None, titulo="", height=None):
    """Gráfica de posiciones (bump chart): una línea por <entidad> con su lugar
    en el ranking en cada <x>; el #1 va arriba. Todas en gris salvo <resaltar>,
    para no necesitar un color por entidad."""
    if df.empty:
        return _empty_fig(titulo)
    d = df.sort_values([entidad, x])
    orden_x = sorted(d[x].unique())
    fig = go.Figure()
    # Traza invisible con todas las categorías en orden: fija el orden del eje X
    # para que las anotaciones puedan ubicarse por índice (ver abajo).
    fig.add_trace(go.Scatter(x=orden_x, y=[1] * len(orden_x), mode="markers", showlegend=False,
                             hoverinfo="skip", marker=dict(opacity=0)))
    entidades =[e for e in d[entidad].unique() if e != resaltar] + ([resaltar] if resaltar in set(d[entidad]) else [])
    for e in entidades:
        sub = d[d[entidad] == e]
        es_sel = e == resaltar
        color = COLORS["primary"] if es_sel else "#CBD5E1"
        fig.add_trace(go.Scatter(
            x=sub[x].tolist(), y=sub[rank].astype(int).tolist(), mode="lines+markers", name=e, showlegend=False,
            line=dict(color=color, width=3 if es_sel else 1.5),
            marker=dict(size=9 if es_sel else 6, color=color, line=dict(color="#FFFFFF", width=1.5)),
            hovertemplate=f"<b>{e}</b><br>%{{x}}: lugar #%{{y}}<extra></extra>",
        ))
        ult = sub.iloc[-1]
        # Solo se rotula al final de la gráfica: una etiqueta a media gráfica (la
        # entidad dejó de aparecer) se enciman con las líneas. Se ve en el tooltip.
        if ult[x] != orden_x[-1]:
            continue
        # Por índice, no por texto: una categoría como "2025" en una anotación se
        # toma como la posición 2025 del eje y lo estira hasta allá.
        fig.add_annotation(
            x=orden_x.index(ult[x]), y=ult[rank], text=f"<b>{e}</b>" if es_sel else e, showarrow=False,
            xanchor="left", xshift=8,
            font=dict(size=10, color="#1E293B" if es_sel else "#64748B"),
        )
    max_rank = int(d[rank].max())
    layout = dict(_LAYOUT_BASE)
    layout["margin"] = dict(_LAYOUT_BASE["margin"], r=230)
    fig.update_layout(
        **layout, height=height or max(320, 22 * min(max_rank, 25) + 90), title=_title(titulo),
        xaxis=dict(_XAX, title="", type="category"),
        # Rango invertido a mano: el lugar #1 arriba.
        yaxis=dict(_YAX, title="Lugar", range=[max_rank + 0.5, 0.5], dtick=1 if max_rank <= 25 else 5,
                   showgrid=False, zeroline=False),
    )
    return fig


def scatter(df, x, y, size=None, color=None, hover_name=None, titulo="", x_label="", y_label=""):
    if df.empty:
        return _empty_fig(titulo)
    fig = px.scatter(df, x=x, y=y, size=size, color=color, hover_name=hover_name, color_discrete_sequence=_COLOR_SEQ, color_continuous_scale=HEATMAP_COLORSCALE)
    fig.update_layout(**_LAYOUT_BASE, title=_title(titulo), xaxis=dict(_XAX, title=x_label or x), yaxis=dict(_YAX, title=y_label or y))
    return fig


def _empty_fig(titulo=""):
    fig = go.Figure()
    fig.update_layout(**_LAYOUT_BASE, title=_title(titulo), xaxis=dict(visible=False), yaxis=dict(visible=False), annotations=[dict(text="Sin datos para el periodo seleccionado", xref="paper", yref="paper", x=0.5, y=0.5, showarrow=False, font=dict(size=11, color="#94A3B8"))])
    return fig
