---
name: nicla-flash-and-test
description: Build, flash, and verify the Nicla Vision deployment. Use when iterating on NiclaDeployment code — after any change to instances.fpp, topology.fpp, NiclaDeploymentTopology.cpp, or any component used only by the Nicla. Covers the full build→flash→GDS→verify loop and phase-specific smoke tests.
version: 1.0.0
---

# Flash and Test: Nicla Vision


## Key paths

| Thing | Path |
|---|---|
| Deployment sources | `PROVESFlightControllerReference/NiclaDeployment/` |
| Build cache | `build-nicla/` |
| Firmware artifact | `build-artifacts/nicla/zephyr.hex` |
| Dictionary | `build-artifacts/nicla/zephyr/fprime-zephyr-deployment/dict/NiclaDeploymentTopologyDictionary.json` |
| Board | `arduino_nicla_vision/stm32h747xx/m7` |

---

## 1. Build

```bash
make build-nicla
```

If the build cache is stale (after changing `.fpp` files or `CMakeLists.txt`):

```bash
make generate-nicla build-nicla
```

**Check for**: zero errors, `zephyr.hex` present in `build-artifacts/nicla/`.

---

## 2. Flash

The Nicla uses USB DFU. There are two ways to enter DFU mode:

### Option A — Software trigger via F Prime command (preferred after first flash)

With GDS connected and firmware running, send the trigger command. The Nicla deployment includes a `bootloaderTrigger` component that writes `0xdf59` to TAMP_BKP0R (RTC backup register 0, address `0x58004050`) and calls `sys_reboot()`. The Arduino ArduinoCore-mbed bootloader reads this register at startup and enters USB DFU mode when it finds `0xdf59`.

1. In GDS → send `bootloaderTrigger.TRIGGER_BOOTLOADER`
2. In a terminal, **immediately** run `make flash-nicla`

`make flash-nicla` will auto-detect DFU mode and wait up to 30 seconds for the device to appear, so you do not need to race it:

```bash
make flash-nicla
# Output: "No DFU device found. Waiting up to 30s..."
# → Send bootloaderTrigger.TRIGGER_BOOTLOADER from GDS
# → "DFU device detected." — flashes automatically
```

### Option B — Manual double-tap RST (required for first flash)

Double-tap the RST button quickly — the orange LED pulses slowly when DFU is active.

```bash
make flash-nicla
```

### Option C — SWD debug probe

```bash
make flash-nicla RUNNER=openocd
make flash-nicla RUNNER=jlink
```

---

**After flashing**: the board reboots and waits 3 seconds (USB CDC ACM init delay) before the F Prime topology starts.

If `dfu-util -l` shows nothing after double-tap, the tap didn't register — try again. On macOS, you may need to allow the USB device in System Settings → Privacy & Security.

---

## 3. Connect the GDS

The Nicla communicates over its USB CDC ACM port. Find the device:

```bash
# macOS — use cu.* (not tty.*; fprime-gds rejects tty.* on macOS)
ls /dev/cu.usbmodem*
# Linux
ls /dev/ttyACM*
```

```bash
make gds-nicla UART_DEVICE=/dev/cu.usbmodemXXXX
```

For headless / agent use (no browser):
```bash
make gds-nicla UART_DEVICE=/dev/cu.usbmodemXXXX GDS_COMMAND="$(UV_RUN) fprime-gds -g none"
```

Open `http://localhost:5000` to reach the GDS UI.

**Signs the GDS is not connecting**:
- No telemetry channels updating → wrong serial device, or board didn't boot (check LED)
- "Deframer sync lost" in GDS logs → console UART is enabled; rebuild with `CONFIG_UART_CONSOLE=n` (see `boards/arduino_nicla_vision.conf`)

---

## 4. Phase-by-phase verification

### Phase 1 — two deployments build

After `make build-nicla`:
- `build-artifacts/nicla/zephyr.hex` exists
- After flashing and GDS connect: `version.FrameworkVersion` and `version.ProjectVersion` channels update within 1 s of boot (sent by `Version::config(true)` at topology startup, then flushed by the first 1 Hz `tlmSend.Run` tick)

Smoke test commands to send from GDS:
- `cmdDisp.CMD_NO_OP` → expect `cmdDisp.OpCodeCompleted` event

**Phase 1 status**: ✅ COMPLETE as of `0e26a623`. All 3 automated integration tests pass on hardware via `make test-integration-nicla`: `CMD_NO_OP` → OpCodeCompleted, `VERSION(FRAMEWORK)` → `FrameworkVersion` channel, `VERSION(PROJECT)` → `ProjectVersion` channel.

### Phase 2 — watchdog and time

The green LED (`led0`, connected to `gpioWatchdog`) should blink **1 s on / 1 s off** after boot.

```
# In GDS, observe:
health.PingLateWarning  # should NOT fire within 30 s
```

**Hardware watchdog reboot test** (once `HwWatchdog` is wired):
1. Send `watchdog.STOP_WATCHDOG` from GDS
2. The board should reset within the configured `iwdg1` timeout (a few seconds)
3. After reset: board reboots, LED starts blinking again, GDS reconnects
4. Check for a boot-count or boot-event that incremented

**Petting-disabled reboot test** (verify iwdg1 fires when not petted):
1. Break the petting path (e.g., block the rate group by temporarily commenting out `rateGroup1Hz.RateGroupMemberOut[N] -> watchdog.run`)
2. Build and flash
3. Board should reset within the `iwdg1` timeout without any explicit stop command
4. Revert the change

Time sync check (once `SyncedTime` is wired):
```
# channel should read false until TIME arrives from flight controller
syncedTime.Synced == false
syncedTime.LastSyncAge     # increases monotonically
```

### Phase 3 — hub with small messages

Both boards must be connected: Nicla via USB to your laptop, flight controller via its own USB or UART.

1. Open `make gds` (merged dictionary) — Nicla commands appear with `0xF...` opcodes
2. Send a Nicla command (e.g., `cmdDisp.CMD_NO_OP` on the Nicla side, opcode `0xF1000XXX`) from the merged GDS
3. Expect `OK` response routed back through the flight controller
4. Watch `niclaHub.PacketsReceived` / `hubLink.FramesReceived` on the flight-controller side increment
5. Send `niclaManager.NICLA_POWER_OFF` → Nicla link goes down → Nicla commands fail immediately
6. Send `niclaManager.NICLA_POWER_ON` → link recovers

---

## 5. Common issues

| Symptom | Likely cause | Fix |
|---|---|---|
| `dfu-util: No DFU capable USB device found` | Not in DFU mode | Send `bootloaderTrigger.TRIGGER_BOOTLOADER` from GDS, or double-tap RST |
| GDS connects but no telemetry | UART console enabled | Check `boards/arduino_nicla_vision.conf` has `CONFIG_PRINTK=y` only; console should stay off on the data UART |
| `Deframer: sync lost` in GDS logs | F Prime framing corrupt | Likely a stray `printk` in the code path; remove it |
| LED not blinking | Watchdog not configured or rate group not running | Check `topology.fpp` RateGroups connections; verify `gpioWatchdog.open()` is called in `configureTopology()` |
| `health.PingLateWarning` immediately on boot | A component's queue is full or task didn't start | Check stack sizes in `instances.fpp`; look at event log for earlier fatal |
| `fprime-gds` exits immediately | Wrong dictionary path | Run `find build-artifacts/nicla -name "*.json"` to find the actual dict |
| Board not found after flash | USB re-enumeration lag | Wait 4–5 s after flash before looking for `/dev/tty.usbmodem*` |

---

## 6. Iteration loop

```
edit code
  → make build-nicla
  → (from GDS) bootloaderTrigger.TRIGGER_BOOTLOADER → make flash-nicla
  → verify in GDS
  → repeat
```

First flash on a new board still requires double-tap RST to get a firmware with `bootloaderTrigger` onto it. All subsequent flashes are automated via GDS.

If only changing `.cpp`/`.hpp` (no `.fpp` or `CMakeLists.txt` changes): `build-nicla` alone is sufficient; `generate-nicla` is not needed.

If changing `.fpp` or topology: always run `make generate-nicla build-nicla` to regenerate autocoded files.
