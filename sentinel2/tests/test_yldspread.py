"""YLD spread states: recovered pixels stay visible, onset is the first persistent month (offline)."""
import numpy as np
import pandas as pd

from s2yld import animate as A
from s2yld import yldspread as Y


def test_spread_states_track_recovery_and_onset(monkeypatch):
    grid = A.Grid(None, None, (1, 4))
    areca = np.array([[True, True, True, False]])
    dates = list(pd.date_range("2024-01-01", periods=3, freq="MS"))

    def frames(ds, mask):
        pers = [np.array([[1, 0, 0, 0]], bool), np.array([[1, 1, 0, 0]], bool), np.array([[0, 1, 0, 0]], bool)]
        cls = [np.array([[4, 3, 1, 1]], "uint8"), None, np.array([[2, 4, 3, 1]], "uint8")]
        for d, c, p in zip(ds, cls, pers):
            yield d, c, p, {"pct_suspected": np.nan}

    monkeypatch.setattr(A, "read_month", lambda d, kind: (np.zeros((1, 4)), grid))
    monkeypatch.setattr(A, "_inside_fn", lambda taluk: (lambda meta: np.ones((1, 4), bool)))
    monkeypatch.setattr(A, "arecanut_mask", lambda g: areca)
    monkeypatch.setattr(A, "decline_frames", frames)
    st = Y.spread_states(dates, {"taluk": None})
    last = st["frames"][-1][1]
    assert list(last[0]) == [2, 4, 3, 0]               # pixel 0 recovered, 1 persistent, 2 suspected, 3 not arecanut
    assert list(st["onset"][0]) == [0, 1, -1, -1]
    assert st["frames"][1][2] is False                  # cloud month: carried forward, no new observation
    t = st["table"]
    assert t.pct_ever_persistent.iloc[-1] == np.float64(100 * 2 / 3) and t.pct_recovered.iloc[-1] == 100 / 3
