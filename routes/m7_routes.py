"""Routes Flask — M7 : affectation dynamique des patients aux lits."""

import copy
import csv
import json
from io import StringIO
from json import JSONDecodeError

from flask import Blueprint, Response, render_template, request

from modules.m7_lits import solve

bp = Blueprint("m7", __name__, url_prefix="/m7")

SCENARIO_PRESETS = {
    "normal": {
        "key": "normal",
        "title": "1. Journée normale",
        "badge": "Routine",
        "description": "3 patients, 3 lits compatibles en Cardiologie et Pneumologie sur 5 jours.",
        "horizon": 5,
        "non_mixite_chambres": False,
        "fermetures_lits": {},
        "data": {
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
                    "occupied": False,
                    "unavailable_days": "",
                    "cleaning_days": 0,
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
                    "occupied": False,
                    "unavailable_days": "",
                    "cleaning_days": 0,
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
                    "occupied": False,
                    "unavailable_days": "",
                    "cleaning_days": 0,
                    "assignment_cost": 7,
                },
            ],
            "capacite_chambres": {"R001": 1, "R002": 1, "R003": 1},
            "capacite_soins": {
                "cardiologie": {"1": 8, "2": 8, "3": 8, "4": 8, "5": 8},
                "pneumologie": {"1": 6, "2": 6, "3": 6, "4": 6, "5": 6},
            },
            "capacite_equipements": {},
        },
    },
    "saturation": {
        "key": "saturation",
        "title": "2. Afflux d'urgences (Plan Blanc)",
        "badge": "Crise / Saturation",
        "description": "5 patients en Cardiologie (dont 3 urgences vitales) pour seulement 2 lits : arbitrage automatique par gravité.",
        "horizon": 5,
        "non_mixite_chambres": False,
        "fermetures_lits": {},
        "data": {
            "patients": [
                {
                    "id": "URG-01",
                    "service": "cardiologie",
                    "urgency": 10,
                    "gender": "M",
                    "isolation_required": False,
                    "stay_duration": 2,
                    "arrival_day": 1,
                    "max_wait": 0,
                    "care_level": 3,
                    "daily_care_hours": 4,
                    "required_equipment": ["monitor", "respirator"],
                },
                {
                    "id": "URG-02",
                    "service": "cardiologie",
                    "urgency": 9,
                    "gender": "F",
                    "isolation_required": False,
                    "stay_duration": 2,
                    "arrival_day": 1,
                    "max_wait": 1,
                    "care_level": 2,
                    "daily_care_hours": 3,
                    "required_equipment": ["monitor"],
                },
                {
                    "id": "URG-03",
                    "service": "cardiologie",
                    "urgency": 8,
                    "gender": "M",
                    "isolation_required": False,
                    "stay_duration": 2,
                    "arrival_day": 2,
                    "max_wait": 1,
                    "care_level": 2,
                    "daily_care_hours": 3,
                    "required_equipment": ["monitor"],
                },
                {
                    "id": "PROG-04",
                    "service": "cardiologie",
                    "urgency": 2,
                    "gender": "F",
                    "isolation_required": False,
                    "stay_duration": 2,
                    "arrival_day": 1,
                    "max_wait": 3,
                    "care_level": 1,
                    "daily_care_hours": 1,
                    "required_equipment": [],
                },
                {
                    "id": "PROG-05",
                    "service": "cardiologie",
                    "urgency": 1,
                    "gender": "M",
                    "isolation_required": False,
                    "stay_duration": 3,
                    "arrival_day": 1,
                    "max_wait": 1,
                    "care_level": 2,
                    "daily_care_hours": 2,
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
                    "equipment": ["monitor", "respirator"],
                    "care_level": 3,
                    "available": True,
                    "occupied": False,
                    "unavailable_days": "",
                    "cleaning_days": 0,
                    "assignment_cost": 12,
                },
                {
                    "id": "L002",
                    "hospital_id": "H001",
                    "service": "cardiologie",
                    "room_id": "R002",
                    "isolation": False,
                    "equipment": ["monitor"],
                    "care_level": 2,
                    "available": True,
                    "occupied": False,
                    "unavailable_days": "",
                    "cleaning_days": 0,
                    "assignment_cost": 8,
                },
            ],
            "capacite_chambres": {"R001": 1, "R002": 1},
            "capacite_soins": {
                "cardiologie": {"1": 10, "2": 10, "3": 10, "4": 10, "5": 10},
            },
            "capacite_equipements": {
                "respirator": {"1": 1, "2": 1, "3": 1, "4": 1, "5": 1},
            },
        },
    },
    "isolement": {
        "key": "isolement",
        "title": "3. Isolement & Maintenance de lit",
        "badge": "Infectiologie",
        "description": "Chambre double privatisée par un patient contagieux + lit L-INF3 fermé pour maintenance les jours 1 et 2.",
        "horizon": 5,
        "non_mixite_chambres": True,
        "fermetures_lits": {"L-INF3": [1, 2]},
        "data": {
            "patients": [
                {
                    "id": "ISO-01",
                    "service": "infectiologie",
                    "urgency": 9,
                    "gender": "F",
                    "isolation_required": True,
                    "stay_duration": 2,
                    "arrival_day": 1,
                    "max_wait": 0,
                    "care_level": 3,
                    "daily_care_hours": 4,
                    "required_equipment": ["monitor"],
                },
                {
                    "id": "PAT-02",
                    "service": "infectiologie",
                    "urgency": 5,
                    "gender": "F",
                    "isolation_required": False,
                    "stay_duration": 2,
                    "arrival_day": 1,
                    "max_wait": 2,
                    "care_level": 2,
                    "daily_care_hours": 2,
                    "required_equipment": [],
                },
                {
                    "id": "PAT-03",
                    "service": "infectiologie",
                    "urgency": 4,
                    "gender": "F",
                    "isolation_required": False,
                    "stay_duration": 2,
                    "arrival_day": 2,
                    "max_wait": 2,
                    "care_level": 2,
                    "daily_care_hours": 2,
                    "required_equipment": [],
                },
            ],
            "lits": [
                {
                    "id": "L-INF1",
                    "hospital_id": "H001",
                    "service": "infectiologie",
                    "room_id": "CH-DOUBLE-1",
                    "isolation": True,
                    "equipment": ["monitor"],
                    "care_level": 3,
                    "available": True,
                    "occupied": False,
                    "unavailable_days": "",
                    "cleaning_days": 1,
                    "assignment_cost": 10,
                },
                {
                    "id": "L-INF2",
                    "hospital_id": "H001",
                    "service": "infectiologie",
                    "room_id": "CH-DOUBLE-1",
                    "isolation": False,
                    "equipment": ["monitor"],
                    "care_level": 2,
                    "available": True,
                    "occupied": False,
                    "unavailable_days": "",
                    "cleaning_days": 0,
                    "assignment_cost": 8,
                },
                {
                    "id": "L-INF3",
                    "hospital_id": "H001",
                    "service": "infectiologie",
                    "room_id": "CH-ISO-2",
                    "isolation": True,
                    "equipment": ["monitor"],
                    "care_level": 3,
                    "available": True,
                    "occupied": False,
                    "unavailable_days": "1,2",
                    "cleaning_days": 0,
                    "assignment_cost": 12,
                },
            ],
            "capacite_chambres": {"CH-DOUBLE-1": 2, "CH-ISO-2": 1},
            "capacite_soins": {
                "infectiologie": {"1": 10, "2": 10, "3": 10, "4": 10, "5": 10},
            },
            "capacite_equipements": {},
        },
    },
    "penurie": {
        "key": "penurie",
        "title": "4. Pénurie personnel (M6) & respirateurs",
        "badge": "Réanimation",
        "description": "3 lits libres en Réanimation, mais seulement 10h d'infirmiers/jour et 1 respirateur disponible aux jours 1-2.",
        "horizon": 4,
        "non_mixite_chambres": False,
        "fermetures_lits": {},
        "data": {
            "patients": [
                {
                    "id": "REA-01",
                    "service": "reanimation",
                    "urgency": 9,
                    "gender": "M",
                    "isolation_required": False,
                    "stay_duration": 2,
                    "arrival_day": 1,
                    "max_wait": 1,
                    "care_level": 3,
                    "daily_care_hours": 6,
                    "required_equipment": ["respirator", "monitor"],
                },
                {
                    "id": "REA-02",
                    "service": "reanimation",
                    "urgency": 7,
                    "gender": "F",
                    "isolation_required": False,
                    "stay_duration": 2,
                    "arrival_day": 1,
                    "max_wait": 2,
                    "care_level": 3,
                    "daily_care_hours": 5,
                    "required_equipment": ["respirator", "monitor"],
                },
                {
                    "id": "REA-03",
                    "service": "reanimation",
                    "urgency": 6,
                    "gender": "M",
                    "isolation_required": False,
                    "stay_duration": 2,
                    "arrival_day": 1,
                    "max_wait": 2,
                    "care_level": 2,
                    "daily_care_hours": 4,
                    "required_equipment": ["monitor"],
                },
            ],
            "lits": [
                {
                    "id": "L-REA1",
                    "hospital_id": "H001",
                    "service": "reanimation",
                    "room_id": "R-REA1",
                    "isolation": True,
                    "equipment": ["respirator", "monitor"],
                    "care_level": 3,
                    "available": True,
                    "occupied": False,
                    "unavailable_days": "",
                    "cleaning_days": 0,
                    "assignment_cost": 20,
                },
                {
                    "id": "L-REA2",
                    "hospital_id": "H001",
                    "service": "reanimation",
                    "room_id": "R-REA2",
                    "isolation": True,
                    "equipment": ["respirator", "monitor"],
                    "care_level": 3,
                    "available": True,
                    "occupied": False,
                    "unavailable_days": "",
                    "cleaning_days": 0,
                    "assignment_cost": 18,
                },
                {
                    "id": "L-REA3",
                    "hospital_id": "H001",
                    "service": "reanimation",
                    "room_id": "R-REA3",
                    "isolation": False,
                    "equipment": ["respirator", "monitor"],
                    "care_level": 3,
                    "available": True,
                    "occupied": False,
                    "unavailable_days": "",
                    "cleaning_days": 0,
                    "assignment_cost": 15,
                },
            ],
            "capacite_chambres": {"R-REA1": 1, "R-REA2": 1, "R-REA3": 1},
            "capacite_soins": {
                "reanimation": {"1": 10, "2": 10, "3": 14, "4": 14},
            },
            "capacite_equipements": {
                "respirator": {"1": 1, "2": 1, "3": 2, "4": 2},
            },
        },
    },
    "hongrois": {
        "key": "hongrois",
        "title": "5. Comparaison Méthode Hongroise (1 jour)",
        "badge": "Benchmark SciPy",
        "description": "Affectation statique sur 1 jour en Chirurgie permettant de comparer directement Gurobi (PLNE) et l'algorithme Hongrois (SciPy).",
        "horizon": 1,
        "non_mixite_chambres": False,
        "fermetures_lits": {},
        "data": {
            "patients": [
                {
                    "id": "CHIR-01",
                    "service": "chirurgie",
                    "urgency": 8,
                    "gender": "F",
                    "isolation_required": False,
                    "stay_duration": 1,
                    "arrival_day": 1,
                    "max_wait": 0,
                    "care_level": 2,
                    "daily_care_hours": 3,
                    "required_equipment": ["monitor"],
                },
                {
                    "id": "CHIR-02",
                    "service": "chirurgie",
                    "urgency": 6,
                    "gender": "M",
                    "isolation_required": False,
                    "stay_duration": 1,
                    "arrival_day": 1,
                    "max_wait": 0,
                    "care_level": 1,
                    "daily_care_hours": 2,
                    "required_equipment": [],
                },
                {
                    "id": "CHIR-03",
                    "service": "chirurgie",
                    "urgency": 3,
                    "gender": "F",
                    "isolation_required": False,
                    "stay_duration": 1,
                    "arrival_day": 1,
                    "max_wait": 0,
                    "care_level": 1,
                    "daily_care_hours": 2,
                    "required_equipment": [],
                },
            ],
            "lits": [
                {
                    "id": "L-CH1",
                    "hospital_id": "H001",
                    "service": "chirurgie",
                    "room_id": "R-CH1",
                    "isolation": False,
                    "equipment": ["monitor"],
                    "care_level": 2,
                    "available": True,
                    "occupied": False,
                    "unavailable_days": "",
                    "cleaning_days": 0,
                    "assignment_cost": 12,
                },
                {
                    "id": "L-CH2",
                    "hospital_id": "H001",
                    "service": "chirurgie",
                    "room_id": "R-CH2",
                    "isolation": False,
                    "equipment": [],
                    "care_level": 2,
                    "available": True,
                    "occupied": False,
                    "unavailable_days": "",
                    "cleaning_days": 0,
                    "assignment_cost": 5,
                },
            ],
            "capacite_chambres": {"R-CH1": 1, "R-CH2": 1},
            "capacite_soins": {},
            "capacite_equipements": {},
        },
    },
}

EXAMPLE_DATA = SCENARIO_PRESETS["normal"]["data"]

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
    normalized = str(value or "").strip().lower()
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
        label = "Patients" if prefix == "patient" else "Lits"
        raise ValueError(f"Ajoutez au moins une ligne dans le tableau « {label} ».")
    return rows


def _simple_form_data() -> tuple[dict, dict, list, list]:
    """Construit les données depuis les tableaux Patients et Lits."""
    raw_patients = _read_simple_rows("patient", PATIENT_COLUMNS)
    raw_beds = _read_simple_rows("bed", BED_COLUMNS)
    cleaning_list = request.form.getlist("bed_cleaning_days")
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
    for idx, row in enumerate(raw_beds):
        if not row["id"] or not row["service"]:
            raise ValueError("Chaque lit doit avoir un identifiant et un service.")
        clean_val = (
            int(cleaning_list[idx].strip() or 0)
            if idx < len(cleaning_list) and cleaning_list[idx].strip()
            else 0
        )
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
                "cleaning_days": clean_val,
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
    non_mixite = _parse_bool(
        request.form.get("non_mixite_chambres", "false"),
        "non-mixité des chambres",
    )
    params = {
        "horizon_jours": int(request.form.get("horizon_jours", "7")),
        "fermetures_lits": closures,
        "non_mixite_chambres": non_mixite,
    }
    return data, params, patients, beds


def _recover_form_state_on_error() -> tuple[list, list, str, str, str, str, bool]:
    """Récupère les lignes déjà saisies par l'utilisateur pour ne jamais perdre son travail en cas d'erreur."""
    p_cols = {c: request.form.getlist(f"patient_{c}") for c in PATIENT_COLUMNS}
    b_cols = {c: request.form.getlist(f"bed_{c}") for c in BED_COLUMNS}
    clean_cols = request.form.getlist("bed_cleaning_days")

    recovered_patients = []
    if p_cols["id"]:
        for row in zip(*(p_cols[c] for c in PATIENT_COLUMNS)):
            if not any(v.strip() for v in row):
                continue
            item = dict(zip(PATIENT_COLUMNS, row))
            recovered_patients.append(
                {
                    "id": item["id"],
                    "service": item["service"],
                    "urgency": item["urgency"] or 1,
                    "gender": item["gender"] or "mixte",
                    "isolation_required": item["isolation"].lower() in {"true", "1", "oui"},
                    "stay_duration": item["stay"] or 1,
                    "arrival_day": item["arrival"] or 1,
                    "max_wait": item["wait"] or 0,
                    "care_level": item["care_level"] or 0,
                    "daily_care_hours": item["care_hours"] or 0,
                    "required_equipment": [x.strip() for x in item["equipment"].split(",") if x.strip()],
                }
            )

    recovered_beds = []
    if b_cols["id"]:
        for idx, row in enumerate(zip(*(b_cols[c] for c in BED_COLUMNS))):
            if not any(v.strip() for v in row):
                continue
            item = dict(zip(BED_COLUMNS, row))
            clean_val = clean_cols[idx] if idx < len(clean_cols) else "0"
            recovered_beds.append(
                {
                    "id": item["id"],
                    "hospital_id": item["hospital_id"],
                    "service": item["service"],
                    "room_id": item["room_id"],
                    "isolation": item["isolation"].lower() in {"true", "1", "oui"},
                    "equipment": [x.strip() for x in item["equipment"].split(",") if x.strip()],
                    "care_level": item["care_level"] or 0,
                    "available": item["available"].lower() not in {"false", "0", "non"},
                    "occupied": item["occupied"].lower() in {"true", "1", "oui"},
                    "unavailable_days": item["unavailable_days"],
                    "cleaning_days": clean_val or 0,
                    "assignment_cost": item["cost"] or 0,
                }
            )

    if not recovered_patients:
        recovered_patients = copy.deepcopy(EXAMPLE_DATA["patients"])
    if not recovered_beds:
        recovered_beds = copy.deepcopy(EXAMPLE_DATA["lits"])

    cap_chambres = request.form.get("capacite_chambres") or json.dumps(EXAMPLE_DATA["capacite_chambres"], ensure_ascii=False)
    cap_soins = request.form.get("capacite_soins") or json.dumps(EXAMPLE_DATA["capacite_soins"], ensure_ascii=False, indent=2)
    cap_eq = request.form.get("capacite_equipements") or json.dumps(EXAMPLE_DATA.get("capacite_equipements", {}), ensure_ascii=False, indent=2)
    fermetures = request.form.get("fermetures_lits", "")
    non_mixite = request.form.get("non_mixite_chambres", "false").lower() in {"true", "1", "oui"}
    return recovered_patients, recovered_beds, cap_chambres, cap_soins, cap_eq, fermetures, non_mixite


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
    """Affiche les deux modes de saisie du module M7 avec scénarios pré-configurés."""
    if request.method == "POST" and request.form.get("action") != "edit":
        return resultats_m7()

    # Retour depuis la page de résultats avec conservation des données
    if request.method == "POST" and request.form.get("action") == "edit":
        payload_str = request.form.get("scenario_state_json", "")
        if payload_str:
            try:
                state = json.loads(payload_str)
                data = state.get("data", EXAMPLE_DATA)
                horizon = state.get("horizon", 5)
                fermetures_str = (
                    json.dumps(state.get("fermetures_lits", {}), ensure_ascii=False)
                    if state.get("fermetures_lits")
                    else ""
                )
                return render_template(
                    "m7_lits.html",
                    patients=data.get("patients", EXAMPLE_DATA["patients"]),
                    beds=data.get("lits", EXAMPLE_DATA["lits"]),
                    data_json=json.dumps(data, ensure_ascii=False, indent=2),
                    capacities_text=json.dumps(data.get("capacite_chambres", {}), ensure_ascii=False),
                    staff_text=json.dumps(data.get("capacite_soins", {}), ensure_ascii=False, indent=2),
                    equipment_text=json.dumps(
                        data.get("capacite_equipements", {}), ensure_ascii=False, indent=2
                    ),
                    horizon=horizon,
                    fermetures_text=fermetures_str,
                    non_mixite=state.get("non_mixite_chambres", False),
                    presets=SCENARIO_PRESETS,
                    presets_json=json.dumps(SCENARIO_PRESETS, ensure_ascii=False),
                    current_preset=state.get("preset", "custom"),
                    error=None,
                    active_tab="manual",
                )
            except (JSONDecodeError, TypeError):
                pass

    preset_key = request.args.get("scenario", "normal")
    if preset_key not in SCENARIO_PRESETS:
        preset_key = "normal"
    preset = SCENARIO_PRESETS[preset_key]
    data = preset["data"]
    fermetures_str = (
        json.dumps(preset["fermetures_lits"], ensure_ascii=False)
        if preset.get("fermetures_lits")
        else ""
    )

    return render_template(
        "m7_lits.html",
        patients=data["patients"],
        beds=data["lits"],
        data_json=json.dumps(data, ensure_ascii=False, indent=2),
        capacities_text=json.dumps(data.get("capacite_chambres", {}), ensure_ascii=False),
        staff_text=json.dumps(data.get("capacite_soins", {}), ensure_ascii=False, indent=2),
        equipment_text=json.dumps(
            data.get("capacite_equipements", {}), ensure_ascii=False, indent=2
        ),
        horizon=preset["horizon"],
        fermetures_text=fermetures_str,
        non_mixite=preset.get("non_mixite_chambres", False),
        presets=SCENARIO_PRESETS,
        presets_json=json.dumps(SCENARIO_PRESETS, ensure_ascii=False),
        current_preset=preset_key,
        error=None,
        active_tab="manual",
    )


@bp.route("/exemple.csv")
def telecharger_exemple_csv():
    """Fournit un fichier CSV modèle prêt à télécharger pour les utilisateurs."""
    csv_lines = [
        "type,id,service,urgency,gender,isolation_required,stay_duration,arrival_day,max_wait,care_level,daily_care_hours,required_equipment,hospital_id,room_id,isolation,equipment,available,occupied,cleaning_days,assignment_cost",
        "patient,P001,cardiologie,5,F,false,3,1,2,2,2,,,,,,,,,",
        "patient,P002,cardiologie,2,M,false,2,1,1,1,1,,,,,,,,,",
        "patient,P003,pneumologie,4,F,true,2,2,1,3,3,monitor,,,,,,,,",
        "lit,L001,cardiologie,,,,,,,,,,H001,R001,false,,2,true,false,0,10",
        "lit,L002,cardiologie,,,,,,,,,,H001,R002,false,,2,true,false,0,8",
        "lit,L003,pneumologie,,,,,,,,,,H002,R003,true,monitor,3,true,false,0,7",
    ]
    return Response(
        "\n".join(csv_lines) + "\n",
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=modele_m7_patients_lits.csv"},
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
                "capacite_equipements": data.get("capacite_equipements", {}),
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
                    "capacite_soins": params.get("capacite_soins", data.get("capacite_soins", {})),
                    "capacite_equipements": params.get("capacite_equipements", data.get("capacite_equipements", {})),
                    "non_mixite_chambres": params.get("non_mixite_chambres", False),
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
        (
            rec_patients,
            rec_beds,
            cap_chambres,
            cap_soins,
            cap_eq,
            fermetures_str,
            non_mixite,
        ) = _recover_form_state_on_error()
        error = f"Impossible de résoudre les données : {exc}"
        return render_template(
            "m7_lits.html",
            patients=rec_patients,
            beds=rec_beds,
            data_json=json.dumps(EXAMPLE_DATA, ensure_ascii=False, indent=2),
            capacities_text=cap_chambres,
            staff_text=cap_soins,
            equipment_text=cap_eq,
            horizon=request.form.get("horizon_jours", "5"),
            fermetures_text=fermetures_str,
            non_mixite=non_mixite,
            presets=SCENARIO_PRESETS,
            presets_json=json.dumps(SCENARIO_PRESETS, ensure_ascii=False),
            current_preset="custom",
            error=error,
            active_tab=mode,
        )

    scenario_state = {
        "data": data,
        "horizon": params["horizon_jours"],
        "fermetures_lits": params.get("fermetures_lits", {}),
        "non_mixite_chambres": params.get("non_mixite_chambres", False),
        "preset": request.form.get("active_preset", "custom"),
    }

    return render_template(
        "m7_resultats.html",
        result=result,
        mode=mode,
        horizon=params["horizon_jours"],
        nb_patients=len(data["patients"]),
        nb_lits=len(data["lits"]),
        scenario_state_json=json.dumps(scenario_state, ensure_ascii=False),
        result_json=json.dumps(result, ensure_ascii=False, indent=2),
    )
