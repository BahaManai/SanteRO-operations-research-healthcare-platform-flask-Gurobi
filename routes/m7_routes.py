"""Routes Flask — M7 : affectation dynamique des patients aux lits & Plan Hospitalier Temps Réel."""

import copy
import csv
import json
from datetime import datetime
from io import StringIO
from json import JSONDecodeError
from pathlib import Path

from flask import Blueprint, Response, jsonify, render_template, request

from modules.m7_lits import solve

bp = Blueprint("m7", __name__, url_prefix="/m7")

# Fichier de sauvegarde persistant ("Saved Data") de l'état réel de l'hôpital pour M7
SAVED_HOSPITAL_PATH = Path(__file__).resolve().parent.parent / "modules" / "m7_hopital_saved.json"

DEFAULT_SAVED_HOSPITAL = {
    "nom_etablissement": "Centre Hospitalier Régional",
    "derniere_mise_a_jour": "2026-11-29 13:00",
    "blocs": [
        {
            "id": "BLOC-A",
            "nom": "Bloc A — Pôle Coeur & Poumons",
            "couleur": "#0284c7",
            "services": ["cardiologie", "pneumologie"],
            "description": "Unité de soins continus cardiologiques et pneumologie avec chambres d'isolement.",
        },
        {
            "id": "BLOC-B",
            "nom": "Bloc B — Soins Critiques & Urgences",
            "couleur": "#dc2626",
            "services": ["reanimation", "urgences"],
            "description": "Réanimation polyvalente et déchocage d'urgence vitale (respirateurs & moniteurs).",
        },
        {
            "id": "BLOC-C",
            "nom": "Bloc C — Chirurgie & Maladies Infectieuses",
            "couleur": "#7c3aed",
            "services": ["chirurgie", "infectiologie"],
            "description": "Hospitalisation post-opératoire et secteur confiné à pression négative.",
        },
        {
            "id": "BLOC-D",
            "nom": "Bloc D — Pédiatrie & Soins Spécialisés",
            "couleur": "#0d9488",
            "services": ["pediatrie"],
            "description": "Unité pédiatrique dédiée avec surveillance continue et chambre mère-enfant.",
        },
    ],
    "lits": [
        # BLOC A — Cardiologie (4 lits : 1 chambre double R-A101, 2 chambres simples R-A102, R-A103)
        {
            "id": "L-CAR-01",
            "hospital_id": "CHR-Nord",
            "bloc": "Bloc A — Pôle Coeur & Poumons",
            "service": "cardiologie",
            "room_id": "CH-A101",
            "isolation": False,
            "equipment": ["monitor"],
            "care_level": 2,
            "available": True,
            "occupied": True,
            "occupant_name": "Mme Martin (J-1)",
            "occupied_gender": "F",
            "occupied_isolation": False,
            "unavailable_days": "",
            "cleaning_days": 0,
            "assignment_cost": 8,
        },
        {
            "id": "L-CAR-02",
            "hospital_id": "CHR-Nord",
            "bloc": "Bloc A — Pôle Coeur & Poumons",
            "service": "cardiologie",
            "room_id": "CH-A101",
            "isolation": False,
            "equipment": ["monitor"],
            "care_level": 2,
            "available": True,
            "occupied": False,
            "occupant_name": "",
            "occupied_gender": "",
            "occupied_isolation": False,
            "unavailable_days": "",
            "cleaning_days": 0,
            "assignment_cost": 8,
        },
        {
            "id": "L-CAR-03",
            "hospital_id": "CHR-Nord",
            "bloc": "Bloc A — Pôle Coeur & Poumons",
            "service": "cardiologie",
            "room_id": "CH-A102",
            "isolation": True,
            "equipment": ["monitor", "oxygen"],
            "care_level": 3,
            "available": True,
            "occupied": False,
            "occupant_name": "",
            "occupied_gender": "",
            "occupied_isolation": False,
            "unavailable_days": "",
            "cleaning_days": 1,
            "assignment_cost": 10,
        },
        {
            "id": "L-CAR-04",
            "hospital_id": "CHR-Nord",
            "bloc": "Bloc A — Pôle Coeur & Poumons",
            "service": "cardiologie",
            "room_id": "CH-A103",
            "isolation": False,
            "equipment": ["monitor"],
            "care_level": 2,
            "available": False,
            "occupied": False,
            "occupant_name": "Maintenance capteur",
            "occupied_gender": "",
            "occupied_isolation": False,
            "unavailable_days": "1,2",
            "cleaning_days": 0,
            "assignment_cost": 9,
        },
        # BLOC A — Pneumologie (3 lits)
        {
            "id": "L-PNE-01",
            "hospital_id": "CHR-Nord",
            "bloc": "Bloc A — Pôle Coeur & Poumons",
            "service": "pneumologie",
            "room_id": "CH-A201",
            "isolation": True,
            "equipment": ["monitor", "oxygen", "respirator"],
            "care_level": 3,
            "available": True,
            "occupied": False,
            "occupant_name": "",
            "occupied_gender": "",
            "occupied_isolation": False,
            "unavailable_days": "",
            "cleaning_days": 1,
            "assignment_cost": 9,
        },
        {
            "id": "L-PNE-02",
            "hospital_id": "CHR-Nord",
            "bloc": "Bloc A — Pôle Coeur & Poumons",
            "service": "pneumologie",
            "room_id": "CH-A202",
            "isolation": False,
            "equipment": ["oxygen"],
            "care_level": 2,
            "available": True,
            "occupied": True,
            "occupant_name": "M. Bernard",
            "occupied_gender": "M",
            "occupied_isolation": False,
            "unavailable_days": "",
            "cleaning_days": 0,
            "assignment_cost": 7,
        },
        {
            "id": "L-PNE-03",
            "hospital_id": "CHR-Nord",
            "bloc": "Bloc A — Pôle Coeur & Poumons",
            "service": "pneumologie",
            "room_id": "CH-A203",
            "isolation": True,
            "equipment": ["monitor", "oxygen"],
            "care_level": 2,
            "available": True,
            "occupied": False,
            "occupant_name": "",
            "occupied_gender": "",
            "occupied_isolation": False,
            "unavailable_days": "",
            "cleaning_days": 0,
            "assignment_cost": 8,
        },
        # BLOC B — Réanimation & Urgences (5 lits)
        {
            "id": "L-REA-01",
            "hospital_id": "CHR-Nord",
            "bloc": "Bloc B — Soins Critiques & Urgences",
            "service": "reanimation",
            "room_id": "BOX-R1",
            "isolation": True,
            "equipment": ["monitor", "respirator", "oxygen"],
            "care_level": 3,
            "available": True,
            "occupied": True,
            "occupant_name": "Patient Intubé #1",
            "occupied_gender": "M",
            "occupied_isolation": False,
            "unavailable_days": "",
            "cleaning_days": 1,
            "assignment_cost": 18,
        },
        {
            "id": "L-REA-02",
            "hospital_id": "CHR-Nord",
            "bloc": "Bloc B — Soins Critiques & Urgences",
            "service": "reanimation",
            "room_id": "BOX-R2",
            "isolation": True,
            "equipment": ["monitor", "respirator", "oxygen"],
            "care_level": 3,
            "available": True,
            "occupied": False,
            "occupant_name": "",
            "occupied_gender": "",
            "occupied_isolation": False,
            "unavailable_days": "",
            "cleaning_days": 1,
            "assignment_cost": 16,
        },
        {
            "id": "L-REA-03",
            "hospital_id": "CHR-Nord",
            "bloc": "Bloc B — Soins Critiques & Urgences",
            "service": "reanimation",
            "room_id": "BOX-R3",
            "isolation": False,
            "equipment": ["monitor", "respirator", "oxygen"],
            "care_level": 3,
            "available": True,
            "occupied": False,
            "occupant_name": "",
            "occupied_gender": "",
            "occupied_isolation": False,
            "unavailable_days": "",
            "cleaning_days": 1,
            "assignment_cost": 15,
        },
        {
            "id": "L-URG-01",
            "hospital_id": "CHR-Nord",
            "bloc": "Bloc B — Soins Critiques & Urgences",
            "service": "urgences",
            "room_id": "UHCD-01",
            "isolation": False,
            "equipment": ["monitor", "oxygen"],
            "care_level": 2,
            "available": True,
            "occupied": False,
            "occupant_name": "",
            "occupied_gender": "",
            "occupied_isolation": False,
            "unavailable_days": "",
            "cleaning_days": 0,
            "assignment_cost": 6,
        },
        {
            "id": "L-URG-02",
            "hospital_id": "CHR-Nord",
            "bloc": "Bloc B — Soins Critiques & Urgences",
            "service": "urgences",
            "room_id": "UHCD-02",
            "isolation": True,
            "equipment": ["monitor", "oxygen"],
            "care_level": 3,
            "available": True,
            "occupied": False,
            "occupant_name": "",
            "occupied_gender": "",
            "occupied_isolation": False,
            "unavailable_days": "",
            "cleaning_days": 0,
            "assignment_cost": 7,
        },
        # BLOC C — Chirurgie & Infectiologie (4 lits)
        {
            "id": "L-CHI-01",
            "hospital_id": "CHR-Nord",
            "bloc": "Bloc C — Chirurgie & Maladies Infectieuses",
            "service": "chirurgie",
            "room_id": "CH-C301",
            "isolation": False,
            "equipment": ["monitor", "oxygen"],
            "care_level": 2,
            "available": True,
            "occupied": False,
            "occupant_name": "",
            "occupied_gender": "",
            "occupied_isolation": False,
            "unavailable_days": "",
            "cleaning_days": 0,
            "assignment_cost": 8,
        },
        {
            "id": "L-CHI-02",
            "hospital_id": "CHR-Nord",
            "bloc": "Bloc C — Chirurgie & Maladies Infectieuses",
            "service": "chirurgie",
            "room_id": "CH-C301",
            "isolation": False,
            "equipment": ["oxygen"],
            "care_level": 2,
            "available": True,
            "occupied": True,
            "occupant_name": "M. Dubois (Post-Op)",
            "occupied_gender": "M",
            "occupied_isolation": False,
            "unavailable_days": "",
            "cleaning_days": 0,
            "assignment_cost": 7,
        },
        {
            "id": "L-INF-01",
            "hospital_id": "CHR-Nord",
            "bloc": "Bloc C — Chirurgie & Maladies Infectieuses",
            "service": "infectiologie",
            "room_id": "ISO-C401",
            "isolation": True,
            "equipment": ["monitor", "oxygen"],
            "care_level": 3,
            "available": True,
            "occupied": True,
            "occupant_name": "Mme Petit (Isolement)",
            "occupied_gender": "F",
            "occupied_isolation": True,
            "unavailable_days": "",
            "cleaning_days": 1,
            "assignment_cost": 11,
        },
        {
            "id": "L-INF-02",
            "hospital_id": "CHR-Nord",
            "bloc": "Bloc C — Chirurgie & Maladies Infectieuses",
            "service": "infectiologie",
            "room_id": "ISO-C402",
            "isolation": True,
            "equipment": ["monitor", "oxygen", "respirator"],
            "care_level": 3,
            "available": True,
            "occupied": False,
            "occupant_name": "",
            "occupied_gender": "",
            "occupied_isolation": False,
            "unavailable_days": "",
            "cleaning_days": 1,
            "assignment_cost": 12,
        },
        # BLOC D — Pédiatrie (3 lits)
        {
            "id": "L-PED-01",
            "hospital_id": "CHR-Nord",
            "bloc": "Bloc D — Pédiatrie & Soins Spécialisés",
            "service": "pediatrie",
            "room_id": "PED-D101",
            "isolation": True,
            "equipment": ["monitor", "oxygen"],
            "care_level": 2,
            "available": True,
            "occupied": True,
            "occupant_name": "Enfant Léo M.",
            "occupied_gender": "M",
            "occupied_isolation": False,
            "unavailable_days": "",
            "cleaning_days": 0,
            "assignment_cost": 8,
        },
        {
            "id": "L-PED-02",
            "hospital_id": "CHR-Nord",
            "bloc": "Bloc D — Pédiatrie & Soins Spécialisés",
            "service": "pediatrie",
            "room_id": "PED-D102",
            "isolation": False,
            "equipment": ["monitor"],
            "care_level": 2,
            "available": True,
            "occupied": False,
            "occupant_name": "",
            "occupied_gender": "",
            "occupied_isolation": False,
            "unavailable_days": "",
            "cleaning_days": 0,
            "assignment_cost": 7,
        },
        {
            "id": "L-PED-03",
            "hospital_id": "CHR-Nord",
            "bloc": "Bloc D — Pédiatrie & Soins Spécialisés",
            "service": "pediatrie",
            "room_id": "PED-D102",
            "isolation": False,
            "equipment": ["oxygen"],
            "care_level": 1,
            "available": True,
            "occupied": False,
            "occupant_name": "",
            "occupied_gender": "",
            "occupied_isolation": False,
            "unavailable_days": "",
            "cleaning_days": 0,
            "assignment_cost": 6,
        },
    ],
    "patients_attente_urgences": [],
    "historique_urgences": [
        {
            "horodatage": "Aujourd'hui 09:15",
            "patient_id": "URG-INIT-01",
            "nom": "Mme Petit",
            "service": "infectiologie",
            "urgence": 9,
            "lit_id": "L-INF-01",
            "bloc": "Bloc C — Chirurgie & Maladies Infectieuses",
            "chambre": "ISO-C401",
        }
    ],
}


def load_saved_hospital() -> dict:
    """Charge les données sauvegardées de l'hôpital (ou initialise le fichier si absent)."""
    if SAVED_HOSPITAL_PATH.exists():
        try:
            content = json.loads(SAVED_HOSPITAL_PATH.read_text(encoding="utf-8"))
            if isinstance(content, dict) and isinstance(content.get("lits"), list):
                if "Saved Data" in str(content.get("nom_etablissement", "")):
                    content["nom_etablissement"] = "Centre Hospitalier Régional"
                if "patients_attente_urgences" not in content:
                    content["patients_attente_urgences"] = []
                else:
                    # Supprimer les anciens patients fictifs WAIT-01..WAIT-04 s'ils provenaient d'une graine statique sans motif
                    content["patients_attente_urgences"] = [
                        p
                        for p in content["patients_attente_urgences"]
                        if not (str(p.get("id", "")).startswith("WAIT-0") and "motif_attente" not in p)
                    ]
                existing_bloc_ids = {b.get("id") for b in content.get("blocs", [])}
                for default_bloc in DEFAULT_SAVED_HOSPITAL["blocs"]:
                    if default_bloc["id"] not in existing_bloc_ids:
                        content.setdefault("blocs", []).append(copy.deepcopy(default_bloc))
                existing_bed_ids = {b.get("id") for b in content.get("lits", [])}
                for default_bed in DEFAULT_SAVED_HOSPITAL["lits"]:
                    if default_bed["service"] == "pediatrie" and default_bed["id"] not in existing_bed_ids:
                        content["lits"].append(copy.deepcopy(default_bed))
                return content
        except (JSONDecodeError, OSError):
            pass
    fresh = copy.deepcopy(DEFAULT_SAVED_HOSPITAL)
    save_hospital_state(fresh)
    return fresh


def save_hospital_state(state: dict) -> None:
    """Sauvegarde sur disque l'état courant des blocs et lits de l'hôpital."""
    state["derniere_mise_a_jour"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    SAVED_HOSPITAL_PATH.write_text(
        json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def summarize_saved_hospital(state: dict) -> dict:
    """Construit la synthèse par bloc, service et chambre pour la visualisation Saved Data."""
    beds = state.get("lits", [])
    total = len(beds)
    occupied = sum(1 for b in beds if b.get("occupied"))
    closed = sum(1 for b in beds if not b.get("available") and not b.get("occupied"))
    free = max(0, total - occupied - closed)

    blocks_summary = []
    for bloc in state.get("blocs", []):
        bloc_name = bloc["nom"]
        b_beds = [
            b
            for b in beds
            if b.get("bloc") == bloc_name or b.get("service") in bloc.get("services", [])
        ]
        b_tot = len(b_beds)
        b_occ = sum(1 for b in b_beds if b.get("occupied"))
        b_closed = sum(1 for b in b_beds if not b.get("available") and not b.get("occupied"))
        b_free = max(0, b_tot - b_occ - b_closed)
        # Regrouper par service puis par chambre
        services_map = {}
        for b in b_beds:
            srv = b["service"]
            rm = b.get("room_id", b["id"])
            services_map.setdefault(srv, {}).setdefault(rm, []).append(b)

        blocks_summary.append(
            {
                "id": bloc["id"],
                "nom": bloc_name,
                "couleur": bloc.get("couleur", "#0284c7"),
                "description": bloc.get("description", ""),
                "total": b_tot,
                "libres": b_free,
                "occupes": b_occ,
                "fermes": b_closed,
                "taux_pct": round(100 * b_occ / (b_tot - b_closed)) if (b_tot - b_closed) > 0 else 0,
                "services": services_map,
            }
        )

    return {
        "total": total,
        "libres": free,
        "occupes": occupied,
        "fermes": closed,
        "taux_global_pct": round(100 * occupied / (total - closed)) if (total - closed) > 0 else 0,
        "blocs": blocks_summary,
    }


SCENARIO_PRESETS = {
    "normal": {
        "key": "normal",
        "title": "1. Journée normale",
        "badge": "Routine",
        "description": "3 patients, 3 lits compatibles en Cardiologie et Pneumologie sur 5 jours.",
        "horizon": 5,
        "non_mixite_chambres": True,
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
        "non_mixite_chambres": True,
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
        "non_mixite_chambres": True,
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
        "non_mixite_chambres": True,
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


def _extend_daily_quotas_to_horizon(quotas: dict, horizon: int) -> dict:
    """Étend automatiquement les quotas journaliers (M6/équipements) si l'utilisateur choisit un grand horizon."""
    if not isinstance(quotas, dict):
        return {}
    extended = {}
    for key, by_day in quotas.items():
        if not isinstance(by_day, dict) or not by_day:
            continue
        day_map = {str(k): v for k, v in by_day.items()}
        last_known = list(by_day.values())[-1]
        for d in range(1, horizon + 1):
            if str(d) not in day_map:
                day_map[str(d)] = last_known
        extended[key] = day_map
    return extended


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
    preferred_beds = request.form.getlist("patient_preferred_bed")
    horizon = int(request.form.get("horizon_jours", "7"))

    patients = []
    for idx, row in enumerate(raw_patients):
        if not row["id"] or not row["service"]:
            raise ValueError("Chaque patient doit avoir un identifiant et un service.")
        pref_bed = (
            preferred_beds[idx].strip()
            if idx < len(preferred_beds) and preferred_beds[idx].strip()
            else ""
        )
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
                "preferred_bed": pref_bed,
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
        data["capacite_soins"] = _extend_daily_quotas_to_horizon(
            json.loads(care_capacity_text), horizon
        )
    if equipment_capacity_text:
        data["capacite_equipements"] = _extend_daily_quotas_to_horizon(
            json.loads(equipment_capacity_text), horizon
        )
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
        "horizon_jours": horizon,
        "fermetures_lits": closures,
        "non_mixite_chambres": non_mixite,
    }
    return data, params, patients, beds


def _recover_form_state_on_error() -> tuple[list, list, str, str, str, str, bool]:
    """Récupère les lignes déjà saisies par l'utilisateur pour ne jamais perdre son travail en cas d'erreur."""
    p_cols = {c: request.form.getlist(f"patient_{c}") for c in PATIENT_COLUMNS}
    b_cols = {c: request.form.getlist(f"bed_{c}") for c in BED_COLUMNS}
    clean_cols = request.form.getlist("bed_cleaning_days")
    pref_cols = request.form.getlist("patient_preferred_bed")

    recovered_patients = []
    if p_cols["id"]:
        for idx, row in enumerate(zip(*(p_cols[c] for c in PATIENT_COLUMNS))):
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
                    "preferred_bed": pref_cols[idx] if idx < len(pref_cols) else "",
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


def _render_m7_dashboard_page(
    *,
    error: str | None = None,
    flash_success: str | None = None,
):
    """Rend la Page 1 (/m7/) : Tableau de bord synthétique (KPIs, Occupation par service, Comparatif, Alertes)."""
    saved_hospital = load_saved_hospital()
    saved_summary = summarize_saved_hospital(saved_hospital)
    current_date_str = datetime.now().strftime("%d %b %Y · %H:%M")
    return render_template(
        "m7_lits.html",
        saved_hospital=saved_hospital,
        saved_summary=saved_summary,
        saved_hospital_json=json.dumps(saved_hospital, ensure_ascii=False),
        current_date_str=current_date_str,
        error=error,
        flash_success=flash_success,
    )


def _render_m7_hospital_page(
    *,
    error: str | None = None,
    flash_success: str | None = None,
):
    """Rend la Page Plan (/m7/hopital-plan) : Visualisation interactive de l'hôpital & Configuration CRUD (Blocs, Chambres, Lits)."""
    saved_hospital = load_saved_hospital()
    saved_summary = summarize_saved_hospital(saved_hospital)
    current_date_str = datetime.now().strftime("%d %b %Y · %H:%M")
    all_services = sorted(
        {
            *(b.get("service", "") for b in saved_hospital.get("lits", []) if b.get("service")),
            *(s for bl in saved_hospital.get("blocs", []) for s in bl.get("services", [])),
        }
    )
    return render_template(
        "m7_hopital_plan.html",
        saved_hospital=saved_hospital,
        saved_summary=saved_summary,
        saved_hospital_json=json.dumps(saved_hospital, ensure_ascii=False),
        all_services=all_services,
        current_date_str=current_date_str,
        error=error,
        flash_success=flash_success,
    )


def _render_m7_affectation_page(
    *,
    patients: list,
    beds: list,
    data_obj: dict,
    capacities_text: str,
    staff_text: str,
    equipment_text: str,
    horizon: int | str,
    fermetures_text: str,
    non_mixite: bool,
    current_preset: str,
    error: str | None = None,
    flash_success: str | None = None,
    active_tab: str = "manual",
    active_choice: str = "urgence",
):
    """Rend la Page 2 (/m7/affectation) : Choix entre Affectation Urgente et Planification Multi-Jours."""
    saved_hospital = load_saved_hospital()
    saved_summary = summarize_saved_hospital(saved_hospital)
    current_date_str = datetime.now().strftime("%d %b %Y · %H:%M")
    all_services = sorted(
        {
            *(b.get("service", "") for b in saved_hospital.get("lits", []) if b.get("service")),
            *(s for bl in saved_hospital.get("blocs", []) for s in bl.get("services", [])),
            "cardiologie",
            "pneumologie",
            "reanimation",
            "urgences",
            "chirurgie",
            "infectiologie",
            "pediatrie",
        }
    )
    return render_template(
        "m7_affectation.html",
        patients=patients,
        beds=beds,
        data_json=json.dumps(data_obj, ensure_ascii=False, indent=2),
        capacities_text=capacities_text,
        staff_text=staff_text,
        equipment_text=equipment_text,
        horizon=horizon,
        fermetures_text=fermetures_text,
        non_mixite=non_mixite,
        presets=SCENARIO_PRESETS,
        presets_json=json.dumps(SCENARIO_PRESETS, ensure_ascii=False),
        current_preset=current_preset,
        saved_hospital=saved_hospital,
        saved_summary=saved_summary,
        saved_hospital_json=json.dumps(saved_hospital, ensure_ascii=False),
        all_services=all_services,
        current_date_str=current_date_str,
        error=error,
        flash_success=flash_success,
        active_tab=active_tab,
        active_choice=active_choice,
    )


@bp.route("/", methods=["GET", "POST"])
def page_m7():
    """Page 1 : Tableau de bord synthétique (KPIs, Alertes, Occupation et Comparatif par service)."""
    if request.method == "POST" and request.form.get("action") == "edit":
        return page_affectation_m7()
    if request.method == "POST":
        return resultats_m7()
    return _render_m7_dashboard_page()


@bp.route("/hopital-plan", methods=["GET"])
def page_hopital_plan_m7():
    """Page dédiée : Plan interactif de l'hôpital (Smart Bed Finder, Blocs, Chambres, Lits) et Configuration."""
    return _render_m7_hospital_page()


@bp.route("/affectation", methods=["GET", "POST"])
def page_affectation_m7():
    """Page 2 : Affectation des patients (Choix 1 : Affectation Urgente | Choix 2 : Planification)."""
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
                return _render_m7_affectation_page(
                    patients=data.get("patients", EXAMPLE_DATA["patients"]),
                    beds=data.get("lits", EXAMPLE_DATA["lits"]),
                    data_obj=data,
                    capacities_text=json.dumps(data.get("capacite_chambres", {}), ensure_ascii=False),
                    staff_text=json.dumps(data.get("capacite_soins", {}), ensure_ascii=False, indent=2),
                    equipment_text=json.dumps(
                        data.get("capacite_equipements", {}), ensure_ascii=False, indent=2
                    ),
                    horizon=horizon,
                    fermetures_text=fermetures_str,
                    non_mixite=state.get("non_mixite_chambres", True),
                    current_preset=state.get("preset", "custom"),
                    active_choice="planification",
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
    choix = request.args.get("choix", "urgence")
    if choix not in ("urgence", "planification"):
        choix = "urgence"

    # Si l'utilisateur demande d'utiliser directement les lits de l'hôpital sauvegardé pour la planification
    use_hospital_beds = request.args.get("source") == "hopital"
    beds_for_planner = data["lits"]
    cap_chambres = data.get("capacite_chambres", {})
    if use_hospital_beds:
        saved_h = load_saved_hospital()
        beds_for_planner = [
            {**b, "unavailable_days": "" if b.get("occupied") else b.get("unavailable_days", "")}
            for b in saved_h.get("lits", [])
        ]
        cap_chambres = {}
        for b in beds_for_planner:
            r_id = b.get("room_id", b["id"])
            cap_chambres[r_id] = cap_chambres.get(r_id, 0) + 1
        choix = "planification"

    return _render_m7_affectation_page(
        patients=data["patients"],
        beds=beds_for_planner,
        data_obj=data,
        capacities_text=json.dumps(cap_chambres, ensure_ascii=False),
        staff_text=json.dumps(data.get("capacite_soins", {}), ensure_ascii=False, indent=2),
        equipment_text=json.dumps(
            data.get("capacite_equipements", {}), ensure_ascii=False, indent=2
        ),
        horizon=preset["horizon"],
        fermetures_text=fermetures_str,
        non_mixite=preset.get("non_mixite_chambres", True),
        current_preset="hopital" if use_hospital_beds else preset_key,
        active_choice=choix,
    )


@bp.route("/hopital/lit-etat", methods=["POST"])
def modifier_etat_lit_sauvegarde():
    """Change en 1 clic l'état d'un lit dans les données sauvegardées de l'hôpital (Libérer / Maintenance / Réouvrir)."""
    state = load_saved_hospital()
    bed_id = (request.form.get("bed_id") or "").strip()
    new_status = (request.form.get("new_status") or "").strip()

    target = next((b for b in state["lits"] if b["id"] == bed_id), None)
    if target is None:
        return jsonify({"ok": False, "error": f"Lit {bed_id} introuvable."}), 404

    if new_status == "free":
        target["available"] = True
        target["occupied"] = False
        target["occupant_name"] = ""
        target["occupied_gender"] = ""
        target["occupied_isolation"] = False
        target["unavailable_days"] = ""
    elif new_status == "maintenance":
        target["available"] = False
        target["occupied"] = False
        target["occupant_name"] = "En maintenance"
        target["occupied_gender"] = ""
        target["occupied_isolation"] = False
    elif new_status == "occupied":
        target["available"] = True
        target["occupied"] = True
        target["occupant_name"] = request.form.get("occupant_name", "Patient hospitalisé").strip() or "Patient hospitalisé"

    save_hospital_state(state)
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return jsonify({"ok": True, "state": state, "summary": summarize_saved_hospital(state)})

    return _render_m7_hospital_page(
        flash_success=f"État du lit {bed_id} mis à jour et sauvegardé dans l'hôpital."
    )


@bp.route("/hopital/reinitialiser", methods=["POST"])
def reinitialiser_hopital_sauvegarde():
    """Réinitialise les données sauvegardées de l'hôpital avec la configuration de référence."""
    if SAVED_HOSPITAL_PATH.exists():
        SAVED_HOSPITAL_PATH.unlink(missing_ok=True)
    fresh = copy.deepcopy(DEFAULT_SAVED_HOSPITAL)
    save_hospital_state(fresh)
    return _render_m7_hospital_page(
        flash_success="L'infrastructure de l'hôpital (Blocs, Chambres et Lits) a été réinitialisée."
    )


@bp.route("/hopital/parametres", methods=["POST"])
def modifier_parametres_hopital():
    """Renomme l'établissement hospitalier sur la Page 1."""
    state = load_saved_hospital()
    nom = (request.form.get("nom_etablissement") or "").strip()
    if nom:
        state["nom_etablissement"] = nom
        save_hospital_state(state)
    return _render_m7_hospital_page(
        flash_success="Informations de l'établissement mises à jour."
    )


@bp.route("/hopital/ajouter-bloc", methods=["POST"])
def ajouter_bloc_sauvegarde():
    """Ajoute un nouveau Bloc hospitalier (avec création optionnelle de lits initiaux)."""
    state = load_saved_hospital()
    bloc_id_raw = (request.form.get("bloc_id") or "").strip().upper()
    bloc_nom = (request.form.get("bloc_nom") or "").strip()
    couleur = (request.form.get("bloc_couleur") or "#0d9488").strip()
    description = (request.form.get("bloc_description") or "").strip()
    services = [
        s.strip().lower()
        for s in (request.form.get("bloc_services") or "").split(",")
        if s.strip()
    ]
    nb_lits_init = max(0, min(20, int(request.form.get("bloc_nb_lits_init") or 0)))

    if not bloc_nom:
        return _render_m7_hospital_page(error="Veuillez indiquer le nom du nouveau bloc.")
    if not services:
        return _render_m7_hospital_page(
            error="Indiquez au moins un service médical pour ce bloc (ex: neurologie)."
        )

    existing_ids = {b["id"] for b in state.get("blocs", [])}
    if not bloc_id_raw:
        idx = len(existing_ids) + 1
        while f"BLOC-{idx}" in existing_ids:
            idx += 1
        bloc_id_raw = f"BLOC-{idx}"
    elif bloc_id_raw in existing_ids:
        return _render_m7_hospital_page(
            error=f"Un bloc avec l'identifiant {bloc_id_raw} existe déjà."
        )

    new_bloc = {
        "id": bloc_id_raw,
        "nom": bloc_nom,
        "couleur": couleur,
        "services": services,
        "description": description or f"Pôle hospitalier regroupant {', '.join(services)}.",
    }
    state.setdefault("blocs", []).append(new_bloc)

    # Création optionnelle de lits initiaux pour visualiser immédiatement le bloc sur la carte
    primary_srv = services[0]
    prefix = primary_srv[:3].upper()
    existing_bed_ids = {b["id"] for b in state.get("lits", [])}
    created_beds = []
    for k in range(1, nb_lits_init + 1):
        seq = k
        while f"L-{prefix}-{seq:02d}" in existing_bed_ids:
            seq += 1
        b_id = f"L-{prefix}-{seq:02d}"
        existing_bed_ids.add(b_id)
        created_beds.append(b_id)
        state.setdefault("lits", []).append(
            {
                "id": b_id,
                "hospital_id": "CHR-Nord",
                "bloc": bloc_nom,
                "service": primary_srv,
                "room_id": f"CH-{bloc_id_raw[-1]}{k:02d}",
                "isolation": k == 1,
                "equipment": ["monitor", "oxygen"] if k == 1 else ["monitor"],
                "care_level": 2,
                "available": True,
                "occupied": False,
                "occupant_name": "",
                "occupied_gender": "",
                "occupied_isolation": False,
                "unavailable_days": "",
                "cleaning_days": 0,
                "assignment_cost": 9,
            }
        )

    save_hospital_state(state)
    extra = f" avec {len(created_beds)} lit(s) créé(s) ({', '.join(created_beds)})" if created_beds else ""
    return _render_m7_hospital_page(
        flash_success=f"Bloc « {bloc_nom} » ajouté avec succès{extra}."
    )


@bp.route("/hopital/supprimer-bloc", methods=["POST"])
def supprimer_bloc_sauvegarde():
    """Supprime un bloc hospitalier et ses lits rattachés."""
    state = load_saved_hospital()
    bloc_id = (request.form.get("bloc_id") or "").strip()
    bloc_obj = next((b for b in state.get("blocs", []) if b["id"] == bloc_id), None)
    if not bloc_obj:
        return _render_m7_hospital_page(error=f"Bloc {bloc_id} introuvable.")
    if len(state.get("blocs", [])) <= 1:
        return _render_m7_hospital_page(
            error="Impossible de supprimer le dernier bloc de l'hôpital."
        )

    bloc_name = bloc_obj["nom"]
    state["blocs"] = [b for b in state["blocs"] if b["id"] != bloc_id]
    state["lits"] = [b for b in state.get("lits", []) if b.get("bloc") != bloc_name]
    save_hospital_state(state)
    return _render_m7_hospital_page(
        flash_success=f"Le bloc « {bloc_name} » et ses lits associés ont été retirés."
    )


def _build_plotly_charts(result: dict, horizon: int) -> dict:
    """Génère des graphiques interactifs Plotly (HTML intégrable) à partir de la solution M7."""
    charts = {"occupation_html": "", "repartition_html": "", "benchmark_html": ""}
    sol = result.get("solution") or {}
    if not sol:
        return charts

    try:
        import plotly.graph_objects as go
    except ImportError:
        return charts

    # 1. Graphique en barres groupées : Taux d'occupation (%) par service et par jour
    occ_rates = sol.get("taux_occupation") or {}
    if occ_rates:
        services = sorted({k.split("|")[0] for k in occ_rates})
        days = list(range(1, horizon + 1))
        fig_occ = go.Figure()
        palette = ["#0284c7", "#7c3aed", "#dc2626", "#059669", "#d97706", "#0891b2"]
        for idx, srv in enumerate(services):
            y_vals = [round(occ_rates.get(f"{srv}|{d}", 0.0) * 100, 1) for d in days]
            fig_occ.add_trace(
                go.Bar(
                    name=srv.capitalize(),
                    x=[f"Jour {d}" for d in days],
                    y=y_vals,
                    marker_color=palette[idx % len(palette)],
                    text=[f"{v:.0f}%" for v in y_vals],
                    textposition="outside",
                )
            )
        fig_occ.update_layout(
            title="Taux d'occupation effectif par service (%)",
            barmode="group",
            yaxis=dict(title="Occupation (%)", range=[0, 118]),
            margin=dict(l=40, r=20, t=48, b=36),
            height=300,
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="#f8fafc",
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        )
        charts["occupation_html"] = fig_occ.to_html(
            full_html=False, include_plotlyjs="cdn", config={"displayModeBar": False}
        )

    # 2. Diagramme Donut : Répartition des statuts des lits sur l'horizon
    planning = sol.get("planning_lits") or []
    if planning:
        counts = {
            "Patient admis": 0,
            "Isolement": 0,
            "Déjà occupé": 0,
            "Bloqué (Isolement)": 0,
            "Nettoyage": 0,
            "Libre": 0,
            "Fermé / Maint.": 0,
        }
        state_map = {
            "occupied": "Patient admis",
            "isolated": "Isolement",
            "initial_occupied": "Déjà occupé",
            "blocked_iso": "Bloqué (Isolement)",
            "cleaning": "Nettoyage",
            "free": "Libre",
            "closed": "Fermé / Maint.",
        }
        for row in planning:
            for cell in row.get("jours", []):
                lbl = state_map.get(cell.get("etat"), "Libre")
                counts[lbl] += 1
        labels = [k for k, v in counts.items() if v > 0]
        values = [v for v in counts.values() if v > 0]
        color_map = {
            "Patient admis": "#2563eb",
            "Isolement": "#a21caf",
            "Déjà occupé": "#4f46e5",
            "Bloqué (Isolement)": "#e11d48",
            "Nettoyage": "#eab308",
            "Libre": "#16a34a",
            "Fermé / Maint.": "#94a3b8",
        }
        fig_pie = go.Figure(
            data=[
                go.Pie(
                    labels=labels,
                    values=values,
                    hole=0.45,
                    marker_colors=[color_map[l] for l in labels],
                    textinfo="label+percent",
                )
            ]
        )
        fig_pie.update_layout(
            title="Répartition des journées-lits sur l'horizon",
            margin=dict(l=20, r=20, t=48, b=24),
            height=300,
            paper_bgcolor="rgba(0,0,0,0)",
            showlegend=False,
        )
        charts["repartition_html"] = fig_pie.to_html(
            full_html=False, include_plotlyjs=False, config={"displayModeBar": False}
        )

    # 3. Graphique comparatif : SciPy (Hongrois statique J1) vs Gurobi (PLNE dynamique)
    scipy_cmp = sol.get("comparaison_scipy")
    if scipy_cmp:
        fig_cmp = go.Figure(
            data=[
                go.Bar(
                    name="Patients admis",
                    x=["Méthode Hongroise (SciPy 1j)", f"Gurobi PLNE ({horizon}j)"],
                    y=[len(scipy_cmp.get("affectations", {})), sol.get("patients_affectes", 0)],
                    marker_color="#0e7490",
                    text=[len(scipy_cmp.get("affectations", {})), sol.get("patients_affectes", 0)],
                    textposition="outside",
                ),
                go.Bar(
                    name="Patients en attente",
                    x=["Méthode Hongroise (SciPy 1j)", f"Gurobi PLNE ({horizon}j)"],
                    y=[len(scipy_cmp.get("liste_attente", [])), len(sol.get("liste_attente", []))],
                    marker_color="#ea580c",
                    text=[len(scipy_cmp.get("liste_attente", [])), len(sol.get("liste_attente", []))],
                    textposition="outside",
                ),
            ]
        )
        fig_cmp.update_layout(
            title="Comparaison : Algorithme Hongrois vs PLNE Gurobi",
            barmode="group",
            yaxis=dict(title="Nombre de patients"),
            margin=dict(l=40, r=20, t=48, b=36),
            height=290,
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="#f8fafc",
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        )
        charts["benchmark_html"] = fig_cmp.to_html(
            full_html=False, include_plotlyjs=False, config={"displayModeBar": False}
        )

    return charts


@bp.route("/hopital/ajouter-lit", methods=["POST"])
def ajouter_lit_sauvegarde():
    """Ajoute rapidement un nouveau lit dans un bloc de l'hôpital sauvegardé (Saved Data)."""
    state = load_saved_hospital()
    bloc_id = (request.form.get("new_bed_bloc") or "BLOC-A").strip()
    bloc_obj = next((b for b in state.get("blocs", []) if b["id"] == bloc_id), state["blocs"][0])
    service = (request.form.get("new_bed_service") or bloc_obj["services"][0]).strip().lower()
    bed_id = (request.form.get("new_bed_id") or "").strip().upper()
    if not bed_id:
        bed_id = f"L-{service[:3].upper()}-{len(state['lits']) + 1:02d}"
    room_id = (request.form.get("new_bed_room") or "").strip().upper() or f"CH-{len(state['lits']) + 1:03d}"
    care_level = int(request.form.get("new_bed_care_level") or 2)
    isolation = _parse_bool(request.form.get("new_bed_isolation", "false"), "isolement")
    equip = _parse_list(request.form.get("new_bed_equipment", ""), "équipements")
    assignment_cost = float(request.form.get("new_bed_cost") or 10)
    initial_status = (request.form.get("new_bed_status") or "free").strip()

    if any(b["id"] == bed_id for b in state["lits"]):
        return _render_m7_hospital_page(
            error=f"Un lit avec l'identifiant {bed_id} existe déjà dans l'hôpital sauvegardé."
        )

    state["lits"].append(
        {
            "id": bed_id,
            "hospital_id": (request.form.get("new_bed_hospital") or "CHR-Nord").strip() or "CHR-Nord",
            "bloc": bloc_obj["nom"],
            "service": service,
            "room_id": room_id,
            "isolation": isolation,
            "equipment": equip,
            "care_level": care_level,
            "available": initial_status != "maintenance",
            "occupied": initial_status == "occupied",
            "occupant_name": "Patient présent" if initial_status == "occupied" else ("En maintenance" if initial_status == "maintenance" else ""),
            "occupied_gender": "",
            "occupied_isolation": False,
            "unavailable_days": "",
            "cleaning_days": int(request.form.get("new_bed_cleaning") or (1 if isolation else 0)),
            "assignment_cost": assignment_cost,
        }
    )
    if service not in bloc_obj.get("services", []):
        bloc_obj.setdefault("services", []).append(service)

    save_hospital_state(state)
    return _render_m7_hospital_page(
        flash_success=f"Nouveau lit {bed_id} ajouté dans {bloc_obj['nom']} (Service {service.capitalize()}, Chambre {room_id})."
    )


@bp.route("/hopital/modifier-lit", methods=["POST"])
def modifier_lit_sauvegarde():
    """Modifie les caractéristiques complètes d'un lit existant de l'hôpital (Chambre, Service, Soins, Équipements, Isolement, Coût)."""
    state = load_saved_hospital()
    bed_id = (request.form.get("bed_id") or "").strip()
    target = next((b for b in state.get("lits", []) if b["id"] == bed_id), None)
    if target is None:
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return jsonify({"ok": False, "error": f"Lit {bed_id} introuvable."}), 404
        return _render_m7_hospital_page(error=f"Lit {bed_id} introuvable.")

    if request.form.get("room_id"):
        target["room_id"] = request.form.get("room_id").strip().upper()
    if request.form.get("service"):
        target["service"] = request.form.get("service").strip().lower()
    if request.form.get("bloc_id"):
        b_obj = next((b for b in state.get("blocs", []) if b["id"] == request.form.get("bloc_id").strip()), None)
        if b_obj:
            target["bloc"] = b_obj["nom"]
            if target["service"] not in b_obj.get("services", []):
                b_obj.setdefault("services", []).append(target["service"])
    if request.form.get("care_level") is not None and request.form.get("care_level") != "":
        target["care_level"] = int(float(request.form.get("care_level")))
    if request.form.get("isolation") is not None:
        target["isolation"] = _parse_bool(request.form.get("isolation"), "isolement")
    if "equipment" in request.form:
        target["equipment"] = _parse_list(request.form.get("equipment", ""), "équipements")
    if request.form.get("assignment_cost") is not None and request.form.get("assignment_cost") != "":
        target["assignment_cost"] = float(request.form.get("assignment_cost"))
    if request.form.get("cleaning_days") is not None and request.form.get("cleaning_days") != "":
        target["cleaning_days"] = int(request.form.get("cleaning_days"))

    save_hospital_state(state)
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return jsonify({"ok": True, "state": state, "summary": summarize_saved_hospital(state)})
    return _render_m7_hospital_page(
        flash_success=f"Lit {bed_id} mis à jour avec succès."
    )


@bp.route("/hopital/supprimer-lit", methods=["POST"])
def supprimer_lit_sauvegarde():
    """Supprime un lit de l'infrastructure hospitalière sauvegardée."""
    state = load_saved_hospital()
    bed_id = (request.form.get("bed_id") or "").strip()
    if len(state.get("lits", [])) <= 1:
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return jsonify({"ok": False, "error": "L'hôpital doit conserver au moins un lit."}), 400
        return _render_m7_hospital_page(error="L'hôpital doit conserver au moins un lit.")

    before_len = len(state["lits"])
    state["lits"] = [b for b in state["lits"] if b["id"] != bed_id]
    if len(state["lits"]) == before_len:
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return jsonify({"ok": False, "error": f"Lit {bed_id} introuvable."}), 404
        return _render_m7_hospital_page(error=f"Lit {bed_id} introuvable.")

    save_hospital_state(state)
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return jsonify({"ok": True, "state": state, "summary": summarize_saved_hospital(state)})
    return _render_m7_hospital_page(
        flash_success=f"Le lit {bed_id} a été supprimé de l'hôpital."
    )


@bp.route("/hopital/retirer-attente", methods=["POST"])
def retirer_patient_attente_sauvegarde():
    """Retire un patient de la liste d'attente de l'hôpital (ou vide toute la liste si patient_id='*')."""
    state = load_saved_hospital()
    pid = (request.form.get("patient_id") or "").strip()
    if pid == "*":
        state["patients_attente_urgences"] = []
        msg = "La liste d'attente de l'hôpital a été vidée."
    else:
        state["patients_attente_urgences"] = [
            p for p in state.get("patients_attente_urgences", []) if p.get("id") != pid
        ]
        msg = f"Le patient {pid} a été retiré de la liste d'attente."
    save_hospital_state(state)
    return _render_m7_hospital_page(flash_success=msg)


@bp.route("/simuler-crise", methods=["POST"])
def simuler_crise_what_if():
    """Simule en direct (What-If) un événement de crise sur la solution courante et compare Avant / Après."""
    state_raw = request.form.get("scenario_state_json", "")
    crisis_type = (request.form.get("crisis_type") or "").strip()
    if not state_raw:
        from flask import redirect, url_for

        return redirect(url_for("m7.page_m7"))

    state = json.loads(state_raw)
    data_before = copy.deepcopy(state["data"])
    horizon = int(state.get("horizon", 5))
    fermetures_before = copy.deepcopy(state.get("fermetures_lits", {}))
    non_mixite = bool(state.get("non_mixite_chambres", True))

    params_before = {
        "horizon_jours": horizon,
        "fermetures_lits": fermetures_before,
        "capacite_soins": data_before.get("capacite_soins", {}),
        "capacite_equipements": data_before.get("capacite_equipements", {}),
        "non_mixite_chambres": non_mixite,
    }
    res_before = solve(data_before, params_before)

    data_after = copy.deepcopy(data_before)
    fermetures_after = copy.deepcopy(fermetures_before)
    crisis_label = ""

    if crisis_type == "urgence_vitale":
        target_srv = (
            request.form.get("crisis_service")
            or (data_after["lits"][0]["service"] if data_after["lits"] else "cardiologie")
        ).strip()
        existing_ids = {p["id"] for p in data_after["patients"]}
        idx = 1
        while f"CRISE-URG-{idx:02d}" in existing_ids:
            idx += 1
        new_pid = f"CRISE-URG-{idx:02d}"
        data_after["patients"].append(
            {
                "id": new_pid,
                "nom": f"Urgence Vitale #{idx}",
                "service": target_srv,
                "urgency": 10,
                "gender": "mixte",
                "isolation_required": False,
                "stay_duration": min(2, horizon),
                "arrival_day": 1,
                "max_wait": 0,
                "care_level": 2,
                "daily_care_hours": 3,
                "required_equipment": [],
            }
        )
        crisis_label = f"Injection d'une urgence vitale immédiate ({new_pid}, priorité 10, service {target_srv.capitalize()}) au Jour 1"
    elif crisis_type == "panne_lit":
        bed_id = (request.form.get("crisis_bed_id") or "").strip()
        if not bed_id:
            open_bed = next((b for b in data_after["lits"] if b.get("available", True) and not b.get("occupied", False)), None)
            bed_id = open_bed["id"] if open_bed else data_after["lits"][0]["id"]
        closed_days = list(range(1, min(2, horizon) + 1))
        fermetures_after[bed_id] = sorted(set(fermetures_after.get(bed_id, []) + closed_days))
        crisis_label = f"Panne / Maintenance imprévue du lit {bed_id} sur les jours {', '.join(f'J{d}' for d in closed_days)}"
    elif crisis_type == "penurie_soins":
        # Réduction de 40 % des heures de soins infirmiers (scénario grève / absence M6)
        caps = data_after.get("capacite_soins") or {}
        if not caps:
            services = sorted({b["service"] for b in data_after["lits"]})
            caps = {s: {str(d): 4 for d in range(1, horizon + 1)} for s in services}
        else:
            for s, by_day in caps.items():
                for d_k, val in by_day.items():
                    by_day[d_k] = max(1, round(float(val) * 0.6, 1))
        data_after["capacite_soins"] = caps
        crisis_label = "Pénurie de personnel infirmier M6 (-40 % d'heures de soins disponibles)"
    else:
        crisis_label = "Réoptimisation du scénario"

    params_after = {
        "horizon_jours": horizon,
        "fermetures_lits": fermetures_after,
        "capacite_soins": data_after.get("capacite_soins", {}),
        "capacite_equipements": data_after.get("capacite_equipements", {}),
        "non_mixite_chambres": non_mixite,
    }
    res_after = solve(data_after, params_after)

    what_if_report = {
        "libelle": crisis_label,
        "admis_avant": res_before["solution"]["patients_affectes"] if res_before["statut"] == "optimal" else 0,
        "admis_apres": res_after["solution"]["patients_affectes"] if res_after["statut"] == "optimal" else 0,
        "attente_avant": len(res_before["solution"]["liste_attente"]),
        "attente_apres": len(res_after["solution"]["liste_attente"]),
        "attente_moy_avant": res_before["solution"].get("kpi", {}).get("attente_moyenne_jours", 0.0),
        "attente_moy_apres": res_after["solution"].get("kpi", {}).get("attente_moyenne_jours", 0.0),
        "cout_avant": res_before["objectif"] or 0.0,
        "cout_apres": res_after["objectif"] or 0.0,
    }

    new_state = {
        "data": data_after,
        "horizon": horizon,
        "fermetures_lits": fermetures_after,
        "non_mixite_chambres": non_mixite,
        "preset": "custom",
    }
    charts = _build_plotly_charts(res_after, horizon)
    available_services = sorted({b["service"] for b in data_after["lits"]})
    available_bed_ids = [b["id"] for b in data_after["lits"] if b.get("available", True) and not b.get("occupied", False)]

    return render_template(
        "m7_resultats.html",
        result=res_after,
        mode="what_if",
        saved_confirmation=None,
        what_if_report=what_if_report,
        charts=charts,
        available_services=available_services,
        available_bed_ids=available_bed_ids,
        horizon=horizon,
        nb_patients=len(data_after["patients"]),
        nb_lits=len(data_after["lits"]),
        scenario_state_json=json.dumps(new_state, ensure_ascii=False),
        result_json=json.dumps(res_after, ensure_ascii=False, indent=2),
    )


@bp.route("/urgence", methods=["POST"])
def affecter_urgence_maintenant():
    """Affecte immédiatement en urgence un patient en se basant sur les données sauvegardées de l'hôpital (Saved Data)."""
    state = load_saved_hospital()
    saved_beds = copy.deepcopy(state["lits"])

    patient_id = (request.form.get("urg_id") or "").strip() or f"URG-{len(state.get('historique_urgences', [])) + 1:02d}"
    patient_name = (request.form.get("urg_nom") or "").strip() or patient_id
    service = (request.form.get("urg_service") or "cardiologie").strip()
    urgency = float(request.form.get("urg_urgency") or 10)
    gender = (request.form.get("urg_gender") or "mixte").strip()
    isolation = _parse_bool(request.form.get("urg_isolation", "false"), "isolement")
    care_level = float(request.form.get("urg_care_level") or 2)
    stay_duration = max(1, int(request.form.get("urg_stay") or 2))
    preferred_bed = (request.form.get("urg_preferred_bed") or "").strip()
    equipments = _parse_list(request.form.get("urg_equipment", ""), "équipements")
    save_to_hospital = _parse_bool(request.form.get("urg_save_state", "true"), "sauvegarder")

    emergency_patient = {
        "id": patient_id,
        "nom": patient_name,
        "service": service,
        "urgency": urgency,
        "gender": gender,
        "isolation_required": isolation,
        "stay_duration": stay_duration,
        "arrival_day": 1,
        "max_wait": 0,  # Urgence immédiate : Maintenant (Jour 1, 0 attente)
        "care_level": care_level,
        "daily_care_hours": 3,
        "required_equipment": equipments,
        "preferred_bed": preferred_bed,
    }

    # Calculer automatiquement la capacité de chaque chambre de l'hôpital sauvegardé
    room_caps = {}
    for b in saved_beds:
        r_id = b.get("room_id", b["id"])
        room_caps[r_id] = room_caps.get(r_id, 0) + 1
        # Si un occupant actuel de sexe connu est dans le lit, restreindre la chambre à ce sexe si non-mixte
        if b.get("occupied") and b.get("occupied_gender") in ("F", "M"):
            for mate in saved_beds:
                if mate.get("room_id") == r_id and not mate.get("occupied"):
                    mate["allowed_gender"] = b["occupied_gender"]

    data = {
        "patients": [emergency_patient],
        "lits": saved_beds,
        "capacite_chambres": room_caps,
    }
    params = {
        "horizon_jours": stay_duration,
        "fermetures_lits": {},
        "non_mixite_chambres": True,
    }

    result = solve(data, params)
    assigned_bed_id = result["solution"]["affectations"].get(patient_id)

    saved_confirmation = None
    waiting_recorded_notice = None
    if assigned_bed_id and save_to_hospital:
        # Si ce patient était déjà en file d'attente, on l'en retire puisqu'il vient d'obtenir un lit
        state["patients_attente_urgences"] = [
            p for p in state.get("patients_attente_urgences", []) if p.get("id") != patient_id
        ]
        for b in state["lits"]:
            if b["id"] == assigned_bed_id:
                b["occupied"] = True
                b["available"] = True
                b["occupant_name"] = f"{patient_name} ({patient_id})"
                b["occupied_gender"] = gender.upper() if gender.upper() in ("F", "M") else ""
                b["occupied_isolation"] = isolation
                bloc_name = b.get("bloc", "")
                room_name = b.get("room_id", b["id"])
                state.setdefault("historique_urgences", []).insert(
                    0,
                    {
                        "horodatage": datetime.now().strftime("%d/%m %H:%M"),
                        "patient_id": patient_id,
                        "nom": patient_name,
                        "service": service,
                        "urgence": int(urgency),
                        "lit_id": assigned_bed_id,
                        "bloc": bloc_name,
                        "chambre": room_name,
                    },
                )
                saved_confirmation = (
                    f"Affectation d'urgence enregistrée dans l'hôpital : {patient_name} ({patient_id}) "
                    f"a été placé immédiatement dans le lit {assigned_bed_id} ({bloc_name}, Chambre {room_name})."
                )
                break
        save_hospital_state(state)
    elif not assigned_bed_id and save_to_hospital:
        motif = (
            result.get("solution", {}).get("motifs_attente", {}).get(patient_id)
            or "Aucun lit compatible disponible immédiatement."
        )
        waiting_entry = {
            **emergency_patient,
            "motif_attente": motif,
            "horodatage": datetime.now().strftime("%d/%m %H:%M"),
            "origine": "Urgence immédiate",
        }
        queue = [
            p for p in state.get("patients_attente_urgences", []) if p.get("id") != patient_id
        ]
        queue.insert(0, waiting_entry)
        state["patients_attente_urgences"] = queue
        save_hospital_state(state)
        waiting_recorded_notice = (
            f"Aucun lit compatible n'était libre immédiatement : {patient_name} ({patient_id}) "
            f"a été ajouté automatiquement à la liste d'attente de l'hôpital (visible en Page 1)."
        )

    scenario_state = {
        "data": data,
        "horizon": stay_duration,
        "fermetures_lits": {},
        "non_mixite_chambres": True,
        "preset": "custom",
    }

    charts = _build_plotly_charts(result, stay_duration)
    available_services = sorted({b["service"] for b in saved_beds})
    available_bed_ids = [b["id"] for b in saved_beds if b.get("available", True) and not b.get("occupied", False)]

    return render_template(
        "m7_resultats.html",
        result=result,
        mode="urgence_saved",
        saved_confirmation=saved_confirmation,
        waiting_recorded_notice=waiting_recorded_notice,
        what_if_report=None,
        charts=charts,
        available_services=available_services,
        available_bed_ids=available_bed_ids,
        horizon=stay_duration,
        nb_patients=1,
        nb_lits=len(saved_beds),
        scenario_state_json=json.dumps(scenario_state, ensure_ascii=False),
        result_json=json.dumps(result, ensure_ascii=False, indent=2),
    )


@bp.route("/api/hospital-state", methods=["GET"])
def api_hospital_state():
    """Retourne l'état synchronisé réel de l'hôpital sauvegardé et sa synthèse par service."""
    state = load_saved_hospital()
    if "patients_attente_urgences" not in state:
        state["patients_attente_urgences"] = copy.deepcopy(
            DEFAULT_SAVED_HOSPITAL["patients_attente_urgences"]
        )
    return jsonify(
        {
            "ok": True,
            "state": state,
            "summary": summarize_saved_hospital(state),
        }
    )


@bp.route("/api/optimize", methods=["POST"])
def api_optimize_live():
    """Exécute le moteur Gurobi M7 sur l'hôpital sauvegardé (ou un payload JSON) et renvoie le comparatif Avant/Après."""
    payload = request.get_json(silent=True) or {}
    state = load_saved_hospital()
    beds = copy.deepcopy(payload.get("lits") or state.get("lits", []))
    patients = copy.deepcopy(
        payload.get("patients")
        if payload.get("patients") is not None
        else state.get("patients_attente_urgences", [])
    )
    horizon = max(1, int(payload.get("horizon_jours", 5)))
    commit_changes = bool(payload.get("commit", False))

    total_beds = len(beds)
    occ_before = sum(1 for b in beds if b.get("occupied"))
    unavail_before = sum(1 for b in beds if not b.get("available") and not b.get("occupied"))
    avail_before = max(0, total_beds - occ_before - unavail_before)
    active_denom = max(1, total_beds - unavail_before)

    if not patients:
        return jsonify(
            {
                "ok": True,
                "empty_queue": True,
                "result": {
                    "statut": "optimal",
                    "objectif": 0.0,
                    "temps": 0.0,
                    "solution": {"affectations": {}, "liste_attente": [], "details_admissions": []},
                },
                "before_after": {
                    "before": {
                        "occupied_beds": occ_before,
                        "available_beds": avail_before,
                        "waiting_patients": 0,
                        "occupancy_rate_pct": round(100.0 * occ_before / active_denom, 1),
                    },
                    "after": {
                        "new_assignments": 0,
                        "day1_assignments": 0,
                        "occupied_beds": occ_before,
                        "available_beds": avail_before,
                        "waiting_patients": 0,
                        "occupancy_rate_pct": round(100.0 * occ_before / active_denom, 1),
                    },
                },
                "state": state,
                "summary": summarize_saved_hospital(state),
            }
        )

    room_caps = {}
    for b in beds:
        r_id = b.get("room_id", b["id"])
        room_caps[r_id] = room_caps.get(r_id, 0) + 1
        if b.get("occupied") and b.get("occupied_gender") in ("F", "M"):
            for mate in beds:
                if mate.get("room_id") == r_id and not mate.get("occupied"):
                    mate["allowed_gender"] = b["occupied_gender"]

    solve_data = {
        "patients": patients,
        "lits": beds,
        "capacite_chambres": payload.get("capacite_chambres") or room_caps,
        "capacite_soins": payload.get("capacite_soins") or {},
        "capacite_equipements": payload.get("capacite_equipements") or {},
    }
    solve_params = {
        "horizon_jours": horizon,
        "fermetures_lits": payload.get("fermetures_lits") or {},
        "non_mixite_chambres": bool(payload.get("non_mixite_chambres", True)),
    }

    result = solve(solve_data, solve_params)
    sol = result.get("solution") or {}
    assignments = sol.get("affectations") or {}
    adm_days = sol.get("dates_admission") or {}
    day1_new = sum(1 for pid, d in adm_days.items() if d == 1)
    occ_after = occ_before + len(assignments)
    avail_after = max(0, avail_before - len(assignments))

    if commit_changes and assignments:
        patient_by_id = {p["id"]: p for p in patients}
        for pid, bid in assignments.items():
            p_obj = patient_by_id.get(pid, {})
            for b in state["lits"]:
                if b["id"] == bid:
                    b["occupied"] = True
                    b["available"] = True
                    b["occupant_name"] = f"{p_obj.get('nom', pid)} ({pid})"
                    g = str(p_obj.get("gender", "")).upper()
                    b["occupied_gender"] = g if g in ("F", "M") else ""
                    b["occupied_isolation"] = bool(p_obj.get("isolation_required", False))
                    break
        remaining_ids = set(sol.get("liste_attente") or [])
        state["patients_attente_urgences"] = [
            p for p in patients if p["id"] in remaining_ids
        ]
        save_hospital_state(state)

    before_after = {
        "before": {
            "occupied_beds": occ_before,
            "available_beds": avail_before,
            "waiting_patients": len(patients),
            "occupancy_rate_pct": round(100.0 * occ_before / active_denom, 1),
        },
        "after": {
            "new_assignments": len(assignments),
            "day1_assignments": day1_new,
            "occupied_beds": min(total_beds - unavail_before, occ_after),
            "available_beds": avail_after,
            "waiting_patients": len(sol.get("liste_attente") or []),
            "occupancy_rate_pct": round(
                100.0 * min(total_beds - unavail_before, occ_after) / active_denom, 1
            ),
        },
    }

    return jsonify(
        {
            "ok": True,
            "result": result,
            "before_after": before_after,
            "state": state,
            "summary": summarize_saved_hospital(state),
        }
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
            horizon_up = int(request.form.get("horizon_jours", "7"))
            params = {
                "horizon_jours": horizon_up,
                "fermetures_lits": _parse_closures(
                    request.form.get("fermetures_lits", "")
                ),
                "capacite_soins": _extend_daily_quotas_to_horizon(
                    data.get("capacite_soins", {}), horizon_up
                ),
                "capacite_equipements": _extend_daily_quotas_to_horizon(
                    data.get("capacite_equipements", {}), horizon_up
                ),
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
                    "non_mixite_chambres": params.get("non_mixite_chambres", True),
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
        return _render_m7_affectation_page(
            patients=rec_patients,
            beds=rec_beds,
            data_obj=EXAMPLE_DATA,
            capacities_text=cap_chambres,
            staff_text=cap_soins,
            equipment_text=cap_eq,
            horizon=request.form.get("horizon_jours", "5"),
            fermetures_text=fermetures_str,
            non_mixite=non_mixite,
            current_preset="custom",
            error=error,
            active_tab=mode,
            active_choice="planification",
        )

    scenario_state = {
        "data": data,
        "horizon": params["horizon_jours"],
        "fermetures_lits": params.get("fermetures_lits", {}),
        "non_mixite_chambres": params.get("non_mixite_chambres", True),
        "preset": request.form.get("active_preset", "custom"),
    }

    # Si demandé par le formulaire de la Page 2, enregistrer les patients non affectés dans la file d'attente de l'hôpital
    waiting_recorded_notice = None
    sync_waiting = _parse_bool(request.form.get("sync_waiting_hospital", "false"), "sync_waiting")
    waiting_details = result.get("solution", {}).get("details_attente") or []
    if sync_waiting and waiting_details:
        state = load_saved_hospital()
        patient_by_id = {str(p.get("id")): p for p in data.get("patients", [])}
        queue = list(state.get("patients_attente_urgences", []))
        added_count = 0
        for w in waiting_details:
            pid = w["patient_id"]
            src_p = patient_by_id.get(pid, {})
            entry = {
                "id": pid,
                "nom": src_p.get("nom", src_p.get("name", pid)),
                "service": w["service"],
                "urgency": w["urgence"],
                "gender": src_p.get("gender", src_p.get("sexe", "mixte")),
                "isolation_required": w["isolement"],
                "stay_duration": w["duree_sejour"],
                "arrival_day": w["jour_arrivee"],
                "max_wait": w["attente_max"],
                "care_level": src_p.get("care_level", src_p.get("niveau_soins", 2)),
                "daily_care_hours": src_p.get("daily_care_hours", 2),
                "required_equipment": w["equipements"],
                "motif_attente": w["raison"],
                "horodatage": datetime.now().strftime("%d/%m %H:%M"),
                "origine": "Planification",
            }
            queue = [p for p in queue if p.get("id") != pid]
            queue.insert(0, entry)
            added_count += 1
        state["patients_attente_urgences"] = queue
        save_hospital_state(state)
        waiting_recorded_notice = (
            f"{added_count} patient(s) non affecté(s) ont été ajoutés automatiquement à la liste d'attente de l'hôpital (visible en Page 1)."
        )

    charts = _build_plotly_charts(result, params["horizon_jours"])
    available_services = sorted({b["service"] for b in data["lits"]})
    available_bed_ids = [b["id"] for b in data["lits"] if b.get("available", True) and not b.get("occupied", False)]

    return render_template(
        "m7_resultats.html",
        result=result,
        mode=mode,
        saved_confirmation=None,
        waiting_recorded_notice=waiting_recorded_notice,
        what_if_report=None,
        charts=charts,
        available_services=available_services,
        available_bed_ids=available_bed_ids,
        horizon=params["horizon_jours"],
        nb_patients=len(data["patients"]),
        nb_lits=len(data["lits"]),
        scenario_state_json=json.dumps(scenario_state, ensure_ascii=False),
        result_json=json.dumps(result, ensure_ascii=False, indent=2),
    )
