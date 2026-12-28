# PlatformIO pre-script. Leave the global package cache untouched.
import os
import shutil
from pathlib import Path

Import("env")  # Provided by SCons.
compiler = os.getenv("PRISM_NATIVE_BIN")
if compiler:
    bindir = Path(compiler)
    if not (bindir / "riscv32-esp-elf-gcc").is_file():
        raise RuntimeError("Missing native RISC-V toolchain")
    env.PrependENVPath("PATH", str(bindir))
    if shutil.which("riscv32-esp-elf-gcc", path=env["ENV"]["PATH"]) != str(bindir / "riscv32-esp-elf-gcc"):
        raise RuntimeError("The configured RISC-V compiler is not first on PATH")
