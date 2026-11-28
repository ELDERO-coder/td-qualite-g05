SET NAMES utf8mb4;

CREATE TABLE IF NOT EXISTS dq.quarantaine (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  batch_id VARCHAR(20) NOT NULL,
  entite VARCHAR(40) NOT NULL,
  source_systeme VARCHAR(20) NOT NULL DEFAULT 'crm',
  source_id VARCHAR(20) NOT NULL,
  bronze_row_id BIGINT NOT NULL,
  rule_id VARCHAR(10) NULL,
  motif_code VARCHAR(40) NOT NULL,
  motif VARCHAR(255) NOT NULL,
  mis_en_attente_le DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_quarantaine (batch_id, entite, source_systeme, bronze_row_id, motif_code),
  KEY idx_quarantaine_batch (batch_id, entite)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS silver.contrat (
  silver_row_id BIGINT AUTO_INCREMENT PRIMARY KEY,
  bronze_row_id BIGINT NOT NULL,
  contrat_id VARCHAR(12) NOT NULL,
  souscripteur_id VARCHAR(12) NOT NULL,
  assure_id VARCHAR(12) NULL,
  code_type VARCHAR(10) NOT NULL,
  date_debut DATE NOT NULL,
  date_fin DATE NOT NULL,
  duree_garantie_mois INT NOT NULL,
  prime_annuelle DECIMAL(10,2) NULL,
  date_derniere_cotisation DATE NULL,
  _batch_id VARCHAR(20) NOT NULL,
  UNIQUE KEY uq_silver_contrat (contrat_id),
  KEY idx_silver_contrat_batch (_batch_id),
  KEY idx_silver_contrat_bronze (bronze_row_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS silver.sinistre (
  silver_row_id BIGINT AUTO_INCREMENT PRIMARY KEY,
  bronze_row_id BIGINT NOT NULL,
  sinistre_id VARCHAR(12) NOT NULL,
  contrat_id VARCHAR(12) NOT NULL,
  date_survenance DATE NOT NULL,
  date_declaration DATE NULL,
  type_sinistre VARCHAR(40) NULL,
  montant_estime DECIMAL(12,2) NULL,
  adresse_sinistre VARCHAR(160) NULL,
  cp_sinistre VARCHAR(10) NULL,
  ville_sinistre VARCHAR(80) NULL,
  canal_saisie VARCHAR(30) NULL,
  _batch_id VARCHAR(20) NOT NULL,
  UNIQUE KEY uq_silver_sinistre (sinistre_id),
  KEY idx_silver_sinistre_batch (_batch_id),
  KEY idx_silver_sinistre_bronze (bronze_row_id),
  KEY idx_silver_sinistre_contrat (contrat_id),
  CONSTRAINT fk_silver_sinistre_contrat FOREIGN KEY (contrat_id)
    REFERENCES silver.contrat (contrat_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS gold.contrat_certifie (
  contrat_id VARCHAR(12) PRIMARY KEY,
  souscripteur_cli_id CHAR(10) NOT NULL,
  assure_cli_id CHAR(10) NULL,
  code_type VARCHAR(10) NOT NULL,
  date_debut DATE NOT NULL,
  date_fin DATE NOT NULL,
  duree_garantie_mois INT NOT NULL,
  prime_annuelle DECIMAL(10,2) NULL,
  date_derniere_cotisation DATE NULL,
  bronze_row_id BIGINT NOT NULL,
  silver_row_id BIGINT NOT NULL,
  _batch_id VARCHAR(20) NOT NULL,
  KEY idx_gold_contrat_batch (_batch_id),
  CONSTRAINT fk_gold_contrat_souscripteur FOREIGN KEY (souscripteur_cli_id)
    REFERENCES gold.client_unique (cli_id),
  CONSTRAINT fk_gold_contrat_assure FOREIGN KEY (assure_cli_id)
    REFERENCES gold.client_unique (cli_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS gold.sinistre_certifie (
  sinistre_id VARCHAR(12) PRIMARY KEY,
  contrat_id VARCHAR(12) NOT NULL,
  date_survenance DATE NOT NULL,
  date_declaration DATE NULL,
  type_sinistre VARCHAR(40) NULL,
  montant_estime DECIMAL(12,2) NULL,
  adresse_sinistre VARCHAR(160) NULL,
  cp_sinistre VARCHAR(10) NULL,
  ville_sinistre VARCHAR(80) NULL,
  canal_saisie VARCHAR(30) NULL,
  bronze_row_id BIGINT NOT NULL,
  silver_row_id BIGINT NOT NULL,
  _batch_id VARCHAR(20) NOT NULL,
  KEY idx_gold_sinistre_batch (_batch_id),
  KEY idx_gold_sinistre_contrat (contrat_id),
  CONSTRAINT fk_gold_sinistre_contrat FOREIGN KEY (contrat_id)
    REFERENCES gold.contrat_certifie (contrat_id)
) ENGINE=InnoDB;
