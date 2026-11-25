"""Tests unitaires pour le module M7 (affectation des patients aux lits)."""

from io import BytesIO

import pytest

pytest.importorskip("gurobipy")

from app import create_app
from modules.m7_lits import solve


def _data():
    return {
        "patients": [
            {
                "id": "P1",
                "service_requis": "cardiologie",
                "sexe": "F",
                "isolement": False,
            },
            {
                "id": "P2",
                "service_requis": "cardiologie",
                "sexe": "F",
                "isolement": False,
            },
        ],
        "lits": [
            {
                "id": "L1",
                "service": "cardiologie",
                "sexe": "F",
                "isolement": False,
            }
        ],
    }


def test_m7_minimizes_waiting_then_assignment_cost():
    data = _data()
    data["couts_affectation"] = {
        "P1": {"L1": 1},
        "P2": {"L1": 10},
    }

    result = solve(data, params={})

    assert result["statut"] == "optimal"
    assert result["objectif"] == pytest.approx(1)
    assert result["solution"]["affectations"] == {"P1": "L1"}
    assert result["solution"]["liste_attente"] == ["P2"]
    assert result["solution"]["taux_occupation"]["cardiologie|1"] == pytest.approx(1)
    comparison = result["solution"]["comparaison_scipy"]
    assert comparison["objectif"] == pytest.approx(result["objectif"])
    assert comparison["liste_attente"] == ["P2"]
    assert comparison["temps"] >= 0
    assert comparison["contraintes_prises_en_compte"]


def test_m7_prevents_mixed_gender_in_the_same_room():
    data = {
        "patients": [
            {"id": "P-M", "service": "cardiologie", "gender": "M"},
            {"id": "P-F", "service": "cardiologie", "gender": "F"},
        ],
        "lits": [
            {"id": "L1", "service": "cardiologie", "room_id": "R1"},
            {"id": "L2", "service": "cardiologie", "room_id": "R1"},
        ],
        "capacite_chambres": {"R1": 2},
    }

    result = solve(data, params={"horizon_jours": 1})

    assert len(result["solution"]["affectations"]) == 1
    assert len(result["solution"]["liste_attente"]) == 1


def test_m7_hungarian_comparison_is_always_static_reference():
    data = {
        "patients": [
            {
                "id": "P1",
                "service": "cardiologie",
                "arrival_day": 1,
                "stay_duration": 2,
                "max_wait": 1,
            }
        ],
        "lits": [{"id": "L1", "service": "cardiologie"}],
    }

    result = solve(data, params={"horizon_jours": 3})

    comparison = result["solution"]["comparaison_scipy"]
    assert comparison["libelle"] == "Méthode Hongroise (statique 1j)"
    assert comparison["affectations"] == {"P1": "L1"}
    assert comparison["temps"] >= 0


def test_m7_isolation_blocks_other_beds_in_occupancy_indicators():
    data = {
        "patients": [
            {
                "id": "P-ISO",
                "service": "infectiologie",
                "isolation_required": True,
            }
        ],
        "lits": [
            {
                "id": "L-ISO",
                "service": "infectiologie",
                "room_id": "R1",
                "isolation": True,
            },
            {
                "id": "L-NORMAL",
                "service": "infectiologie",
                "room_id": "R1",
            },
        ],
        "capacite_chambres": {"R1": 2},
    }

    result = solve(data, params={"horizon_jours": 1})
    solution = result["solution"]

    assert solution["occupation_par_service_jour"]["infectiologie|1"] == 2
    assert solution["lits_bloques_isolement_par_service_jour"]["infectiologie|1"] == 1
    assert solution["lits_libres_par_service_jour"]["infectiologie|1"] == 0
    assert solution["taux_occupation"]["infectiologie|1"] == pytest.approx(1)


def test_m7_respects_compatibility_and_unavailable_beds():
    data = _data()
    data["lits"].append(
        {
            "id": "L2",
            "service": "cardiologie",
            "sexe": "F",
            "isolement": True,
        }
    )
    data["compatibilites"] = {
        "P1": {"L1": False, "L2": True},
        "P2": {"L1": True, "L2": False},
    }

    result = solve(data, params={"lits_indisponibles": ["L1"]})

    assert result["solution"]["affectations"] == {"P1": "L2"}
    assert result["solution"]["liste_attente"] == ["P2"]


def test_m7_rejects_unknown_unavailable_bed():
    with pytest.raises(ValueError, match="Lits indisponibles inconnus"):
        solve(_data(), params={"lits_indisponibles": ["L999"]})


def test_m7_rejects_duplicate_patient_ids():
    data = _data()
    data["patients"][1]["id"] = "P1"

    with pytest.raises(ValueError, match="identifiants des patients"):
        solve(data, params={})


def test_m7_page_accepts_simple_form():
    client = create_app().test_client()

    response = client.post(
        "/m7/resultats",
        data={
            "mode": "manual",
            "patient_id": ["P1"],
            "patient_service": ["cardiologie"],
            "patient_urgency": ["3"],
            "patient_gender": ["F"],
            "patient_isolation": ["false"],
            "patient_stay": ["2"],
            "patient_arrival": ["1"],
            "patient_wait": ["1"],
            "patient_care_level": ["1"],
            "patient_care_hours": ["1"],
            "patient_equipment": [""],
            "bed_id": ["L1"],
            "bed_hospital_id": ["H1"],
            "bed_service": ["cardiologie"],
            "bed_room_id": ["R1"],
            "bed_isolation": ["false"],
            "bed_equipment": [""],
            "bed_care_level": ["2"],
            "bed_available": ["true"],
            "bed_occupied": ["false"],
            "bed_unavailable_days": [""],
            "bed_cost": ["0"],
            "horizon_jours": ["3"],
            "fermetures_lits": [""],
            "capacite_chambres": ['{"R1":1}'],
            "capacite_soins": [""],
            "capacite_equipements": [""],
        },
    )

    assert response.status_code == 200
    assert "P1".encode() in response.data
    assert "L1".encode() in response.data
    assert b"R\xc3\xa9sultats de l'affectation dynamique" in response.data


def test_m7_input_page_has_two_numbered_tabs():
    client = create_app().test_client()

    response = client.get("/m7/")

    assert response.status_code == 200
    assert b"1. Saisie manuelle" in response.data
    assert b"2. Import CSV / JSON" in response.data
    assert b"role=\"tablist\"" in response.data


def test_m7_results_get_returns_to_input_page():
    client = create_app().test_client()

    response = client.get("/m7/resultats")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/m7/")


def test_m7_dynamic_model_respects_length_of_stay_and_bed_closure():
    data = {
        "patients": [
            {
                "id": "P1",
                "service": "cardiologie",
                "urgency": 5,
                "arrival_day": 1,
                "stay_duration": 2,
                "max_wait": 2,
            },
            {
                "id": "P2",
                "service": "cardiologie",
                "urgency": 1,
                "arrival_day": 1,
                "stay_duration": 1,
                "max_wait": 3,
            },
        ],
        "lits": [
            {
                "id": "L1",
                "service": "cardiologie",
                "available": True,
                "assignment_cost": 0,
            }
        ],
    }

    result = solve(
        data,
        params={"horizon_jours": 4, "fermetures_lits": {"L1": [1]}},
    )

    assert result["solution"]["dates_admission"] == {"P1": 2, "P2": 4}
    assert result["solution"]["occupation_par_service_jour"]["cardiologie|2"] == 1
    assert result["solution"]["occupation_par_service_jour"]["cardiologie|3"] == 1
    assert result["solution"]["occupation_par_service_jour"]["cardiologie|4"] == 1


def test_m7_urgency_has_priority_over_assignment_cost():
    data = {
        "patients": [
            {
                "id": "urgent",
                "service": "urgences",
                "urgency": 10,
                "arrival_day": 1,
                "stay_duration": 1,
                "max_wait": 0,
            },
            {
                "id": "normal",
                "service": "urgences",
                "urgency": 1,
                "arrival_day": 1,
                "stay_duration": 1,
                "max_wait": 0,
            },
        ],
        "lits": [
            {
                "id": "L1",
                "service": "urgences",
                "available": True,
                "assignment_cost": 100,
            }
        ],
    }

    result = solve(data, params={"horizon_jours": 1})

    assert result["solution"]["affectations"] == {"urgent": "L1"}
    assert result["solution"]["liste_attente"] == ["normal"]


def test_m7_isolation_patient_uses_room_as_single_occupancy():
    data = {
        "patients": [
            {
                "id": "P-ISO",
                "service": "infectiologie",
                "urgency": 5,
                "arrival_day": 1,
                "stay_duration": 1,
                "max_wait": 1,
                "isolation_required": True,
            },
            {
                "id": "P-NORMAL",
                "service": "infectiologie",
                "urgency": 1,
                "arrival_day": 1,
                "stay_duration": 1,
                "max_wait": 1,
            },
        ],
        "lits": [
            {
                "id": "L-ISO",
                "service": "infectiologie",
                "room_id": "R1",
                "isolation": True,
            },
            {
                "id": "L-NORMAL",
                "service": "infectiologie",
                "room_id": "R1",
                "isolation": False,
            },
        ],
        "capacite_chambres": {"R1": 2},
    }

    result = solve(data, params={"horizon_jours": 2})

    admissions = result["solution"]["dates_admission"]
    assert set(admissions) == {"P-ISO", "P-NORMAL"}
    assert admissions["P-ISO"] != admissions["P-NORMAL"]


def test_m7_staff_capacity_can_leave_patient_waiting():
    data = {
        "patients": [
            {
                "id": "P1",
                "service": "cardiologie",
                "daily_care_hours": 4,
                "arrival_day": 1,
                "stay_duration": 1,
            }
        ],
        "lits": [{"id": "L1", "service": "cardiologie"}],
        "capacite_soins": {"cardiologie": {"1": 2}},
    }

    result = solve(data, params={"horizon_jours": 1})

    assert result["solution"]["affectations"] == {}
    assert result["solution"]["liste_attente"] == ["P1"]
    assert "Quota d'heures de soins infirmiers dépassé" in result["solution"][
        "motifs_attente"
    ]["P1"]


def test_m7_waiting_reason_explains_missing_required_equipment():
    data = {
        "patients": [
            {
                "id": "P1",
                "service": "cardiologie",
                "required_equipment": ["respirateur"],
            }
        ],
        "lits": [{"id": "L1", "service": "cardiologie", "equipment": []}],
    }

    result = solve(data, params={"horizon_jours": 1})

    assert result["solution"]["motifs_attente"]["P1"] == (
        "Niveau de soins ou équipement (respirateur) insuffisant"
    )


def test_m7_cleaning_blocks_bed_without_counting_patient_as_hospitalized():
    data = {
        "patients": [
            {
                "id": "P1",
                "service": "cardiologie",
                "arrival_day": 1,
                "stay_duration": 1,
                "max_wait": 0,
            }
        ],
        "lits": [
            {
                "id": "L1",
                "service": "cardiologie",
                "cleaning_days": 1,
            }
        ],
    }

    result = solve(data, params={"horizon_jours": 2})

    assert result["solution"]["occupation_par_service_jour"]["cardiologie|2"] == 1
    assert result["solution"]["patients_hospitalises_service_jour"]["cardiologie|2"] == 0


def test_m7_page_accepts_json_file():
    client = create_app().test_client()
    json_content = (
        b'{"patients":[{"id":"P1","service_requis":"cardiologie","sexe":"F",'
        b'"isolement":false}],"lits":[{"id":"L1","service":"cardiologie",'
        b'"sexe":"F","isolement":false}]}'
    )

    response = client.post(
        "/m7/resultats",
        data={
            "mode": "upload",
            "data_file": (BytesIO(json_content), "instance.json"),
            "lits_indisponibles": "",
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 200
    assert "P1".encode() in response.data
    assert "L1".encode() in response.data


def test_m7_results_page_displays_waiting_reason():
    client = create_app().test_client()
    json_content = (
        b'{"patients":[{"id":"P1","service":"cardiologie",'
        b'"required_equipment":["respirateur"]}],'
        b'"lits":[{"id":"L1","service":"cardiologie","equipment":[]}]}'
    )

    response = client.post(
        "/m7/resultats",
        data={
            "mode": "upload",
            "data_file": (BytesIO(json_content), "instance.json"),
            "lits_indisponibles": "",
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 200
    assert "Motif du non-placement".encode() in response.data
    assert "Niveau de soins ou équipement (respirateur) insuffisant".encode() in response.data


def test_m7_page_accepts_csv_file():
    client = create_app().test_client()
    csv_content = (
        b"type,id,service,sexe,isolement,hopital_id,couts_affectation\n"
        b'patient,P1,cardiologie,F,false,,"{""L1"":5}"\n'
        b"lit,L1,cardiologie,F,false,H1,\n"
    )

    response = client.post(
        "/m7/resultats",
        data={
            "mode": "upload",
            "data_file": (BytesIO(csv_content), "instance.csv"),
            "lits_indisponibles": "",
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 200
    assert "P1".encode() in response.data
    assert "L1".encode() in response.data
    assert "5.00".encode() in response.data
