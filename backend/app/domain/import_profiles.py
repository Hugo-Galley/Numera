"""Profils d'import (banques, courtiers) : calcul pur, sans fichier ni base.

Un profil est une description déclarative (fichier TOML, cf. `app/import_profiles/README.md`) qui traduit les
colonnes d'un export bancaire vers les colonnes canoniques du pipeline d'import (`Date`, `Commercant`,
`Montant`, `Categorie`, `Note`). Il ne contient aucune règle métier : le montant reste signé ici, le sens
(`Type`) et la positivité du montant sont décidés plus loin par `parse_row`.
"""
import re
from dataclasses import dataclass, field
from typing import Any

from app.core.errors import BusinessRuleError
from app.core.i18n import tr
from app.domain.csv_import import (
    MANDATORY_COLUMNS,
    REQUIRED_COLUMNS,
    canonicalize_row,
    decode_csv,
    normalize_header,
    parse_amount,
    read_csv,
)

ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]*$")
# Colonnes canoniques que le profil peut remplir ; chaque entrée = un ou plusieurs en-têtes (le premier non vide gagne).
TEXT_FIELDS = {"date": "Date", "merchant": "Commercant", "category": "Categorie", "note": "Note", "currency": "Devise"}
AMOUNT_FIELDS = {"amount", "debit", "credit"}
FEE_LABEL = "Frais"  # donnée enregistrée (libellé, clé de doublon) : jamais traduite
FEE_FIELD = "fee"  # frais prélevés en plus du montant : une ligne à part


@dataclass(frozen=True)
class ImportProfile:
    id: str
    name: str
    verified: bool  # format confronté à un export réel ; sinon décrit d'après des sources tierces
    detect_headers: tuple[str, ...]
    columns: dict[str, tuple[str, ...]]  # clé de TEXT_FIELDS / AMOUNT_FIELDS -> en-têtes du fichier
    delimiter: str | None = None
    skip_lines: int = 0
    filter_column: str | None = None
    filter_values: tuple[str, ...] = ()
    sources: tuple[str, ...] = field(default=())


def _as_tuple(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        return (value,)
    return tuple(str(v) for v in value)


def profile_from_dict(data: dict[str, Any]) -> ImportProfile:
    """Construit et valide un profil lu depuis un fichier TOML ; `ValueError` avec un message explicite sinon."""
    profile_id = str(data.get("id") or "")
    if not ID_PATTERN.match(profile_id):
        raise ValueError(f"invalid id {profile_id!r}: lowercase letters, digits and dashes only")
    detect = _as_tuple((data.get("detect") or {}).get("headers"))
    if not detect:
        raise ValueError(f"{profile_id}: [detect] headers is required (how to recognise the file)")
    columns = {key: _as_tuple(value) for key, value in (data.get("columns") or {}).items() if _as_tuple(value)}
    unknown = set(columns) - set(TEXT_FIELDS) - AMOUNT_FIELDS - {FEE_FIELD}
    if unknown:
        raise ValueError(f"{profile_id}: unknown columns {sorted(unknown)}")
    if "date" not in columns or "merchant" not in columns:
        raise ValueError(f"{profile_id}: [columns] date and merchant are required")
    if ("amount" in columns) == bool({"debit", "credit"} & set(columns)):
        raise ValueError(f"{profile_id}: give either amount, or debit and/or credit (not both)")
    delimiter = data.get("delimiter")
    if delimiter is not None and delimiter not in (",", ";", "\t"):
        raise ValueError(f"{profile_id}: delimiter must be a comma, a semicolon or a tab")
    flt = data.get("filter") or {}
    return ImportProfile(
        id=profile_id,
        name=str(data.get("name") or profile_id),
        verified=bool(data.get("verified", False)),
        detect_headers=detect,
        columns=columns,
        delimiter=delimiter,
        skip_lines=int(data.get("skip_lines", 0)),
        filter_column=flt.get("column"),
        filter_values=_as_tuple(flt.get("values")),
        sources=_as_tuple(data.get("sources")),
    )


def _normalized(headers: tuple[str, ...] | list[str]) -> set[str]:
    return {normalize_header(h) for h in headers}


def _most_specific(matching: list[ImportProfile]) -> ImportProfile | None:
    """Le profil aux plus nombreux en-têtes de reconnaissance ; à égalité, aucun : on ne devine pas entre deux banques."""
    if not matching:
        return None
    best = max(len(p.detect_headers) for p in matching)
    top = [p for p in matching if len(p.detect_headers) == best]
    return top[0] if len(top) == 1 else None


def detect_profile(profiles: list[ImportProfile], raw_headers: list[str]) -> ImportProfile | None:
    """Profil dont tous les en-têtes de reconnaissance figurent dans le fichier."""
    present = _normalized(raw_headers)
    return _most_specific([p for p in profiles if _normalized(p.detect_headers) <= present])


def _cell(by_header: dict[str, str], headers: tuple[str, ...]) -> str:
    for header in headers:
        value = (by_header.get(normalize_header(header)) or "").strip()
        if value:
            return value
    return ""


def apply_profile(profile: ImportProfile, raw_row: dict[str, str]) -> dict[str, str] | None:
    """Ligne brute -> ligne canonique ; `None` si le filtre du profil l'écarte (opération annulée, en attente…)."""
    by_header = {normalize_header(k): (v or "") for k, v in raw_row.items() if k != "_line"}
    if profile.filter_column and _cell(by_header, (profile.filter_column,)) not in profile.filter_values:
        return None
    out = dict.fromkeys(REQUIRED_COLUMNS, "")
    out["_line"] = str(raw_row.get("_line", ""))
    for key, canonical in TEXT_FIELDS.items():
        if key in profile.columns:
            out[canonical] = _cell(by_header, profile.columns[key])
    out["Montant"] = _signed_amount(profile, by_header)
    return out


def _is_zero(value: str) -> bool:
    try:
        return parse_amount(value) == 0
    except ValueError:
        return False


def fee_row(profile: ImportProfile, raw_row: dict[str, str], row: dict[str, str]) -> dict[str, str] | None:
    """Frais de l'opération `row` (déjà traduite), en ligne séparée « Frais <banque> » : le montant de l'opération
    reste celui du relevé, donc un relevé importé sans ses frais se complète en le rejouant. `None` sans frais."""
    if FEE_FIELD not in profile.columns:
        return None
    by_header = {normalize_header(k): (v or "") for k, v in raw_row.items() if k != "_line"}
    fee = _cell(by_header, profile.columns[FEE_FIELD])
    if not fee or _is_zero(fee):
        return None
    try:
        amount = repr(-parse_amount(fee))
    except ValueError:
        amount = fee  # illisible : parse_row le signalera avec le texte d'origine
    return {**row, "Commercant": f"{FEE_LABEL} {profile.name}", "Montant": amount, "Categorie": "",
            "Note": row["Commercant"]}


def _translate(profile: ImportProfile, raw_row: dict[str, str]) -> list[dict[str, str]]:
    """Lignes canoniques d'une ligne brute : l'opération, puis ses frais ; vide si le filtre l'écarte."""
    row = apply_profile(profile, raw_row)
    if row is None:
        return []
    fee = fee_row(profile, raw_row, row)
    if fee is None:
        return [row]
    return [fee] if _is_zero(row["Montant"]) else [row, fee]


def _signed_amount(profile: ImportProfile, by_header: dict[str, str]) -> str:
    if "amount" in profile.columns:
        return _cell(by_header, profile.columns["amount"])
    debit = _cell(by_header, profile.columns.get("debit", ()))
    credit = _cell(by_header, profile.columns.get("credit", ()))
    if not (debit or credit):
        return ""
    try:
        return repr((parse_amount(credit) if credit else 0.0) - (parse_amount(debit) if debit else 0.0))
    except ValueError:
        return debit or credit  # illisible : parse_row le signalera avec le texte d'origine


@dataclass
class ParsedFile:
    rows: list[dict[str, str]]
    delimiter: str
    raw_headers: list[str]
    profile: ImportProfile | None
    detected: bool  # profil reconnu automatiquement (False : choisi par l'utilisateur, ou aucun)
    ignored: int  # lignes écartées par le filtre du profil


def _read(content: str, profile: ImportProfile | None) -> tuple[list[dict[str, str]], str, list[str]]:
    if profile and profile.skip_lines:
        content = "\n".join(content.splitlines()[profile.skip_lines:])
    return read_csv(content, delimiter=profile.delimiter if profile else None)


def _detect_in_content(content: str, profiles: list[ImportProfile]) -> ImportProfile | None:
    """Chaque profil lit les en-têtes à sa façon (délimiteur, lignes d'en-tête à sauter)."""
    return _most_specific([p for p in profiles if detect_profile([p], _read(content, p)[2])])


def parse_file(file_bytes: bytes, profiles: list[ImportProfile], selection: str = "auto") -> ParsedFile:
    """Lit un relevé. `selection` : « auto » (détecter), « none » (format Numera/Numbers, sans profil) ou l'id
    d'un profil. Mêmes colonnes obligatoires qu'un fichier sans profil."""
    content = decode_csv(file_bytes)
    profile: ImportProfile | None = None
    if selection == "auto":
        profile = _detect_in_content(content, profiles)
    elif selection != "none":
        profile = next((p for p in profiles if p.id == selection), None)
        if profile is None:
            raise BusinessRuleError(tr("import.profile_unknown", profile=selection))
    rows, delimiter, raw_headers = _read(content, profile)
    if not raw_headers:
        raise BusinessRuleError(tr("errors.csv_empty"))
    if profile:
        translated = [_translate(profile, row) for row in rows]
        canonical = [row for lines in translated for row in lines]
        ignored = sum(1 for lines in translated if not lines)
    else:
        canonical, ignored = [canonicalize_row(row) for row in rows], 0
    available = {k for row in canonical for k, v in row.items() if (v or "").strip() != ""}
    missing = [col for col in MANDATORY_COLUMNS if col not in available]
    if missing:
        raise BusinessRuleError(tr("errors.csv_missing_columns", missing=", ".join(missing)))
    return ParsedFile(canonical, delimiter, raw_headers, profile, selection == "auto" and profile is not None, ignored)
