from datetime import datetime, timezone
import importlib.util, pathlib

spec = importlib.util.spec_from_file_location("top5", pathlib.Path(__file__).parents[1] / "scripts" / "top5.py")
T = importlib.util.module_from_spec(spec)
spec.loader.exec_module(T)


def _c(i, ko, conf):
    return {"match_id": f"m{i}", "coup_envoi": ko, "confiance": conf, "pari": "x", "cote": 1.6}


def test_foot_takes_evening_matches_before_night_brazil():
    now = datetime(2026, 12, 2, 9, 0, tzinfo=timezone.utc)
    soir = [_c(i, "2026-12-02T20:00:00+00:00", 0.60 + i / 100) for i in range(4)]
    nuit = [_c(10 + i, "2026-12-03T00:30:00+00:00", 0.70) for i in range(3)]
    ps = T.pick(soir + nuit, [], now, soir_d_abord="2026-12-02")
    assert sum(p["match_id"].startswith("m1") and len(p["match_id"]) == 3 for p in ps) == 1  # one night match fills the 5th place
    assert {f"m{i}" for i in range(4)} <= {p["match_id"] for p in ps}
    assert {p["match_id"] for p in T.pick(soir + nuit, [], now)} >= {"m10", "m11", "m12"}  # without the rule: confidence only
