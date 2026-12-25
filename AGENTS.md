# Proves Core Reference Project - Copilot Instructions

## Project Overview

This is a reference software implementation for the [Proves Kit](https://docs.proveskit.space/en/latest/), combining F Prime (NASA's flight software framework) with Zephyr RTOS to create firmware for embedded flight control boards. The project targets ARM Cortex-M microcontrollers, specifically RP2350 (Raspberry Pi Pico 2) and STM32 boards.

**Repository Size**: ~450MB (primarily from Zephyr workspace and F Prime submodules)
**Languages**: C++ (F Prime components), C (Zephyr integration), Python (testing), FPP (F Prime modeling language), CMake
**Frameworks**: F Prime v4.0.0a1, Zephyr RTOS v4.2.0
**Target Runtime**: Bare metal embedded systems (ARM Cortex-M33/M7)

## Critical Build Prerequisites

### System Dependencies

Before any build steps, ensure you have:

- Python 3.13+ (specified in `.python-version`)
- F Prime system requirements: https://fprime.jpl.nasa.gov/latest/docs/getting-started/installing-fprime/#system-requirements
- Zephyr dependencies: https://docs.zephyrproject.org/latest/develop/getting_started/index.html#install-dependencies
  - **NOTE**: Only install dependencies; do NOT run Zephyr's full setup (handled by Makefile)

### Build Tool: UV Package Manager

This project uses **UV** (v0.8.13) for Python environment management. It is automatically downloaded by the Makefile.

- Do NOT use `pip` or `python -m venv` directly
- Always use `make` targets which invoke UV internally

## Build & Test Workflow

### First-Time Setup (Complete Sequence)

Run these commands **in order** from the repository root. The entire setup takes ~5-10 minutes:

```bash
# Step 1: Initialize git submodules (~1 minute)
make submodules

# Step 2: Create Python virtual environment and install dependencies (~2 minutes)
make fprime-venv

# Step 3: Set up Zephyr workspace and SDK (~3-5 minutes)
make zephyr

# Step 4: Generate F Prime build cache (~1 minute)
make generate

# Step 5: Build the firmware (~2-3 minutes)
make build
```

**IMPORTANT**: The `make` command (default target) runs all of the above automatically.

**Alternative Zephyr Setup**: The new Makefile structure provides more granular Zephyr control:

```bash
# Complete Zephyr setup (equivalent to zephyr)
make zephyr

# Or step-by-step Zephyr setup
make zephyr-config     # Configure west
make zephyr-workspace  # Setup modules and tools
make zephyr-export     # Export environment
make zephyr-python-deps # Install Python dependencies
make zephyr-sdk        # Install SDK
```

### Development Workflow

**After making code changes**:

```bash
# Always run build (it calls generate-if-needed automatically)
make build
```

`make build` resets every submodule. If you have changed or bumped one, read "Submodule edits" under "F Prime skills" first.

**When to run generate explicitly**:

- After modifying `.fpp` files (F Prime component definitions)
- After changing CMakeLists.txt files
- After modifying core F Prime package files
- Command: `make generate`

### Linting & Formatting
**IMPORTANT**: The linter must be run before every commit.
```bash
# Run all pre-commit checks (REQUIRED before committing)
make fmt
```

This runs:

- `clang-format` (C/C++ formatting)
- `cpplint` (C++ style checking using `cpplint.cfg`)
- `ruff` (Python linting and formatting)
- `codespell` (spell checking)
- Standard pre-commit hooks (trailing whitespace, JSON/YAML validation, etc.)

**Configuration**: `.pre-commit-config.yaml`, `cpplint.cfg`, `.clang-format`

### Testing Framework

**Unit Tests**:

```bash
make test-unit
```

Uses CMake/CTest. Unit tests are in `PROVESFlightControllerReference/test/unit-tests/`.

**Testing tiers**: the project's tier model (Helper Test, Component UT, Ztest Lane, SIL, SITL, HWIL) is defined in `GLOSSARY.md`; rollout plan in `docs/plans/testing-roadmap.md`; decisions in `docs/adr/`.

**F Prime Component UTs** (native host build, no hardware):

```bash
make test-fprime-ut    # generate native UT cache if needed, build + run all component UTs
```

The native build lives in `native/` (own `settings.ini`; fprime-zephyr's module registration is platform-guarded so it stays in `library_locations`). Requires host mbedTLS (`brew install mbedtls` / `apt install libmbedtls-dev`). Zephyr-header-bound components register autocode-only natively (see `docs/adr/0002`) and cannot have Component UTs — use helper extraction for those.

To add a UT to a portable component (exemplar: `Components/Watchdog/test/ut/`):

1. Add a `register_fprime_ut` block to the component CMakeLists (copy Watchdog's), listing `test/ut/<Name>TestMain.cpp` + `test/ut/<Name>Tester.cpp` with `UT_AUTO_HELPERS`.
2. `touch` those files as empty stubs (CMake configure needs them to exist), then from `native/` run `fprime-util impl --ut -p <abs component dir> --output-dir <abs component dir>` and rename the `*.template.*` files it writes to `test/ut/` into place. Keep both paths absolute: a relative `--output-dir` can delete existing tester files.
3. Build/run: `make test-fprime-ut` (builds all UTs via `fprime-util build --ut --all` from `native/`, then runs `ctest` scoped to `PROVESFlightControllerReference_` — fprime-extras UTs are excluded; upstream's DropDetector test is seed-flaky). Single component: `ctest --test-dir native/build-fprime-automatic-native-ut -R <Name>`. Run fprime-util from `native/` with `-p <abs component dir>` (as in step 2); from the component dir it finds the Zephyr-only root settings.ini and fails, even with `--build-cache`.
4. Known autocoder quirk: for argument-less `Fw.Signal` from-ports only `ASSERT_from_<port>_SIZE(n)` compiles; the indexed `ASSERT_from_<port>(i)` macro references history types that are never generated.


**Test Framework Details**:

- **Location**: `PROVESFlightControllerReference/test/int/`
- **Framework**: pytest with fprime-gds testing API
- **API**: Uses `IntegrationTestAPI` for sending commands and asserting events/telemetry
- **Communication**: Tests communicate with the board via GDS over UART

**Test Prerequisites**:

1. Board must be connected via USB (appears as CDC ACM device)
2. Firmware must be flashed and running
3. GDS must be running and connected to the board
4. Board must be in operational state (not in bootloader mode)

**Test Examples**:

- **Watchdog Tests**: Start/stop watchdog, verify transition counting
- **IMU Tests**: Send telemetry packets, verify acceleration data
- **RTC Tests**: Set/get time, verify time synchronization

## Project Structure

### Repository Root Files

```
CMakeLists.txt          # Top-level CMake configuration
CMakePresets.json       # CMake presets for Zephyr build
Makefile               # Primary build interface
settings.ini           # F Prime project settings (default board, toolchain)
west.yml               # Zephyr workspace manifest
Kconfig                # Zephyr configuration options
prj.conf               # Zephyr project configuration (USB, I2C, SPI, etc.)
fprime-gds.yml         # GDS command-line defaults
requirements.txt       # Python dependencies
.python-version        # Python version requirement (3.13)
```

### Directory Structure

```
PROVESFlightControllerReference/
├── Components/        # Custom F Prime components
│   ├── ADCS/          # Attitude Determination and Control System
│   ├── AmateurRadio/  # Amateur radio communication
│   ├── AntennaDeployer/ # Antenna deployment mechanism
│   ├── Authenticate/  # HMAC-based command authentication
│   ├── ProvesRouter/  # Packet routing
│   ├── BootloaderTrigger/ # Bootloader mode entry
│   ├── Burnwire/      # Burnwire deployment mechanism
│   ├── CameraHandler/ # Camera management
│   ├── ComDelay/      # Communication delay management
│   ├── DetumbleManager/ # Magnetic detumble control
│   ├── Drv/           # Driver components (IMU, RTC, sensor managers)
│   │   ├── Drv2605Manager/ # Haptic driver
│   │   ├── Ina219Manager/  # Current/power monitor driver
│   │   ├── RtcManager/     # RTC driver
│   │   ├── Tmp112Manager/  # Temperature sensor driver
│   │   └── Veml6031Manager/ # Light sensor driver
│   ├── FatalHandler/  # System error handling
│   ├── FlashWorker/   # Flash memory management
│   ├── FsFormat/      # Filesystem formatting
│   ├── FsSpace/       # Filesystem space monitoring
│   ├── ImuManager/    # LSM6DSO 6-axis IMU management
│   ├── LoadSwitch/    # Power load switch control
│   ├── ModeManager/   # Spacecraft mode management
│   ├── NullPrmDb/     # No-op parameter database
│   ├── PayloadCom/    # Payload communication
│   ├── PowerMonitor/  # Power system monitoring
│   ├── ResetManager/  # System reset management
│   ├── SBand/         # S-Band radio communication
│   ├── StartupManager/ # Startup sequence management
│   ├── ThermalManager/ # Thermal monitoring and control
│   └── Watchdog/      # Hardware watchdog with LED indication
├── ComCcsdsLora/      # CCSDS LoRa communication framing
├── ComCcsdsSband/     # CCSDS S-Band communication framing
├── ComCcsdsUart/      # CCSDS UART communication framing
├── ReferenceDeployment/
│   ├── Main.cpp      # Application entry point
│   └── Top/          # Topology definition
│       ├── instances.fpp   # Component instances
│       └── topology.fpp    # Component connections
├── project/
│   └── config/       # Project-wide FPP configuration
└── test/
    └── int/          # Integration tests (pytest)

lib/
├── fprime/           # F Prime framework (39MB, git submodule)
├── fprime-zephyr/    # F Prime-Zephyr integration (368KB, git submodule)
├── fprime-extras/    # Additional F Prime libraries
└── zephyr-workspace/ # Zephyr RTOS (404MB, git submodule)

boards/               # Custom board definitions
└── bronco_space/
    ├── proves_flight_control_board_v5/     # Base board definition
    ├── proves_flight_control_board_v5c/    # Variant C (LED on GPIO 24)
    └── proves_flight_control_board_v5d/    # Variant D (standard configuration)

bootloader/           # MCUBoot bootloader configuration
Framing/              # F Prime framing/deframing plugin (pip installable)
sequences/            # F Prime command sequences (.seq files)
scripts/              # Utility scripts (key generation, etc.)
tools/                # Development and analysis tools (see tools/README.md)
docs-site/               # Hand-written MkDocs pages (component SDDs are not here)
├── index.md
├── getting-started/     # Setup, build, and flashing documentation
└── additional-resources/  # Board list, board configuration, troubleshooting
```

### Component Documentation

Each component's docs live next to its code, in `<Component>/docs/`. There is no copy step. The MkDocs hook `tools/mkdocs_hooks/component_docs.py` publishes every folder with a `docs/` child under the `extra.component_sources` paths in `mkdocs.yml`:

- `docs/sdd.md` is served at `/components/<Name>/`. Other files keep their names: `docs/USAGE.md` → `/components/<Name>/USAGE/`, `docs/img/x.svg` → `/components/<Name>/img/x.svg`.
- `<Name>` is the component folder name. It must be unique across all sources.
- Every `docs/` folder needs an `sdd.md` with front matter. `title:` is the menu name. `category:` is one of the `extra.component_categories` in `mkdocs.yml` (Core, Communication, Hardware, Sensor, Driver, Storage, Security). A missing or unknown category lands in **Other**.

  ```yaml
  ---
  title: PROVES Router
  category: Security
  ---
  ```

- The hook builds the **Component SDDs** menu. Do not add component pages to `nav:` by hand.
- Link to another component's docs with a normal relative path (`../../LoadSwitch/docs/sdd.md`). Link to code, tests, or FPP with a full `https://github.com/Open-Source-Space-Foundation/proves-core-reference/blob/main/<path>` URL. A relative link to a non-docs file fails the strict build.
- Check docs changes with `make docs-build` (strict, as in CI). Hook tests: `make docs-test`.

### Key Architecture Points

**F Prime + Zephyr Integration**:

- F Prime components defined in `.fpp` files (autocoded to C++)
- Zephyr handles RTOS, drivers, and hardware abstraction
- Main entry point: `PROVESFlightControllerReference/ReferenceDeployment/Main.cpp`
  - **Critical**: 3-second sleep before starting to allow USB CDC ACM initialization
- Build system: CMake with F Prime and Zephyr toolchains
- Default board: `proves_flight_control_board_v5d/rp2350a/m33` (configurable in `settings.ini`)

**Component Types**:

- `.fpp` files: F Prime component definitions (autocoded)
- `.cpp/.hpp` files: Implementation code
- `CMakeLists.txt` in each component: Build registration

## Build System Details

### Generated Artifacts Location

```
build-fprime-automatic-zephyr/  # F Prime + Zephyr build cache
build-artifacts/
├── zephyr.uf2                 # Firmware binary for flashing
└── zephyr/fprime-zephyr-deployment/
    └── dict/ReferenceDeploymentTopologyDictionary.json  # For GDS
```

### CMake Configuration

- **Toolchain**: `lib/fprime-zephyr/cmake/toolchain/zephyr.cmake`
- **Build Type**: Release
- **Board Root**: Repository root (custom board definitions in `boards/`)
- **Important Options**:
  - `FPRIME_ENABLE_FRAMEWORK_UTS=OFF` (no framework unit tests)
  - `FPRIME_ENABLE_AUTOCODER_UTS=OFF` (no autocoder unit tests)

### Makefile Targets Reference

```bash
make help              # Show all available targets
make submodules        # Initialize git submodules
make fprime-venv       # Create Python virtual environment
make zephyr            # Set up Zephyr workspace and ARM toolchain (from lib/makelib/zephyr.mk)
make zephyr-setup      # Conditional Zephyr setup (skips if already set up)
make generate          # Generate F Prime build cache (force)
make generate-if-needed # Generate only if build directory missing
make build             # Build firmware (runs generate-if-needed)
make build-mcuboot     # Build firmware with MCUBoot bootloader signing
make generate-auth-key # Generate AuthDefaultKey.h with a random HMAC key
make fmt               # Run linters and formatters (pre-commit)
make data-budget       # Analyze telemetry data budget (use VERBOSE=1 for details)
make docs-deps         # Install docs dependencies into docs-venv/ and init component-source submodules
make docs-serve        # Serve MkDocs documentation site locally with live reload (http://127.0.0.1:8000)
make docs-build        # Build MkDocs documentation site (strict, as in CI)
make docs-test         # Run the docs hook tests
make gds               # Start F Prime Ground Data System
make gds-integration   # Start GDS without GUI (for CI)
make framer-plugin     # Build and install the CCSDS framing plugin
make sequence SEQ=<name> # Compile a sequence file from sequences/ directory
make sync-sequence-number # Synchronize GDS/flight sequence number
make sync-fprime-skills # Sync the vendored F Prime skills at the pinned nasa/fprime commit
make test-unit         # Run unit tests (CMake/CTest based)
make test-fprime-ut    # Build + run F Prime component UTs (native host build; needs host mbedTLS)
make generate-fprime-ut # (Re)generate the native F Prime UT build cache in native/ (force)
make test-integration  # Run integration tests (requires connected board)
make test-interactive  # Run interactive test selection (use ARGS= for CLI mode)
make bootloader        # Trigger bootloader mode on RP2350
make copy-secrets SECRETS_DIR=<dir> # Copy signing keys and auth key to repo
make make-ci-spacecraft-id # Generate unique spacecraft ID for CI builds
make clean             # Remove all gitignored files
make uv                # Download UV package manager
make pre-commit-install # Install pre-commit hooks
make minimize-uv-cache # Minimize UV cache (CI optimization)
```

### CI/CD Pipeline (`.github/workflows/ci.yaml`)

One workflow runs on every PR and push to `main`. Jobs without a `needs:` link
run in parallel, each on its own runner. The firmware is built once, and every
downstream job downloads the same artifacts.

| Job | Required check | Needs | Notes |
| --- | --- | --- | --- |
| `changes` | | | decides docs-only (the `docs-only` action) |
| `lint` | `lint` | | `make fmt` (pre-commit); always runs |
| `docs` | | | strict MkDocs build and hook tests; always runs |
| `unit-test` | `unit-test` | `changes` | `make test-unit` |
| `fprime-ut` | | `changes` | `make test-fprime-ut`: native component UTs; host mbedTLS, no Zephyr SDK |
| `build` | `build` | `changes` | builds firmware on `deathstar`, uploads artifacts |
| `integration-uart` | `integration-uart` | `build` | flashes, UART tests, YAMCS round-trip (`integration` runner) |
| `integration-radio` | `integration-radio` | `build` | flashes, LoRa radio tests (`integration` runner) |
| `yamcs-build` | | `build` | checks the YAMCS server boots with the MDB |

- `integration-uart` and `integration-radio` start together once `build`
  finishes and land on separate `integration` machines when two are free.
- On PRs that only change markdown or `docs/`/`docs-site/` files, everything
  except `lint` and `docs` is skipped.
- A job skipped because a job it needs failed counts as passing for a required
  check. `build` is a required check, so a failed build still blocks the merge.
  `build` and the hardware jobs use `!cancelled()` so a failed `changes` job
  runs them as for a non-docs PR instead of skipping them.

**Critical for CI Success**:

- Always run `make fmt` before pushing
- Ensure code builds with `make build` locally

## Common Issues & Workarounds

### Issue: Build Fails with "west not found"

**Solution**: Run `make zephyr` to install west and Zephyr SDK.

### Issue: "No such file or directory: fprime-util"

**Solution**: Run `make fprime-venv` to create virtual environment with dependencies.

### Issue: CMake cache errors after changing board configuration

**Solution**: Run `make clean` followed by `make generate build`.

### Issue: Integration tests fail to connect

**Solution**: Ensure GDS is running (`make gds`) and board is connected. Check serial port in GDS output.

### Issue: Build times out (>2 minutes)

**Solution**: First build takes 3-5 minutes. Subsequent builds are faster (~30 seconds). Use `timeout: 300` for initial builds.

## File Modification Guidelines

### When modifying F Prime components:

1. Edit `.fpp` files for interface changes (ports, commands, telemetry, events)
2. Edit `.cpp/.hpp` files for implementation
3. Run `make generate` to regenerate autocoded files
4. Run `make build` to compile
5. Run `make fmt` to lint

### Understanding ReferenceDeploymentTopology and DT_NODE

**Topology Architecture**:
The `ReferenceDeploymentTopology` is the central coordination point for the F Prime application:

**Key Files**:

- `PROVESFlightControllerReference/ReferenceDeployment/Top/ReferenceDeploymentTopology.cpp` - Main topology implementation
- `PROVESFlightControllerReference/ReferenceDeployment/Top/topology.fpp` - FPP topology definition
- `PROVESFlightControllerReference/ReferenceDeployment/Top/instances.fpp` - Component instances

**DT_NODE Usage**:
The topology uses Zephyr Device Tree nodes to access hardware:

```cpp
// Example from ReferenceDeploymentTopology.cpp
static const struct gpio_dt_spec ledGpio = GPIO_DT_SPEC_GET(DT_NODELABEL(led0), gpios);
```

**DT_NODE Explanation**:

- `DT_NODELABEL(led0)` - References the `led0` node from device tree
- `GPIO_DT_SPEC_GET()` - Extracts GPIO specification (port, pin, flags)
- Device tree defines hardware mapping: `led0: led0 { gpios = <&gpio0 23 GPIO_ACTIVE_HIGH>; }`
- Board variants override these mappings (e.g., v5c uses GPIO 24, v5d uses GPIO 23)

**Topology Initialization Sequence**:

1. `initComponents()` - Initialize all F Prime components
2. `setBaseIds()` - Set component ID offsets
3. `connectComponents()` - Wire component ports together
4. `regCommands()` - Register command handlers
5. `configComponents()` - Configure component parameters
6. `loadParameters()` - Load initial parameter values
7. `startTasks()` - Start active component tasks

**Hardware Integration**:

- Topology bridges F Prime components with Zephyr device drivers
- Uses device tree nodes to access sensors, GPIO, UART, etc.
- Board-specific configurations handled through device tree overlays

### When modifying topology:

1. Edit `PROVESFlightControllerReference/ReferenceDeployment/Top/instances.fpp` for new component instances
2. Edit `PROVESFlightControllerReference/ReferenceDeployment/Top/topology.fpp` for connections
3. Run `make generate build`

### When adding new components:

1. Create component directory under `PROVESFlightControllerReference/Components/`
2. Add `CMakeLists.txt` with `register_fprime_library()` or `register_fprime_module()`
3. Add component to parent `CMakeLists.txt` with `add_fprime_subdirectory()`
4. Follow existing component structure (see `Components/Watchdog/` as example)

### ReferenceDeployment Topology and DT_NODE Integration

**Understanding the Topology System**:
The `ReferenceDeploymentTopology` serves as the central coordinator that bridges F Prime components with Zephyr hardware drivers through Device Tree nodes.

**Key Topology Files**:

- `PROVESFlightControllerReference/ReferenceDeployment/Top/ReferenceDeploymentTopology.cpp` - Main implementation
- `PROVESFlightControllerReference/ReferenceDeployment/Top/topology.fpp` - FPP topology definition
- `PROVESFlightControllerReference/ReferenceDeployment/Top/instances.fpp` - Component instances
- `PROVESFlightControllerReference/ReferenceDeployment/Top/ReferenceDeploymentTopologyDefs.hpp` - Type definitions

**DT_NODE Usage Pattern**:

```cpp
// Example from ReferenceDeploymentTopology.cpp
static const struct gpio_dt_spec ledGpio = GPIO_DT_SPEC_GET(DT_NODELABEL(led0), gpios);
```

**How DT_NODE Works**:

1. **Device Tree Definition**: Hardware is defined in `.dts` files (e.g., `led0: led0 { gpios = <&gpio0 23 GPIO_ACTIVE_HIGH>; }`)
2. **DT_NODELABEL**: References the device tree node by label (`led0`)
3. **GPIO_DT_SPEC_GET**: Extracts GPIO specification (port, pin, flags) at compile time
4. **Board Variants**: Different boards override these mappings (v5c uses GPIO 24, v5d uses GPIO 23)

**Topology Initialization Sequence**:

```cpp
void setupTopology(const TopologyState& state) {
    initComponents(state);      // 1. Initialize F Prime components
    setBaseIds();              // 2. Set component ID offsets
    connectComponents();        // 3. Wire component ports together
    regCommands();             // 4. Register command handlers
    configComponents(state);   // 5. Configure component parameters
    loadParameters();          // 6. Load initial parameter values
    startTasks(state);         // 7. Start active component tasks
}
```

**Hardware Integration Points**:

- **GPIO Access**: `GPIO_DT_SPEC_GET(DT_NODELABEL(led0), gpios)` for LED control
- **UART Communication**: Device tree defines CDC ACM UART for console/GDS
- **Sensor Access**: I2C/SPI devices defined in device tree (LSM6DSO, LIS2MDL, etc.)
- **Board-Specific Overrides**: Each board variant can override device tree nodes

**Adding Hardware-Accessing Components**:
When creating components that need hardware access:

1. Define device tree nodes in board `.dts` files
2. Use `DT_NODELABEL()` and `GPIO_DT_SPEC_GET()` in component code
3. Add component to topology in `instances.fpp` and `topology.fpp`
4. Configure hardware access in `ReferenceDeploymentTopology.cpp`

### When modifying board configuration:

1. Edit `settings.ini` to change default board
2. Or use CMake option: `cmake -DBOARD=<board_name>`
3. Board definitions are in `boards/bronco_space/`
4. Run `make clean` then `make generate build`

## Additional Repository Information

### Build Artifacts & Outputs

- **Firmware Binary**: `build-artifacts/zephyr.uf2` (for RP2040/RP2350 boards)
- **Firmware Hex**: `build-artifacts/zephyr.hex` (for STM32 boards)
- **Dictionary**: `build-artifacts/zephyr/fprime-zephyr-deployment/dict/ReferenceDeploymentTopologyDictionary.json`
- **Build Cache**: `build-fprime-automatic-zephyr/` (F Prime + Zephyr build directory)

### Component Architecture

The project includes a comprehensive set of custom F Prime components organized by function:

**ADCS & Control**:
- **ADCS**: Attitude determination and control system
- **DetumbleManager**: Magnetic detumble control

**Communication**:
- **AmateurRadio**: Amateur radio (LoRa) management
- **SBand**: S-Band radio management
- **ComCcsdsLora / ComCcsdsSband / ComCcsdsUart**: CCSDS framing layers for each link
- **ComDelay**: Communication delay management
- **PayloadCom**: Payload communication interface

**Core System**:
- **ModeManager**: Spacecraft operating mode management
- **StartupManager**: Startup sequence and boot count
- **ResetManager**: System reset and watchdog management
- **Watchdog**: Hardware watchdog with LED indication
- **FatalHandler**: System error handling and recovery
- **BootloaderTrigger**: Bootloader mode entry for firmware updates

**Hardware Drivers (Drv/)**:
- **ImuManager**: LSM6DSO 6-axis IMU sensor management
- **Drv2605Manager**: Haptic feedback driver
- **Ina219Manager**: INA219 current/power monitor
- **RtcManager**: RV3028 real-time clock management
- **Tmp112Manager**: TMP112 temperature sensor
- **Veml6031Manager**: VEML6031 ambient light sensor

**Hardware Control**:
- **AntennaDeployer**: Antenna deployment mechanism
- **Burnwire**: Burnwire deployment control
- **CameraHandler**: Camera management
- **LoadSwitch**: Power load switch control
- **PowerMonitor**: Power system monitoring
- **ThermalManager**: Thermal monitoring and control

**Storage**:
- **FlashWorker**: Flash memory read/write management
- **FsFormat**: Filesystem formatting
- **FsSpace**: Filesystem space monitoring
- **NullPrmDb**: No-op parameter database (for systems without persistent storage)

**Security**:
- **Authenticate**: HMAC-based command authentication
- **ProvesRouter**: Routes authenticated vs. unauthenticated commands

### Development Environment

- **Python Version**: 3.13+ (specified in `.python-version`)
- **Package Manager**: UV v0.8.13 (automatically downloaded)
- **Virtual Environment**: `fprime-venv/` (created by Makefile)
- **Zephyr SDK**: ARM toolchain (installed to `~/zephyr-sdk-*`)
- **West Workspace**: `.west/` (Zephyr workspace configuration)

### Git Submodules

The repository uses three main submodules:

- `lib/fprime/` - F Prime framework (NASA's flight software framework)
- `lib/fprime-zephyr/` - F Prime-Zephyr integration layer
- `lib/fprime-extras/` - Additional F Prime libraries
- `lib/zephyr-workspace/` - Zephyr RTOS workspace

### Configuration Files

- `settings.ini` - F Prime project settings and default board
- `prj.conf` - Zephyr project configuration (USB, I2C, SPI, sensors)
- `CMakePresets.json` - CMake presets for different build configurations
- `fprime-gds.yml` - GDS command-line defaults
- `cpplint.cfg` - C++ linting configuration
- `.clang-format` - C/C++ formatting rules

### Development Tools (`tools/`)

The `tools/` directory contains development and analysis tools. See `tools/README.md` for full documentation.

**Data Budget Tool** (`tools/data_budget.py`):
Analyzes F Prime telemetry definitions to calculate serialized byte sizes of telemetry channels and packets. Essential for mission downlink budget planning.

```bash
make data-budget          # Summary: total channels, bytes per telemetry group
make data-budget VERBOSE=1 # Detailed: per-channel sizes, packet breakdowns
```

Output includes bytes per telemetry group (Beacon, Sensor Data, Meta Data, Payload, Health, Parameters).

### Framing Plugin (`Framing/`)

A pip-installable F Prime framing/deframing plugin implementing CCSDS packet framing. Install it with:

```bash
make framer-plugin
```

Required for `make gds-integration` (CI mode GDS). Installed into the virtual environment automatically.

### Command Sequences (`sequences/`)

Pre-defined F Prime command sequences for operational use. Compile a sequence with:

```bash
make sequence SEQ=startup        # Compile sequences/startup.seq
make sequence SEQ=enter_safe     # Compile sequences/enter_safe.seq
```

Available sequences: `startup`, `enter_safe`, `camera_handler_1`, `radio-fast`, `radio_enter_safe`, `your-face`, `not-your-face`.

After compiling, upload the sequence through GDS for execution on the board.

### Authentication & Security

Commands can be HMAC-authenticated using the `TcSecurityDeframer` component. The authentication key is stored in `PROVESFlightControllerReference/Components/TcSecurityDeframer/AuthDefaultKey.h`.

```bash
make generate-auth-key   # Generate a new random HMAC key (only if file doesn't exist)
make copy-secrets SECRETS_DIR=<dir>  # Copy production keys and auth key from a secure directory
```

Firmware is signed with MCUBoot for secure boot. The signing key is at `keys/proves.pem` (copied from the MCUBoot test key or a production key). Build signed firmware with:

```bash
make build-mcuboot       # Build firmware with MCUBoot signing
```

## Trust These Instructions

These instructions are comprehensive and validated. **Only search for additional information if**:

- Instructions are incomplete for your specific task
- You encounter errors not covered in "Common Issues"
- You need board-specific flashing instructions (see docs-site/additional-resources/board-list.md and docs-site/getting-started/build-flash-run.md)

For standard build/test/lint workflows, **trust and follow these instructions exactly** to minimize exploration time and command failures.

## Agent skills

### Issue tracker

GitHub Issues on `open-source-space-foundation/proves-core-reference` (always pass `-R`; this clone has several remotes). See `docs/agents/issue-tracker.md`.

### Triage labels

Default vocabulary: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` and `docs/adr/` at the repo root (created lazily). See `docs/agents/domain.md`.

### F Prime skills

`.claude/skills/fprime-*` and `.claude/skills/jpl-design-principles` are vendored from `nasa/fprime`. Do not edit them: `make sync-fprime-skills` overwrites them. To update, bump `FPRIME_SKILLS_REF` in the `Makefile` and run the sync. Name this project's own skills without the `fprime-` prefix.

The skills assume they are read inside `nasa/fprime`. In this repository, these notes take precedence over them:

- **Paths**: root-relative F Prime paths (`docs/user-manual/`, `docs/how-to/`, `cmake/`, `TestDeploymentsProject/`, `Svc/`, `Fw/`, `GOVERNANCE.md`) are under `lib/fprime/`. This project's components are in `PROVESFlightControllerReference/Components/`.
- **Unit tests**: run `make test-fprime-ut`. `fprime-util` from the repository root selects the Zephyr build, not the native one. To scaffold a test, follow "To add a UT to a portable component" above.
- **Submodule edits**: `make submodules` and every target that depends on it (including `make build`, `make generate` and `make test-fprime-ut`) discard uncommitted and untracked files in every submodule, then check out the commit staged in this repository. Before running one, run `git submodule status` and `git submodule foreach --recursive git status --short`. Ask before continuing if a status line starts with `+` (the submodule is on a different commit), or if any changed file is listed other than the Zephyr `veml6031.c` patch, which the Makefile applies itself. When bumping a submodule, `git add` its path before building, or the build reverts the bump.
- **Integration tests**: write them as `PROVESFlightControllerReference/test/int/<name>_test.py` and run `make test-integration TEST=<name>_test.py`. That target does not look in `<Component>/test/int/`, where the skill puts them. Send commands with `proves_send_and_assert_command` from `common.py`, which uses longer timeouts and retries to suit this hardware; `watchdog_test.py` is an example. For commands that reboot the board, use plain `send_command` as `reset_manager_test.py` does, so a retry cannot reset it twice.
- **Topology**: follow the existing initialization order and `import CdhCore.Subtopology` style in `ReferenceDeployment/Top/`, even where `fprime-topology-development` differs. Do not change either without approval.
- **New components**: `fprime-util new --component` prompts for input. If it cannot run interactively, follow "When adding new components" above.
- **Component diagrams**: skip the `fpp-diagram-render` step in `fprime-component-design-fpp`. Ask before cloning or installing any external tool a skill names.
- **Approvals**: ask the requesting engineer. F Prime's maintainers and CCB only govern changes to F Prime itself.
- **Skills not imported**: some skills mention agents or skills that are absent here (reviewer agents, `fprime-checklist-*`, `fprime-system-test-*`, `maintainer-lookup`, `pr-diff-scoping`, `triage-classifier`, anything in `.github/agents/_shared/`). Skip those steps, and do not fetch them from `nasa/fprime`. Where a skill names `fprime-development`, use `fprime-component-development`. Stop for human review after the requirements, the design and the test plan instead.
- **GDS log times**: check the time base before treating seconds as epoch time. `RtcManager` reports time since boot when the RTC is not seeded or `TIMEBASE` is `TB_PROC_TIME`.

Known errors in the skills. Delete each note once a sync brings in the upstream fix:

- `fprime-cpp-design`: `Fw::StringUtils::string_copy()` returns the destination `char*`, not a byte count, and does not report truncation. Check the source length before copying.
- `fprime-cpp-design`: `format()` returns `Fw::FormatStatus`, not `bool`. Compare it with `Fw::FormatStatus::SUCCESS`.
- `fprime-component-design-fpp`: do not write `import Svc.Sched` or `import Svc.Ping`. `import` takes a port interface; name a port by its qualified type, as in `sync input port run: Svc.Sched`.
- `fprime-component-implementation`: `fprime-util impl` writes `<Component>.template.cpp` and `<Component>.template.hpp`, not `<Component>-template.*`.
- `fprime-component-development`, `fprime-component-unit-test`: the TDD guide they link to is at `lib/fprime/docs/how-to/test/test-driven-development.md`.
- `fprime-component-requirements`: the External References table is required, although the skill's "Output Artifact" section leaves it out.
