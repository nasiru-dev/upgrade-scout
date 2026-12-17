"""Deploy policy checks built on PEP 440 versions."""
from packaging.specifiers import SpecifierSet
from packaging.version import InvalidVersion, Version


def meets_policy(deployed: str, policy: str) -> bool:
    try:
        return Version(deployed) in SpecifierSet(policy)
    except InvalidVersion:
        return False


def newest(versions: list[str]) -> str:
    return str(max(Version(v) for v in versions))
