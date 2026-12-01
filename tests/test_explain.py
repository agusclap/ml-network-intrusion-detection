import pytest
from scipy.special import logit

from src.data import get_X_y
from src.explain import contributions, variable_original
from src.train import build_model


def test_variable_original():
    assert variable_original("num__dur") == "dur"
    assert variable_original("cat__proto_tcp") == "proto"
    assert variable_original("cat__state_infrequent_sklearn") == "state"
    assert variable_original("num__ct_state_ttl") == "ct_state_ttl"   # empieza con "ct_state", no es "state"


def test_contribuciones_suman_la_salida_del_modelo(flujos):
    X, y = get_X_y(flujos, "binary")
    pipeline = build_model("binary", "xgb").fit(X, y)   # "xgb" y no "xgb_sinttl": la fixture no tiene dttl ni ct_state_ttl
    contrib, base = contributions(pipeline, X)

    # una columna por variable del CSV: el one-hot de proto, service y state quedó sumado
    assert set(contrib.columns) == set(X.columns)

    # contribuciones + valor base = salida del modelo antes de la sigmoide
    esperado = logit(pipeline.predict_proba(X)[:, 1])
    suma = (contrib.sum(axis=1) + base).to_numpy()   # a numpy: comparar una Series de pandas con approx da error
    assert suma == pytest.approx(esperado, abs=1e-3)   # tolerancia: XGBoost calcula en float32
