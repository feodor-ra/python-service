"""Source priority and validation of the merged application configuration."""

from datetime import timedelta
from pathlib import Path

import pytest

from . import (
    Disabled,
    NATSSettings,
    Settings,
    SQLiteDatabaseSettings,
    load_settings,
)


def test_defaults_need_no_secrets_and_run_without_external_services(configuration_dir: Path) -> None:
    settings = load_settings()
    assert isinstance(settings.database, SQLiteDatabaseSettings)
    assert settings.database.path == Path(":memory:")
    assert isinstance(settings.nats, Disabled)
    assert settings.readiness_timeout == timedelta(seconds=2)


def test_one_flag_disables_a_section_even_if_other_fields_remain(configuration_dir: Path) -> None:
    (configuration_dir / "configuration.yaml").write_text("database:\n  enable: false\n")
    assert isinstance(load_settings().database, Disabled)


def test_nested_enable_flag_is_parsed_for_the_discriminator(
    configuration_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ORDERS__DATABASE__ENABLE", "false")
    assert isinstance(load_settings().database, Disabled)


def test_init_values_override_env_yaml_and_dotenv(configuration_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (configuration_dir / ".env").write_text("ORDERS__LOG_LEVEL=debug\n")
    (configuration_dir / "configuration.yaml").write_text("log_level: warning\napi: {port: 8123}\n")
    monkeypatch.setenv("ORDERS__LOG_LEVEL", "error")
    settings = Settings.model_validate({"log_level": "info", "api": {"host": "127.0.0.1", "port": 8000}})
    assert settings.log_level == "info"
    assert settings.api.port == 8000


def test_env_beats_local_file(configuration_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (configuration_dir / "configuration.yaml").write_text("log_level: warning\n")
    monkeypatch.setenv("ORDERS__LOG_LEVEL", "error")
    assert load_settings().log_level == "error"


def test_env_overrides_a_nested_field(configuration_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ORDERS__API__PORT", "6543")
    assert load_settings().api.port == 6543


def test_local_file_enables_nats(configuration_dir: Path) -> None:
    (configuration_dir / "configuration.yaml").write_text("nats:\n  enable: true\n  url: nats://x\n")
    assert isinstance(load_settings().nats, NATSSettings)


def test_incomplete_enabled_section_exits_with_message(configuration_dir: Path) -> None:
    (configuration_dir / "configuration.yaml").write_text(
        "database:\n  enable: true\n  type: postgres\n  host: db\n  port: 5432\n  user: u\n"
    )  # postgres also needs `password` and `name`; `path` from the defaults does not satisfy them
    with pytest.raises(SystemExit, match="invalid configuration"):
        load_settings()


def test_unknown_database_type_is_rejected(configuration_dir: Path) -> None:
    (configuration_dir / "configuration.yaml").write_text("database:\n  enable: true\n  type: mysql\n")
    with pytest.raises(SystemExit, match="invalid configuration"):
        load_settings()


def test_init_source_is_validated_without_yaml(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ValueError, match=r"(?s)database.*union_tag_invalid"):
        Settings.model_validate({"database": {"enable": "not-a-bool"}})


def test_unrelated_env_key_is_ignored(configuration_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ORDERS__LOG_LEVEL", "error")
    monkeypatch.setenv("ORDERS__UNKNOWN_SECTION__VALUE", "x")
    assert load_settings().log_level == "error"


def test_enable_accepts_every_bool_spelling_from_env(configuration_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for spelling in ("0", "off", "no", "false"):
        monkeypatch.setenv("ORDERS__NATS__ENABLE", spelling)
        monkeypatch.setenv("ORDERS__NATS__URL", "nats://x")
        assert isinstance(load_settings().nats, Disabled), spelling
    monkeypatch.setenv("ORDERS__NATS__ENABLE", "yes")
    assert isinstance(load_settings().nats, NATSSettings)


def test_unparseable_enable_is_left_for_validation_to_reject(
    configuration_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ORDERS__NATS__ENABLE", "maybe")
    with pytest.raises(SystemExit, match="invalid configuration"):
        load_settings()
    monkeypatch.setenv("ORDERS__NATS__ENABLE", "off")
    monkeypatch.setenv("ORDERS__NATS__URL", "nats://x")
    (configuration_dir / ".env").write_text("ORDERS__NATS__ENABLE=maybe\n")
    assert isinstance(load_settings().nats, Disabled)
    monkeypatch.delenv("ORDERS__NATS__ENABLE")
    monkeypatch.delenv("ORDERS__NATS__URL")
    with pytest.raises(SystemExit, match="invalid configuration"):
        load_settings()


def test_files_are_resolved_again_after_changing_working_directory(
    configuration_dir: Path, tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert load_settings().api.port == 8000
    other_dir = tmp_path_factory.mktemp("other_configuration")
    defaults = (configuration_dir / "configuration.default.yaml").read_text()
    (other_dir / "configuration.default.yaml").write_text(defaults.replace("8000", "8123"))
    monkeypatch.chdir(other_dir)
    assert load_settings().api.port == 8123


def test_missing_default_configuration_is_not_loaded_from_package(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit, match=r"configuration\.default\.yaml"):
        load_settings()


def test_unknown_log_level_is_rejected(configuration_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ORDERS__LOG_LEVEL", "verbose")
    with pytest.raises(SystemExit, match="invalid configuration"):
        load_settings()


def test_env_can_override_duration(configuration_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ORDERS__READINESS_TIMEOUT", "PT0.125S")
    assert load_settings().readiness_timeout == timedelta(milliseconds=125)


def test_database_typo_is_not_discarded(configuration_dir: Path) -> None:
    (configuration_dir / "configuration.yaml").write_text("database:\n  prot: 5432\n")
    with pytest.raises(SystemExit, match="invalid configuration"):
        load_settings()


def test_old_driver_fields_are_rejected_after_deep_merge(configuration_dir: Path) -> None:
    # Deep merge keeps `path` from the defaults, which the postgres branch must reject.
    (configuration_dir / "configuration.yaml").write_text(
        "database: {type: postgres, host: db, port: 5432, user: u, password: p, name: n}\n"
    )
    with pytest.raises(SystemExit, match="invalid configuration") as error:
        load_settings()
    assert "extra_forbidden" in str(error.value.__cause__)


def test_full_local_file_works_without_development_defaults(configuration_dir: Path) -> None:
    (configuration_dir / "configuration.default.yaml").unlink()
    (configuration_dir / "configuration.yaml").write_text(
        "api: {host: localhost, port: 8000}\ndatabase: {enable: true, type: sqlite, path: ':memory:'}\n"
        "nats: {enable: false}\nlog_level: info\nreadiness_timeout: PT2S\n"
    )
    assert isinstance(load_settings().database, SQLiteDatabaseSettings)


def test_dotenv_sits_between_env_and_deep_merged_yaml(configuration_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (configuration_dir / "configuration.yaml").write_text("api: {port: 8123}\nlog_level: warning\n")
    (configuration_dir / ".env").write_text(
        "ORDERS__LOG_LEVEL=debug\nORDERS__NATS__ENABLE=yes\nORDERS__NATS__URL=nats://x\n"
    )
    settings = load_settings()
    assert settings.log_level == "debug"
    assert isinstance(settings.nats, NATSSettings)
    assert settings.api.host == "127.0.0.1"
    assert settings.api.port == 8123
    monkeypatch.setenv("ORDERS__LOG_LEVEL", "error")
    assert load_settings().log_level == "error"


def test_init_values_override_every_source_and_file_secrets_fill_the_rest(configuration_dir: Path) -> None:
    default = configuration_dir / "configuration.default.yaml"
    default.write_text(default.read_text().replace("log_level: info\n", ""))
    secrets = configuration_dir / "secrets"
    secrets.mkdir()
    (secrets / "ORDERS__LOG_LEVEL").write_text("debug\n")
    (configuration_dir / "configuration.yaml").write_text("log_level: warning\n")
    assert Settings.model_validate({"_secrets_dir": secrets}).log_level == "warning"
    assert Settings.model_validate({"_secrets_dir": secrets, "log_level": "info"}).log_level == "info"
