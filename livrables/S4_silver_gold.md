# S4 · PySpark : construire Silver puis Gold

Groupe : Groupe 05 · Lot : `L-2026-10-14` · Oussama : Data Owner. Les règles de survie restent à arbitrer; le seul rapprochement de personne morale approuvé est le couple Meunier documenté ci-dessous. La nouvelle transformation contrat/sinistre est implémentée, mais pas encore exécutée sur la base de démonstration.

## 1. Silver et quarantaine (US-21, US-22)

Script réellement exécuté : `pipelines/transform_s4.py --batch-id L-2026-10-14`. Malgré le titre du gabarit, l'implémentation actuelle est en pandas/SQLAlchemy, pas en PySpark; ne pas annoncer PySpark comme technologie exécutée.

| Traitement | Table | Lignes traitées | Garde-fou |
|---|---|---:|---|
| Nettoyage des espaces, casse et accents d'identité | clients CRM et CIF | 140 000 | Les valeurs sources restent en Bronze et les identifiants Bronze sont conservés. |
| Parse date, normalisation téléphone et email, mapping pays par référentiel | clients CRM et CIF | 140 000 | Aucune coordonnée n'est inventée; une valeur non reconnue reste à surveiller. |
| Restauration d'un zéro de CP seulement si le couple CP/commune est référencé | clients CRM et CIF | 140 000 évalués | Aucun zéro ajouté sans correspondance dans `silver.ref_postal`. |
| Classement de qualité | `silver.client` | 41 510 `A_SURVEILLER`, 98 490 `VALIDE` | Les cas à surveiller sont conservés, pas supprimés. |

Invariant :

| Table | Bronze | Silver | Rejetées | Écart |
|---|---:|---:|---:|---:|
| Clients CRM | 100 000 | 100 000 | 0 | 0 |
| Clients CIF | 40 000 | 40 000 | 0 | 0 |
| Contrats | 100 000 | Transformation ajoutée; mesure post-traitement à exécuter | Quarantaine `dq.quarantaine` ajoutée; comptage après exécution à confirmer | Non vérifié après exécution |
| Sinistres | 100 000 | Transformation ajoutée; mesure post-traitement à exécuter | Quarantaine `dq.quarantaine` ajoutée; comptage après exécution à confirmer | Non vérifié après exécution |

Les anomalies clients restent conservées en Silver avec `statut_qualite='A_SURVEILLER'`. Pour les contrats et sinistres, `pipelines/transform_s4_transactions.py` conserve les lignes Bronze, ne charge dans Silver/Gold que les lignes certifiables et inscrit les autres dans `dq.quarantaine`, avec identifiants Bronze et motifs séparés. Il ne corrige pas les données sources. L'exécution et les comptages Silver/Gold doivent encore être reproduits sur MariaDB avant de présenter des résultats post-traitement.

Idempotence vérifiée par deux exécutions successives : 140 000 lignes Silver, 126 033 lignes Gold, 140 000 références xref, 13 967 paires CRM-CIF fusionnées à chaque exécution.

## 2. Porte S : bronze contre silver (US-23)

| Règle | Sévérité | Taux bronze mesuré | Taux silver | Écart | Explication |
|---|---|---:|---|---|---|
| RQ-001 | Bloquante | 99,200 % | non mesuré | n/a | Contrats non transformés. |
| RQ-003 | Avertissement | 87,998 % | non mesuré | n/a | Téléphones manquants conservés; le traitement n'est pas rejoué comme expectation. |
| RQ-005 | Avertissement | 98,474 % sur les adresses FR | non mesuré | n/a | Contrôle métier complet CP/commune non rejoué sur Silver. |
| RQ-009 | Bloquante | 99,800 % | type normalisé; taux non mesuré | n/a | Les 200 valeurs source inconnues restent à surveiller. |
| RQ-010 | Bloquante | 99,400 % | non mesuré | n/a | Contrats non transformés. |

La porte S complète n'est pas franchie : les attentes bloquantes doivent être exécutées sur Silver pour les entités et les règles concernées. Aucune amélioration de taux n'est revendiquée sans mesure.

## 3. Dédoublonnage et golden record (US-24, US-25)

| Paramètre | Valeur | Justification |
|---|---|---|
| Normalisation testée | Trim, minuscules, suppression d'accents | Évaluation reproductible par `pipelines/evaluate_pairs_s4.py`. |
| Clé exacte de rapprochement de production | Identité + prénom + naissance + CP, chaque valeur non vide et unique par système | Évite les homonymes ambigus; cas non uniques laissés séparés. |
| Score candidat évalué | RapidFuzz ratio pondéré : identité 55 %, prénom 15 %, naissance 20 %, CP 10 % | Mesuré sur le CSV des 200 paires étiquetées. |
| Seuil fuzzy testé | 0,85 | 200 paires : précision 99 % (1 FP), rappel 98 % (2 FN); CRM-CIF seul, 50 paires : 100 %/100 % dans cet échantillon. |
| Fusion fuzzy en production | Aucune | Une seule erreur de faux positif est déjà observée au global; décision Data Owner requise avant fusion. |

| Mesure | Résultat |
|---|---:|
| Paires étiquetées | 200 (100 positives, 100 négatives; 150 CRM-CRM et 50 CRM-CIF) |
| Paires exactes CRM-CIF fusionnées dans ce lot | 13 967 |
| Groupes Gold | 126 033 |
| Paires dans une file de revue | Non implémentée; les candidats flous ne sont pas fusionnés. |
| Paires labels évaluées à 0,85 : précision / rappel | 99 % / 98 % global; 100 % / 100 % sur 50 CRM-CIF |

Le CSV des labels ne contient que 50 cas CRM-CIF; ces taux ne garantissent pas la performance sur toute la population.

### Trace Meunier : rapprochement approuvé, exécution à vérifier

Le Data Owner a explicitement approuvé le rapprochement de ce couple le 28/11/2026. Le nom, l'adresse, le CP, la ville, le téléphone et l'email concordent; la raison sociale diffère par les accents, la casse et la ponctuation. La transformation est limitée à ces deux identifiants exacts et vérifie à chaque exécution l'égalité des attributs attendus. Si l'un des champs diverge ou un ID devient ambigu, elle échoue sans fusion.

| Système | Identifiant source | Raison sociale | Bronze | Silver | Gold avant réexécution |
|---|---|---|---:|---:|---|
| CRM | `A-17929` | Société Meunier SARL | `110723` | `708723` | `CLI-047477` |
| CIF | `K385175` | SOCIETE MEUNIER S.A.R.L. | `54773` | `812773` | `CLI-022264` |

Attributs concordants observés : `91 rue Jules Ferry`, `59000`, Lille, `0922010418`, `contact@societemeuniersarl559.fr`. Avant la réexécution, la trace est `CRM A-17929 → Bronze 110723 → Silver 708723 → Gold CLI-047477` et `CIF K385175 → Bronze 54773 → Silver 812773 → Gold CLI-022264`. La nouvelle règle de rapprochement ajoute cette paire au groupe Gold unique, mais le pipeline n'a pas encore été exécuté dans cet environnement; le nouvel identifiant Gold et la trace après fusion doivent être relevés dans le résultat réel, pas déduits ici.

**Définition Gold approuvée pour cette paire, à vérifier après exécution :**

| Attribut candidat | Valeur proposée | Provenance et justification | Réserve |
|---|---|---|---|
| Identifiants source | CRM `A-17929` + CIF `K385175` | Les deux lignes ont les mêmes adresse, CP, ville, téléphone et email. | Fusion autorisée uniquement pour cette paire exacte; pas de généralisation aux homonymes. |
| Raison sociale affichée | `Société Meunier SARL` | Valeur CRM; CIF fournit `SOCIETE MEUNIER S.A.R.L.`, compatible après normalisation de casse, accent et ponctuation. | La règle de survie CRM-prioritaire est provisoire. |
| Adresse | `91 rue Jules Ferry` | Même valeur CRM et CIF. | À confirmer par le Data Steward. |
| Code postal / ville | `59000` / `Lille` | CRM `59000`/`Lille`; CIF `59000`/`LILLE`. | Casse normalisable sans perte. |
| Téléphone / email | `0922010418` / `contact@societemeuniersarl559.fr` | Valeurs identiques dans les deux sources. | Données de contact concordantes, mais non substitut à une preuve d'identité légale. |
| Identifiant Gold cible | À relever après réexécution de `transform_s4.py` | Les Gold avant réexécution sont `CLI-047477` et `CLI-022264`. | Ne pas annoncer le nouvel identifiant tant que la commande n'a pas été exécutée. |
| Identifiant légal (SIREN) | Non disponible dans les champs examinés | Aucun identifiant légal ne permet ici d'établir seul l'identité juridique. | À obtenir/vérifier avant approbation définitive. |

Décision Data Owner enregistrée dans `livrables/JOURNAL_DECISIONS.md` : fusion de ces deux IDs sur concordance stricte des champs ci-dessus; le SIREN n'est pas présent dans les sources examinées. Cette décision documente l'hypothèse métier approuvée par le Data Owner, mais ne constitue pas une vérification d'identité légale externe. Il existe plusieurs raisons sociales contenant « Meunier »; aucun autre homonyme ne doit être fusionné automatiquement.

Règle technique provisoire de survie : CRM prioritaire, sinon CIF, puis première valeur non nulle pour identité, adresse, téléphone et email. Ce n'est pas une décision validée. Les statuts CIF et les valeurs métier conflictuelles doivent être arbitrés par le Data Owner avant diffusion.

## 4. Gold et client actif (US-27)

| Table Gold | Lignes | Écart/rejet | État |
|---|---:|---:|---|
| `gold.client_unique` | 126 033 avant nouveau rapprochement | 0 rejet au chargement | Le lot antérieur contient 13 967 fusions exactes; l'effet de la paire Meunier approuvée reste à mesurer après réexécution. |
| `gold.xref_identifiants` | 140 000 | 0 orphelin | Chaque xref référence un client Gold. |
| `gold.contrat_certifie` | Table créée par `initdb/03_s4_transaction_layers.sql` | Non mesuré après exécution | À alimenter et contrôler avec `transform_s4_transactions.py`. |
| `gold.sinistre_certifie` | Table créée par `initdb/03_s4_transaction_layers.sql` | Non mesuré après exécution | À alimenter et contrôler avec `transform_s4_transactions.py`. |

Le nombre `ACTIF` Gold est 55 602, comme le calcul CD-001 du lot (contrat en cours et cotisation à jour dans les trois derniers mois, à la référence 14/10/2026). La vue SQL `v_client_actif` n'est pas créée. Les CIF sans type de personne sont provisoirement classés `INACTIF`; cette convention doit être validée par le Data Owner, donc le statut Gold ne doit pas encore être publié.

Les clients ne sont pas rejetés; ils sont conservés et parfois marqués à surveiller. Les tables Silver/Gold contrat-sinistre sont maintenant définies et leur transformation est codée; l'impact des contrats mis en quarantaine sur les sinistres dépendants reste à mesurer après exécution sur MariaDB.

## 5. Traçabilité (US-28)

| Donnée attendue | État de la preuve |
|---|---|
| Société Meunier | Rapprochement exact CRM `A-17929` / CIF `K385175` approuvé et codé; l'exécution doit confirmer le nouvel ID Gold et la trace unifiée. |
| Code postal à zéro initial | Aucun `00000` dans CRM mesuré; cas précis et identifiants de ligne à retrouver dans les sources avant revendication. |
| Adresse de sinistre | Bronze existe et le chargement transactionnel Silver/Gold est codé; le rapprochement BAN (RQ-014) n'est pas implémenté et les résultats restent à mesurer. |

Pour les clients, la chaîne technique disponible est `gold.xref_identifiants` → `silver.client` → `bronze.crm_client` ou `bronze.cif_clients`; elle conserve `silver_row_id`, `bronze_row_id` et le lot en Silver. Les trois exemples demandés ne sont donc pas tous prouvés à ce stade.

## 6. Critères de fin

- [x] Conservation des clients CRM/CIF : Silver + rejets = Bronze.
- [x] Deux exécutions reproduisent les mêmes volumes clients Silver/Gold/xref.
- [x] Règle de fusion ciblée Meunier implémentée après approbation Data Owner; vérifier le résultat et le nouvel `cli_id` après exécution.
- [ ] Porte S complète : tests manquants sur les règles bloquantes et tables contrat/sinistre.
- [ ] Exécuter les transformations après migration; vérifier les comptages, les motifs de quarantaine et la conservation Bronze = Silver accepté + attente.
- [ ] Vue unique `v_client_actif` et contrôles Silver/Gold complets.
- [ ] Trois exemples de lineage validés, dont code postal à zéro initial et sinistre.

## 7. Difficultés et reprise

- Difficultés : clés normalisées répétées, contrainte FK entre xref et Gold, et limites de taille des insertions SQL; la fusion est limitée aux clés uniques et les écritures sont faites en blocs.
- Reprise : script rejoué idempotemment sur le lot `L-2026-10-14`; pas de restauration du volume de données.
- À faire autrement : approuver les statuts et règles de survie avant de traiter le résultat comme Gold publiable.
