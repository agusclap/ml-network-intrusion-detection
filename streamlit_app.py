"""Demo interactiva: clasifica un CSV de flujos de red con el modelo XGBoost entrenado."""
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from src.explain import contributions
from src.inference import load_bundle, predict, validate_input

EJEMPLO = Path(__file__).parent / "examples" / "flujos_test_demo.csv"

MODELOS = {"binary": "xgb_sinttl", "multiclass": "xgb"}   # binaria: modelo principal, sin TTL (issue #24)

st.set_page_config(page_title="Detección de intrusiones con ML", page_icon="🛡️", layout="wide")
st.title("Detección de intrusiones en redes con Machine Learning")
st.write(
        "Subí un CSV con flujos de red (las 42 variables de UNSW-NB15) y un modelo XGBoost los clasifica. "
    "En la tarea binaria se usa el modelo sin las variables de TTL (`sttl`, `dttl`, `ct_state_ttl`), "
    "así que la columna `sttl` de la tabla se muestra solo como referencia. "
    "Si el CSV trae las etiquetas reales (`label` o `attack_cat`), se muestra cuántos acertó."
)

tarea = st.radio(
    "Tarea", ["binary", "multiclass"], horizontal=True,
    format_func=lambda t: "Binaria: normal o ataque" if t == "binary" else "Multiclase: tipo de ataque",
)
archivo = st.file_uploader("CSV de flujos", type="csv")
usar_ejemplo = st.toggle("Usar 17 flujos de ejemplo del test (8 normales y uno de cada ataque)")

# --- Datos de entrada -------------------------------------------------------
if archivo is not None:
    df = pd.read_csv(archivo)
elif usar_ejemplo:
    df = pd.read_csv(EJEMPLO)
else:
    st.info("Subí un CSV o activá el ejemplo para empezar.")
    st.stop()                     # todavía no hay datos: corta acá

# --- Predicción -------------------------------------------------------------
try:
    resultado = predict(df, tarea, MODELOS[tarea])
except ValueError as e:           # validate_input avisa si falta alguna columna
    st.error(f"El CSV no tiene el formato esperado: {e}")
    st.stop()

columna = "etiqueta" if tarea == "binary" else "categoria"
if "sttl" in df.columns:
    resultado["sttl"] = df["sttl"].values   # para ver la relación de las falsas alarmas con el TTL

# --- Comparación con las etiquetas reales, si vienen en el CSV --------------
real = "label" if tarea == "binary" else "attack_cat"
if real in df.columns:
    verdad = df["label"].map({0: "normal", 1: "ataque"}) if tarea == "binary" else df["attack_cat"]
    resultado.insert(1, "real", verdad.values)

# --- Resultados -------------------------------------------------------------
st.subheader("Resultado")
c1, c2, c3 = st.columns(3)
c1.metric("Flujos clasificados", len(resultado))
if tarea == "binary":
    c2.metric("Marcados como ataque", int((resultado["etiqueta"] == "ataque").sum()))
if "real" in resultado.columns:
    aciertos = (resultado["real"] == resultado[columna]).mean()
    c3.metric("Aciertos", f"{aciertos:.0%}")

st.bar_chart(resultado[columna].value_counts())
st.dataframe(resultado, width="stretch", hide_index=True)
st.download_button("Descargar predicciones", resultado.to_csv(index=False), "predicciones.csv", "text/csv")

# --- Explicación de una predicción (solo binaria) ----------------------------
if tarea == "binary":
    st.subheader("¿Por qué el modelo clasificó así a un flujo?")
    pipeline = load_bundle("binary", MODELOS["binary"])["pipeline"]
    X = validate_input(df, list(pipeline.feature_names_in_))
    contrib, base = contributions(pipeline, X)

    def describir(i):
        nombre = f"id {resultado.at[i, 'id']}" if "id" in resultado.columns else f"fila {i}"
        texto = f"{nombre}: {resultado.at[i, 'etiqueta']} (prob. de ataque {resultado.at[i, 'prob_ataque']:.2f})"
        if "real" in resultado.columns:
            texto += f", real: {resultado.at[i, 'real']}"
        return texto

    fila = st.selectbox("Elegí un flujo", resultado.index, format_func=describir)

    top = contrib.loc[fila].sort_values(key=abs, ascending=False).head(10)   # las 10 que más pesan
    datos = pd.DataFrame({"variable": top.index, "contribución": top.values})
    datos["efecto"] = datos["contribución"].map(lambda c: "hacia ataque" if c > 0 else "hacia normal")
    grafico = alt.Chart(datos).mark_bar().encode(
        x=alt.X("contribución:Q", title="Contribución (log-odds)"),
        y=alt.Y("variable:N", sort=None, title=None),     # sort=None: respeta el orden de mayor a menor peso
        color=alt.Color("efecto:N", title=None, legend=alt.Legend(orient="bottom"),
                        scale=alt.Scale(domain=["hacia ataque", "hacia normal"], range=["#d62728", "#1f77b4"])),
        tooltip=["variable", alt.Tooltip("contribución:Q", format=".3f")],
    )
    st.altair_chart(grafico, width="stretch")
    st.caption(
        "Cada barra es cuánto movió esa variable la predicción de este flujo: a la derecha, hacia ataque; "
        "a la izquierda, hacia normal. Son las contribuciones que calcula el propio XGBoost: sumadas al valor "
        f"base ({base:.2f}) dan exactamente la salida del modelo, antes de convertirla en probabilidad."
    )
    st.dataframe(pd.DataFrame({"variable": top.index, "valor en el flujo": X.loc[fila, top.index].astype(str).values,
                               "contribución": top.round(3).values}), hide_index=True)