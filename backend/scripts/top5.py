"""Top 5 of each actor, per sport and per day (owner 2026-11-08 11:53Z): to compare the actors on equal terms,
each one keeps only its 5 strongest positions of the day, like the test selection and a ticket offered to a client.

The daily positions are not touched: this is a separate selection layer, filtered from what each actor already
produced. Same rule for everyone: its 5 positions of highest own confidence, one per match.
- modele: officielle of registre/<jour>, confidence = 50/50 model + market (the site's confidence)
- m: choix_m of registre/<jour> (pre-match only), confidence = market chance (the M's own rule)
- specialiste: specialistes/<jour> V1/V2/V3, confidence = its « chance »
- test: selection_telegram/<jour>, confidence = market chance (already at most 5)

A position is frozen at kick-off -45 min: once frozen it stays in the Top 5 and keeps its slot; free slots are
refilled at each pass only from matches not yet frozen. Results are read back from the sources at each pass.

Usage: top5.py --jour D --registre R.json --specialistes S.json --test T.json [--prev P.json] --out O.json [--retro]
--retro freezes everything (past days, rebuilt from final data).
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timedelta, timezone

N = 5
FREEZE = timedelta(minutes=45)
SPORTS = ("foot", "basket", "tennis")
# actors removed by the owner, per sport (Vincent 2026-11-08 12:01Z: basket specialist V2 removed)
RETIRES = {"basket": {"specialiste"}}
# Vincent 2026-11-26 : un seul acteur par sport. Foot = le spécialiste seul ; basket = le Sur-mesure Analytrack seul
# (la liste « test » de la Version finale) ; tennis = le Mathématicien seul (son Top 5, top5[j].tennis.m). Plus de nouvelles listes pour les autres à partir de ce jour ; le passé reste dans la base, jamais réécrit.
ARRET_DU = "2026-11-26"
GARDES_TOP5 = {"foot": {"specialiste"}, "basket": set(), "tennis": {"m"}}  # Top 5 par acteur encore construits, par sport arrêté
GARDES_FINALE = {"foot": set(), "basket": {"test"}, "tennis": set()}      # listes de la Version finale encore construites
REGLES = {
    "modele": "Ses 5 positions de plus forte confiance (modèle et marché à parts égales), une par match.",
    "m": "Ses 5 choix avant match où le marché voit le plus de chances, une par match.",
    "specialiste": "Ses 5 positions où il se donne le plus de chances, une par match.",
    "test": "Ses 5 positions où le marché voit le plus de chances, une par match.",
}
# Owner 02/12 09:00Z: the day carnet keeps the matches before midnight (Paris); the night matches (Brazil...) only
# enter it when the day has almost nothing. They get their own list, the specialist's night selection, published at
# the evening's last pass (22:50 Paris, with the basket Sur-mesure) and counted apart.
NUIT_A_PART_DU = "2026-12-02"
PEU_DE_MATCHS = 3      # fewer evening matches than this: the night matches may complete the day carnet
NUIT_PUBLIEE = (22, 50)  # Paris time on day J from which the night selection is built
REGLE_NUIT = ("Sa sélection de nuit : ses 5 positions après minuit où il se donne le plus de chances, une par match, "
              "publiée en fin de soirée avec le Sur-mesure basket et comptée à part.")


def _load(path):
    if not path:
        return {}
    try:
        d = json.load(open(path))
    except (OSError, ValueError):
        return {}
    return d.get("data", d) if isinstance(d, dict) else {}


def _when(s):
    try:
        t = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        return t if t.tzinfo else t.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _num(x):
    return x if isinstance(x, (int, float)) else None


def _res(r):
    return {"gagne": "gagne", "perdu": "perdu", "rembourse": "rembourse", "annule": "rembourse"}.get(r)


def candidates(reg: dict, spe: dict, test: dict) -> dict:
    """{sport: {actor: [P...]}} with every position each actor holds today."""
    out = {s: {a: [] for a in REGLES} for s in SPORTS}
    for key, a in (reg.get("avis") or {}).items():
        sport = a.get("sport")
        if sport not in out:
            continue
        base = {"match_id": str(key), "match": a.get("match"), "competition": a.get("competition"),
                "coup_envoi": a.get("coup_envoi")}
        o = a.get("officielle") or {}
        p, pm = _num(o.get("proba")), _num(o.get("proba_marche"))
        if o.get("pari") and _num(o.get("cote")) and (p or pm):
            conf = (p + pm) / 2 if p and pm else (p or pm)
            out[sport]["modele"].append({**base, "pari": o["pari"], "cote": o["cote"], "confiance": round(conf, 4),
                                         "resultat": _res(o.get("resultat"))})
        c = a.get("choix_m") or {}
        if c.get("pari") and _num(c.get("cote")) and _num(c.get("proba_marche")) and not c.get("retire"):
            out[sport]["m"].append({**base, "pari": c["pari"], "cote": c["cote"],
                                    "confiance": round(c["proba_marche"], 4), "resultat": _res(c.get("resultat"))})
    for sport in SPORTS:
        for mid, s in (spe.get(sport) or {}).items():
            conf = _num(s.get("chance")) or _num(s.get("p_marche"))
            if not s.get("pari") or not _num(s.get("cote_prise")) or not conf:
                continue
            key = mid if sport == "foot" else f"{sport}-{mid}"
            out[sport]["specialiste"].append({"match_id": key, "match": s.get("match"),
                                              "competition": s.get("competition"), "coup_envoi": s.get("coup_envoi"),
                                              "pari": s["pari"], "cote": s["cote_prise"], "confiance": round(conf, 4),
                                              "resultat": _res(s.get("resultat")),
                                              "_spe_fige": bool(s.get("fige"))})
    for t in test.get("positions") or []:
        sport = t.get("sport", "foot")
        if sport in out and t.get("pari") and _num(t.get("cote")):
            out[sport]["test"].append({"match_id": f"{sport}-{t.get('match_id')}", "match": t.get("match"),
                                       "competition": t.get("competition"), "coup_envoi": t.get("coup_envoi"),
                                       "pari": t["pari"], "cote": t["cote"],
                                       "confiance": round(_num(t.get("proba_marche")) or 0, 4),
                                       "resultat": _res(t.get("resultat"))})
    return out


# Owner 02/12 08:56Z (« priorité sur les matchs de la journée avant minuit, il prend trop de matchs Brésil à 1 h »):
# from that day on, the foot list takes the matches that kick off before midnight in Paris first; a night match
# (counted with the day before, 00:00-06:00 Paris) only fills the places the evening leaves free.
SOIR_D_ABORD_DU = "2026-12-02"


def _nuit(c: dict, jour: str) -> bool:
    t = _when(c.get("coup_envoi"))
    if t is None:
        return False
    from zoneinfo import ZoneInfo
    return t.astimezone(ZoneInfo("Europe/Paris")).date().isoformat() > jour


def _paris(now: datetime):
    from zoneinfo import ZoneInfo
    return now.astimezone(ZoneInfo("Europe/Paris"))


# Owner 05/12 (via the coordinator): the foot spécialiste now reads the official line-up itself and freezes its own
# choice after reading it, from kick-off -60 min, at the latest -15 min. From that day on, foot.specialiste follows
# the spécialiste: a position freezes as soon as the spécialiste froze it, at the latest 15 min before kick-off, and
# it freezes with the spécialiste's latest choice for that match.
SUIT_SPE_DU = "2026-12-05"
FREEZE_SPE = timedelta(minutes=15)


def _clean(c: dict) -> dict:
    return {k: v for k, v in c.items() if k != "_spe_fige"}


def pick(cands: list[dict], prev: list[dict], now: datetime, retro: bool = False, late_ok: bool = False,
         soir_d_abord: str | None = None, suit_spe: bool = False) -> list[dict]:
    """late_ok: the actor freezes its own picks at kick-off -45 min (tennis, the Mathématicien), so a pick that reaches
    the list a few seconds after that point (29/11, Cobolli +6,5 jeux, owner 30/11) still enters while the match has
    not started.
    suit_spe: foot spécialiste from SUIT_SPE_DU, frozen when the spécialiste froze it or at kick-off -15 min."""
    freeze = FREEZE_SPE if suit_spe else FREEZE
    by_match = {c["match_id"]: c for c in cands}
    kept = []
    for p in prev or []:
        t = _when(p.get("coup_envoi"))
        fresh = by_match.get(p["match_id"])
        if not p.get("fige"):
            due = t is not None and now >= t - freeze
            if suit_spe and fresh and (fresh.get("_spe_fige") or due):
                p = {**_clean(fresh), "fige": True}  # frozen with the spécialiste's own (latest) choice
            elif due:
                p = {**p, "fige": True}  # it was in the Top 5 when its window closed: it stays
        if p.get("fige"):
            # a frozen position never changes; only its result is read back
            if fresh and fresh.get("pari") == p.get("pari") and fresh.get("resultat"):
                p = {**p, "resultat": fresh["resultat"]}
            kept.append(_clean(p))
    taken = {p["match_id"] for p in kept}
    pool = []
    for c in cands:
        if c["match_id"] in taken:
            continue
        t = _when(c.get("coup_envoi"))
        late = t is not None and now >= t - freeze
        frozen = retro or late or (suit_spe and bool(c.get("_spe_fige")))
        if late and not retro and prev is not None and not (late_ok and t is not None and now < t):
            continue  # its kick-off window passed before it entered the Top 5: too late to add it
        pool.append({**_clean(c), "fige": frozen})
    pool.sort(key=lambda c: (bool(soir_d_abord) and _nuit(c, soir_d_abord), -c["confiance"], c.get("coup_envoi") or ""))
    seen = set(taken)
    for c in pool:
        if len(kept) >= N:
            break
        if c["match_id"] in seen:
            continue
        seen.add(c["match_id"])
        kept.append(c)
    return sorted(kept, key=lambda c: c.get("coup_envoi") or "")


# owner 2026-11-19 (« même principe que le foot », basket cotes trop souvent proches de 1,50): every basket list keeps
# only odds 1.70 to 2.00 from that day on; frozen positions of earlier days are never rewritten.
ODDS_SPORT = {"basket": (1.70, 2.00)}
ODDS_SPORT_FROM = "2026-11-19"
_JOUR = {"j": ""}


def _in_range(sport: str, c: dict, actor: str = "") -> bool:
    if _JOUR["j"] < ODDS_SPORT_FROM or actor == "test":  # the basket Sur-mesure keeps its own rule (owner 19/11 08:19, plan B)
        return True
    lo, hi = ODDS_SPORT.get(sport, (0, 99))
    return lo <= c["cote"] <= hi


def ratio(ps: list[dict]) -> dict:
    g = sum(p.get("resultat") == "gagne" for p in ps)
    l = sum(p.get("resultat") == "perdu" for p in ps)
    r = sum(p.get("resultat") == "rembourse" for p in ps)
    return {"gagnees": g, "perdues": l, "remboursees": r, "jouees": g + l}


def build(jour, reg, spe, test, prev, now, retro=False) -> dict:
    _JOUR["j"] = jour
    cands = candidates(reg, spe, test)
    doc = {"jour": jour, "regle": "Chaque acteur garde ses 5 positions de plus forte confiance du jour, par sport, "
                                  "une par match, figées 45 min avant le coup d'envoi.",
           "maj": now.isoformat(timespec="seconds")}
    for s in SPORTS:
        doc[s] = {}
        for a, regle in REGLES.items():
            if a in RETIRES.get(s, ()):
                continue
            if jour >= ARRET_DU and s in GARDES_TOP5 and a not in GARDES_TOP5[s]:
                continue
            pool = [c for c in cands[s][a] if _in_range(s, c, a)]
            nuit = []
            if s == "foot" and a == "specialiste" and jour >= NUIT_A_PART_DU:
                nuit = [c for c in pool if _nuit(c, jour)]
                soir = [c for c in pool if not _nuit(c, jour)]
                if len({c["match_id"] for c in soir}) >= PEU_DE_MATCHS:
                    pool = soir
            ps = pick(pool, ((prev.get(s) or {}).get(a) or {}).get("positions"), now, retro,
                      late_ok=(s == "tennis" and a == "m"),
                      soir_d_abord=jour if s == "foot" and jour >= SOIR_D_ABORD_DU else None,
                      suit_spe=(s == "foot" and a == "specialiste" and jour >= SUIT_SPE_DU))
            if s in ODDS_SPORT and jour >= ODDS_SPORT_FROM and a != "test":
                regle = regle.rstrip(".") + ", cote de 1,70 à 2,00."
            doc[s][a] = {"regle": regle, "positions": ps, "ratio": ratio(ps), "candidats": len(pool)}
            if nuit:
                pn = ((prev.get(s) or {}).get(a + "_nuit") or {}).get("positions")
                p = _paris(now)
                if retro or pn or p.date().isoformat() > jour or (p.date().isoformat() == jour and (p.hour, p.minute) >= NUIT_PUBLIEE):
                    dans_jour = {c["match_id"] for c in ps}
                    nn = [c for c in nuit if c["match_id"] not in dans_jour]
                    psn = pick(nn, pn, now, retro, suit_spe=jour >= SUIT_SPE_DU)
                    doc[s][a + "_nuit"] = {"regle": REGLE_NUIT, "positions": psn, "ratio": ratio(psn),
                                           "candidats": len(nn)}
        if not doc[s]:
            del doc[s]
    return doc


# « Version finale » (owner 2026-11-08 14:09Z), à blanc: the one list kept per sport, plus the test beside it.
# actor -> (minimum odds, rule shown). Same pick (highest confidence, one per match, frozen at kick-off -45 min).
FINALE = {
    "foot": {"modele": (1.70, "Le modèle : ses 5 positions de plus forte confiance du jour, seulement à une cote de 1,70 ou "
                              "plus (moins de 5 s'il n'y en a pas assez)."),
             "test": (0, REGLES["test"])},
    "tennis": {"modele": (0, "Le modèle : ses 5 positions de plus forte confiance du jour, sans filtre de cote."),
               "test": (0, REGLES["test"])},
    "basket": {"m": (0, "Le M : ses 5 choix avant match où le marché voit le plus de chances, seulement à une cote de "
                        "1,70 à 2,00 (moins de 5 s'il n'y en a pas assez)."),
               "test": (0, REGLES["test"])},
}


def build_finale(jour, reg, spe, test, prev, now, retro=False) -> dict:
    _JOUR["j"] = jour
    cands = candidates(reg, spe, test)
    doc = {"jour": jour, "version_finale": True,
           "regle": "Version finale à blanc : une seule liste par sport (foot : modèle, cote 1,70 ou plus ; tennis : "
                    "modèle ; basket : M" + (", cote 1,70 à 2,00" if jour >= ODDS_SPORT_FROM else "") + "), 5 positions au plus par jour, une par match, figées 45 min avant le début. "
                    "La sélection test est montrée à côté.",
           "maj": now.isoformat(timespec="seconds")}
    for s, actors in FINALE.items():
        doc[s] = {}
        for a, (mn, regle) in actors.items():
            if jour >= ARRET_DU and s in GARDES_FINALE and a not in GARDES_FINALE[s]:
                continue
            if s == "basket" and a == "m" and jour < ODDS_SPORT_FROM:
                regle = "Le M : ses 5 choix avant match où le marché voit le plus de chances, sans filtre de cote."
            pool = [c for c in cands[s][a] if c["cote"] >= mn and _in_range(s, c, a)]
            key0 = "test" if a == "test" else "finale"
            ps = pick(pool, ((prev.get(s) or {}).get(key0) or {}).get("positions"), now, retro)
            key = "test" if a == "test" else "finale"  # the page reads the kept list under « finale »
            doc[s][key] = {"regle": regle, "acteur": a, "positions": ps, "ratio": ratio(ps), "candidats": len(pool)}
        if not doc[s]:
            del doc[s]
    if jour >= ARRET_DU:
        doc["regle"] = ("Un seul acteur par sport depuis le 26/11 : ici seulement le basket, le Sur-mesure Analytrack "
                        "(5 positions au plus, une par match, figées 45 min avant le début). En foot c'est le "
                        "spécialiste, en tennis le Mathématicien (leurs Top 5, hors de cette liste).")
    return doc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jour", required=True)
    ap.add_argument("--registre")
    ap.add_argument("--specialistes")
    ap.add_argument("--test")
    ap.add_argument("--prev")
    ap.add_argument("--out", required=True)
    ap.add_argument("--retro", action="store_true")
    ap.add_argument("--finale", action="store_true", help="the « Version finale » doc instead of the Top 5")
    a = ap.parse_args()
    doc = (build_finale if a.finale else build)(a.jour, _load(a.registre), _load(a.specialistes), _load(a.test), _load(a.prev),
                datetime.now(timezone.utc), a.retro)
    json.dump(doc, open(a.out, "w"), ensure_ascii=False, indent=1)
    for s in SPORTS:
        if s not in doc:
            continue
        print(s, {k: f"{len(v['positions'])}/{v['candidats']} {v['ratio']['gagnees']}-{v['ratio']['perdues']}"
                  for k, v in doc[s].items()})


if __name__ == "__main__":
    main()
