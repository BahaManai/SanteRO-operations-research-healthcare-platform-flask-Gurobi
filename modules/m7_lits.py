"""M7 — Affectation dynamique des patients aux lits hospitaliers."""

from math import isfinite
from time import perf_counter


def _as_bool(value, field_name: str) -> bool:
    """Convertit les booléens importés depuis JSON ou CSV."""
    if isinstance(value, bool):
        return value
    if value in (1, "1", "oui", "yes", "true", "True"):
        return True
    if value in (0, "0", "non", "no", "false", "False", "", None):
        return False
    raise ValueError(f"Valeur booléenne invalide pour « {field_name} » : {value!r}.")


def _number(value, field_name: str, *, minimum: float = 0) -> float:
    """Valide un nombre fini positif ou nul."""
    if isinstance(value, bool):
        raise ValueError(f"Valeur numérique invalide pour « {field_name} ».")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Valeur numérique invalide pour « {field_name} ».") from exc
    if not isfinite(number) or number < minimum:
        raise ValueError(
            f"« {field_name} » doit être un nombre fini supérieur ou égal à {minimum}."
        )
    return number


def _equipment_set(value) -> set[str]:
    """Normalise les équipements fournis en liste ou en chaîne séparée par virgules."""
    if value in (None, ""):
        return set()
    if isinstance(value, str):
        return {item.strip() for item in value.split(",") if item.strip()}
    if isinstance(value, (list, tuple, set)):
        return {str(item).strip() for item in value if str(item).strip()}
    raise ValueError("Les équipements doivent être une liste ou une chaîne.")


def _prepare_data(data: dict, params: dict) -> tuple:
    """Normalise les données et génère les dates d'admission possibles."""
    patients = data.get("patients", [])
    beds = data.get("lits", data.get("beds", []))
    if not isinstance(patients, list) or not isinstance(beds, list):
        raise ValueError("« patients » et « lits » doivent être des listes.")
    if not all(isinstance(item, dict) for item in patients + beds):
        raise ValueError("Chaque patient et chaque lit doit être un objet.")

    normalized_patients = []
    for patient in patients:
        if not patient.get("id"):
            raise ValueError("Chaque patient doit avoir un identifiant.")
        normalized = dict(patient)
        normalized["id"] = str(patient["id"])
        normalized["service_requis"] = str(
            patient.get("service_requis", patient.get("service", ""))
        ).strip()
        if not normalized["service_requis"]:
            raise ValueError(f"Service requis manquant pour le patient {normalized['id']}.")
        normalized["arrivee"] = int(
            _number(patient.get("arrival_day", patient.get("jour_arrivee", 1)), "jour_arrivee")
        )
        normalized["sejour"] = int(
            _number(patient.get("stay_duration", patient.get("duree_sejour", 1)), "duree_sejour", minimum=1)
        )
        normalized["attente_max"] = int(
            _number(patient.get("max_wait", patient.get("attente_max", 0)), "attente_max")
        )
        normalized["urgence"] = _number(
            patient.get("urgency", patient.get("urgence", 1)), "urgence", minimum=0.000001
        )
        normalized["niveau_soins"] = _number(
            patient.get("care_level", patient.get("niveau_soins", 0)), "niveau_soins"
        )
        normalized["heures_soins"] = _number(
            patient.get("daily_care_hours", patient.get("heures_soins_jour", 0)),
            "heures_soins_jour",
        )
        normalized["isolement_requis"] = _as_bool(
            patient.get("isolation_required", patient.get("isolement", False)),
            "isolement patient",
        )
        normalized["equipements_requis"] = _equipment_set(
            patient.get("required_equipment", patient.get("equipements_requis", []))
        )
        normalized_patients.append(normalized)

    normalized_beds = []
    for bed in beds:
        if not bed.get("id"):
            raise ValueError("Chaque lit doit avoir un identifiant.")
        normalized = dict(bed)
        normalized["id"] = str(bed["id"])
        normalized["service"] = str(bed.get("service", "")).strip()
        if not normalized["service"]:
            raise ValueError(f"Service manquant pour le lit {normalized['id']}.")
        care_level = bed.get("care_level", bed.get("niveau_soins"))
        normalized["niveau_soins"] = (
            _number(care_level, "niveau_soins lit") if care_level is not None else 10**9
        )
        normalized["isolement_autorise"] = _as_bool(
            bed.get("isolation", bed.get("isolement", False)), "isolement lit"
        )
        normalized["equipements"] = _equipment_set(
            bed.get("equipment", bed.get("equipements", []))
        )
        normalized["disponible"] = _as_bool(
            bed.get("available", True), "disponibilite lit"
        )
        normalized["occupe"] = _as_bool(bed.get("occupied", False), "occupation initiale")
        normalized["jours_occupes"] = {
            int(_number(day, "jour d'occupation", minimum=1))
            for day in (bed.get("occupied_days") or [])
        }
        normalized["jours_disponibles"] = (
            {
                int(_number(day, "jour disponible", minimum=1))
                for day in (bed.get("available_days") or [])
            }
            if bed.get("available_days") is not None
            else None
        )
        normalized["cout"] = _number(
            bed.get("assignment_cost", 0), "coût lit"
        )
        normalized["nettoyage"] = int(
            _number(bed.get("cleaning_days", 0), "jours de nettoyage")
        )
        normalized["chambre"] = str(bed.get("room_id", bed["id"]))
        normalized_beds.append(normalized)

    patient_ids = [patient["id"] for patient in normalized_patients]
    bed_ids = [bed["id"] for bed in normalized_beds]
    if len(patient_ids) != len(set(patient_ids)):
        raise ValueError("Les identifiants des patients doivent être uniques.")
    if len(bed_ids) != len(set(bed_ids)):
        raise ValueError("Les identifiants des lits doivent être uniques.")

    horizon = int(
        _number(
            params.get("horizon_jours", params.get("horizon", 1)),
            "horizon_jours",
            minimum=1,
        )
    )
    closures = params.get("fermetures_lits", {})
    if not isinstance(closures, dict):
        raise ValueError("« fermetures_lits » doit associer chaque lit à une liste de jours.")
    unavailable_beds = {str(bed_id) for bed_id in params.get("lits_indisponibles", [])}
    unknown_beds = unavailable_beds - set(bed_ids)
    unknown_closures = set(map(str, closures)) - set(bed_ids)
    if unknown_beds or unknown_closures:
        unknown = unknown_beds | unknown_closures
        raise ValueError(
            f"Lits indisponibles inconnus : {sorted(unknown)}."
        )
    closure_days = {
        str(bed_id): {int(day) for day in days}
        for bed_id, days in closures.items()
    }
    for bed in normalized_beds:
        if bed["occupe"] and not bed["disponible"]:
            raise ValueError(
                f"Le lit {bed['id']} est déclaré occupé et indisponible."
            )
        if bed["jours_occupes"] & closure_days.get(bed["id"], set()):
            raise ValueError(
                f"Le lit {bed['id']} est déclaré occupé et fermé aux mêmes dates."
            )
        if bed["occupe"] and (
            bed["id"] in unavailable_beds
            or any(day <= horizon for day in closure_days.get(bed["id"], set()))
        ):
            raise ValueError(
                f"Le lit {bed['id']} ne peut pas être occupé et fermé simultanément."
            )

    admission_days = {}
    for patient in normalized_patients:
        earliest = max(1, patient["arrivee"])
        latest = min(
            horizon,
            patient["arrivee"] + patient["attente_max"],
        )
        admission_days[patient["id"]] = list(range(earliest, latest + 1))

    return (
        normalized_patients,
        normalized_beds,
        horizon,
        admission_days,
        unavailable_beds,
        closure_days,
        data.get("couts_affectation", {}),
    )


def _compatible(patient: dict, bed: dict, costs: dict) -> tuple[bool, float]:
    """Retourne la compatibilité médicale et le coût de la paire."""
    compatibility_matrix = costs.get("__compatibilites__", {})
    declared = compatibility_matrix.get(patient["id"], {}).get(bed["id"])
    compatible = patient["service_requis"] == bed["service"]
    compatible = compatible and patient["niveau_soins"] <= bed["niveau_soins"]
    compatible = compatible and (
        not patient["isolement_requis"] or bed["isolement_autorise"]
    )
    compatible = compatible and patient["equipements_requis"].issubset(
        bed["equipements"]
    )
    patient_gender = str(patient.get("gender", patient.get("sexe", "mixte"))).upper()
    bed_gender = str(bed.get("allowed_gender", bed.get("sexe", "mixte"))).upper()
    compatible = compatible and (
        bed_gender in {"", "*", "MIXTE", "TOUS"}
        or patient_gender in {"", "MIXTE", "TOUS"}
        or patient_gender == bed_gender
    )
    if declared is not None:
        compatible = compatible and _as_bool(declared, "compatibilite")

    patient_costs = costs.get(patient["id"], {})
    cost = patient_costs.get(bed["id"], bed["cout"])
    return compatible, _number(cost, "coût d'affectation")


def solve(data: dict, params: dict) -> dict:
    """Résout l'affectation dynamique des patients sur un horizon multi-jours.

    Champs patients utiles : ``arrival_day``, ``stay_duration``, ``urgency``,
    ``max_wait``, ``care_level``, ``isolation_required``, ``required_equipment``
    et ``daily_care_hours``.
    Champs lits utiles : ``available``, ``available_days``, ``occupied``,
    ``occupied_days``, ``care_level``, ``isolation``, ``equipment``,
    ``room_id`` et ``assignment_cost``.

    Paramètres : ``horizon_jours``, ``lits_indisponibles``, ``fermetures_lits``,
    et éventuellement ``capacite_soins`` (service -> jour -> heures) et
    ``capacite_equipements`` (équipement -> jour -> quantité disponible).
    """
    started_at = perf_counter()
    (
        patients,
        beds,
        horizon,
        admission_days,
        unavailable_beds,
        closure_days,
        assignment_costs,
    ) = _prepare_data(data, params)
    compatibilities = data.get("compatibilites", {})
    if not isinstance(compatibilities, dict):
        raise ValueError("« compatibilites » doit être un objet JSON.")
    cost_data = dict(assignment_costs)
    cost_data["__compatibilites__"] = compatibilities

    patient_ids = [patient["id"] for patient in patients]
    bed_ids = [bed["id"] for bed in beds]
    patient_by_id = {patient["id"]: patient for patient in patients}
    bed_by_id = {bed["id"]: bed for bed in beds}
    allowed = []
    pair_costs = {}
    for patient in patients:
        for bed in beds:
            is_compatible, cost = _compatible(patient, bed, cost_data)
            if not is_compatible:
                continue
            for admission_day in admission_days[patient["id"]]:
                occupied_days = range(
                    admission_day,
                    admission_day + patient["sejour"] + bed["nettoyage"],
                )
                if any(
                    bed["id"] in unavailable_beds
                    or (bed["jours_disponibles"] is not None and day not in bed["jours_disponibles"])
                    or day in bed["jours_occupes"]
                    or bed["occupe"]
                    or not bed["disponible"]
                    or day in closure_days.get(bed["id"], set())
                    for day in occupied_days
                ):
                    continue
                allowed.append((patient["id"], bed["id"], admission_day))
                pair_costs[patient["id"], bed["id"], admission_day] = cost

    import gurobipy as gp
    from gurobipy import GRB

    with gp.Model("M7_affectation_dynamique") as model:
        model.Params.OutputFlag = 0
        x = model.addVars(allowed, vtype=GRB.BINARY, name="affectation")
        waiting = model.addVars(patient_ids, vtype=GRB.BINARY, name="attente")

        for patient_id in patient_ids:
            model.addConstr(
                gp.quicksum(
                    x[patient_id, bed_id, day]
                    for p_id, bed_id, day in allowed
                    if p_id == patient_id
                )
                + waiting[patient_id]
                == 1,
                name=f"affectation_ou_attente_{patient_id}",
            )

        for bed_id in bed_ids:
            bed = bed_by_id[bed_id]
            for day in range(1, horizon + 1):
                initial_occupancy = int(
                    bed["occupe"] or day in bed["jours_occupes"]
                )
                day_available = (
                    bed["disponible"]
                    and bed_id not in unavailable_beds
                    and day not in closure_days.get(bed_id, set())
                    and (
                        bed["jours_disponibles"] is None
                        or day in bed["jours_disponibles"]
                    )
                )
                capacity = int(day_available)
                model.addConstr(
                    initial_occupancy
                    + gp.quicksum(
                        x[patient_id, candidate_bed, admission_day]
                        for patient_id, candidate_bed, admission_day in allowed
                        if candidate_bed == bed_id
                        and admission_day <= day
                        < admission_day
                        + patient_by_id[patient_id]["sejour"]
                        + bed["nettoyage"]
                    )
                    <= capacity,
                    name=f"capacite_lit_{bed_id}_{day}",
                )

        room_capacity = data.get("capacite_chambres", {})
        room_isolation = model.addVars(
            [(room_id, day) for room_id in {bed["chambre"] for bed in beds}
             for day in range(1, horizon + 1)],
            vtype=GRB.BINARY,
            name="chambre_isolement",
        )
        room_ids = {bed["chambre"] for bed in beds}
        for room_id in room_ids:
            room_beds = [bed for bed in beds if bed["chambre"] == room_id]
            capacity = int(
                _number(
                    room_capacity.get(room_id, len(room_beds)),
                    f"capacite chambre {room_id}",
                    minimum=1,
                )
            )
            for day in range(1, horizon + 1):
                initial_occupancy = sum(
                    int(
                        bed["occupe"]
                        or day in bed["jours_occupes"]
                    )
                    for bed in room_beds
                )
                initial_isolation = any(
                    (bed["occupe"] or day in bed["jours_occupes"])
                    and _as_bool(bed.get("occupied_isolation", False), "isolement occupé")
                    for bed in room_beds
                )
                if initial_isolation:
                    model.addConstr(
                        room_isolation[room_id, day] == 1,
                        name=f"isolement_initial_{room_id}_{day}",
                    )
                model.addConstr(
                    initial_occupancy
                    + gp.quicksum(
                        x[patient_id, bed_id, admission_day]
                        for patient_id, bed_id, admission_day in allowed
                        if bed_by_id[bed_id]["chambre"] == room_id
                        and admission_day <= day
                        < admission_day
                        + patient_by_id[patient_id]["sejour"]
                        + bed_by_id[bed_id]["nettoyage"]
                    )
                    <= capacity
                    - (capacity - 1) * room_isolation[room_id, day],
                    name=f"capacite_chambre_{room_id}_{day}",
                )
                for patient_id, bed_id, admission_day in allowed:
                    if (
                        bed_by_id[bed_id]["chambre"] == room_id
                        and patient_by_id[patient_id]["isolement_requis"]
                        and admission_day <= day
                        < admission_day
                        + patient_by_id[patient_id]["sejour"]
                        + bed_by_id[bed_id]["nettoyage"]
                    ):
                        model.addConstr(
                            room_isolation[room_id, day]
                            >= x[patient_id, bed_id, admission_day],
                            name=f"chambre_isolement_{room_id}_{day}_{patient_id}",
                        )

        staff_capacity = params.get(
            "capacite_soins", data.get("capacite_soins", {})
        )
        for service, by_day in staff_capacity.items():
            for day_key, capacity_value in by_day.items():
                day = int(day_key)
                if not 1 <= day <= horizon:
                    continue
                capacity = _number(
                    capacity_value,
                    f"capacite soins {service} jour {day}",
                )
                model.addConstr(
                    gp.quicksum(
                        patient_by_id[patient_id]["heures_soins"] * x[
                            patient_id, bed_id, admission_day
                        ]
                        for patient_id, bed_id, admission_day in allowed
                        if bed_by_id[bed_id]["service"] == service
                        and admission_day <= day
                        < admission_day
                        + patient_by_id[patient_id]["sejour"]
                    )
                    <= capacity,
                    name=f"capacite_soins_{service}_{day}",
                )

        equipment_capacity = params.get(
            "capacite_equipements", data.get("capacite_equipements", {})
        )
        for equipment, by_day in equipment_capacity.items():
            for day_key, capacity_value in by_day.items():
                day = int(day_key)
                if not 1 <= day <= horizon:
                    continue
                model.addConstr(
                    gp.quicksum(
                        x[patient_id, bed_id, admission_day]
                        for patient_id, bed_id, admission_day in allowed
                        if equipment in patient_by_id[patient_id]["equipements_requis"]
                        and admission_day <= day
                        < admission_day + patient_by_id[patient_id]["sejour"]
                    )
                    <= _number(
                        capacity_value,
                        f"capacité équipement {equipment} jour {day}",
                    ),
                    name=f"capacite_equipement_{equipment}_{day}",
                )

        occupancy = gp.quicksum(
            patient["urgence"] * waiting[patient["id"]]
            for patient in patients
        )
        delay = gp.quicksum(
            patient_by_id[patient_id]["urgence"]
            * (day - patient_by_id[patient_id]["arrivee"])
            * x[patient_id, bed_id, day]
            for patient_id, bed_id, day in allowed
        )
        assignment_cost = gp.quicksum(
            pair_costs[patient_id, bed_id, day] * x[patient_id, bed_id, day]
            for patient_id, bed_id, day in allowed
        )

        objective_values = []
        for priority, objective, objective_name in (
            (3, occupancy, "non_admission_ponderee"),
            (2, delay, "attente_ponderee_urgence"),
            (1, assignment_cost, "cout_affectation"),
        ):
            model.setObjective(objective, GRB.MINIMIZE)
            model.optimize()
            if model.Status != GRB.OPTIMAL:
                break
            optimum = objective.getValue()
            objective_values.append(optimum)
            if priority > 1:
                model.addConstr(
                    objective <= optimum + 1e-6,
                    name=f"fixer_{objective_name}",
                )

        if model.Status != GRB.OPTIMAL:
            return {
                "statut": "infaisable",
                "objectif": None,
                "solution": {
                    "affectations": {},
                    "liste_attente": patient_ids,
                    "taux_occupation": {},
                    "cout_total": None,
                    "patients_hospitalises_service_jour": {},
                },
                "temps": perf_counter() - started_at,
            }

        assignments = {}
        admission_for_patient = {}
        for patient_id, bed_id, day in allowed:
            if x[patient_id, bed_id, day].X > 0.5:
                assignments[patient_id] = bed_id
                admission_for_patient[patient_id] = day

        waiting_list = [
            patient_id for patient_id in patient_ids if waiting[patient_id].X > 0.5
        ]
        occupancy_by_service_day = {}
        hospitalized_by_service_day = {}
        free_beds_by_service_day = {}
        occupancy_rates = {}
        for day in range(1, horizon + 1):
            services = {bed["service"] for bed in beds}
            for service in services:
                active_beds = [
                    bed
                    for bed in beds
                    if bed["service"] == service
                    and bed["disponible"]
                    and bed["id"] not in unavailable_beds
                    and day not in closure_days.get(bed["id"], set())
                    and (
                        bed["jours_disponibles"] is None
                        or day in bed["jours_disponibles"]
                    )
                ]
                occupied_count = sum(
                    int(
                        bed["occupe"]
                        or day in bed["jours_occupes"]
                        or any(
                            assigned_bed == bed["id"]
                            and admission_day <= day
                            < admission_day
                            + patient_by_id[patient_id]["sejour"]
                            + bed["nettoyage"]
                            for patient_id, assigned_bed in assignments.items()
                            for admission_day in [admission_for_patient[patient_id]]
                        )
                    )
                    for bed in active_beds
                )
                hospitalized_count = sum(
                    int(
                        bed["occupe"]
                        or day in bed["jours_occupes"]
                        or any(
                            assigned_bed == bed["id"]
                            and admission_day <= day
                            < admission_day
                            + patient_by_id[patient_id]["sejour"]
                            for patient_id, assigned_bed in assignments.items()
                            for admission_day in [admission_for_patient[patient_id]]
                        )
                    )
                    for bed in active_beds
                )
                key = f"{service}|{day}"
                occupancy_by_service_day[key] = occupied_count
                hospitalized_by_service_day[key] = hospitalized_count
                free_beds_by_service_day[key] = max(
                    0, len(active_beds) - occupied_count
                )
                occupancy_rates[key] = (
                    occupied_count / len(active_beds) if active_beds else 0.0
                )

        wait_days = {
            patient_id: admission_for_patient[patient_id]
            - patient_by_id[patient_id]["arrivee"]
            for patient_id in admission_for_patient
        }
        total_cost = float(assignment_cost.getValue())
        hospitalized_by_service = {
            service: hospitalized_by_service_day.get(
                f"{service}|{horizon}", 0
            )
            for service in {bed["service"] for bed in beds}
        }

        comparison = _hungarian_comparison(
            patients,
            beds,
            allowed,
            pair_costs,
            horizon,
        )
        return {
            "statut": "optimal",
            "objectif": total_cost,
            "solution": {
                "affectations": assignments,
                "dates_admission": admission_for_patient,
                "jours_attente": wait_days,
                "liste_attente": waiting_list,
                "taux_occupation": occupancy_rates,
                "occupation_par_service_jour": occupancy_by_service_day,
                "lits_libres_par_service_jour": free_beds_by_service_day,
                "patients_hospitalises_par_service": hospitalized_by_service,
                "patients_hospitalises_service_jour": hospitalized_by_service_day,
                "patients_affectes": len(assignments),
                "cout_total": total_cost,
                "valeurs_objectifs": {
                    "non_admission_ponderee": objective_values[0],
                    "attente_ponderee_urgence": objective_values[1],
                    "cout_affectation": objective_values[2],
                },
                "comparaison_scipy": comparison,
                "kpi": {
                    "attente_moyenne_jours": (
                        sum(wait_days.values()) / len(wait_days) if wait_days else 0.0
                    ),
                    "attente_max_jours": max(wait_days.values(), default=0),
                    "patients_non_affectes": len(waiting_list),
                },
            },
            "temps": perf_counter() - started_at,
        }


def _hungarian_comparison(
    patients: list,
    beds: list,
    allowed: list,
    costs: dict,
    horizon: int,
) -> dict | None:
    """Compare au solveur hongrois uniquement sur le cas statique d'un jour."""
    if not patients or horizon != 1 or any(
        patient["sejour"] != 1 or patient["arrivee"] != 1
        for patient in patients
    ):
        return None
    if any(day != 1 for _, _, day in allowed):
        return None

    from scipy.optimize import linear_sum_assignment

    patient_ids = [patient["id"] for patient in patients]
    bed_ids = [bed["id"] for bed in beds]
    maximum_cost = max(costs.values(), default=0.0)
    penalty_scale = (maximum_cost + 1) * (len(patient_ids) + len(bed_ids) + 1)
    waiting_penalties = {
        patient["id"]: patient["urgence"] * penalty_scale for patient in patients
    }
    forbidden_penalty = max(waiting_penalties.values(), default=0) * (
        len(patient_ids) + 1
    ) + penalty_scale
    cost_matrix = [
        [
            costs.get((patient_id, bed_id, 1), forbidden_penalty)
            for bed_id in bed_ids
        ]
        + [waiting_penalties[patient_id]] * len(patient_ids)
        for patient_id in patient_ids
    ]
    rows, columns = linear_sum_assignment(cost_matrix)
    assignments = {
        patient_ids[row]: bed_ids[column]
        for row, column in zip(rows, columns)
        if column < len(bed_ids)
        and (patient_ids[row], bed_ids[column], 1) in costs
    }
    return {
        "methode": "scipy.optimize.linear_sum_assignment",
        "affectations": assignments,
        "liste_attente": [
            patient_id for patient_id in patient_ids if patient_id not in assignments
        ],
        "objectif": float(
            sum(
                costs[patient_id, bed_id, 1]
                for patient_id, bed_id in assignments.items()
            )
        ),
    }
