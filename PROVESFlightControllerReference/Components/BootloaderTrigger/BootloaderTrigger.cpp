// ======================================================================
// \title  BootloaderTrigger.cpp
// \author aychar
// \brief  cpp file for BootloaderTrigger component implementation class
// ======================================================================

#include "PROVESFlightControllerReference/Components/BootloaderTrigger/BootloaderTrigger.hpp"

#ifdef CONFIG_SOC_STM32H747XX_M7
// 0xdf59 at 0x58004050 (TAMP_BKP0R): verified by disassembly of NICLA_VISION/bootloader.elf.
#include <zephyr/sys/reboot.h>
#else
#include <pico/bootrom.h>
#endif

namespace Components {

// ----------------------------------------------------------------------
// Component construction and destruction
// ----------------------------------------------------------------------

BootloaderTrigger ::BootloaderTrigger(const char* const compName) : BootloaderTriggerComponentBase(compName) {}

BootloaderTrigger ::~BootloaderTrigger() {}

// In the future this command/component should either be removed entirely, or some kind of protection
// should be added to ensure this can't be ran when the satellite is in space
void BootloaderTrigger ::TRIGGER_BOOTLOADER_cmdHandler(FwOpcodeType opCode, U32 cmdSeq) {
#ifdef CONFIG_SOC_STM32H747XX_M7
    *reinterpret_cast<volatile uint32_t*>(0x58024800U) |= (1U << 8);  // PWR_CR1.DBP: unlock backup domain
    *reinterpret_cast<volatile uint32_t*>(0x58004050U) = 0xdf59U;
    sys_reboot(SYS_REBOOT_COLD);
#else
    reset_usb_boot(0, 0);
#endif
}

}  // namespace Components
