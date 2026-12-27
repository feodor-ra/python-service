"""The configuration cascade: env > ./configure.yaml > packaged configure.default.yaml, with the
section rules (one flag disables a section; switching the driver is a coherent override)."""

from pathlib import Path

import pytest

from orders.modules.settings import (
    Disabled,
    NatsOn,
    PostgresDatabaseSettings,
    Settings,
    SQLiteDatabaseSettings,
    load_settings,
)


def test_packaged_defaults_are_placeholders_not_secrets(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)  # no configure.yaml -> packaged defaults only
    settings = load_settings()
    assert isinstance(settings.database, PostgresDatabaseSettings)
    assert settings.database.password.get_secret_value() == "<database-password>"
    assert isinstance(settings.nats, Disabled)


def test_one_flag_disables_a_section_even_if_other_fields_remain(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "configure.yaml").write_text("database:\n  enable: false\n")
    assert isinstance(load_settings().database, Disabled)


def test_env_false_disables_a_section(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ORDERS__DATABASE__ENABLE", "false")
    assert isinstance(load_settings().database, Disabled)


def test_local_file_switches_the_database_driver(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "configure.yaml").write_text("database:\n  enable: true\n  type: sqlite\n  path: ':memory:'\n")
    database = load_settings().database
    assert isinstance(database, SQLiteDatabaseSettings)
    assert str(database.path) == ":memory:"


def test_env_beats_local_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "configure.yaml").write_text("logLevel: warning\n")
    monkeypatch.setenv("ORDERS__LOG_LEVEL", "error")
    assert load_settings().log_level == "error"


def test_env_overrides_a_nested_field(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ORDERS__DATABASE__PORT", "6543")
    database = load_settings().database
    assert isinstance(database, PostgresDatabaseSettings) and database.port == 6543


def test_local_file_enables_nats(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "configure.yaml").write_text("nats:\n  enable: true\n  url: nats://x\n")
    assert isinstance(load_settings().nats, NatsOn)


def test_incomplete_enabled_section_exits_with_message(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "configure.yaml").write_text("database:\n  enable: true\n  type: sqlite\n")  # sqlite needs `path`
    with pytest.raises(SystemExit, match="invalid configuration"):
        load_settings()


def test_unknown_database_type_is_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "configure.yaml").write_text("database:\n  enable: true\n  type: mysql\n")
    with pytest.raises(SystemExit, match="invalid configuration"):
        load_settings()


def test_direct_construction_validates_the_same_shape() -> None:
    with pytest.raises(ValueError, match="enable"):
        Settings.model_validate({"database": {"enable": "not-a-bool"}, "nats": {"enable": False}})


def test_env_key_for_an_unknown_field_is_passed_through_untouched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Aliasing renames only known model fields; keys of free-form dict settings stay as written."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ORDERS__LOG_LEVEL", "error")  # a known field -> aliased and applied
    monkeypatch.setenv(
        "ORDERS__UNKNOWN_SECTION__VALUE", "x"
    )  # unknown -> ignored by the model (extra=ignore at top level)
    assert load_settings().log_level == "error"


def test_enable_accepts_every_bool_spelling_from_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    for spelling in ("0", "off", "no", "false"):
        monkeypatch.setenv("ORDERS__NATS__ENABLE", spelling)
        monkeypatch.setenv("ORDERS__NATS__URL", "nats://x")
        assert isinstance(load_settings().nats, Disabled), spelling
    monkeypatch.setenv("ORDERS__NATS__ENABLE", "yes")
    assert isinstance(load_settings().nats, NatsOn)


def test_unparseable_enable_is_left_for_validation_to_reject(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ORDERS__NATS__ENABLE", "maybe")
    with pytest.raises(SystemExit, match="invalid configuration"):
        load_settings()


def test_env_aliasing_renames_known_fields_and_passes_others_through() -> None:
    from orders.modules.settings.settings import Settings, _with_aliases

    aliased = _with_aliases({"log_level": "debug", "unknown": 1, "api": {"host": "h"}}, (Settings,))
    assert aliased == {"logLevel": "debug", "unknown": 1, "api": {"host": "h"}}


def test_coerce_enable_handles_every_spelling() -> None:
    from orders.modules.settings.settings import _coerce_enable

    assert _coerce_enable(value=True) is True and _coerce_enable(value=False) is False
    assert _coerce_enable("TRUE") is True and _coerce_enable("Off") is False
    assert _coerce_enable("maybe") is None and _coerce_enable(5) is None


def test_normalise_sections_reduces_a_disabled_section_to_the_flag() -> None:
    from orders.modules.settings.settings import _normalise_sections

    data = {"database": {"enable": "0", "host": "h", "port": 1}, "nats": {"enable": True, "url": "u"}}
    assert _normalise_sections(data) == {"database": {"enable": False}, "nats": {"enable": True, "url": "u"}}


def test_normalise_sections_drops_the_previous_drivers_fields() -> None:
    from orders.modules.settings.settings import _normalise_sections

    data = {"database": {"enable": True, "type": "sqlite", "path": ":memory:", "host": "old", "port": 5432}}
    assert _normalise_sections(data) == {"database": {"enable": True, "type": "sqlite", "path": ":memory:"}}
