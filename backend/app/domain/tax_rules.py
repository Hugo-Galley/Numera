"""Règles fiscales françaises chiffrées, par année. Seul fichier qui porte ces valeurs.

Valeurs de secours : chaque jour, les chiffres officiels les remplacent (`domain/tax_figures.py`,
`services/investissement/tax_figures.py`), et tout calcul lit `current_rules(db, year)`. Cette table sert tant qu'une
source n'a pas répondu, pour la démo et pour les années passées. Vérifiées le 2026-12-30 (sources ci-dessous) ; à
compléter chaque fin d'année : le plafond PER de l'année N dépend du PASS de N-1.

Sources :
- Brochure « Principales nouveautés revenus 2025 », impots.gouv.fr (LFSS 2026, art. 12) : CSG capital 9,2 % -> 10,6 %
  (prélèvements sociaux 17,2 % -> 18,6 %) à compter des revenus 2025 déclarés en 2026 pour les revenus du patrimoine
  (dont plus-values de cession de valeurs mobilières), et à compter du 1.1.2026 pour les produits de placement
  (dividendes). Assurance-vie, revenus fonciers et plus-values immobilières restent à 17,2 %.
- PASS 2024 = 46 368 EUR, PASS 2025 = 47 100 EUR, PASS 2026 = 48 060 EUR (arrêté du 22.12.2025).
- Plafond PER par année de versement : notice 2041-GX (impots.gouv.fr, tableau des reports) : 4 637 / 37 094 EUR en 2025,
  4 710 / 37 680 EUR en 2026, 4 806 / 38 448 EUR en 2027. La fiche F34982 de Service-Public annonce 38 448 EUR pour 2026
  à côté du plancher 4 710 EUR : elle mélange deux années, ne pas s'y fier.
- Taux au 1.8.2026 (arrêtés des 28 et 29.7.2026) : Livret A et LDDS 1,7 %, LEP 2,5 %, jusqu'au 31.1.2027.
- PFU 2027 : 12,8 % + 18,6 % (aide du simulateur impots.gouv.fr, revenus versés à compter du 1.1.2027).
- Livret A : 22 950 EUR (hors intérêts capitalisés) ; PEA : 150 000 EUR de versements ;
  assurance-vie : abattement de 4 600 EUR (seul) / 9 200 EUR (couple) sur les gains de rachats après 8 ans.
- Livret Jeune : 1 600 EUR de versements, intérêts capitalisés exclus (economie.gouv.fr).
- LDDS : 12 000 EUR ; LEP : 10 000 EUR, réservé aux foyers sous un plafond de revenus fiscal (service-public.fr),
  intérêts capitalisés autorisés à dépasser les deux plafonds.
- PEE : versements volontaires <= 25 % de la rémunération brute annuelle ; chaque versement indisponible 5 ans
  (sauf cas de déblocage anticipé) ; abondement employeur <= 8 % du PASS (3 844,80 EUR en 2026), non suivi ici.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class TaxRules:
    year: int
    pea_ceiling: float            # plafond de versements cumulés du PEA
    livret_a_ceiling: float       # plafond de dépôts du Livret A
    per_rate: float               # part des revenus pro déductible au PER
    per_floor: float              # plafond de déduction minimal (10 % du PASS N-1)
    per_ceiling: float            # plafond de déduction maximal (10 % de 8 PASS N-1)
    av_allowance_single: float    # abattement annuel sur les gains de rachat d'AV > 8 ans (seul)
    av_allowance_couple: float    # idem, couple
    livret_jeune_ceiling: float   # plafond de versements du Livret Jeune (intérêts capitalisés exclus)
    pee_voluntary_rate: float     # versements volontaires PEE : part de la rémunération brute annuelle
    pee_lock_years: int           # indisponibilité de chaque versement au PEE
    pfu_rate_dividends: float     # PFU sur les dividendes perçus dans l'année (12,8 % + prélèvements sociaux à la source)
    pfu_rate_gains: float         # PFU sur les plus-values de cession de l'année (12,8 % + prélèvements sociaux)
    ldds_ceiling: float = 12_000.0  # plafond de dépôts du LDDS (hors intérêts capitalisés)
    lep_ceiling: float = 10_000.0   # plafond de dépôts du LEP (hors intérêts capitalisés)
    income_tax_flat_rate: float = 0.128   # part d'impôt sur le revenu du PFU
    livret_a_rate: float | None = None    # taux d'intérêt annuel ; None = inconnu pour l'année, jamais supposé
    ldds_rate: float | None = None
    lep_rate: float | None = None


RULES_BY_YEAR: dict[int, TaxRules] = {
    # Plafond PER 2025 = 10 % du PASS 2024 (46 368) : plancher 4 637, maximum 37 094.
    # Dividendes perçus en 2025 : PS à 17,2 % -> 30 % ; plus-values de 2025 : PS à 18,6 % -> 31,4 %.
    2025: TaxRules(2025, 150_000.0, 22_950.0, 0.10, 4_637.0, 37_094.0, 4_600.0, 9_200.0, 1_600.0, 0.25, 5, 0.30, 0.314),
    # Plafond PER 2026 = 10 % du PASS 2025 (47 100) : plancher 4 710, maximum 37 680. PS à 18,6 % : 31,4 %.
    2026: TaxRules(2026, 150_000.0, 22_950.0, 0.10, 4_710.0, 37_680.0, 4_600.0, 9_200.0, 1_600.0, 0.25, 5, 0.314, 0.314,
                   livret_a_rate=0.017, ldds_rate=0.017, lep_rate=0.025),
    # Plafond PER 2027 = 10 % du PASS 2026 (48 060) : plancher 4 806, maximum 38 448. Taux des livrets révisés au 1er février.
    2027: TaxRules(2027, 150_000.0, 22_950.0, 0.10, 4_806.0, 38_448.0, 4_600.0, 9_200.0, 1_600.0, 0.25, 5, 0.314, 0.314),
}


def rules_for(year: int) -> TaxRules:
    """Règles de l'année ; à défaut, de la plus proche année connue (jamais d'erreur)."""
    if year in RULES_BY_YEAR:
        return RULES_BY_YEAR[year]
    nearest = min(RULES_BY_YEAR, key=lambda known: abs(known - year))
    return RULES_BY_YEAR[nearest]
