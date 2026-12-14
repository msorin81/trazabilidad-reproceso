import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from reproceso import brand
from reproceso import data as D
from reproceso import seleccion as S
from reproceso import ui

c = ui.ctx()
base = c["traz_f"]

brand.header("Stock al final de mes", "Estibas pendientes de reproceso registradas en la hoja de cada mes")
if base.empty:
    ui.no_data(); st.stop()

estados_all = sorted(c["traz"]["estado"].unique())  # opciones estables, no dependen del filtro
f1, f2 = st.columns([2, 1])
estados = f1.multiselect("Estados que cuentan como stock", estados_all,
                         default=[e for e in D.ESTADOS_STOCK if e in estados_all], key="stk_estados",
                         help="Por defecto «Cuantificado», igual que el reporte de Power BI.")
df = D.stock(base, estados or None)
if df.empty:
    ui.no_data(); st.stop()
periodos = sorted(df["periodo"].unique())
sel = f2.selectbox("Mes de la foto", periodos[::-1], format_func=D.periodo_label, key="stk_mes")
snap = df[df["periodo"] == sel]

prev = [p for p in periodos if p < sel]
v, v_prev = snap["qq"].sum(), (df[df["periodo"] == prev[-1]]["qq"].sum() if prev else None)
brand.grupo(f"Cierre de {D.periodo_label(sel)}", "mes elegido en «Mes de la foto»")
k = st.columns(4)
ui.kpi(k[0], "Stock del mes (qq)", ui.fnum(v),
       delta=None if v_prev is None else f"{ui.fnum(v - v_prev)} qq", delta_color="inverse",
       help=None if v_prev is None else f"Variación frente a {D.periodo_label(prev[-1])}.")
ui.kpi(k[1], "Estibas", ui.fnum(len(snap), 0))
ui.kpi(k[2], "Días prom. en stock", ui.fnum(snap["dias_en_stock"].mean()),
       help="Fin de mes (u hoy, si es el mes en curso) − fecha de ingreso.")
ui.kpi(k[3], "Estibas > 60 días", ui.fnum((snap["dias_en_stock"] > 60).sum(), 0))

if (snap["dias_en_stock"] > 90).any():
    q90 = snap.loc[snap["dias_en_stock"] > 90, "qq"].sum()
    brand.note(f"⚠️ <b>Atención:</b> {ui.fnum(q90)} qq ({ui.fnum((snap['dias_en_stock'] > 90).sum(), 0)} "
               f"estibas) llevan más de 90 días en stock en {D.periodo_label(sel)}.", risk=True)

# «Ver por»: los gráficos y la matriz se colorean por categoría o por tipo de azúcar (crudo, blanco, …).
# Los gráficos trabajan sobre la columna «categoria», así que la vista por tipo la reemplaza en una copia;
# las tarjetas y el detalle siguen con los datos originales.
VER = st.radio("Ver por", ["Categoría", "Tipo de azúcar"], horizontal=True, key="stk_ver",
               help="Categoría: No conforme, Avería… · Tipo de azúcar: Blanco, Blanco Especial, Crudo, Mezcla "
                    "(columna «Tipo de azúcar» del libro de stock). Cambia los gráficos y la matriz de esta página.")
POR_TIPO = VER == "Tipo de azúcar"
POR = "tipo de azúcar" if POR_TIPO else "categoría"


def _vista(d: pd.DataFrame) -> pd.DataFrame:
    return d.assign(categoria=d["tipo_azucar"].fillna("(Sin dato)")) if POR_TIPO else d


dv, snapv = _vista(df), _vista(snap)

if POR_TIPO and not snapv.empty:
    # cifras claras del mes de la foto: una ficha por tipo (cantidad, % y estibas), en orden de mayor a menor
    rt = snapv.groupby("categoria").agg(qq=("qq", "sum"), est=("qq", "size")).sort_values("qq", ascending=False)
    tot_t = rt["qq"].sum()
    fichas = "".join(
        f"<div style='flex:1 1 150px;border:1px solid #e3e2de;border-left:6px solid {ui.cat_color(t)};"
        f"border-radius:6px;padding:6px 10px;background:#fff'>"
        f"<div style='font-size:.8rem;color:#6D6E71'>{t}</div>"
        f"<div style='font-size:1.25rem;font-weight:700;color:#1A1A1A'>{ui.fnum(r.qq)} qq</div>"
        f"<div style='font-size:.8rem;color:#6D6E71'>{ui.fnum(r.qq / tot_t * 100 if tot_t else 0)} % · "
        f"{ui.fnum(r.est, 0)} estibas</div></div>"
        for t, r in rt.iterrows())
    st.markdown(f"<div style='font-size:.9rem;color:#267939;font-weight:700;margin:4px 0'>"
                f"Stock por tipo de azúcar · cierre de {D.periodo_label(sel)}</div>"
                f"<div style='display:flex;flex-wrap:wrap;gap:8px;margin-bottom:8px'>{fichas}</div>",
                unsafe_allow_html=True)

st.subheader(f"Evolución del stock de fin de mes por {POR}")
S.grafico_por_categoria(dv, "stock_tipo" if POR_TIPO else "stock", modo="foto", height=360)
if POR_TIPO and (dv["categoria"] == "(Sin dato)").any():
    sd = dv[dv["categoria"] == "(Sin dato)"]
    st.caption(f"«(Sin dato)»: estibas con la columna «Tipo de azúcar» vacía en el Excel "
               f"({', '.join(D.periodo_label(p) for p in sorted(sd['periodo'].unique())[:6])}"
               f"{' …' if sd['periodo'].nunique() > 6 else ''}). Los libros 2021–2022 no traen esa columna.")

a, b = st.columns(2)
with a:
    st.subheader(f"Por causa · {D.periodo_label(sel)}")
    n = st.slider("Mostrar las principales", 5, 30, 15, key="stk_n_causa")
    ui.show(ui.top_bar(snapv, "causa", n=n))
    ui.detalle_otras(snapv, "causa", n, por=POR)
with b:
    st.subheader(f"Por código de producto · {D.periodo_label(sel)}")
    n2 = st.slider("Mostrar los principales", 5, 30, 15, key="stk_n_cod")
    ui.show(ui.top_bar(snapv, "codigo", n=n2))
    ui.detalle_otras(snapv, "codigo", n2, por=POR)

st.subheader(f"Antigüedad del stock · {D.periodo_label(sel)}")
ag = snapv.assign(rango=ui.aging_bucket(snap["dias_en_stock"]))
g = ag.groupby(["rango", "categoria"], observed=False)["qq"].sum().reset_index()
fig = go.Figure()
for cat in [x for x in ui.CAT_COLORS if x in g["categoria"].unique()]:
    s = g[g["categoria"] == cat]
    if s["qq"].sum() == 0:
        continue
    fig.add_bar(x=s["rango"].astype(str), y=s["qq"], name=cat, marker_color=ui.cat_color(cat),
                hovertemplate=f"%{{x}}<br>{cat}: %{{y:,.1f}} qq<extra></extra>")
fig.update_layout(barmode="stack")
tot_ag = g.groupby("rango", observed=False)["qq"].sum().reindex(ui.AGING_ORDER).fillna(0)
ui.add_totals(fig, tot_ag.index, tot_ag.values)
fig.update_traces(selector=dict(type="bar"), texttemplate="%{y:,.1f}", textposition="inside")
fig.for_each_trace(lambda tr: tr.update(textfont_color=ui.tinta(tr.marker.color)) if tr.type == "bar" else None)
fig.update_xaxes(categoryorder="array", categoryarray=ui.AGING_ORDER)
ui.style(fig, height=340)
ui.headroom(fig, tot_ag.max(), 1.15)
ui.show(fig)

st.subheader(f"Matriz {POR} × mes (qq)")
# el stock es una foto de cada cierre: no se suma entre meses (se promedia); los meses con hoja pero sin
# stock cuentan como 0
hojas = sorted(base["periodo"].unique())
mt = dv.pivot_table(index="categoria", columns="periodo", values="qq", aggfunc="sum", fill_value=0) \
    .reindex(columns=hojas, fill_value=0)
mt = mt.loc[[x for x in ui.CAT_COLORS if x in mt.index] + [x for x in mt.index if x not in ui.CAT_COLORS]]
mt.loc["Total"] = mt.sum()
prom, maxi = mt.mean(axis=1), mt.max(axis=1)
mt.columns = [D.periodo_label(x) for x in mt.columns]
meses_cols = list(mt.columns)
mt["Promedio mensual"], mt["Máximo"] = prom, maxi
mt = mt[["Promedio mensual", "Máximo"] + meses_cols]  # el resumen primero: visible sin desplazarse
mt.index.name = "Tipo de azúcar" if POR_TIPO else "Categoría"
ui.show_pivot(mt)
st.caption("Cada mes es el stock al cierre (una foto): por eso se muestran el promedio y el máximo de "
           "los meses (primeras columnas), no la suma. Un mes en 0 tiene hoja pero ninguna estiba «Cuantificado».")

st.subheader(f"Detalle del stock · {D.periodo_label(sel)}")
ui.detail_table(snap.sort_values("dias_en_stock", ascending=False),
                ["estiba", "qq", "estado", "categoria", "tipo_azucar", "codigo", "fecha_produccion_txt",
                 "fecha_ingreso", "dias_en_stock", "rango_marcacion", "causa", "presentacion_kg",
                 "observaciones"], key="stk", filename=f"stock_{pd.Timestamp(sel):%Y_%m}")
