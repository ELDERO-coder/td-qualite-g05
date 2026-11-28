import os
import sys
import unittest
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from transaction_quality import (  # noqa: E402
    approved_meunier_pair_matches,
    assess_claim,
    assess_contract,
    parse_date,
    parse_decimal,
    parse_integer,
)


class TransactionQualityTests(unittest.TestCase):
    def setUp(self):
        self.contract = {
            "bronze_row_id": 1,
            "contrat_id": "CT-1",
            "souscripteur_id": "A-1",
            "assure_id": "0",
            "code_type": "AUTO",
            "date_debut": "2025-01-01",
            "date_fin": "2026-01-01",
            "duree_garantie_mois": "12",
            "prime_annuelle": "125.50",
            "date_derniere_cotisation": "2025-12-01",
        }

    def test_valid_contract_converts_sentinel_to_null(self):
        normalized, issues = assess_contract(self.contract, {"A-1"}, {"AUTO"})

        self.assertEqual([], issues)
        self.assertIsNone(normalized["assure_id"])
        self.assertEqual(date(2025, 1, 1), normalized["date_debut"])

    def test_contract_issues_are_reported_by_rule(self):
        invalid = dict(self.contract, date_fin="2024-12-31", duree_garantie_mois="18",
                       code_type="UNKNOWN", souscripteur_id="MISSING", assure_id="MISSING")

        _, issues = assess_contract(invalid, {"A-1"}, {"AUTO"})

        self.assertEqual(
            {"RQ-001", "RQ-010", "RQ-011", "RQ-012", "RQ-013"},
            {rule for rule, _, _ in issues},
        )

    def test_claim_with_pending_parent_and_out_of_period_has_both_reasons(self):
        claim = {
            "bronze_row_id": 2,
            "sinistre_id": "S-1",
            "contrat_id": "CT-1",
            "date_survenance": "2026-02-01",
            "date_declaration": "2026-02-02",
            "montant_estime": "50.00",
        }

        _, issues = assess_claim(claim, self.contract, set())

        self.assertEqual(
            {"CONTRAT_EN_ATTENTE", "RQ-017"},
            {code for _, code, _ in issues},
        )

    def test_claim_with_valid_parent_and_coverage_is_accepted(self):
        claim = {
            "bronze_row_id": 3,
            "sinistre_id": "S-2",
            "contrat_id": "CT-1",
            "date_survenance": "2025-06-01",
            "date_declaration": "2025-06-02",
            "montant_estime": "50.00",
        }

        values, issues = assess_claim(claim, self.contract, {"CT-1"})

        self.assertEqual([], issues)
        self.assertEqual("CT-1", values["contrat_id"])

    def test_approved_meunier_pair_requires_exact_ids_and_matching_evidence(self):
        crm = {
            "source_id": "A-17929",
            "identite_normalisee": "societe meunier sarl",
            "adresse_normalisee": "91 rue Jules Ferry",
            "cp": "59000",
            "ville_normalisee": "Lille",
            "telephone_normalise": "0922010418",
            "email_normalise": "contact@societemeuniersarl559.fr",
        }
        cif = {
            "source_id": "K385175",
            "identite_normalisee": "SOCIETE MEUNIER S.A.R.L.",
            "adresse_normalisee": "91 rue Jules Ferry",
            "cp": "59000",
            "ville_normalisee": "LILLE",
            "telephone_normalise": "0922010418",
            "email_normalise": "contact@societemeuniersarl559.fr",
        }

        self.assertTrue(approved_meunier_pair_matches(crm, cif))
        self.assertFalse(approved_meunier_pair_matches(crm, dict(cif, source_id="K-OTHER")))
        self.assertFalse(approved_meunier_pair_matches(crm, dict(cif, cp="75000")))

    def test_parse_date_accepts_date_objects(self):
        self.assertEqual(date(2026, 10, 14), parse_date(date(2026, 10, 14)))

    def test_non_finite_numbers_are_rejected(self):
        self.assertIsNone(parse_decimal("NaN"))
        self.assertIsNone(parse_decimal("Infinity"))
        self.assertIsNone(parse_integer("NaN"))


if __name__ == "__main__":
    unittest.main()
