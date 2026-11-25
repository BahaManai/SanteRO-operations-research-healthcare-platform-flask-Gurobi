"""Routes Flask — M7 : affectation dynamique des patients aux lits."""

import csv
import json
from io import StringIO
from json import JSONDecodeError

from flask import Blueprint, render_template, request

from modules.m7_lits import solve

bp = Blueprint("m7", __name__, url_prefix="/m7")

EXAMPLE_DATA = {
    "patients": [
        {
            "id": "P001",
            "service": "cardiologie",
            "urgency": 5,
            "gender": "F",
            "isolation_required": False,
            "stay_duration": 3,
            "arrival_day": 1,
            "max_wait": 2,
            "care_level": 2,
            "daily_care_hours": 2,
            "required_equipment": [],
        },
        {
            "id": "P002",
            "service": "cardiologie",
            "urgency": 2,
            "gender": "M",
            "isolation_required": False,
            "stay_duration": 2,
            "arrival_day": 1,
            "max_wait": 1,
            "care_level": 1,
            "daily_care_hours": 1,
            "required_equipment": [],
        },
        {
            "id": "P003",
            "service": "pneumologie",
            "urgency": 4,
            "gender": "F",
            "isolation_required": True,
            "stay_duration": 2,
            "arrival_day": 2,
            "max_wait": 1,
            "care_level": 3,
            "daily_care_hours": 3,
            "required_equipment": ["monitor"],
        },
    ],
    "lits": [
        {
            "id": "L001",
            "hospital_id": "H001",
            "service": "cardiologie",
            "room_id": "R001",
            "isolation": False,
            "equipment": [],
            "care_level": 2,
            "available": True,
            "assignment_cost": 10,
        },
        {
            "id": "L002",
            "hospital_id": "H001",
            "service": "cardiologie",
            "room_id": "R002",
            "isolation": False,
            "equipment": [],
            "care_level": 2,
            "available": True,
            "assignment_cost": 8,
        },
        {
            "id": "L003",
            "hospital_id": "H002",
            "service": "pneumologie",
            "room_id": "R003",
            "isolation": True,
            "equipment": ["monitor"],
            "care_level": 3,
            "available": True,
            "assignment_cost": 7,
        },
    ],
    "capacite_chambres": {"R001": 1, "R002": 1, "R003": 1},
    "capacite_soins": {
        "cardiologie": {"1": 8, "2": 8, "3": 8, "4": 8, "5": 8},
        "pneumologie": {"1": 6, "2": 6, "3": 6, "4": 6, "5": 6},
    },
}

PATIENT_COLUMNS = (
    "id",
    "service",
    "urgency",
    "gender",
    "isolation",
    "stay",
    "arrival",
    "wait",
    "care_level",
    "care_hours",
    "equipment",
)
BED_COLUMNS = (
    "id",
    "hospital_id",
    "service",
    "room_id",
    "isolation",
    "equipment",
    "care_level",
    "available",
    "occupied",
    "unavailable_days",
    "cost",
)


def _parse_bool(value: str, field: str) -> bool:
    """Convertit une valeur CSV ou formulaire en booléen."""
    normalized = value.strip().lower()
    if normalized in {"true", "1", "oui", "yes"}:
        return True
    if normalized in {"false", "0", "non", "no", ""}:
        return False
    raise ValueError(f"Valeur invalide pour « {field} » : indiquez oui ou non.")


def _parse_list(value, field: str) -> list:
    """Convertit une liste JSON ou une chaîne séparée par virgules."""
    if isinstance(value, list):
        return value
    if value in (None, ""):
        return []
    if not isinstance(value, str):
        raise ValueError(f"« {field} » doit être une liste.")
    if value.lstrip().startswith("["):
        parsed = json.loads(value)
        if not isinstance(parsed, list):
            raise ValueError(f"« {field} » doit être une liste JSON.")
        return parsed
    return [item.strip() for item in value.split(",") if item.strip()]


def _read_simple_rows(prefix: str, columns: tuple) -> list[dict]:
    """Lit les colonnes répétées des tableaux du formulaire manuel."""
    values = {column: request.form.getlist(f"{prefix}_{column}") for column in columns}
    lengths = {len(column_values) for column_values in values.values()}
    if len(lengths) > 1:
        raise ValueError("Le formulaire contient des lignes incomplètes.")
    rows = []
    for row in zip(*(values[column] for column in columns)):
        if not any(value.strip() for value in row):
            continue
        item = {column: value.strip() for column, value in zip(columns, row)}
        rows.append(item)
    if not rows:
        raise ValueError(f"Ajoutez au moins un élément dans le tableau « {prefix} ».")
    return rows


def _simple_form_data() -> tuple[dict, dict, list, list]:
    """Construit les données depuis les tableaux Patients et Lits."""
    raw_patients = _read_simple_rows("patient", PATIENT_COLUMNS)
    raw_beds = _read_simple_rows("bed", BED_COLUMNS)
    patients = []
    for row in raw_patients:
        if not row["id"] or not row["service"]:
            raise ValueError("Chaque patient doit avoir un identifiant et un service.")
        patients.append(
            {
                **row,
                "urgency": float(row["urgency"] or 1),
                "gender": row["gender"] or "mixte",
                "isolation_required": _parse_bool(row["isolation"], "isolement patient"),
                "stay_duration": int(row["stay"] or 1),
                "arrival_day": int(row["arrival"] or 1),
                "max_wait": int(row["wait"] or 0),
                "care_level": float(row["care_level"] or 0),
                "daily_care_hours": float(row["care_hours"] or 0),
                "required_equipment": _parse_list(
                    row["equipment"], "équipements requis"
                ),
            }
        )
    beds = []
    for row in raw_beds:
        if not row["id"] or not row["service"]:
            raise ValueError("Chaque lit doit avoir un identifiant et un service.")
        beds.append(
            {
                **row,
                "isolation": _parse_bool(row["isolation"], "isolement lit"),
                "equipment": _parse_list(row["equipment"], "équipements du lit"),
                "care_level": float(row["care_level"] or 0),
                "available": _parse_bool(row["available"], "disponibilité du lit"),
                "occupied": _parse_bool(row["occupied"], "occupation du lit"),
                "occupied_days": [],
                "assignment_cost": float(row["cost"] or 0),
                "cleaning_days": 0,
            }
        )

    data = {"patients": patients, "lits": beds}
    room_capacity_text = request.form.get("capacite_chambres", "").strip()
    care_capacity_text = request.form.get("capacite_soins", "").strip()
    equipment_capacity_text = request.form.get(
        "capacite_equipements", ""
    ).strip()
    if room_capacity_text:
        data["capacite_chambres"] = json.loads(room_capacity_text)
    if care_capacity_text:
        data["capacite_soins"] = json.loads(care_capacity_text)
    if equipment_capacity_text:
        data["capacite_equipements"] = json.loads(equipment_capacity_text)
    closures = _parse_closures(
        request.form.get("fermetures_lits", "")
    )
    for raw_bed in raw_beds:
        bed_id = raw_bed["id"]
        days = [
            int(day)
            for day in _parse_list(
                raw_bed["unavailable_days"], "jours indisponibles"
            )
        ]
        if days:
            closures.setdefault(bed_id, [])
            closures[bed_id] = sorted(set(closures[bed_id] + days))
    params = {
        "horizon_jours": int(request.form.get("horizon_jours", "7")),
        "fermetures_lits": closures,
    }
    return data, params, patients, beds


def _parse_closures(value: str) -> dict:
    """Lit les fermetures temporaires sous forme JSON {lit: [jours]}."""
    if not value.strip():
        return {}
    closures = json.loads(value)
    if not isinstance(closures, dict) or not all(
        isinstance(days, list) for days in closures.values()
    ):
        raise ValueError("Fermetures : utilisez un objet JSON de la forme {\"L001\": [2, 3]}.")
    return closures


def _csv_data(content: str) -> dict:
    """Lit le CSV combiné : type=patient ou type=lit, une ligne par entité."""
    try:
        dialect = csv.Sniffer().sniff(content[:2048], delimiters=",;")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(StringIO(content), dialect=dialect)
    if not reader.fieldnames or "type" not in reader.fieldnames:
        raise ValueError("Le CSV doit contenir une colonne « type » (patient ou lit).")
    patients, beds, costs = [], [], {}
    for line, row in enumerate(reader, start=2):
        row_type = (row.get("type") or "").strip().lower()
        item = {key: (value or "").strip() for key, value in row.items() if key != "type"}
        try:
            if row_type == "patient":
                item["id"] = item.get("id") or item.get("patient_id", "")
                item["service"] = item.get("service") or item.get("service_requis", "")
                item["urgency"] = item.get("urgency", item.get("urgence", "1")) or "1"
                item["gender"] = item.get("gender", item.get("sexe", "mixte")) or "mixte"
                item["isolation_required"] = _parse_bool(
                    item.get("isolation_required", item.get("isolement", "")),
                    "isolement patient",
                )
                item["stay_duration"] = int(
                    item.get("stay_duration", item.get("duree_sejour", "1")) or 1
                )
                item["arrival_day"] = int(
                    item.get("arrival_day", item.get("jour_arrivee", "1")) or 1
                )
                item["max_wait"] = int(item.get("max_wait", "0") or 0)
                item["care_level"] = float(
                    item.get("care_level", item.get("niveau_soins", "0")) or 0
                )
                item["daily_care_hours"] = float(
                    item.get("daily_care_hours", "0") or 0
                )
                item["required_equipment"] = _parse_list(
                    item.get("required_equipment", ""), "équipements requis"
                )
                cost_text = item.get("couts_affectation", "").strip()
                if cost_text:
                    patient_costs = json.loads(cost_text)
                    if not isinstance(patient_costs, dict):
                        raise ValueError("couts_affectation doit être un objet JSON.")
                    costs[item["id"]] = patient_costs
                patients.append(item)
            elif row_type == "lit":
                item["id"] = item.get("id") or item.get("bed_id", "")
                item["service"] = item.get("service", "")
                item["isolation"] = _parse_bool(
                    item.get("isolation", item.get("isolement", "")), "isolement lit"
                )
                item["equipment"] = _parse_list(
                    item.get("equipment", ""), "équipements du lit"
                )
                item["available"] = _parse_bool(
                    item.get("available", "true"), "disponibilité du lit"
                )
                item["occupied"] = _parse_bool(
                    item.get("occupied", "false"), "occupation du lit"
                )
                item["care_level"] = float(item.get("care_level", "0") or 0)
                item["assignment_cost"] = float(
                    item.get("assignment_cost", "0") or 0
                )
                item["occupied_days"] = _parse_list(
                    item.get("occupied_days", ""), "jours occupés"
                )
                item["available_days"] = _parse_list(
                    item.get("available_days", ""), "jours disponibles"
                ) or None
                item["cleaning_days"] = int(item.get("cleaning_days", "0") or 0)
                beds.append(item)
            else:
                raise ValueError("le type doit être « patient » ou « lit ».")
        except (ValueError, JSONDecodeError) as exc:
            raise ValueError(f"Erreur à la ligne {line} du CSV : {exc}") from exc
    if not patients or not beds:
        raise ValueError("Le CSV doit contenir au moins un patient et un lit.")
    return {
        "patients": patients,
        "lits": beds,
        "couts_affectation": costs,
    }


def _validate_json_data(data) -> dict:
    """Vérifie la structure de base d'un fichier JSON importé."""
    if not isinstance(data, dict):
        raise ValueError("Le fichier JSON doit contenir un objet.")
    if "lits" not in data and "beds" in data:
        data["lits"] = data["beds"]
    if not isinstance(data.get("patients"), list) or not isinstance(data.get("lits"), list):
        raise ValueError("Le JSON doit contenir les listes « patients » et « lits ».")
    if not data["patients"] or not data["lits"]:
        raise ValueError("Le JSON doit contenir au moins un patient et un lit.")
    return data


@bp.route("/", methods=["GET", "POST"])
def page_m7():
    """Affiche les deux modes de saisie du module M7."""
    if request.method == "POST":
        return resultats_m7()

    data = EXAMPLE_DATA
    return render_template(
        "m7_lits.html",
        patients=data["patients"],
        beds=data["lits"],
        data_json=json.dumps(data, ensure_ascii=False, indent=2),
        capacities_text=json.dumps(data["capacite_chambres"], ensure_ascii=False),
        staff_text=json.dumps(data["capacite_soins"], ensure_ascii=False, indent=2),
        equipment_text=json.dumps(
            data.get("capacite_equipements", {}), ensure_ascii=False, indent=2
        ),
        horizon=5,
        error=None,
        active_tab="manual",
    )


@bp.route("/resultats", methods=["GET", "POST"])
def resultats_m7():
    """Traite une saisie et affiche la solution sur une page dédiée."""
    if request.method == "GET":
        from flask import redirect, url_for

        return redirect(url_for("m7.page_m7"))

    mode = request.form.get("mode", "manual")
    try:
        if mode == "manual":
            data, params, _, _ = _simple_form_data()
        elif mode == "upload":
            upload = request.files.get("data_file")
            if upload is None or not upload.filename:
                raise ValueError("Sélectionnez un fichier CSV ou JSON.")
            content = upload.read().decode("utf-8-sig")
            extension = upload.filename.rsplit(".", 1)[-1].lower()
            if extension == "json":
                data = _validate_json_data(json.loads(content))
            elif extension == "csv":
                data = _csv_data(content)
            else:
                raise ValueError("Formats acceptés : CSV ou JSON.")
            params = {
                "horizon_jours": int(request.form.get("horizon_jours", "7")),
                "fermetures_lits": _parse_closures(
                    request.form.get("fermetures_lits", "")
                ),
                "capacite_soins": data.get("capacite_soins", {}),
            }
        else:
            raise ValueError("Méthode d'entrée inconnue.")

        result = solve(data, params)
        if params.get("fermetures_lits") and result["statut"] == "optimal":
            reference = solve(
                data,
                {
                    "horizon_jours": params["horizon_jours"],
                    "fermetures_lits": {},
                    "capacite_soins": params.get("capacite_soins", {}),
                },
            )
            if reference["statut"] == "optimal":
                result["comparaison_scenario"] = {
                    "patients_admis_avant": reference["solution"]["patients_affectes"],
                    "patients_admis_apres": result["solution"]["patients_affectes"],
                    "attente_avant": len(reference["solution"]["liste_attente"]),
                    "attente_apres": len(result["solution"]["liste_attente"]),
                    "cout_avant": reference["objectif"],
                    "cout_apres": result["objectif"],
                }
    except (JSONDecodeError, UnicodeDecodeError, csv.Error, ValueError, TypeError, KeyError) as exc:
        data = EXAMPLE_DATA
        result = None
        error = f"Impossible de résoudre les données : {exc}"
        return render_template(
            "m7_lits.html",
            patients=data["patients"],
            beds=data["lits"],
            data_json=json.dumps(data, ensure_ascii=False, indent=2),
            capacities_text=json.dumps(data["capacite_chambres"], ensure_ascii=False),
            staff_text=json.dumps(data["capacite_soins"], ensure_ascii=False, indent=2),
            equipment_text=json.dumps(
                data.get("capacite_equipements", {}), ensure_ascii=False, indent=2
            ),
            horizon=request.form.get("horizon_jours", "5"),
            error=error,
            active_tab=mode,
        )

    return render_template(
        "m7_resultats.html",
        result=result,
        mode=mode,
        nb_patients=len(data["patients"]),
        nb_lits=len(data["lits"]),
    )
