"""Tests du modèle et de l'interface Flask du module M6."""

import pytest

from modules.m6_personnel import SERVICES, solve


EXPECTED_KEYS = {"statut", "objectif", "solution", "temps"}


def _parametres(nb_infirmiers=3, nb_jours=7, besoins=None, **supplement):
    params = {
        "nb_infirmiers": nb_infirmiers,
        "nb_jours": nb_jours,
        "besoins_min": besoins or {},
        "limite_temps": 10,
        "nb_workers": 1,
    }
    params.update(supplement)
    return params


def test_solve_refuse_une_periode_non_supportee_sans_solveur():
    with pytest.raises(ValueError, match="7 ou 28"):
        solve({}, {"nb_infirmiers": 3, "nb_jours": 14})


def test_solve_refuse_plus_de_cinq_jours_par_semaine():
    with pytest.raises(ValueError, match="deux repos"):
        solve({}, _parametres(max_jours_semaine=6))


def test_solve_contrat_et_couverture():
    pytest.importorskip("ortools")
    besoins = {"matin": [1] * 7, "soir": [0] * 7, "nuit": [1, 0, 0, 0, 0, 0, 0]}
    resultat = solve({}, _parametres(3, besoins=besoins))

    assert EXPECTED_KEYS.issubset(resultat)
    assert resultat["statut"] in {"optimal", "faisable"}
    assert resultat["temps"] >= 0
    assert len(resultat["solution"]["planning"]) == 3
    planning = {ligne["infirmier"]: ligne["jours"] for ligne in resultat["solution"]["planning"]}
    for jour in range(7):
        assert sum(lignes[jour] == "matin" for lignes in planning.values()) >= 1
        assert sum(lignes[jour] == "nuit" for lignes in planning.values()) >= besoins["nuit"][jour]
    for jours in planning.values():
        assert sum(service is not None for service in jours) <= 5
        for jour in range(6):
            if jours[jour] == "nuit":
                assert jours[jour + 1] is None


def test_solve_retourne_infaisable_si_la_couverture_est_impossible():
    pytest.importorskip("ortools")
    besoins = {"matin": [2, 0, 0, 0, 0, 0, 0]}
    resultat = solve({}, _parametres(1, besoins=besoins))
    assert resultat["statut"] == "infaisable"
    assert EXPECTED_KEYS.issubset(resultat)


def test_couts_et_preferences_sont_configurables():
    pytest.importorskip("ortools")
    besoins = {"matin": [1, 0, 0, 0, 0, 0, 0]}
    params = _parametres(
        2,
        besoins=besoins,
        couts_services={"matin": 2, "soir": 3, "nuit": 4},
        preferences=[{"infirmier": "I1", "jour": 0, "service": "matin", "souhaite": True}],
        penalite_preferences=8,
    )
    resultat = solve({}, params)
    assert resultat["statut"] == "optimal"
    assert resultat["objectif"] == pytest.approx(2)


def test_route_affiche_formulaire_et_transmet_les_parametres(monkeypatch):
    pytest.importorskip("flask")
    from app import create_app
    from routes import m6_routes

    app = create_app()
    reponses = []
    monkeypatch.setattr(m6_routes, "_charger_personnel", lambda: [
        {"id": "I1", "nom": "Test", "prenom": "Infirmier", "contrat": "Temps partiel",
         "indisponibilites": [], "max_jours_semaine": 4, "max_heures_semaine": 32}
    ])

    def faux_solve(data, params):
        reponses.append((data, params))
        return {"statut": "infaisable", "objectif": 0.0, "solution": {}, "temps": 0.01}

    monkeypatch.setattr(m6_routes, "solve", faux_solve)
    client = app.test_client()
    page = client.get("/m6/")
    assert page.status_code == 200
    assert page.content_type == "text/html; charset=utf-8"
    assert "Équipe à planifier" in page.get_data(as_text=True)
    assert "Période" in page.get_data(as_text=True)
    assert "Ã‰quipe" not in page.get_data(as_text=True)
    assert "Générer le planning" in page.get_data(as_text=True)
    assert "+ Ajouter un infirmier" in page.get_data(as_text=True)
    assert "Modifier" in page.get_data(as_text=True)
    assert 'data-contract="Temps partiel"' in page.get_data(as_text=True)
    assert 'data-days-max="4"' in page.get_data(as_text=True)
    assert 'data-hours-max="32"' in page.get_data(as_text=True)

    formulaire = {
        "nb_jours": "7",
        "limite_temps": "5",
        "cout_matin": "1",
        "cout_soir": "1.15",
        "cout_nuit": "1.5",
        "heures_matin": "8",
        "heures_soir": "8",
        "heures_nuit": "8",
        "penalite_preferences": "10",
        "infirmier_id[]": ["I1"],
        "indisponibilites[]": ["2,5"],
        # Même si un client envoie ces anciens champs, le backend doit utiliser le registre.
        "contrat[]": ["Contrat falsifié"],
        "max_jours[]": ["1"],
        "max_heures[]": ["8"],
    }
    for service in SERVICES:
        for jour in range(28):
            formulaire[f"besoin_{service}_{jour}"] = "0"
    formulaire["besoin_matin_0"] = "1"
    reponse = client.post("/m6/", data=formulaire)
    assert reponse.status_code == 200
    assert len(reponses) == 1
    data, params = reponses[0]
    assert data == {}
    assert params["infirmiers"][0]["id"] == "I1"
    assert params["infirmiers"][0]["contrat"] == "Temps partiel"
    assert params["infirmiers"][0]["max_jours_semaine"] == 4
    assert params["infirmiers"][0]["max_heures_semaine"] == 32
    assert params["infirmiers"][0]["indisponibilites"] == [2, 5]
    assert params["nb_jours"] == 7
    assert params["besoins_min"]["matin"][0] == 1


def test_charge_registre_utf8_avec_bom_et_separateur_semicolon(tmp_path, monkeypatch):
    from app import create_app
    from routes import m6_routes

    registre = tmp_path / "personnel.csv"
    registre.write_text(
        "id;nom;prenom;contrat;max_jours_semaine;max_heures_semaine\n"
        "IDE-01;García;Élodie;Temps plein;5;40\n",
        encoding="utf-8-sig",
    )
    monkeypatch.setattr(m6_routes, "PERSONNEL_CSV", registre)

    personnes = m6_routes._charger_personnel()

    assert len(personnes) == 1
    assert personnes[0]["id"] == "IDE-01"
    assert personnes[0]["nom"] == "García"
    assert personnes[0]["prenom"] == "Élodie"
    assert personnes[0]["contrat"] == "Temps plein"
    assert personnes[0]["max_jours_semaine"] == 5
    assert personnes[0]["max_heures_semaine"] == 40
    page = create_app().test_client().get("/m6/")
    assert page.status_code == 200
    assert "IDE-01" in page.get_data(as_text=True)
    assert "Registre du personnel à compléter" not in page.get_data(as_text=True)


def test_registre_absent_est_explique_sans_personnel_fictif(monkeypatch):
    from app import create_app
    from routes import m6_routes

    def registre_absent():
        raise FileNotFoundError("Le fichier data/personnel.csv est absent.")

    monkeypatch.setattr(m6_routes, "_charger_personnel", registre_absent)
    page = create_app().test_client().get("/m6/")

    assert page.status_code == 200
    contenu = page.get_data(as_text=True)
    assert "data/personnel.csv est absent" in contenu
    assert "data/personnel.csv" in contenu
    assert "I1" not in contenu


def test_selection_multiple_conserve_ids_et_limites():
    from routes.m6_routes import _personnel_formulaire
    from werkzeug.datastructures import MultiDict

    registre = [
        {"id": "IDE-01", "contrat": "A", "max_jours_semaine": 5, "max_heures_semaine": 40,
         "nom": "Ben Ali", "prenom": "Sana"},
        {"id": "IDE-02", "contrat": "B", "max_jours_semaine": 4, "max_heures_semaine": 32,
         "nom": "Trabelsi", "prenom": "Meriem"},
    ]
    formulaire = MultiDict([
        ("infirmier_id[]", "IDE-01"), ("infirmier_id[]", "IDE-02"),
        ("indisponibilites[]", ""), ("indisponibilites[]", "2"),
    ])

    resultat = _personnel_formulaire(formulaire, registre)

    assert [p["id"] for p in resultat] == ["IDE-01", "IDE-02"]
    assert [p["contrat"] for p in resultat] == ["A", "B"]
    assert [p["max_jours_semaine"] for p in resultat] == [5, 4]
    assert [p["max_heures_semaine"] for p in resultat] == [40.0, 32.0]
    assert [p["indisponibilites"] for p in resultat] == [[], [2]]


def test_ajout_modification_et_detection_doublons_csv(tmp_path, monkeypatch):
    from routes import m6_routes

    registre = tmp_path / "personnel.csv"
    registre.write_text(
        "id,nom,prenom,contrat,max_jours_semaine,max_heures_semaine\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(m6_routes, "PERSONNEL_CSV", registre)
    ajout = {"personnel_action": "ajouter", "id": "IDE-01", "nom": "Ben Ali",
             "prenom": "Sana", "contrat": "Temps plein", "max_jours_semaine": "5",
             "max_heures_semaine": "40"}

    assert m6_routes._enregistrer_personnel(ajout) == "ajoute"
    assert registre.read_text(encoding="utf-8").count("IDE-01") == 1
    with pytest.raises(ValueError, match="existe déjà"):
        m6_routes._enregistrer_personnel(ajout)

    ajout_second = {**ajout, "id": "IDE-02", "nom": "Trabelsi"}
    m6_routes._enregistrer_personnel(ajout_second)
    modification = {**ajout_second, "action": "enregistrer_personnel", "personnel_action": "modifier",
                    "original_id": "IDE-02", "prenom": "Meriem", "max_heures_semaine": "36"}
    assert m6_routes._enregistrer_personnel(modification) == "modifie"
    personnes = m6_routes._charger_personnel()
    assert [p["id"] for p in personnes] == ["IDE-01", "IDE-02"]
    assert personnes[1]["prenom"] == "Meriem"
    assert personnes[1]["max_heures_semaine"] == 36

    doublon = {**modification, "id": "IDE-01"}
    with pytest.raises(ValueError, match="déjà utilisé"):
        m6_routes._enregistrer_personnel(doublon)


def test_interface_enregistre_et_recharge_un_infirmier(tmp_path, monkeypatch):
    from app import create_app
    from routes import m6_routes

    registre = tmp_path / "personnel.csv"
    registre.write_text(
        "id,nom,prenom,contrat,max_jours_semaine,max_heures_semaine\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(m6_routes, "PERSONNEL_CSV", registre)
    client = create_app().test_client()
    ajout = {"action": "enregistrer_personnel", "personnel_action": "ajouter", "id": "IDE-77",
             "nom": "Khalfallah", "prenom": "Amel", "contrat": "Temps plein",
             "max_jours_semaine": "5", "max_heures_semaine": "40"}

    reponse = client.post("/m6/", data=ajout, follow_redirects=True)
    assert reponse.status_code == 200
    assert "IDE-77" in reponse.get_data(as_text=True)
    assert "L’infirmier a été ajouté au registre." in reponse.get_data(as_text=True)

    modification = {**ajout, "personnel_action": "modifier", "original_id": "IDE-77",
                    "prenom": "Amel-Sana", "max_heures_semaine": "36"}
    reponse = client.post("/m6/", data=modification, follow_redirects=True)
    assert "Amel-Sana" in reponse.get_data(as_text=True)
    assert len(m6_routes._charger_personnel()) == 1
