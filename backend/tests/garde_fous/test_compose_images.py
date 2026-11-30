"""Le compose « images publiées » ne doit pas dériver du compose de production.

`infra/docker-compose.images.yml` est joint à chaque Release (renommé `docker-compose.yml`) : il décrit les
mêmes services que `infra/docker-compose.prod.yml`, mais avec les images GHCR au lieu de `build:`.
"""
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).parents[3]
PUBLISHED = {
    "backend": "numera-backend",
    "backup": "numera-backend",
    "mcp-server": "numera-mcp",
    "frontend": "numera-frontend",
}
# Seuls ces champs diffèrent volontairement (construction locale / chemins de volumes).
DIFFERENT = {"build", "image", "volumes"}


def load(name: str) -> dict:
    return yaml.safe_load((REPO_ROOT / name).read_text())["services"]


def test_same_services_and_settings_as_prod():
    prod, images = load("infra/docker-compose.prod.yml"), load("infra/docker-compose.images.yml")
    assert set(images) == set(prod)
    for name, service in prod.items():
        wanted = {k: v for k, v in service.items() if k not in DIFFERENT}
        got = {k: v for k, v in images[name].items() if k not in DIFFERENT}
        assert got == wanted, name


def test_images_are_ours_and_never_built():
    for name, service in load("infra/docker-compose.images.yml").items():
        assert "build" not in service, name
        assert service["image"] == f"ghcr.io/hugo-galley/{PUBLISHED[name]}:${{{VERSION_REQUIRED}}}", name


# Version obligatoire : jamais `latest` par défaut (une image tirée sans le savoir). La release
# remplace ce motif par la version publiée (`NUMERA_VERSION:-X.Y.Z`, cf. release.yml).
VERSION_REQUIRED = "NUMERA_VERSION:?required"

# Seul le conteneur backup détient la clé de chiffrement et le jeton GitHub des sauvegardes.
BACKUP_ONLY_SECRETS = {"BACKUP_KEY", "GITHUB_BACKUP_TOKEN", "GITHUB_BACKUP_REPO"}


def _env_names(service: dict) -> set[str]:
    return {entry.split("=", 1)[0] for entry in service.get("environment", [])}


def test_backup_secrets_live_only_in_the_backup_container():
    for compose in ("infra/docker-compose.prod.yml", "infra/docker-compose.images.yml", "infra/docker-compose.yml"):
        services = load(compose)
        for name, service in services.items():
            if name != "backup":
                assert not _env_names(service) & BACKUP_ONLY_SECRETS, f"{compose}: {name}"
        assert "BACKUP_TRIGGER_MODE=signal" in services["backend"]["environment"], compose


def test_release_workflow_pins_the_required_version():
    workflow = (REPO_ROOT / ".github/workflows/release.yml").read_text()
    assert "s/NUMERA_VERSION:?[^}]*}/NUMERA_VERSION:-$version}/" in workflow


def test_data_lives_next_to_the_compose_file():
    for name, service in load("infra/docker-compose.images.yml").items():
        for volume in service.get("volumes", []):
            assert not volume.startswith("./backend/"), f"{name}: {volume}"
