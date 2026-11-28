# Dossier Go/No-Go — Migration des données AssurConnect vers le CRM

**Groupe :** Groupe 05 · **Lot :** `L-2026-10-14` · **État du dossier :** NO-GO opérationnel déclaré; preuve de signature non jointe
**Destinataire :** Direction Générale · **Dernière mise à jour :** 28/11/2026

## 1. Recommandation

> **NO-GO pour la publication du lot `L-2026-10-14` vers le CRM cible.**

1. Le certificat réel `CERT-L20261014-132851` conclut à **NO_GO** : seulement **2 règles bloquantes sur 19** sont mesurées conformes dans leur couche attendue; 17 ne sont pas couvertes.
2. Les données clients sont transformées : **140 000** lignes dans Silver, dont **41 510** marquées `A_SURVEILLER`. Le code et les tables Silver/Gold contrat-sinistre ainsi que la quarantaine à motifs ont été ajoutés, mais n'ont pas encore été exécutés/mesurés sur MariaDB; la porte S complète n'est donc pas vérifiée.
3. La réconciliation de publication **RQ-025**, les tables CRM cibles et le chargeur transactionnel sont absents. Aucune publication vers le CRM n’a eu lieu.

Le refus de publication protège la cible; il ne signifie pas que toutes les données sources ont été corrigées ou que Gold est entièrement certifié.

## 2. Preuves de qualité par couche

Les résultats indiquent la couche réellement testée. **« Non mesuré » ne signifie pas « conforme ».** Les seuils de catalogue sont des propositions de travail; leur approbation par le Data Owner n’est pas consignée.

| Dimension / règle | Source ou Bronze | Silver | Gold / cible | Seuil de référence | Conclusion |
|---|---|---|---|---|---|
| Réconciliation et métadonnées (RQ-021/022) | 100 %; 385 262 lignes rapprochées, zéro écart sur 7 tables | Sans objet pour ces contrôles | Sans objet | 100 % | Conforme en Bronze seulement |
| Cohérence des dates (RQ-001) | Bronze : 99,200 %; 800 échecs sur 100 000 contrats | Non mesuré | Non mesuré | 100 % proposé | Non conforme en Bronze; porte S non évaluée |
| Complétude téléphone (RQ-003) | Bronze : 87,998 %; 5 989 échecs sur 49 898 souscripteurs | Non mesuré | Non mesuré | 98 % proposé | Sous le seuil proposé; avertissement |
| Validité code postal FR (RQ-005) | Bronze : 98,474 %; 1 456 échecs sur 95 437 lignes testées | Non mesuré par expectation | Non mesuré | 98 % proposé | Scan source en échec; pas de preuve Silver/Gold |
| Intégrité référentielle (RQ-011/012/013) | CRM : 200 types inconnus, 1 000 souscripteurs orphelins et 300 assurés orphelins après exclusion de la sentinelle `0` | Transformation/quarantaine codée; exécution non vérifiée | Tables Gold définies; données après exécution non mesurées | 100 % proposé | Non certifiable |
| Traçabilité de publication (RQ-025) | Sans objet | Sans objet | Aucune réconciliation Gold → CRM cible | 100 % proposé | Non implémenté |

### Certificat et empreinte

| Champ du certificat `dq.certificat_qualite` | Valeur attestée dans le livrable S5 |
|---|---|
| `certificat_id` | `CERT-L20261014-132851` |
| `batch_id` | `L-2026-10-14` |
| `nb_bloquantes_testees` | 2 |
| `nb_bloquantes_ok` | 2 |
| `decision` | `NO_GO` |
| `empreinte_gold` (SHA-256) | `85b9884af4b72ecb46a8784e86402625befbc5e6eb41cc1091fbd6e9ae05e01e` |
| `signataire` | `NULL` / aucun signataire |

La ligne a été relue directement dans MariaDB, sans modifier la base. L’export de cette ligne est joint dans [`CERTIFICAT_QUALITE.csv`](./CERTIFICAT_QUALITE.csv). Il confirme le NO-GO, l’absence de signataire et l’empreinte Gold ci-dessus.

```sql
SELECT certificat_id, batch_id, nb_bloquantes_testees, nb_bloquantes_ok,
       empreinte_gold, decision, signataire, commentaire, emis_le
FROM dq.certificat_qualite
WHERE certificat_id = 'CERT-L20261014-132851';
```

### État des exemples de traçabilité demandés

1. **Client — cas Meunier de Lille :** CRM `A-17929` et CIF `K385175` sont tracés jusqu'à deux Gold avant la nouvelle exécution (`CLI-047477` et `CLI-022264`). Leur fusion ciblée a été approuvée par le Data Owner et codée; exécuter S4 pour relever l'identifiant Gold unifié réel. L'absence de SIREN signifie que l'identité légale externe n'est pas vérifiée.
2. **Code postal à zéro initial :** le pipeline ne restaure un zéro que si le couple code postal/commune existe dans le référentiel; aucun cas précis avec ses identifiants de ligne n'est encore vérifié.
3. **Adresse de sinistre :** Bronze disponible et tables Silver/Gold créées; lineage post-traitement à vérifier après exécution.

## 3. Écarts et hypothèses ouvertes

### Mesure des contrats à examiner et impact sur les sinistres

Recomptage en lecture seule sur les 100 000 contrats CRM. L'union est calculée par identifiant de contrat afin de ne pas additionner deux fois les lignes présentant plusieurs motifs.

| Contrôle | Contrats concernés |
|---|---:|
| Fin antérieure ou égale au début (RQ-001) | 800 |
| Durée hors domaine (RQ-010) | 600 |
| Type absent du référentiel (RQ-011) | 200 |
| Souscripteur orphelin (RQ-012) | 1 000 |
| Assuré orphelin, sentinelle `0` exclue (RQ-013) | 300 |
| **Union : au moins un de ces motifs** | **2 892 / 100 000 (2,892 %)** |
| Sans aucun de ces cinq motifs | 97 108 / 100 000 (97,108 %) |

Il y a 2 900 occurrences de règles et 2 892 contrats distincts : huit contrats cumulent deux motifs. Parmi les 100 000 sinistres, 1 092 sont rattachés à un contrat ayant au moins un de ces motifs; 14 de ces sinistres sont aussi hors période de garantie. Tous motifs confondus, 1 200 sinistres sont hors garantie (RQ-017). Le pipeline de quarantaine est codé, mais les résultats post-traitement n'ont pas été mesurés dans cet environnement; les volumes ci-dessus restent les mesures source.

**Comment challenger le résultat sans masquer les anomalies :** le code conserve Bronze intact et enregistre dans `dq.quarantaine` le lot, la ligne Bronze et un motif par anomalie; les anomalies de référence (souscripteur/assuré/type) sont séparées des anomalies de dates/durée. Après migration et exécution, comparer `Bronze = Silver accepté + lignes distinctes en attente`, vérifier les motifs multiples et examiner les 1 092 sinistres touchés avec le Data Steward. Aucune correction automatique ni seuil métier nouveau n'est introduit.

| Écart | Chiffre observé | Règle / couche | Conséquence pour le CRM | Responsable proposé |
|---|---:|---|---|---|
| Anomalies dans les données Gold | Tables et code Silver/Gold ajoutés; volumes après exécution non mesurés | RQ-001, RQ-011/012/013/017; S/G | Le périmètre reste non certifié jusqu'à exécution et contrôle des lineage | Ingénieur qualité |
| Contrats candidats à l'attente | 2 892 contrats source distincts (2,892 %); code de quarantaine écrit, exécution non vérifiée | RQ-001/010/011/012/013; CRM | Ne présenter aucun compte Silver/quarantaine comme observé avant de rejouer le pipeline | Ingénieur qualité + Data Steward |
| Clients à surveiller | 41 510 clients marqués `A_SURVEILLER`; aucun rejet client dans `dq.rejets` | Silver | Les lignes sont conservées; statut distinct d'une quarantaine | Ingénieur qualité + Data Steward |
| Sinistres rattachés aux contrats candidats | 1 092/100 000; dont 14 également hors garantie, mesure source | RQ-017; CRM | Exécution Silver/Gold et revue conjointe requises avant publication | Data Steward |
| Alertes source | RQ-003 : 5 989; RQ-005 : 1 456; RQ-007 : 3 050; RQ-014 : 12,1 % d’adresses BAN non reconnues | CRM source | Qualification métier requise; pas de correction automatique | Data Steward |
| Couverture du certificat | 17/19 règles bloquantes non mesurées dans la couche attendue | Catalogue / certificat S5 | Publication interdite | Data Owner |
| Réconciliation après chargement | Non disponible; aucune ligne chargée | RQ-025 / CRM cible | Égalité des volumes et empreintes non prouvée | Ingénieur qualité |

**Hypothèses à valider par le métier :**

- définition unique CD-001 du client actif et périmètre souscripteur/assuré;
- convention `assure_id = 0` : sentinelle d’assuré non renseigné; 300 orphelins réels restent après son exclusion;
- statut par défaut des clients CIF et règle de survie des attributs (priorité CRM actuellement provisoire);
- autorisation ou interdiction de toute fusion floue : le seuil 0,85 est évalué sur 200 paires (99 % de précision, 98 % de rappel), mais aucune fusion floue n’est appliquée en production;
- fusion de personnes morales : le Data Owner a approuvé la fusion limitée à CRM `A-17929` / CIF `K385175`, consignée en décision 9; le pipeline et les concordances de champs sont codés, mais le résultat unifié doit être vérifié après exécution. Aucun SIREN n'est fourni;
- sévérités et seuils du catalogue : les valeurs inscrites dans `initdb/02_dq_regles.sql` sont à approuver par le Data Owner.

## 4. Décision, rôles et conditions avant toute publication

Le journal `livrables/JOURNAL_DECISIONS.md` ne contient actuellement aucune décision signée. Les seuils de 100 % pour les règles bloquantes, de 98 % pour les avertissements et l’écart nul de RQ-018 sont des **propositions de référence**, pas des décisions approuvées.

| Rôle | Attribution de travail à confirmer |
|---|---|
| Décideur / Data Owner | Oussama (rôle S5 confirmé par le groupe) |
| Contrôle métier / Data Steward | Romeo (Dewano dans le dépôt), rôle S5 confirmé par le groupe |
| Exécution des contrôles et pipeline | Paul, Ingénieur qualité (rôle S5 confirmé); contributions détaillées à partager dans `livrables/00_equipe.md` |

| Condition avant demande de GO | Responsable proposé | Échéance |
|---|---|---|
| Appliquer la migration `03_s4_transaction_layers.sql`, exécuter la transformation client puis contrat/sinistre, vérifier les comptages, motifs, conservation Bronze et lineage; compléter les contrôles bloquants restants | Ingénieur qualité; revue Data Steward | Avant toute nouvelle certification |
| Faire arbitrer et consigner CD-001, sentinelle, statuts CIF, règles de survie et sévérités | Data Owner, avec le Data Steward | Avant le gel de Gold |
| Implémenter RQ-025 et le chargeur transactionnel; vérifier empreinte, refus NO-GO, atomicité et égalité avec la cible CRM | Ingénieur qualité | Avant toute publication |
| Réexécuter le certificat et joindre son export direct pour toute nouvelle décision (l’export NO-GO actuel est joint) | Ingénieur qualité; signature Data Owner seulement si la décision le permet | Avant remise / nouvelle bascule |

**Décision NO-GO :** le dossier recommande de ne pas publier le lot. La signature formelle du Data Owner et sa preuve ne sont pas fournies; le certificat historique reste `NO_GO` et son champ `signataire` demeure `NULL`. Ajouter une signature réelle avant de présenter le dossier comme signé; aucune signature n'est créée par ce dépôt.

## Références du dépôt

`livrables/S1_bronze_profilage.md`; `livrables/S2_regles_great_expectations.md`; `livrables/S3_integrite_soda.md`; `livrables/S4_silver_gold.md`; `livrables/S5_certificat_publication.md`; `livrables/JOURNAL_DECISIONS.md`; `AVANCEMENT.md`; `pipelines/certify_s5.py`; `pipelines/publish_s5.py`.
