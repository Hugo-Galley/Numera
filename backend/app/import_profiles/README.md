# Profils d'import de banques

Un profil dit à Numera comment lire l'export CSV d'une banque ou d'un courtier : quelles colonnes sont la date,
le libellé, le montant. Un fichier TOML par profil, rien à programmer. Numera reconnaît le profil tout seul à
partir des en-têtes du fichier ; l'utilisateur peut aussi le choisir à la main dans la page d'import.

## Contribuer un profil

1. Exporte un relevé depuis ta banque. **Ne le commite jamais** (données bancaires réelles).
2. Crée `<id>.toml` ici (`id` : minuscules, chiffres, tirets, identique au nom du fichier).
3. Crée `samples/<id>.csv` : un fichier **synthétique** de 3 à 6 lignes, avec les vrais en-têtes de la banque et
   des libellés, montants et dates inventés. Garde le séparateur, l'encodage et le format des nombres du vrai
   export.
4. Ajoute le profil dans le dictionnaire `EXPECTED` de `backend/tests/budget/test_import_profiles.py` (nombre de
   lignes lues et écartées, première ligne attendue), puis lance :
   `cd backend && PYTHONPATH=. python3.11 -m pytest tests/budget/test_import_profiles.py -q`.
5. Titre de PR : `feat(import): profil <banque>`. Indique dans la PR si tu as confronté le format à un vrai export.

## Format

```toml
id = "ma-banque"
name = "Ma Banque"            # nom affiché
verified = false              # true seulement si le format a été confronté à un export réel de la banque
sources = ["d'où vient la description du format"]
delimiter = ";"               # facultatif : « , », « ; » ou tabulation (sinon détecté)
skip_lines = 0                # facultatif : lignes à sauter avant la ligne d'en-têtes (relevés avec préambule)

[detect]
# En-têtes qui doivent TOUS figurer dans le fichier pour reconnaître cette banque (casse, accents,
# espaces et ponctuation ignorés). Prends des en-têtes propres à la banque : si deux profils les reconnaissent
# avec le même nombre d'en-têtes, Numera n'en choisit aucun.
headers = ["Date opération", "Libellé", "Débit", "Crédit"]

[columns]
date = "Date opération"       # formats lus : JJ/MM/AAAA, AAAA-MM-JJ, avec ou sans heure
merchant = ["Libellé", "Détail"]   # une ou plusieurs colonnes : la première non vide gagne
amount = "Montant"            # montant signé (négatif = dépense), OU bien :
# debit = "Débit"             # colonnes séparées : débit = sortie, crédit = entrée
# credit = "Crédit"
category = "Catégorie"        # facultatif
note = "Commentaire"          # facultatif
currency = "Devise"           # facultatif : une ligne dans une autre devise que le compte est convertie
fee = "Frais"                 # facultatif : frais prélevés en plus du montant, importés en ligne « Frais <banque> »

# Facultatif : n'importer que les lignes dont la colonne vaut l'une de ces valeurs (opérations terminées…).
[filter]
column = "Statut"
values = ["COMPLETED"]
```

`amount` et `debit`/`credit` s'excluent. Les nombres (`1 234,56`, `1,234.56`, `-12.5 €`) et les dates sont lus
comme dans tout import Numera. Numera conserve les montants positifs et déduit le sens du signe : un profil ne
fait que dire où sont les colonnes.

## Ce qu'un profil ne fait pas

- Pas de taux de change : Numera convertit au taux du jour de l'opération, et refuse une ligne dont la devise n'a pas
  de taux.
- Pas de soldes ni de types d'opération propres à la banque.
- Pas d'opérations sur titres : pour un courtier, seuls les mouvements d'espèces d'un export de type relevé
  conviennent ; les ordres de bourse passent par la saisie des opérations d'investissement.
