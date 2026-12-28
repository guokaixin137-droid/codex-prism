#pragma once
#include <stdint.h>

// Pick a profile in platformio.ini. For a new assembly, derive another
// profile and give it a separate NVS namespace for rotation and mirror.
namespace prismboard {
struct Prism50 {
  // ST7789 on the global SPI bus. The display is write-only.
  static constexpr int width=240, height=320;
  static constexpr int sck=4, mosi=6, cs=7, dc=5, rst=10;
  static constexpr uint32_t spiHz=40000000;
  static constexpr bool rotate180=true, mirror=true;
  static constexpr int button=9;  // INPUT_PULLUP, pressed low

  // ADXL-compatible accelerometer with single-tap latch.
  static constexpr bool motion=true;
  static constexpr int sda=0, scl=1;
  static constexpr uint8_t motionAddress=0x53;
  static constexpr uint32_t i2cHz=400000;

  static constexpr bool importAquarium=true;
  static constexpr const char *settings(){return "prism";}
};

// Example for a direct-view display using the same SPI wiring and BOOT key.
struct Square240 : Prism50 {
  static constexpr int height=240;
  static constexpr bool rotate180=false, mirror=false;
  static constexpr bool motion=false, importAquarium=false;
  static constexpr const char *settings(){return "prism240";}
};

#ifndef PRISM_PROFILE
#define PRISM_PROFILE Prism50
#endif
using Board=PRISM_PROFILE;
constexpr int top=(Board::height-240)/2;
static_assert(Board::width==240 && (Board::height==240 || Board::height==320),
              "Use a 240x240 or 240x320 portrait ST7789 panel");
static_assert(Board::spiHz>0 && (!Board::motion || Board::i2cHz>0),
              "An enabled bus needs a nonzero clock");
static_assert(!Board::motion || (Board::motionAddress>0 && Board::motionAddress<128),
              "Use a 7-bit motion sensor address");

// Check collisions among enabled peripherals. Board-specific reserved pins
// and electrical compatibility still need to be checked against the schematic.
constexpr uint32_t bitForPin(int n){
  return n>=0 && n<32 ? uint32_t(1)<<n : 0;
}
constexpr uint32_t usedPins=
    bitForPin(Board::sck)|bitForPin(Board::mosi)|bitForPin(Board::cs)|
    bitForPin(Board::dc)|bitForPin(Board::rst)|bitForPin(Board::button)|
    (Board::motion ? bitForPin(Board::sda)|bitForPin(Board::scl) : 0);
static_assert(__builtin_popcount(usedPins)==6+(Board::motion?2:0),
              "Each enabled signal must have its own GPIO in the 0..31 range");
} // namespace prismboard
