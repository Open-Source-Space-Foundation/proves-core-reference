"""
nicla_phase1_test.py:

Phase 1 smoke tests for the Nicla Vision deployment.

Phase 1 definition:
  - build-artifacts/nicla/zephyr.hex exists after make build-nicla
  - After flashing and GDS connect: version.FrameworkVersion and
    version.ProjectVersion channels carry a non-empty string
  - cmdDisp.CMD_NO_OP roundtrip succeeds

Run with:
    make test-integration-nicla
"""

import pytest
from fprime_gds.common.testing_fw.api import IntegrationTestAPI

pytestmark = [pytest.mark.nicla]

_CMD_DISPATCH = "NiclaDeployment.cmdDisp"
_VERSION = "NiclaDeployment.version"


def test_01_no_op(fprime_test_api: IntegrationTestAPI, start_gds) -> None:
    """CMD_NO_OP roundtrip: topology is running and commands are dispatched."""
    fprime_test_api.clear_histories()
    fprime_test_api.send_and_assert_command(
        f"{_CMD_DISPATCH}.CMD_NO_OP",
        timeout=10,
        max_delay=10,
    )


def test_02_framework_version_telemetry(
    fprime_test_api: IntegrationTestAPI, start_gds
) -> None:
    """version.FrameworkVersion arrives at GDS with a non-empty string.

    Sends VERSION(FRAMEWORK) to trigger a fresh tlmWrite_FrameworkVersion,
    then asserts the channel was received.  This works regardless of whether
    GDS connected before or after board boot.
    """
    fprime_test_api.clear_histories()
    fprime_test_api.send_and_assert_command(
        f"{_VERSION}.VERSION",
        args=["FRAMEWORK"],
        timeout=10,
        max_delay=10,
    )
    result = fprime_test_api.assert_telemetry(
        f"{_VERSION}.FrameworkVersion",
        timeout=5,
    )
    value = str(result.get_val()).strip()
    assert value, (
        f"version.FrameworkVersion should be a non-empty string, got: {result.get_val()!r}"
    )


def test_03_project_version_telemetry(
    fprime_test_api: IntegrationTestAPI, start_gds
) -> None:
    """version.ProjectVersion arrives at GDS with a non-empty string.

    Sends VERSION(PROJECT) to trigger a fresh tlmWrite_ProjectVersion,
    then asserts the channel was received.
    """
    fprime_test_api.clear_histories()
    fprime_test_api.send_and_assert_command(
        f"{_VERSION}.VERSION",
        args=["PROJECT"],
        timeout=10,
        max_delay=10,
    )
    result = fprime_test_api.assert_telemetry(
        f"{_VERSION}.ProjectVersion",
        timeout=5,
    )
    value = str(result.get_val()).strip()
    assert value, (
        f"version.ProjectVersion should be a non-empty string, got: {result.get_val()!r}"
    )
