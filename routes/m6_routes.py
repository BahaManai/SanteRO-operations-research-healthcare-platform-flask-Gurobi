"""Routes Flask du module M6 : planning du personnel."""

import csv
import json
import math
import os
from pathlib import Path

from flask import Blueprint, redirect, render_template, request, url_for

from modules.m6_personnel import COUTS_PAR_DEFAUT, HEURES_PAR_DEFAUT, SERVICES, solve

bp = Blueprint("m6", __name__, url_prefix="/m6")
LIBELLES_SERVICES = {"matin": "Matin", "soir": "Soir", "nuit": "Nuit"}
JOURS = ("Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche")
PERSONNEL_CSV = Path(__file__).resolve().parents[1] / "data" / "personnel.csv"
COLONNES_PERSONNEL = ("id", "nom", "prenom", "contrat", "max_jours_semaine", "max_heures_semaine")


def _charger_personnel():
    """Lit le registre commun sans créer d'enregistrements fictifs."""
    if not PERSONNEL_CSV.exists():
        raise FileNotFoundError("Le fichier data/personnel.csv est absent.")
    with PERSONNEL_CSV.open(encoding="utf-8-sig", newline="") as fichier:
        sample = fichier.read(4096)
        fichier.seek(0)
        try:
            dialecte = csv.Sniffer().sniff(sample, delimiters=",;\t") if sample else csv.excel
        except csv.Error:
            dialecte = csv.excel
        lecteur = csv.DictReader(fichier, dialect=dialecte)
        champs = [champ.strip().casefold() for champ in (lecteur.fieldnames or []) if champ]
        if not set(COLONNES_PERSONNEL).issubset(champs):
            raise ValueError("Le registre CSV doit contenir id, nom, prenom, contrat, max_jours_semaine et max_heures_semaine.")
        lignes = list(lecteur)
    resultat = []
    for ligne in lignes:
        ligne = {str(k).strip().casefold(): (v or "").strip() for k, v in ligne.items() if k}
        identifiant = ligne.get("id", "")
        if not identifiant:
            raise ValueError("Chaque infirmier du registre doit avoir un identifiant.")
        try:
            max_jours = int(ligne["max_jours_semaine"])
            max_heures = float(ligne["max_heures_semaine"])
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Les limites hebdomadaires de {identifiant} sont invalides.") from exc
        if not ligne.get("nom") or not ligne.get("prenom") or not ligne.get("contrat"):
            raise ValueError(f"Le nom, le prénom et le contrat de {identifiant} sont obligatoires.")
        if not 0 <= max_jours <= 5 or not math.isfinite(max_heures) or max_heures < 0:
            raise ValueError(f"Les limites hebdomadaires de {identifiant} sont hors plage.")
        resultat.append({
            "id": identifiant,
            "nom": ligne.get("nom", ""),
            "prenom": ligne.get("prenom", ""),
            "contrat": ligne["contrat"],
            "indisponibilites": [],
            "max_jours_semaine": max_jours,
            "max_heures_semaine": max_heures,
        })
    ids = [personne["id"] for personne in resultat]
    if len(ids) != len(set(ids)):
        raise ValueError("Le registre contient des identifiants en double.")
    return resultat


def _enregistrer_personnel(formulaire):
    """Ajoute ou modifie un infirmier dans le registre CSV de M6."""
    action = formulaire.get("personnel_action", "ajouter")
    identifiant = formulaire.get("id", "").strip()
    nom = formulaire.get("nom", "").strip()
    prenom = formulaire.get("prenom", "").strip()
    contrat = formulaire.get("contrat", "").strip()
    try:
        max_jours = int(formulaire.get("max_jours_semaine", ""))
        max_heures = float(formulaire.get("max_heures_semaine", ""))
    except (TypeError, ValueError) as exc:
        raise ValueError("Saisissez des limites hebdomadaires valides.") from exc
    if not all((identifiant, nom, prenom, contrat)):
        raise ValueError("Tous les champs sont obligatoires.")
    if not 0 <= max_jours <= 5:
        raise ValueError("Le maximum est de cinq jours par semaine.")
    if not math.isfinite(max_heures) or max_heures < 0:
        raise ValueError("Le maximum d’heures doit être un nombre positif ou nul.")

    try:
        personnel = _charger_personnel()
    except FileNotFoundError:
        personnel = []
    index = next((i for i, personne in enumerate(personnel) if personne["id"] == identifiant), None)
    if action == "modifier":
        original_id = formulaire.get("original_id", "").strip()
        index = next((i for i, personne in enumerate(personnel) if personne["id"] == original_id), None)
        if index is None:
            raise ValueError("Cet infirmier n’existe plus dans le registre. Actualisez la page.")
        if identifiant != original_id and any(p["id"] == identifiant for p in personnel):
            raise ValueError("Cet identifiant est déjà utilisé par un autre infirmier.")
        if identifiant != original_id:
            raise ValueError("L’identifiant technique ne peut pas être modifié.")
        personnel[index] = {"id": original_id, "nom": nom, "prenom": prenom,
                            "contrat": contrat, "max_jours_semaine": max_jours,
                            "max_heures_semaine": max_heures, "indisponibilites": []}
        message = "modifie"
    elif action == "ajouter":
        if index is not None:
            raise ValueError("Cet identifiant existe déjà. Choisissez un identifiant unique.")
        personnel.append({"id": identifiant, "nom": nom, "prenom": prenom,
                          "contrat": contrat, "max_jours_semaine": max_jours,
                          "max_heures_semaine": max_heures, "indisponibilites": []})
        message = "ajoute"
    else:
        raise ValueError("Action de gestion du personnel inconnue.")

    temporaire = PERSONNEL_CSV.with_name(PERSONNEL_CSV.name + ".tmp")
    try:
        with temporaire.open("w", encoding="utf-8", newline="") as fichier:
            writer = csv.DictWriter(fichier, fieldnames=COLONNES_PERSONNEL, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(personnel)
            fichier.flush()
            os.fsync(fichier.fileno())
        os.replace(temporaire, PERSONNEL_CSV)
    finally:
        if temporaire.exists():
            temporaire.unlink()
    return message


def _valeur_nombre(formulaire, cle, defaut, entier=False):
    valeur = formulaire.get(cle, str(defaut))
    try:
        return int(valeur) if entier else float(valeur)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Le champ « {cle} » doit contenir une valeur numérique.") from exc


def _personnel_formulaire(formulaire, registre):
    par_id = {personne["id"]: personne for personne in registre}
    ids = formulaire.getlist("infirmier_id[]")
    indisponibilites = formulaire.getlist("indisponibilites[]")
    nombre = len(ids)
    if not nombre or len(indisponibilites) != nombre:
        raise ValueError("Sélectionnez au moins un infirmier du registre.")
    personnel = []
    for i, identifiant in enumerate(ids):
        identifiant = identifiant.strip()
        if identifiant not in par_id:
            raise ValueError("Un infirmier sélectionné n’existe plus dans le registre du personnel.")
        try:
            jours = [int(j.strip()) for j in indisponibilites[i].split(",") if j.strip()]
        except ValueError as exc:
            raise ValueError(f"Vérifiez les indisponibilités de {identifiant}.") from exc
        personne = dict(par_id[identifiant])
        personne["indisponibilites"] = jours
        personnel.append(personne)
    if len({p["id"] for p in personnel}) != len(personnel):
        raise ValueError("Un infirmier ne peut être sélectionné qu’une fois.")
    return personnel


def _etat_initial(registre):
    return {
        "nb_jours": 7, "couts_services": dict(COUTS_PAR_DEFAUT),
        "heures_services": dict(HEURES_PAR_DEFAUT),
        "besoins_min": {s: [2 if s != "nuit" else 1] * 28 for s in SERVICES},
        "infirmiers": [], "penalite_preferences": 10, "preferences_json": "[]",
        "limite_temps": 30, "registre": registre,
    }


@bp.route("/", methods=["GET", "POST"])
def page_m6():
    registre_message = None
    try:
        registre = _charger_personnel()
        if not registre:
            registre_message = "Le registre ne contient encore aucun infirmier. Ajoutez un enregistrement avec le bouton de cette étape."
    except FileNotFoundError:
        registre = []
        registre_message = "data/personnel.csv est absent. Vous pouvez créer le registre en ajoutant votre premier infirmier ici."
    except (OSError, UnicodeError, csv.Error, ValueError) as exc:
        registre = []
        registre_message = f"Le registre du personnel n’a pas pu être lu : {exc}"
    etat = _etat_initial(registre)
    etat["registre_message"] = registre_message
    resultat = erreur = None
    erreur_personnel = None
    formulaire_personnel = {}
    ouvrir_dialogue = False
    if request.method == "POST" and request.form.get("action") == "enregistrer_personnel":
        formulaire_personnel = request.form.to_dict()
        ouvrir_dialogue = True
        try:
            operation = _enregistrer_personnel(request.form)
            return redirect(url_for("m6.page_m6", personnel=operation))
        except (OSError, UnicodeError, csv.Error, ValueError) as exc:
            erreur_personnel = str(exc)
    elif request.method == "POST":
        try:
            nb_jours = _valeur_nombre(request.form, "nb_jours", 7, entier=True)
            if nb_jours not in (7, 28):
                raise ValueError("Choisissez une période de 7 ou 28 jours.")
            personnel = _personnel_formulaire(request.form, registre)
            besoins = {s: [_valeur_nombre(request.form, f"besoin_{s}_{j}", 0, entier=True)
                           for j in range(nb_jours)] for s in SERVICES}
            couts = {s: _valeur_nombre(request.form, f"cout_{s}", COUTS_PAR_DEFAUT[s]) for s in SERVICES}
            heures = {s: _valeur_nombre(request.form, f"heures_{s}", HEURES_PAR_DEFAUT[s]) for s in SERVICES}
            penalite = _valeur_nombre(request.form, "penalite_preferences", 10)
            limite_temps = _valeur_nombre(request.form, "limite_temps", 30)
            prefs_texte = request.form.get("preferences_json", "[]")
            try:
                preferences = json.loads(prefs_texte or "[]")
            except json.JSONDecodeError as exc:
                raise ValueError("Une préférence est invalide. Vérifiez les champs saisis.") from exc
            etat.update(nb_jours=nb_jours, infirmiers=personnel, besoins_min=besoins,
                        couts_services=couts, heures_services=heures,
                        penalite_preferences=penalite, preferences_json=prefs_texte,
                        limite_temps=limite_temps)
            params = {"nb_jours": nb_jours, "nb_infirmiers": len(personnel), "infirmiers": personnel,
                      "besoins_min": besoins, "couts_services": couts, "heures_services": heures,
                      "penalite_preferences": penalite, "preferences": preferences,
                      "limite_temps": limite_temps, "max_jours_semaine": 5, "max_heures_semaine": 40}
            resultat = solve({}, params)
        except (ValueError, RuntimeError) as exc:
            erreur = str(exc)
            try:
                etat["nb_jours"] = int(request.form.get("nb_jours", 7))
            except ValueError:
                pass
            etat["preferences_json"] = request.form.get("preferences_json", "[]")
            etat["infirmiers"] = []
            for identifiant, absences in zip(
                request.form.getlist("infirmier_id[]"),
                request.form.getlist("indisponibilites[]")):
                source = next((p for p in registre if p["id"] == identifiant), {})
                etat["infirmiers"].append({**source, "id": identifiant,
                    "indisponibilites_texte": absences})
            for s in SERVICES:
                etat["couts_services"][s] = request.form.get(f"cout_{s}", COUTS_PAR_DEFAUT[s])
                etat["heures_services"][s] = request.form.get(f"heures_{s}", HEURES_PAR_DEFAUT[s])
                etat["besoins_min"][s] = [request.form.get(f"besoin_{s}_{j}", "0") for j in range(28)]
    messages_personnel = {"ajoute": "L’infirmier a été ajouté au registre.",
                          "modifie": "Les informations de l’infirmier ont été mises à jour."}
    return render_template("m6_personnel.html", etat=etat, resultat=resultat, erreur=erreur,
                           erreur_personnel=erreur_personnel, formulaire_personnel=formulaire_personnel,
                           ouvrir_dialogue=ouvrir_dialogue,
                           succes_personnel=messages_personnel.get(request.args.get("personnel")),
                           services=SERVICES, libelles_services=LIBELLES_SERVICES, jours=JOURS), 200, {
                               "Content-Type": "text/html; charset=utf-8"
                           }
