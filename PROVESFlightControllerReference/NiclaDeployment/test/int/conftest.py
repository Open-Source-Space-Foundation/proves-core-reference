"""
conftest.py:

Pytest configuration for Nicla Vision integration tests.

Usage:
    # In one terminal — GDS must already be running against the Nicla:
    make gds-nicla UART_DEVICE=/dev/cu.usbmodemXXXX

    # In another terminal:
    make test-integration-nicla

The --with-nicla flag is required; without it every test is skipped so that
the Nicla suite can be collected by an IDE or CI runner without a board
attached and without producing failures.
"""

import time

import pytest
from fprime_gds.common.testing_fw.api import IntegrationTestAPI

NICLA_CMD_DISPATCH = "NiclaDeployment.cmdDisp"

# How long to wait for the first successful CMD_NO_OP before giving up.
_GDS_READY_TIMEOUT_S = 30


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--with-nicla",
        action="store_true",
        default=False,
        help="Enable Nicla Vision hardware integration tests. "
        "Requires GDS running: make gds-nicla UART_DEVICE=...",
    )


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers",
        "nicla: marks tests that require a Nicla Vision board connected via USB",
    )


def pytest_collection_modifyitems(
    config: pytest.Config, items: list[pytest.Item]
) -> None:
    if config.getoption("--with-nicla"):
        return
    skip = pytest.mark.skip(
        reason="Nicla Vision board not enabled (pass --with-nicla to run)"
    )
    for item in items:
        item.add_marker(skip)


@pytest.fixture(scope="session")
def start_gds(fprime_test_api_session: IntegrationTestAPI) -> None:
    """Wait up to 30 s for the Nicla GDS to become responsive.

    Sends CMD_NO_OP in a retry loop. The board has a 3 s USB CDC ACM init
    delay at startup, so the first attempt may well fail.
    """
    deadline = time.time() + _GDS_READY_TIMEOUT_S
    last_exc: Exception | None = None
    while time.time() < deadline:
        try:
            fprime_test_api_session.send_and_assert_command(
                f"{NICLA_CMD_DISPATCH}.CMD_NO_OP",
                timeout=5,
                max_delay=5,
            )
            return
        except Exception as exc:
            last_exc = exc
            time.sleep(1)
    pytest.fail(
        f"Nicla GDS did not become responsive within {_GDS_READY_TIMEOUT_S} s. "
        f"Last error: {last_exc}"
    )
