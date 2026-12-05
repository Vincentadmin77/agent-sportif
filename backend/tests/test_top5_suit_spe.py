from datetime import datetime, timezone
import importlib.util, pathlib
spec = importlib.util.spec_from_file_location("top5", pathlib.Path(__file__).parents[1] / "scripts" / "top5.py")
top5 = importlib.util.module_from_spec(spec); spec.loader.exec_module(top5)

KO = "2026-12-05T13:00:00+00:00"


def c(pari, fige=False, conf=0.6):
    return {"match_id": "m1", "match": "A - B", "coup_envoi": KO, "pari": pari, "cote": 1.6, "confiance": conf,
            "resultat": None, "_spe_fige": fige}


def at(h, m):
    return datetime(2026, 12, 5, h, m, tzinfo=timezone.utc)


def test_not_frozen_at_h45_follows_change_until_h15():
    prev = top5.pick([c("X")], [], at(10, 0), suit_spe=True)
    assert prev[0]["fige"] is False and "_spe_fige" not in prev[0]
    out = top5.pick([c("Y")], prev, at(12, 20), suit_spe=True)  # H-40: old rule would have frozen X
    assert out[0]["pari"] == "Y" and out[0]["fige"] is False


def test_frozen_with_latest_choice_at_h15():
    prev = top5.pick([c("X")], [], at(10, 0), suit_spe=True)
    out = top5.pick([c("Y")], prev, at(12, 50), suit_spe=True)
    assert out[0]["pari"] == "Y" and out[0]["fige"] is True


def test_frozen_as_soon_as_specialiste_froze():
    prev = top5.pick([c("X")], [], at(10, 0), suit_spe=True)
    out = top5.pick([c("Y", fige=True)], prev, at(12, 5), suit_spe=True)
    assert out[0]["pari"] == "Y" and out[0]["fige"] is True
    again = top5.pick([c("Z", fige=True)], out, at(12, 30), suit_spe=True)
    assert again[0]["pari"] == "Y"


def test_old_rule_unchanged():
    prev = top5.pick([c("X")], [], at(10, 0))
    out = top5.pick([c("Y")], prev, at(12, 20))
    assert out[0]["pari"] == "X" and out[0]["fige"] is True
