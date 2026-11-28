# -*- coding: utf-8 -*-
"""Construit Silver/Gold contrat-sinistre et met en attente les lignes non certifiables."""
import argparse
import os

import pandas as pd
from sqlalchemy import create_engine, text

from transaction_quality import assess_claim, assess_contract, clean

DEFAULT_BATCH = "L-2026-10-14"
DEFAULT_URL = os.environ.get("DQ_DB_URL", "******mariadb:3306/crm")
CONTRACT_RULES = ("RQ-001", "RQ-010", "RQ-011", "RQ-012", "RQ-013")


def append_quarantine(rows, batch_id, entity, source_id, bronze_id, issues):
    for rule_id, code, message in issues:
        rows.append({
            "batch_id": batch_id,
            "entite": entity,
            "source_systeme": "crm",
            "source_id": clean(source_id) or f"BRONZE-{bronze_id}",
            "bronze_row_id": int(bronze_id),
            "rule_id": rule_id,
            "motif_code": code,
            "motif": message,
        })


def record_measure(connection, batch_id, layer, rule_id, target, tested, failures):
    connection.execute(text("""
        INSERT INTO dq.dq_history
            (batch_id, couche, rule_id, table_cible, nb_testees, nb_echecs)
        VALUES (:batch, :layer, :rule, :target, :tested, :failures)
    """), {
        "batch": batch_id, "layer": layer, "rule": rule_id, "target": target,
        "tested": int(tested), "failures": int(failures),
    })


def required_tables_exist(connection):
    required = {
        ("dq", "quarantaine"),
        ("silver", "contrat"),
        ("silver", "sinistre"),
        ("gold", "contrat_certifie"),
        ("gold", "sinistre_certifie"),
    }
    found = {
        (row["table_schema"], row["table_name"])
        for row in connection.execute(text("""
            SELECT table_schema, table_name
            FROM information_schema.tables
            WHERE (table_schema, table_name) IN (
                ('dq', 'quarantaine'),
                ('silver', 'contrat'),
                ('silver', 'sinistre'),
                ('gold', 'contrat_certifie'),
                ('gold', 'sinistre_certifie')
            )
        """)).mappings()
    }
    missing = sorted(required - found)
    if missing:
        names = ", ".join(f"{schema}.{table}" for schema, table in missing)
        raise RuntimeError(
            f"Schéma S4 transactionnel absent ({names}). "
            "Appliquer initdb/03_s4_transaction_layers.sql avant le pipeline."
        )


def load_reference_data(engine, batch_id):
    params = {"batch": batch_id}
    contracts = pd.read_sql(text("""
        SELECT bronze_row_id, contrat_id, souscripteur_id, assure_id, code_type,
               date_debut, date_fin, duree_garantie_mois, prime_annuelle,
               date_derniere_cotisation
        FROM bronze.crm_contrat
        WHERE _batch_id=:batch
        ORDER BY bronze_row_id
    """), engine, params=params).to_dict(orient="records")
    claims = pd.read_sql(text("""
        SELECT bronze_row_id, sinistre_id, contrat_id, date_survenance,
               date_declaration, type_sinistre, montant_estime, adresse_sinistre,
               cp_sinistre, ville_sinistre, canal_saisie
        FROM bronze.crm_sinistre
        WHERE _batch_id=:batch
        ORDER BY bronze_row_id
    """), engine, params=params).to_dict(orient="records")
    with engine.connect() as connection:
        client_ids = {
            clean(row[0]) for row in connection.execute(text("SELECT client_id FROM crm.client"))
            if clean(row[0])
        }
        type_codes = {
            clean(row[0]) for row in connection.execute(text("SELECT code_type FROM crm.type_contrat"))
            if clean(row[0])
        }
        gold_clients = {
            clean(row["source_id"]): clean(row["cli_id"])
            for row in connection.execute(text("""
                SELECT source_id, cli_id FROM gold.xref_identifiants
                WHERE source_systeme='crm'
            """)).mappings()
            if clean(row["source_id"]) and clean(row["cli_id"])
        }
        required_tables_exist(connection)
    return contracts, claims, client_ids, type_codes, gold_clients


def prepare_rows(contracts, claims, client_ids, type_codes, gold_clients, batch_id):
    quarantine = []
    silver_contracts = []
    contract_raw_by_id = {}
    contract_values_by_id = {}
    contract_issues_by_id = {}
    issue_counts = {rule: 0 for rule in (*CONTRACT_RULES, "RQ-017")}

    for source in contracts:
        contract_id = clean(source.get("contrat_id"))
        if contract_id and contract_id in contract_raw_by_id:
            raise RuntimeError(f"Identifiant contrat dupliqué dans Bronze: {contract_id}")
        values, issues = assess_contract(source, client_ids, type_codes)
        issue_rule_ids = {rule_id for rule_id, _, _ in issues}
        if (
            values["souscripteur_id"]
            and values["souscripteur_id"] not in gold_clients
            and "RQ-012" not in issue_rule_ids
        ):
            issues.append(("RQ-012", "RQ-012_GOLD", "Souscripteur sans identifiant Gold CRM."))
        if (
            values["assure_id"]
            and values["assure_id"] not in gold_clients
            and "RQ-013" not in issue_rule_ids
        ):
            issues.append(("RQ-013", "RQ-013_GOLD", "Assuré sans identifiant Gold CRM."))
        if contract_id:
            contract_raw_by_id[contract_id] = source
            contract_values_by_id[contract_id] = values
            contract_issues_by_id[contract_id] = issues
        for rule_id, _, _ in issues:
            if rule_id in issue_counts:
                issue_counts[rule_id] += 1
        if issues:
            append_quarantine(
                quarantine, batch_id, "contrat", contract_id,
                source["bronze_row_id"], issues,
            )
            continue
        values["_batch_id"] = batch_id
        silver_contracts.append(values)

    accepted_contract_ids = {row["contrat_id"] for row in silver_contracts}
    silver_claims = []
    for source in claims:
        contract_id = clean(source.get("contrat_id"))
        raw_contract = contract_raw_by_id.get(contract_id)
        values, issues = assess_claim(source, raw_contract, accepted_contract_ids)
        for rule_id, _, _ in issues:
            if rule_id == "RQ-017":
                issue_counts[rule_id] += 1
        if issues:
            append_quarantine(
                quarantine, batch_id, "sinistre", values["sinistre_id"],
                source["bronze_row_id"], issues,
            )
            continue
        values["_batch_id"] = batch_id
        silver_claims.append(values)

    return (
        silver_contracts, silver_claims, quarantine, contract_raw_by_id,
        contract_values_by_id, issue_counts,
    )


def delete_batch(connection, batch_id):
    for table in (
        "gold.sinistre_certifie",
        "gold.contrat_certifie",
        "silver.sinistre",
        "silver.contrat",
    ):
        connection.execute(text(f"DELETE FROM {table} WHERE _batch_id=:batch"), {"batch": batch_id})
    connection.execute(text("""
        DELETE FROM dq.quarantaine
        WHERE batch_id=:batch AND entite IN ('contrat', 'sinistre')
    """), {"batch": batch_id})


def build_gold_contracts(silver_contracts, gold_clients, batch_id):
    rows = []
    for source in silver_contracts:
        record = dict(source)
        record["souscripteur_cli_id"] = gold_clients[record.pop("souscripteur_id")]
        insured_id = record.pop("assure_id")
        record["assure_cli_id"] = gold_clients.get(insured_id) if insured_id else None
        rows.append(record)
    return pd.DataFrame(rows, columns=[
        "bronze_row_id", "silver_row_id", "contrat_id", "code_type", "date_debut", "date_fin",
        "duree_garantie_mois", "prime_annuelle", "date_derniere_cotisation",
        "_batch_id", "souscripteur_cli_id", "assure_cli_id",
    ])


def measure_lineage(connection, batch_id):
    checks = (
        (
            "silver.client.crm",
            """
            SELECT COUNT(*) AS tested,
                   COALESCE(SUM(b.bronze_row_id IS NULL), 0) AS failures
            FROM silver.client s
            LEFT JOIN bronze.crm_client b
              ON b.bronze_row_id=s.bronze_row_id AND b._batch_id=s._batch_id
             AND b.client_id=s.source_id
            WHERE s._batch_id=:batch AND s.source_systeme='crm'
            """,
        ),
        (
            "silver.client.cif",
            """
            SELECT COUNT(*) AS tested,
                   COALESCE(SUM(b.bronze_row_id IS NULL), 0) AS failures
            FROM silver.client s
            LEFT JOIN bronze.cif_clients b
              ON b.bronze_row_id=s.bronze_row_id AND b._batch_id=s._batch_id
             AND b.column0=s.source_id
            WHERE s._batch_id=:batch AND s.source_systeme='cif'
            """,
        ),
        (
            "gold.xref_identifiants",
            """
            SELECT COUNT(*) AS tested,
                   COALESCE(SUM(
                       s.silver_row_id IS NULL
                       OR (x.source_systeme='crm' AND bcrm.bronze_row_id IS NULL)
                       OR (x.source_systeme='cif' AND bcif.bronze_row_id IS NULL)
                       OR x.source_systeme NOT IN ('crm', 'cif')
                   ), 0) AS failures
            FROM gold.xref_identifiants x
            JOIN gold.client_unique g
              ON g.cli_id=x.cli_id AND g._batch_id=:batch
            LEFT JOIN silver.client s
              ON s.silver_row_id=x.silver_row_id
             AND s.bronze_row_id=x.bronze_row_id
             AND s.source_systeme=x.source_systeme
             AND s.source_id=x.source_id
             AND s._batch_id=g._batch_id
            LEFT JOIN bronze.crm_client bcrm
              ON x.source_systeme='crm' AND bcrm.bronze_row_id=x.bronze_row_id
             AND bcrm._batch_id=g._batch_id AND bcrm.client_id=x.source_id
            LEFT JOIN bronze.cif_clients bcif
              ON x.source_systeme='cif' AND bcif.bronze_row_id=x.bronze_row_id
             AND bcif._batch_id=g._batch_id AND bcif.column0=x.source_id
            """,
        ),
        (
            "gold.client_unique",
            """
            SELECT COUNT(*) AS tested,
                   COALESCE(SUM(NOT EXISTS (
                       SELECT 1 FROM gold.xref_identifiants x WHERE x.cli_id=g.cli_id
                   )), 0) AS failures
            FROM gold.client_unique g
            WHERE g._batch_id=:batch
            """,
        ),
        (
            "silver.contrat",
            """
            SELECT COUNT(*) AS tested,
                   COALESCE(SUM(b.bronze_row_id IS NULL), 0) AS failures
            FROM silver.contrat s
            LEFT JOIN bronze.crm_contrat b
              ON b.bronze_row_id=s.bronze_row_id AND b._batch_id=s._batch_id
            WHERE s._batch_id=:batch
            """,
        ),
        (
            "silver.sinistre",
            """
            SELECT COUNT(*) AS tested,
                   COALESCE(SUM(b.bronze_row_id IS NULL), 0) AS failures
            FROM silver.sinistre s
            LEFT JOIN bronze.crm_sinistre b
              ON b.bronze_row_id=s.bronze_row_id AND b._batch_id=s._batch_id
            WHERE s._batch_id=:batch
            """,
        ),
        (
            "gold.contrat_certifie",
            """
            SELECT COUNT(*) AS tested,
                   COALESCE(SUM(
                       s.silver_row_id IS NULL OR s.bronze_row_id<>g.bronze_row_id
                       OR b.bronze_row_id IS NULL
                   ), 0) AS failures
            FROM gold.contrat_certifie g
            LEFT JOIN silver.contrat s
              ON s.silver_row_id=g.silver_row_id AND s._batch_id=g._batch_id
            LEFT JOIN bronze.crm_contrat b
              ON b.bronze_row_id=g.bronze_row_id AND b._batch_id=g._batch_id
            WHERE g._batch_id=:batch
            """,
        ),
        (
            "gold.sinistre_certifie",
            """
            SELECT COUNT(*) AS tested,
                   COALESCE(SUM(
                       s.silver_row_id IS NULL OR s.bronze_row_id<>g.bronze_row_id
                       OR b.bronze_row_id IS NULL
                   ), 0) AS failures
            FROM gold.sinistre_certifie g
            LEFT JOIN silver.sinistre s
              ON s.silver_row_id=g.silver_row_id AND s._batch_id=g._batch_id
            LEFT JOIN bronze.crm_sinistre b
              ON b.bronze_row_id=g.bronze_row_id AND b._batch_id=g._batch_id
            WHERE g._batch_id=:batch
            """,
        ),
    )
    for target, query in checks:
        result = connection.execute(text(query), {"batch": batch_id}).mappings().one()
        record_measure(
            connection, batch_id, "SILVER", "RQ-023", target,
            result["tested"], result["failures"],
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch-id", default=DEFAULT_BATCH)
    parser.add_argument("--url", default=DEFAULT_URL)
    args = parser.parse_args()
    engine = create_engine(args.url)
    (
        contracts, claims, client_ids, type_codes, gold_clients,
    ) = load_reference_data(engine, args.batch_id)
    (
        silver_contracts, silver_claims, quarantine, contract_raw_by_id,
        contract_values_by_id, issue_counts,
    ) = prepare_rows(contracts, claims, client_ids, type_codes, gold_clients, args.batch_id)

    quarantined_contract_rows = {
        row["bronze_row_id"] for row in quarantine if row["entite"] == "contrat"
    }
    quarantined_claim_rows = {
        row["bronze_row_id"] for row in quarantine if row["entite"] == "sinistre"
    }
    if len(contracts) != len(silver_contracts) + len(quarantined_contract_rows):
        raise RuntimeError("Conservation contrat invalide: Bronze != Silver accepté + quarantaine.")
    if len(claims) != len(silver_claims) + len(quarantined_claim_rows):
        raise RuntimeError("Conservation sinistre invalide: Bronze != Silver accepté + quarantaine.")

    silver_contract_frame = pd.DataFrame(silver_contracts)
    silver_claim_frame = pd.DataFrame(silver_claims)
    quarantine_frame = pd.DataFrame(quarantine, columns=[
        "batch_id", "entite", "source_systeme", "source_id", "bronze_row_id",
        "rule_id", "motif_code", "motif",
    ])
    with engine.begin() as connection:
        delete_batch(connection, args.batch_id)
        if not silver_contract_frame.empty:
            silver_contract_frame.to_sql(
                "contrat", connection, schema="silver", if_exists="append",
                index=False, method="multi", chunksize=500,
            )
        if not quarantine_frame.empty:
            quarantine_frame.to_sql(
                "quarantaine", connection, schema="dq", if_exists="append",
                index=False, method="multi", chunksize=500,
            )

        silver_contracts_with_ids = pd.read_sql(text("""
            SELECT silver_row_id, bronze_row_id, contrat_id, souscripteur_id, assure_id,
                   code_type, date_debut, date_fin, duree_garantie_mois,
                   prime_annuelle, date_derniere_cotisation, _batch_id
            FROM silver.contrat
            WHERE _batch_id=:batch ORDER BY contrat_id
        """), connection, params={"batch": args.batch_id})
        gold_contract_frame = build_gold_contracts(
            silver_contracts_with_ids.to_dict(orient="records"), gold_clients, args.batch_id
        )
        if not gold_contract_frame.empty:
            gold_contract_frame.to_sql(
                "contrat_certifie", connection, schema="gold", if_exists="append",
                index=False, method="multi", chunksize=500,
            )

        if not silver_claim_frame.empty:
            silver_claim_frame.to_sql(
                "sinistre", connection, schema="silver", if_exists="append",
                index=False, method="multi", chunksize=500,
            )
        silver_claims_with_ids = pd.read_sql(text("""
            SELECT silver_row_id, bronze_row_id, sinistre_id, contrat_id,
                   date_survenance, date_declaration, type_sinistre, montant_estime,
                   adresse_sinistre, cp_sinistre, ville_sinistre, canal_saisie, _batch_id
            FROM silver.sinistre
            WHERE _batch_id=:batch ORDER BY sinistre_id
        """), connection, params={"batch": args.batch_id})
        gold_claim_frame = silver_claims_with_ids.copy()
        if not gold_claim_frame.empty:
            gold_claim_frame.to_sql(
                "sinistre_certifie", connection, schema="gold", if_exists="append",
                index=False, method="multi", chunksize=500,
            )

        for rule in CONTRACT_RULES:
            accepted_count = len(silver_contracts)
            source_failures = issue_counts[rule]
            record_measure(connection, args.batch_id, "CRM", rule, "crm.contrat",
                           len(contracts), source_failures)
            layer = "SILVER" if rule in {"RQ-001", "RQ-010"} else "GOLD"
            target = "silver.contrat" if layer == "SILVER" else "gold.contrat_certifie"
            record_measure(connection, args.batch_id, layer, rule, target, accepted_count, 0)
        record_measure(connection, args.batch_id, "CRM", "RQ-017", "crm.sinistre",
                       len(claims), issue_counts["RQ-017"])
        record_measure(connection, args.batch_id, "GOLD", "RQ-017", "gold.sinistre_certifie",
                       len(silver_claims), 0)

        for entity, source_count, accepted_count, pending_rows in (
            ("contrat", len(contracts), len(silver_contracts), quarantined_contract_rows),
            ("sinistre", len(claims), len(silver_claims), quarantined_claim_rows),
        ):
            record_measure(
                connection, args.batch_id, "SILVER", "RQ-024",
                f"silver.{entity}", source_count,
                abs(source_count - accepted_count - len(pending_rows)),
            )
        measure_lineage(connection, args.batch_id)

    print(
        f"Lot {args.batch_id}: contrats Bronze={len(contracts)}, "
        f"Silver/Gold acceptés={len(silver_contracts)}, "
        f"contrats distincts en quarantaine={len(quarantined_contract_rows)}."
    )
    print(
        f"Sinistres Bronze={len(claims)}, Silver/Gold acceptés={len(silver_claims)}, "
        f"sinistres distincts en quarantaine={len(quarantined_claim_rows)}."
    )
    print(
        f"Motifs enregistrés dans dq.quarantaine={len(quarantine)}; "
        f"Silver/Gold transactionnel reconstruit de manière idempotente."
    )


if __name__ == "__main__":
    main()
