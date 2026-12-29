"""The server-signed form token behind the /host time trap."""

from __future__ import annotations

import dataclasses

import pytest

from app import config, form_token

NOW = 1_800_000_000_000


@pytest.fixture
def secrets_env(monkeypatch: pytest.MonkeyPatch):
    def _set(*, own: str = "", smtp_password: str = "") -> None:
        smtp = dataclasses.replace(config.settings.smtp, password=smtp_password)
        monkeypatch.setattr(
            config,
            "settings",
            dataclasses.replace(config.settings, form_token_secret=own, smtp=smtp),
        )

    _set(smtp_password="mail-password")

    return _set


def test_token_shape(secrets_env) -> None:
    issued_at, signature = form_token.issue(NOW).split(".")
    assert issued_at == str(NOW)
    assert len(signature) == 64
    int(signature, 16)


@pytest.mark.parametrize(
    ("age_ms", "valid"),
    [
        (-1, False),
        (0, False),
        (2_999, False),
        (3_000, True),
        (2 * 60 * 60 * 1000, True),
        (2 * 60 * 60 * 1000 + 1, False),
    ],
)
def test_token_age_window(secrets_env, age_ms: int, valid: bool) -> None:
    assert form_token.is_valid(form_token.issue(NOW), NOW + age_ms) is valid


@pytest.mark.parametrize(
    "token",
    [
        "",
        "x",
        "123",
        "123.",
        ".abc",
        "123.zz",
        f"{NOW}.{'0' * 64}",
        f"{NOW}.{'ñ' * 64}",
        f"-5.{'0' * 64}",
        f"١٢٣.{'0' * 64}",
    ],
)
def test_malformed_or_forged_token_is_rejected(secrets_env, token: str) -> None:
    assert not form_token.is_valid(token, NOW + 5_000)


def test_signature_does_not_transfer_to_another_time(secrets_env) -> None:
    signature = form_token.issue(NOW).split(".")[1]
    assert not form_token.is_valid(f"{NOW - 10_000}.{signature}", NOW)


def test_token_is_bound_to_the_smtp_password(secrets_env) -> None:
    token = form_token.issue(NOW)
    secrets_env(smtp_password="another-password")
    assert not form_token.is_valid(token, NOW + 5_000)


def test_own_secret_takes_precedence(secrets_env) -> None:
    secrets_env(own="o" * 32, smtp_password="one")
    token = form_token.issue(NOW)
    secrets_env(own="o" * 32, smtp_password="two")
    assert form_token.is_valid(token, NOW + 5_000)


def test_without_any_secret_the_key_is_stable_within_the_process(
    secrets_env,
) -> None:
    secrets_env()
    assert form_token.is_valid(form_token.issue(NOW), NOW + 5_000)
