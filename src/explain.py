"""Explicación de cada predicción: cuánto aporta cada variable a la salida de XGBoost."""
import pandas as pd
import xgboost as xgb

from src.config import CATEGORICAL_COLS


def variable_original(nombre: str) -> str:
    """Traduce el nombre de una columna del preprocesador a la variable del CSV.

    "num__dur" -> "dur";  "cat__proto_tcp" -> "proto";  "cat__state_infrequent_sklearn" -> "state"
    """
    if nombre.startswith("cat__"):
        columna = nombre.removeprefix("cat__")
        for variable in CATEGORICAL_COLS:
            if columna.startswith(variable + "_"):
                return variable
    return nombre.removeprefix("num__")


def contributions(pipeline, X: pd.DataFrame) -> tuple[pd.DataFrame, float]:
    """Contribución de cada variable a la predicción de cada flujo, en log-odds.

    Positiva empuja hacia "ataque" y negativa hacia "normal". La suma de todas más el valor
    base da exactamente la salida del modelo antes de la sigmoide: logit(prob_ataque).
    """
    Xt = pipeline[:-1].transform(X)                                   # todos los pasos menos el modelo
    nombres = pipeline.named_steps["prep"].get_feature_names_out()    # 185 columnas después del one-hot
    contribs = pipeline[-1].get_booster().predict(xgb.DMatrix(Xt), pred_contribs=True)

    # la última columna de contribs es el valor base; las demás, una por columna del preprocesador
    por_columna = pd.DataFrame(contribs[:, :-1], columns=nombres, index=X.index)
    # se suman las columnas del one-hot de cada variable (proto_tcp + proto_udp + ... -> proto)
    por_variable = por_columna.T.groupby(variable_original, sort=False).sum().T
    return por_variable, float(contribs[0, -1])
