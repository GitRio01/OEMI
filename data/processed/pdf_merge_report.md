# Évaluation et fusion des indicateurs PDF

- Mode : **apply**
- Observations structurées candidates : 54.
- Observations réellement insérées : 54.
- Destination : `observations_complementaires`; données existantes inchangées (`ON CONFLICT DO NOTHING`).
- Les valeurs nationales et district-wide ne sont pas ventilées par commune; les indicateurs migratoires ne représentent pas les trajets quotidiens.

| Fichier | Lignes extraites | Doublons | Nouvelles lignes | Table cible | Transformation / statut |
|---|---:|---:|---:|---|---|
| `les_transports_en_chiffres_2023_1.pdf` | 10 | 0 | 10 | `observations_complementaires` | Extraction manuelle vérifiée; année, unité, période, géographie, page/table et note de portée conservées en dimensions/raw_json. (chargement appliqué (ON CONFLICT DO NOTHING)) |
| `les_transports_en_chiffres_1er_semestre_2024_version_finale.pdf` | 24 | 0 | 24 | `observations_complementaires` | Extraction manuelle vérifiée; année, unité, période, géographie, page/table et note de portée conservées en dimensions/raw_json. (chargement appliqué (ON CONFLICT DO NOTHING)) |
| `Chiffres_Cles_CIV_2025.pdf` | 11 | 0 | 11 | `observations_complementaires` | Extraction manuelle vérifiée; année, unité, période, géographie, page/table et note de portée conservées en dimensions/raw_json. (chargement appliqué (ON CONFLICT DO NOTHING)) |
| `Analyses_Thematiques_Tome2_Migration.pdf` | 9 | 0 | 9 | `observations_complementaires` | Extraction manuelle vérifiée; année, unité, période, géographie, page/table et note de portée conservées en dimensions/raw_json. (chargement appliqué (ON CONFLICT DO NOTHING)) |
| `Cahier_des_charges_Orange_EcoMobility_Intelligence_Professionnel.pdf` | N/A — document de référence | N/A | 0 | `Aucun chargement` | Cahier des charges et spécifications du projet; pas une source de statistiques observées. (évalué, non importé) |
| `RGPH2021-RESULTATS-GLOBAUX-VF.pdf` | N/A — document de référence | N/A | 0 | `Aucun chargement` | Population des 14 unités du district déjà chargée depuis la même source; aucune ligne locale recopiée. (évalué, non importé) |
| `SMI_CIV-Round 1 Report_.pdf` | N/A — document de référence | N/A | 0 | `Aucun chargement` | Enquête OIM 2023 limitée au Bounkani (317 villages); hors zone d'étude OEMI Abidjan, non importée. (évalué, non importé) |
| `SSATP_UTM_FinalReport_COTEDIVOIRE - FINAL EDIT.pdf` | N/A — document de référence | N/A | 0 | `Aucun chargement` | Rapport de politiques de mobilité urbaine (2018); contexte qualitatif ancien, non converti en observations. (évalué, non importé) |

## Évaluation d'usage

- Les rapports 2023 et S1 2024 ajoutent des séries d'achalandage SOTRA/lagunaire, trafic aérien d'Abidjan, fret et sécurité routière. Elles sont agrégées et ne remplacent pas `mobilite_agregee` (qui attend une valeur par zone et période).
- Le rapport Migration RGPH ajoute des indicateurs de migration résidentielle au niveau du district; ils ne doivent pas être interprétés comme des flux de navetteurs ou de déplacements quotidiens.
- `Chiffres_Cles_CIV_2025.pdf` ajoute une série démographique nationale. La valeur de 2021 n'est pas réinsérée dans `population_territoriale`; les autres années restent au niveau NATIONAL.
- RGPH global n'est pas dupliqué: les 14 lignes locales existantes proviennent déjà du RGPH 2021. Le cahier des charges, le SMI Bounkani (hors périmètre) et le rapport SSATP 2018 restent des références documentaires.
- La licence de réutilisation des statistiques PDF n'est pas explicite dans les fichiers; conserver l'attribution et la vérifier avant redistribution.

### Références de provenance

Chaque observation porte la page, le tableau/graphique, la période et le texte de contexte dans `dimensions_json` et `raw_json`; le `source_catalog` conserve le SHA-256 du PDF source.
