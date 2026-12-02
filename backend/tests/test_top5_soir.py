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


def _spe(ms):
    return {"foot": {m["match_id"]: {"pari": "x", "cote_prise": 1.6, "chance": m["confiance"], "match": m["match_id"],
                                     "coup_envoi": m["coup_envoi"]} for m in ms}}


def test_night_matches_get_their_own_list_published_late_evening():
    soir = [_c(i, "2026-12-02T20:00:00+00:00", 0.60 + i / 100) for i in range(4)]
    nuit = [_c(10 + i, "2026-12-03T00:30:00+00:00", 0.70) for i in range(3)]
    spe = _spe(soir + nuit)
    matin = T.build("2026-12-02", {}, spe, {}, {}, datetime(2026, 12, 2, 9, 0, tzinfo=timezone.utc))
    assert {p["match_id"] for p in matin["foot"]["specialiste"]["positions"]} == {f"m{i}" for i in range(4)}
    assert "specialiste_nuit" not in matin["foot"]
    soiree = T.build("2026-12-02", {}, spe, {}, matin, datetime(2026, 12, 2, 21, 50, tzinfo=timezone.utc))  # 22:50 Paris
    assert {p["match_id"] for p in soiree["foot"]["specialiste_nuit"]["positions"]} == {"m10", "m11", "m12"}
    assert {p["match_id"] for p in soiree["foot"]["specialiste"]["positions"]} == {f"m{i}" for i in range(4)}


def test_night_matches_complete_the_day_when_it_is_almost_empty():
    soir = [_c(i, "2026-12-02T20:00:00+00:00", 0.60) for i in range(2)]
    nuit = [_c(10 + i, "2026-12-03T00:30:00+00:00", 0.70 - i / 100) for i in range(5)]
    d = T.build("2026-12-02", {}, _spe(soir + nuit), {}, {}, datetime(2026, 12, 2, 21, 50, tzinfo=timezone.utc))
    jour = {p["match_id"] for p in d["foot"]["specialiste"]["positions"]}
    assert jour == {"m0", "m1", "m10", "m11", "m12"}
    assert {p["match_id"] for p in d["foot"]["specialiste_nuit"]["positions"]} == {"m13", "m14"}
