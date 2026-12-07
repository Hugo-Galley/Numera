"""Profils d'import livrés : un fichier TOML par banque dans `app/import_profiles/` (cf. son README)."""
import tomllib
from functools import cache
from pathlib import Path

from app.domain.import_profiles import ImportProfile, profile_from_dict

PROFILES_DIR = Path(__file__).resolve().parents[2] / "import_profiles"


def load_profiles(directory: Path) -> list[ImportProfile]:
    """Tous les `*.toml` du dossier, triés par id ; un profil invalide ou en double fait échouer le chargement
    (message avec le nom du fichier) plutôt que de disparaître en silence."""
    profiles: list[ImportProfile] = []
    for path in sorted(directory.glob("*.toml")):
        try:
            profiles.append(profile_from_dict(tomllib.loads(path.read_text(encoding="utf-8"))))
        except (ValueError, tomllib.TOMLDecodeError) as exc:
            raise ValueError(f"{path.name}: {exc}") from exc
    ids = [p.id for p in profiles]
    if len(set(ids)) != len(ids):
        raise ValueError(f"duplicate profile ids: {sorted(i for i in set(ids) if ids.count(i) > 1)}")
    return profiles


@cache
def list_profiles() -> list[ImportProfile]:
    return load_profiles(PROFILES_DIR)
