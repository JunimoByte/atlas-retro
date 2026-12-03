"""Atlas | Tests | Backup | Profile Management.

Unit tests for backup/profile.py.
Covers path expansion, wildcard resolution, profile validation, and lookup.
"""

# =============================================================================
# IMPORTS
# =============================================================================

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

import atlas.backup.profile as profile_module
from atlas.backup.profile import (
    _expand_path_by_type,
    _expand_wildcard,
    _validate_profile_path,
    find_profile,
    get_browser_name_from_path,
)

# =============================================================================
# FIXTURES
# =============================================================================


@pytest.fixture(autouse=True)
def clear_path_cache() -> None:
    """Clear the profile path cache and lru_cache before each test."""
    profile_module._PATH_CACHE.clear()
    profile_module._expand_path_by_type.cache_clear()
    yield
    profile_module._PATH_CACHE.clear()
    profile_module._expand_path_by_type.cache_clear()


# =============================================================================
# TESTS — Expand wildcard
# =============================================================================


def test_expand_wildcard_no_wildcard_returns_path(tmp_path: Path) -> None:
    """Verify that literal paths are returned when no wildcards are present."""
    sub = tmp_path / "profiles"
    sub.mkdir()
    assert sub in _expand_wildcard(tmp_path, Path("profiles"))


def test_expand_wildcard_matches_glob(tmp_path: Path) -> None:
    """Verify wildcard matching for directory segments."""
    (tmp_path / "Profile 1").mkdir()
    (tmp_path / "Profile 2").mkdir()
    assert len(_expand_wildcard(tmp_path, Path("Profile *"))) == 2


def test_expand_wildcard_nonexistent_base(tmp_path: Path) -> None:
    """Verify that an empty list is returned for nonexistent base paths."""
    assert _expand_wildcard(tmp_path / "missing", Path("sub")) == []


def test_expand_wildcard_empty_rel_path_returns_base(tmp_path: Path) -> None:
    """Verify that the base path is returned for an empty relative path."""
    assert tmp_path in _expand_wildcard(tmp_path, Path(""))


def test_expand_wildcard_handles_oserror_on_exists(tmp_path: Path) -> None:
    """Verify that OSError on base.exists() returns empty list safely."""
    with patch.object(Path, "exists", side_effect=OSError("Access denied")):
        assert _expand_wildcard(tmp_path, Path("sub*")) == []
        assert _expand_wildcard(tmp_path, Path("")) == []


# =============================================================================
# TESTS — Expand path by type
# =============================================================================


def test_expand_path_by_type_skips_unexpanded_env_vars() -> None:
    """Verify that unexpanded Windows %VAR% bases are skipped safely."""
    mock_types = {"TestOS": {"CUSTOM": ["%NONEXISTENT_VAR_12345%"]}}
    with patch.dict(profile_module.PATH_TYPES, mock_types, clear=True):
        assert _expand_path_by_type("CUSTOM", "profile", "TestOS") == []


def test_expand_path_by_type_skips_empty_expansion() -> None:
    """Verify that env vars expanding to empty strings are skipped."""
    mock_types = {"TestOS": {"CUSTOM": ["$NONEXISTENT_VAR_54321"]}}
    with patch.dict(profile_module.PATH_TYPES, mock_types, clear=True):
        assert _expand_path_by_type("CUSTOM", "profile", "TestOS") == []


# =============================================================================
# TESTS — Validate profile path
# =============================================================================


def test_validate_profile_path_returns_none_for_missing(
    tmp_path: Path,
) -> None:
    """Verify that None is returned for nonexistent paths."""
    assert _validate_profile_path(tmp_path / "nonexistent", None) is None


def test_validate_profile_path_no_signature_required(tmp_path: Path) -> None:
    """Verify that any existing directory is accepted without a signature."""
    assert _validate_profile_path(tmp_path, False) == str(tmp_path.resolve())


def test_validate_profile_path_with_matching_signature(tmp_path: Path) -> None:
    """Verify that validation passes with a matching signature."""
    (tmp_path / "Preferences").write_text("{}")
    assert _validate_profile_path(tmp_path, "Preferences") is not None


def test_validate_profile_path_with_missing_signature(tmp_path: Path) -> None:
    """Verify that validation fails when the signature is absent."""
    assert _validate_profile_path(tmp_path, "Preferences") is None


def test_validate_profile_path_with_list_signature_any_match(
    tmp_path: Path,
) -> None:
    """Verify that any matching signature in a list satisfies validation."""
    (tmp_path / "Bookmarks").write_text("{}")
    assert (
        _validate_profile_path(tmp_path, ["Preferences", "Bookmarks"])
        is not None
    )


def test_validate_profile_path_caches_result(tmp_path: Path) -> None:
    """Verify that validation results are cached."""
    (tmp_path / "Preferences").write_text("{}")
    result1 = _validate_profile_path(tmp_path, "Preferences")
    result2 = _validate_profile_path(tmp_path, "Preferences")
    assert result1 == result2
    assert len(profile_module._PATH_CACHE) >= 1


# =============================================================================
# TESTS — Find profile
# =============================================================================


def test_find_profile_returns_empty_for_unknown_browser() -> None:
    """Verify that unknown browsers return an empty list."""
    assert find_profile("UnknownBrowser", "windows", browsers_data={}) == []


def test_find_profile_returns_empty_for_empty_os() -> None:
    """Verify that an empty OS string returns no profiles."""
    assert find_profile("Chrome", "", browsers_data={"Chrome": {}}) == []


def test_find_profile_discovers_real_path(tmp_path: Path) -> None:
    """Verify that profiles are discovered when paths and signatures match."""
    profile_dir = tmp_path / "ProfileDir"
    profile_dir.mkdir()
    (profile_dir / "Preferences").write_text("{}")

    fake_browsers = {
        "TestBrowser": {
            "Windows": [
                {
                    "Path": str(profile_dir),
                    "Type": "APPDATA",
                    "Signature": "Preferences",
                }
            ]
        }
    }

    with patch.object(
        profile_module, "_expand_path_by_type", return_value=[profile_dir]
    ):
        result = find_profile(
            "TestBrowser", "windows", browsers_data=fake_browsers
        )

    assert len(result) >= 1


def test_find_profile_deduplicates_paths(tmp_path: Path) -> None:
    """Verify that resolved profile paths are deduplicated."""
    profile_dir = tmp_path / "Profile"
    profile_dir.mkdir()
    (profile_dir / "Prefs").write_text("{}")

    fake_browsers = {
        "TestBrowser": {
            "Windows": [
                {"Path": str(profile_dir), "Type": "A", "Signature": "Prefs"},
                {"Path": str(profile_dir), "Type": "A", "Signature": "Prefs"},
            ]
        }
    }

    with patch.object(
        profile_module, "_expand_path_by_type", return_value=[profile_dir]
    ):
        result = find_profile(
            "TestBrowser", "windows", browsers_data=fake_browsers
        )

    assert len(result) == len(set(r.lower() for r in result))


# =============================================================================
# TESTS — Get browser name from path
# =============================================================================


def test_get_browser_name_from_path_returns_unknown_for_empty() -> None:
    """Verify that 'Unknown' is returned for empty paths."""
    assert get_browser_name_from_path("") == "Unknown"


def test_get_browser_name_from_path_returns_unknown_for_no_match(
    tmp_path: Path,
) -> None:
    """Verify that 'Unknown' is returned when no browser matches the path."""
    result = get_browser_name_from_path(
        str(tmp_path / "SomeRandomPath"), browsers_data={}
    )
    assert result == "Unknown"


def test_expand_path_by_type_skips_unexpanded_posix_vars(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify unset POSIX $XDG_CONFIG_HOME variables are skipped safely."""
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    profile_module._expand_path_by_type.cache_clear()
    mock_types = {"Linux": {"HOME": ["$XDG_CONFIG_HOME"]}}
    with patch.dict(profile_module.PATH_TYPES, mock_types, clear=True):
        assert profile_module._expand_path_by_type(
            "HOME", "chrome", "Linux"
        ) == []


def test_get_browser_name_from_path_respects_directory_boundary(
    tmp_path: Path,
) -> None:
    """Verify Chrome path does not falsely match 'Chrome Canary' prefix."""
    canary = tmp_path / "Chrome Canary" / "Default"
    canary.mkdir(parents=True)
    chrome = tmp_path / "Chrome"
    chrome.mkdir()

    fake_browsers = {
        "Chrome": {
            "Linux": [
                {"Path": str(chrome), "Type": "HOME", "Signature": False}
            ]
        }
    }
    with patch.object(
        profile_module, "_expand_path_by_type", return_value=[chrome]
    ):
        assert (
            get_browser_name_from_path(
                str(canary),
                browsers_data=fake_browsers,
                operating_system="Linux",
            )
            == "Unknown"
        )


def test_expand_path_by_type_resolves_windows_csidl_for_localized_xp(
    tmp_path: Path,
) -> None:
    """Verify localized XP shell folders resolve when %LOCALAPPDATA% unset."""
    localized = tmp_path / "Configuracion local" / "Datos de programa"
    target = localized / "Chrome"
    target.mkdir(parents=True)

    profile_module._expand_path_by_type.cache_clear()
    with patch.dict(
        profile_module.PATH_TYPES,
        {"Windows": {"LOCALAPPDATA": ["%LOCALAPPDATA%"]}},
        clear=True,
    ), patch(
        "atlas.backup.profile._shell_folder_path_csidl", return_value=localized
    ):
        results = profile_module._expand_path_by_type(
            "LOCALAPPDATA", "Chrome", "Windows"
        )
        assert target in results


def test_validate_profile_path_rejects_regular_file(tmp_path: Path) -> None:
    """Verify regular files are rejected even when Signature is False."""
    regular_file = tmp_path / "not_a_dir"
    regular_file.write_text("file", encoding="utf-8")
    assert profile_module._validate_profile_path(regular_file, False) is None


# =============================================================================
# TEST EXECUTION
# =============================================================================

if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
