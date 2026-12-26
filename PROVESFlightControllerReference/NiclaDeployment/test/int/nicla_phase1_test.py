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

    Version::config(true) is called during topology init and immediately
    calls tlmWrite_FrameworkVersion; the channel is flushed to GDS on the
    first 1 Hz tlmSend.Run tick (within 1 s of boot).  start=None searches
    the full history so we find it even if it arrived before this test.
    """
    result = fprime_test_api.assert_telemetry(
        f"{_VERSION}.FrameworkVersion",
        start=None,
        timeout=5,
    )
    value = str(result.get_val()).strip()
    assert value, (
        f"version.FrameworkVersion should be a non-empty string, got: {result.get_val()!r}"
    )


def test_03_project_version_telemetry(
    fprime_test_api: IntegrationTestAPI, start_gds
) -> None:
    """version.ProjectVersion arrives at GDS with a non-empty string."""
    result = fprime_test_api.assert_telemetry(
        f"{_VERSION}.ProjectVersion",
        start=None,
        timeout=5,
    )
    value = str(result.get_val()).strip()
    assert value, (
        f"version.ProjectVersion should be a non-empty string, got: {result.get_val()!r}"
    )
