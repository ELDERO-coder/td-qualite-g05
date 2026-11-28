"""Pure validation helpers shared by the S4 transaction pipeline and its tests."""
import math
import re
import unicodedata
from datetime import date, datetime
from decimal import Decimal, InvalidOperation


def clean(value):
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    value = re.sub(r"\s+", " ", str(value)).strip()
    return value or None


def parse_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    value = clean(value)
    if not value:
        return None
    for pattern in ("%Y-%m-%d", "%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(value, pattern).date()
        except ValueError:
            continue
    return None


def parse_integer(value):
    value = clean(value)
    if not value:
        return None
    try:
        number = Decimal(value)
    except InvalidOperation:
        return None
    if not number.is_finite() or number != number.to_integral_value():
        return None
    return int(number)


def parse_decimal(value):
    value = clean(value)
    if not value:
        return None
    try:
        number = Decimal(value.replace(",", "."))
    except InvalidOperation:
        return None
    return number if number.is_finite() else None


def normalized(value):
    value = clean(value)
    if not value:
        return None
    value = unicodedata.normalize("NFKD", value)
    value = "".join(char for char in value if not unicodedata.combining(char))
    return value.casefold()


def company_name_key(value):
    value = normalized(value)
    if not value:
        return None
    value = value.replace(".", "")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", value)).strip()


def approved_meunier_pair_matches(crm, cif):
    if clean(crm.get("source_id")) != "A-17929" or clean(cif.get("source_id")) != "K385175":
        return False
    if company_name_key(crm.get("identite_normalisee")) != company_name_key(cif.get("identite_normalisee")):
        return False
    exact_fields = (
        ("cp", lambda value: clean(value)),
        ("ville_normalisee", normalized),
        ("adresse_normalisee", normalized),
        ("telephone_normalise", clean),
        ("email_normalise", lambda value: clean(value).casefold() if clean(value) else None),
    )
    return all(
        normalize(crm.get(field)) is not None
        and normalize(crm.get(field)) == normalize(cif.get(field))
        for field, normalize in exact_fields
    )


def assess_contract(row, crm_client_ids, contract_type_codes):
    contract_id = clean(row.get("contrat_id"))
    subscriber_id = clean(row.get("souscripteur_id"))
    insured_id = clean(row.get("assure_id"))
    if insured_id == "0":
        insured_id = None
    contract_type = clean(row.get("code_type"))
    start_date = parse_date(row.get("date_debut"))
    end_date = parse_date(row.get("date_fin"))
    duration = parse_integer(row.get("duree_garantie_mois"))
    premium_raw = clean(row.get("prime_annuelle"))
    premium = parse_decimal(premium_raw)
    last_payment_raw = clean(row.get("date_derniere_cotisation"))
    last_payment = parse_date(last_payment_raw)

    issues = []
    if not contract_id:
        issues.append((None, "IDENTIFIANT_CONTRAT_ABSENT", "Identifiant contrat absent."))
    if start_date is None or end_date is None or end_date <= start_date:
        issues.append(("RQ-001", "RQ-001", "Dates de début/fin absentes ou fin antérieure/égale au début."))
    if duration not in {12, 24, 36, 60}:
        issues.append(("RQ-010", "RQ-010", "Durée de garantie hors domaine [12, 24, 36, 60]."))
    if not contract_type or contract_type not in contract_type_codes:
        issues.append(("RQ-011", "RQ-011", "Type de contrat absent du référentiel."))
    if not subscriber_id or subscriber_id not in crm_client_ids:
        issues.append(("RQ-012", "RQ-012", "Souscripteur absent du référentiel client CRM."))
    if insured_id and insured_id not in crm_client_ids:
        issues.append(("RQ-013", "RQ-013", "Assuré absent du référentiel client CRM; sentinelle 0 exclue."))
    if premium_raw and premium is None:
        issues.append((None, "PRIME_INVALIDE", "Prime annuelle non convertible en décimal."))
    if last_payment_raw and last_payment is None:
        issues.append((None, "COTISATION_DATE_INVALIDE", "Date de dernière cotisation non convertible."))

    return {
        "bronze_row_id": int(row["bronze_row_id"]),
        "contrat_id": contract_id,
        "souscripteur_id": subscriber_id,
        "assure_id": insured_id,
        "code_type": contract_type,
        "date_debut": start_date,
        "date_fin": end_date,
        "duree_garantie_mois": duration,
        "prime_annuelle": premium,
        "date_derniere_cotisation": last_payment,
    }, issues


def assess_claim(row, raw_contract, accepted_contract_ids):
    sinistre_id = clean(row.get("sinistre_id"))
    contract_id = clean(row.get("contrat_id"))
    event_date = parse_date(row.get("date_survenance"))
    declaration_date = parse_date(row.get("date_declaration"))
    issues = []

    if not contract_id or raw_contract is None:
        issues.append((None, "CONTRAT_ABSENT", "Aucun contrat source correspondant au sinistre."))
    elif contract_id not in accepted_contract_ids:
        issues.append((None, "CONTRAT_EN_ATTENTE", "Contrat parent placé en quarantaine; sinistre conservé en Bronze."))

    if raw_contract is not None:
        start_date = parse_date(raw_contract.get("date_debut"))
        end_date = parse_date(raw_contract.get("date_fin"))
        if event_date is None or start_date is None or end_date is None or not start_date <= event_date <= end_date:
            issues.append(("RQ-017", "RQ-017", "Date de survenance absente ou hors période de garantie."))

    values = {
        "bronze_row_id": int(row["bronze_row_id"]),
        "sinistre_id": sinistre_id,
        "contrat_id": contract_id,
        "date_survenance": event_date,
        "date_declaration": declaration_date,
        "type_sinistre": clean(row.get("type_sinistre")),
        "montant_estime": parse_decimal(row.get("montant_estime")),
        "adresse_sinistre": clean(row.get("adresse_sinistre")),
        "cp_sinistre": clean(row.get("cp_sinistre")),
        "ville_sinistre": clean(row.get("ville_sinistre")),
        "canal_saisie": clean(row.get("canal_saisie")),
    }
    if not sinistre_id:
        issues.append((None, "IDENTIFIANT_SINISTRE_ABSENT", "Identifiant sinistre absent."))
    if values["date_declaration"] is None and clean(row.get("date_declaration")):
        issues.append((None, "DATE_DECLARATION_INVALIDE", "Date de déclaration non convertible."))
    if values["montant_estime"] is None and clean(row.get("montant_estime")):
        issues.append((None, "MONTANT_INVALIDE", "Montant estimé non convertible en décimal."))
    return values, issues
