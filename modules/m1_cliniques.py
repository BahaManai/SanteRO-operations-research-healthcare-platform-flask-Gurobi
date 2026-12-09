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


def solve(data: dict, params: dict) -> dict:
    """Solve the weighted multi-criteria M1 model with Gurobi.

    The objective is 0.70 * normalized weighted distance plus 0.30 * normalized cost.
    Optional references keep scenario scores comparable to their initial configuration.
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
        raise ValueError(f"Impossible d'ouvrir {p} cliniques : seulement {len(sites)} sites candidats sont disponibles.")
    try:
        budget = float(params["budget"])
    except (KeyError, TypeError, ValueError):
        raise ValueError("Saisissez un budget total valide pour la construction et l'installation.") from None
    if not (0 <= budget < float("inf")):
        raise ValueError("Le budget total doit ?tre un montant fini sup?rieur ou ?gal ? z?ro.")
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
        try:
            cost = float(s["cout_fixe"])
        except (KeyError, TypeError, ValueError):
            raise ValueError(f"Co?t fixe manquant pour le site {_identifier(s)} : renseignez cout_fixe dans sites_candidats.csv.") from None
        if not (0 <= cost < float("inf")):
            raise ValueError(f"Co?t fixe invalide pour le site {_identifier(s)}.")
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
                d = float(supplied[cid][sid]) if cid in supplied and sid in supplied[cid] else _distance(c, s)
            except (TypeError, ValueError, KeyError):
                raise ValueError(f"Distance invalide entre {cid} et {sid}.") from None
            if d < 0 or not d < float("inf"):
                raise ValueError(f"Distance invalide entre {cid} et {sid}.")
            distances[cid][sid] = d

    distance_reference = sum(
        float(c["population"]) * max(distances[_identifier(c)].values())
        for c in communes
    )
    cost_reference = sum(sorted((float(s["cout_fixe"]) for s in sites), reverse=True)[:p])
    try:
        distance_reference = float(params["d_ref"] if params.get("d_ref") is not None else distance_reference)
        cost_reference = float(params["c_ref"] if params.get("c_ref") is not None else cost_reference)
    except (TypeError, ValueError):
        raise ValueError("Les r?f?rences de normalisation doivent ?tre num?riques.") from None
    if not (0 < distance_reference < float("inf")):
        raise ValueError("D_ref doit ?tre strictement positif pour normaliser les distances.")
    if not (0 < cost_reference < float("inf")):
        raise ValueError("C_ref doit ?tre strictement positif pour normaliser les co?ts.")

    try:
        import gurobipy as gp
        from gurobipy import GRB
    except ImportError as exc:
        raise RuntimeError("Gurobi (gurobipy) n'est pas installé.") from exc

    model = gp.Model("M1_p_median")
    model.Params.OutputFlag = 0
    opened = model.addVars(sids, vtype=GRB.BINARY, name="ouvert")
    assigned = model.addVars(cids, sids, vtype=GRB.BINARY, name="affectation")
    distance_expr = gp.quicksum(
        float(c["population"]) * distances[_identifier(c)][sid] * assigned[_identifier(c), sid]
        for c in communes for sid in sids
    )
    cost_expr = gp.quicksum(float(s["cout_fixe"]) * opened[_identifier(s)] for s in sites)
    model.setObjective(0.70 * distance_expr / distance_reference + 0.30 * cost_expr / cost_reference, GRB.MINIMIZE)
    model.addConstr(gp.quicksum(opened[sid] for sid in sids) == p, name="nombre_cliniques")
    model.addConstr(gp.quicksum(float(s["cout_fixe"]) * opened[_identifier(s)] for s in sites) <= budget, name="budget_total")
    for i, cid in enumerate(cids):
        model.addConstr(gp.quicksum(assigned[cid, sid] for sid in sids) == 1, name=f"affectation_{i}")
        for j, sid in enumerate(sids):
            model.addConstr(assigned[cid, sid] <= opened[sid], name=f"site_ouvert_{i}_{j}")
    model.optimize()
    elapsed = perf_counter() - start
    if model.Status == GRB.INFEASIBLE:
        status = "infaisable"
    elif model.Status in (GRB.OPTIMAL, GRB.TIME_LIMIT) and model.SolCount:
        status = "optimal" if model.Status == GRB.OPTIMAL else "faisable"
    else:
        raise RuntimeError(f"Gurobi n'a pas produit de solution (statut {model.Status}).")
    if not model.SolCount:
        return {"statut": status, "objectif": None, "analyse_multicritere": None,
                "solution": {"sites_ouverts": [], "affectations": {}, "nb_centres": 0,
                             "cout_total": 0.0, "budget": budget, "budget_restant": budget}, "temps": elapsed}
    selected = [s for s in sites if opened[_identifier(s)].X > .5]
    selected_ids = {_identifier(s) for s in selected}
    allocation = {}
    for c in communes:
        cid = _identifier(c)
        sid = next(sid for sid in sids if assigned[cid, sid].X > .5)
        allocation[cid] = {"site_id": sid, "distance": distances[cid][sid], "population": float(c["population"])}
    distance_total = sum(float(c["population"]) * allocation[_identifier(c)]["distance"] for c in communes)
    cost_total = sum(float(s["cout_fixe"]) for s in selected)
    distance_normalisee = distance_total / distance_reference
    cout_normalise = cost_total / cost_reference
    contribution_distance = 0.70 * distance_normalisee
    contribution_cout = 0.30 * cout_normalise
    final_score = contribution_distance + contribution_cout
    criteria = {"distance_ponderee": distance_total, "cout_total": cost_total,
                "d_ref": distance_reference, "c_ref": cost_reference,
                "distance_normalisee": distance_normalisee, "cout_normalise": cout_normalise,
                "contribution_distance": contribution_distance, "contribution_cout": contribution_cout,
                "poids_distance": 0.70, "poids_cout": 0.30, "score_final": final_score}
    return {"statut": status, "objectif": final_score, "analyse_multicritere": criteria, "solution": {
        "sites_ouverts": selected, "affectations": allocation,
        "cout_total": cost_total, "budget": budget,
        "budget_restant": budget - cost_total,
        "distances": distances, "nb_centres": len(selected_ids),
        "population_totale": sum(float(c["population"]) for c in communes),
        "nb_communes": len(communes),
        "distance_maximale": max((a["distance"] for a in allocation.values()), default=0.0),
        "distance_moyenne": sum(allocation[_identifier(c)]["distance"] * float(c["population"]) for c in communes) / max(1, sum(float(c["population"]) for c in communes)),
    }, "temps": elapsed}
