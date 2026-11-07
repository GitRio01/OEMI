# Protocole d'enquête de terrain (modèle à valider au jalon J1)

Objectif : contrôler la cohérence des commerces OSM / données publiques et mesurer des indicateurs ponctuels (comptage de
piétons sur une plage donnée, présence d'un supermarché, etc.). Fichier : `data/raw/field_surveys/field_surveys.csv`
(colonnes du modèle `data/templates/field_surveys.csv`).

* Une ligne = une observation : `observation_code` unique, `observed_at`, `commune`, `zone_code`, `observation_type`,
  `observation_value`, `unit`, coordonnées GPS **du lieu observé** (pas d'une personne), `protocol_version`.
* **Interdit** : noms, téléphones, e-mails, pièces d'identité, photos de personnes. Le chargeur refuse tout fichier
  contenant une colonne de ce type.
* Consentement et autorisations locales à documenter par l'équipe avant la collecte ; échantillonnage et horaires à
  définir avec l'encadrant.
