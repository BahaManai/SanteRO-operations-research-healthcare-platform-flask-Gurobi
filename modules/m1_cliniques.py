"""Solveur du problème de localisation p-médian pour le module M1."""
from __future__ import annotations

from math import asin, cos, radians, sin, sqrt
from time import perf_counter


def _identifier(obj):
    return str(obj.get("id", obj.get("nom", "")))


def _distance(a, b):
    x1, y1 = float(a["x"]), float(a["y"])
    x2, y2 = float(b["x"]), float(b["y"])
    if all(-180 <= x <= 180 for x in (x1, x2)) and all(-90 <= y <= 90 for y in (y1, y2)):
        lat1, lat2 = radians(y1), radians(y2)
        dlat, dlon = lat2-lat1, radians(x2-x1)
        h = sin(dlat/2)**2 + cos(lat1)*cos(lat2)*sin(dlon/2)**2
        return 6371.0088 * 2 * asin(sqrt(min(1, h)))
    return sqrt((x1-x2)**2 + (y1-y2)**2)


def _optional_float(params: dict, key: str, label: str, *, minimum: float = 0.0, strict: bool = False) -> float | None:
    raw = params.get(key)
    if raw in (None, ""):
        return None
    try:
        val = float(raw)
    except (TypeError, ValueError):
        raise ValueError(f"{label} doit être un nombre valide.") from None
    if not (val < float("inf")) or (val <= minimum if strict else val < minimum):
        comp = "strictement supérieur" if strict else "supérieur ou égal"
        raise ValueError(f"{label} doit être {comp} à {minimum:g}.")
    return val


def solve(data: dict, params: dict) -> dict:
    """Résout un p-médian pondéré par population avec Gurobi.

    ``data`` contient ``communes`` et ``sites_candidats`` (listes de dictionnaires).
    Une matrice facultative ``distances`` peut être fournie sous forme
    ``{id_commune: {id_site: distance}}``.
    Paramètres optionnels dans ``params`` : ``facteur_detour`` (>= 1.0),
    ``budget_max`` (>= 0), ``rayon_max`` (> 0), ``capacite_max`` (> 0).
    """
    start = perf_counter()
    communes = list(data.get("communes") or [])
    sites = list(data.get("sites_candidats") or data.get("sites") or [])
    if not communes:
        raise ValueError("Aucune commune disponible pour le calcul.")
    if not sites:
        raise ValueError("Aucun site candidat disponible pour le calcul.")
    try:
        raw_p = params.get("nb_centres", params.get("p", 0))
        p = int(raw_p)
        if float(raw_p) != p:
            raise ValueError
    except (TypeError, ValueError):
        raise ValueError("Le nombre de cliniques doit être un entier.") from None
    if p < 1:
        raise ValueError("Le nombre de cliniques doit être supérieur ou égal à 1.")
    if p > len(sites):
        pluriel = "s" if len(sites) > 1 else ""
        verbe = "sont disponibles" if len(sites) > 1 else "est disponible"
        raise ValueError(f"Impossible d'ouvrir {p} cliniques : seulement {len(sites)} site{pluriel} candidat{pluriel} {verbe}.")

    detour = _optional_float(params, "facteur_detour", "Le facteur de détour routier", minimum=1.0)
    detour = 1.0 if detour is None else detour
    budget_max = _optional_float(params, "budget_max", "Le budget maximal", minimum=0.0)
    rayon_max = _optional_float(params, "rayon_max", "Le rayon maximal", minimum=0.0, strict=True)
    capacite_max = _optional_float(params, "capacite_max", "La capacité maximale par clinique", minimum=0.0, strict=True)
    for c in communes:
        if not _identifier(c):
            raise ValueError("Chaque commune doit avoir un identifiant.")
        try:
            pop = float(c["population"])
        except (KeyError, TypeError, ValueError):
            raise ValueError(f"Population manquante ou invalide pour la commune {_identifier(c)}.") from None
        if not (pop >= 0 and pop < float("inf")):
            raise ValueError(f"Population invalide pour la commune {_identifier(c)}.")
    for s in sites:
        if not _identifier(s):
            raise ValueError("Chaque site candidat doit avoir un identifiant.")
        try:
            float(s["x"]); float(s["y"])
        except (KeyError, TypeError, ValueError):
            raise ValueError(f"Coordonnées manquantes ou invalides pour le site {_identifier(s)}.") from None
        if s.get("cout_fixe") not in (None, ""):
            try:
                cost_val = float(s["cout_fixe"])
            except (TypeError, ValueError):
                raise ValueError(f"Coût fixe invalide pour le site {_identifier(s)}.") from None
            if cost_val < 0 or not cost_val < float("inf"):
                raise ValueError(f"Coût fixe invalide pour le site {_identifier(s)}.")
    for c in communes:
        try:
            float(c["x"]); float(c["y"])
        except (KeyError, TypeError, ValueError):
            raise ValueError(f"Coordonnées manquantes ou invalides pour la commune {_identifier(c)}.") from None

    cids, sids = [_identifier(c) for c in communes], [_identifier(s) for s in sites]
    if len(set(cids)) != len(cids) or len(set(sids)) != len(sids):
        raise ValueError("Les identifiants des communes et des sites doivent être uniques.")
    supplied = data.get("distances") or {}
    distances = {}
    for c in communes:
        cid = _identifier(c)
        distances[cid] = {}
        for s in sites:
            sid = _identifier(s)
            try:
                if cid in supplied and sid in supplied[cid]:
                    d = float(supplied[cid][sid])
                else:
                    d = _distance(c, s) * detour
            except (TypeError, ValueError, KeyError):
                raise ValueError(f"Distance invalide entre {cid} et {sid}.") from None
            if d < 0 or not d < float("inf"):
                raise ValueError(f"Distance invalide entre {cid} et {sid}.")
            distances[cid][sid] = d

    try:
        import gurobipy as gp
        from gurobipy import GRB
    except ImportError as exc:
        raise RuntimeError("Gurobi (gurobipy) n'est pas installé.") from exc

    model = gp.Model("M1_p_median")
    model.Params.OutputFlag = 0
    opened = model.addVars(sids, vtype=GRB.BINARY, name="ouvert")
    assigned = model.addVars(cids, sids, vtype=GRB.BINARY, name="affectation")
    model.setObjective(gp.quicksum(
        float(c["population"]) * distances[_identifier(c)][sid] * assigned[_identifier(c), sid]
        for c in communes for sid in sids
    ), GRB.MINIMIZE)
    model.addConstr(gp.quicksum(opened[sid] for sid in sids) == p, name="nombre_cliniques")
    if budget_max is not None:
        model.addConstr(
            gp.quicksum(float(s.get("cout_fixe") or 0) * opened[_identifier(s)] for s in sites) <= budget_max,
            name="budget_max",
        )
    if capacite_max is not None:
        for sid in sids:
            model.addConstr(
                gp.quicksum(float(c["population"]) * assigned[_identifier(c), sid] for c in communes) <= capacite_max * opened[sid],
                name=f"capacite_{sid}",
            )
    for i, cid in enumerate(cids):
        model.addConstr(gp.quicksum(assigned[cid, sid] for sid in sids) == 1, name=f"affectation_{i}")
        for j, sid in enumerate(sids):
            model.addConstr(assigned[cid, sid] <= opened[sid], name=f"site_ouvert_{i}_{j}")
            if rayon_max is not None and distances[cid][sid] > rayon_max:
                assigned[cid, sid].UB = 0.0
    model.optimize()
    elapsed = perf_counter() - start
    if model.Status == GRB.INFEASIBLE:
        status = "infaisable"
    elif model.Status in (GRB.OPTIMAL, GRB.TIME_LIMIT) and model.SolCount:
        status = "optimal" if model.Status == GRB.OPTIMAL else "faisable"
    else:
        raise RuntimeError(f"Gurobi n'a pas produit de solution (statut {model.Status}).")
    if not model.SolCount:
        return {"statut": status, "objectif": None, "solution": {"sites_ouverts": [], "affectations": {}}, "temps": elapsed}
    selected = [s for s in sites if opened[_identifier(s)].X > .5]
    selected_ids = {_identifier(s) for s in selected}
    allocation = {}
    for c in communes:
        cid = _identifier(c)
        sid = next(sid for sid in sids if assigned[cid, sid].X > .5)
        allocation[cid] = {"site_id": sid, "distance": distances[cid][sid], "population": float(c["population"])}
    selected_costs = [float(s["cout_fixe"]) for s in selected if s.get("cout_fixe") not in (None, "")]
    return {"statut": status, "objectif": float(model.ObjVal), "solution": {
        "sites_ouverts": selected, "affectations": allocation,
        "distances": distances, "nb_centres": len(selected_ids),
        "population_totale": sum(float(c["population"]) for c in communes),
        "nb_communes": len(communes),
        "distance_maximale": max((a["distance"] for a in allocation.values()), default=0.0),
        "distance_moyenne": sum(allocation[_identifier(c)]["distance"] * float(c["population"]) for c in communes) / max(1, sum(float(c["population"]) for c in communes)),
        "cout_total_implantation": sum(selected_costs) if selected and len(selected_costs) == len(selected) else None,
        "facteur_detour": detour,
    }, "temps": elapsed}
