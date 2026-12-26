# Installation and platform support

## Tested platform

The current commands were executed on Omarchy Linux (Arch family), Python 3.11 in the project's existing environment, CPU-only PyTorch and ns-3 3.44 Python distribution. The compiled local C++ validator built and ran. Other operating systems below are documented, not empirically tested here.

## Prerequisites

- Python 3.11 and project `.venv` (or set `HOSPITAL_PYTHON` to a compatible interpreter with the pinned packages).
- C++20 compiler, `pkg-config` not required for the tested pip wheel, standard C/C++ build tools.
- ns-3 3.44 pip distribution (`ns3==3.44.post0`) for the supplied Linux build script.
- Optional LibreOffice for DOCX-to-PDF review. `python-docx` 1.2.0 is available in the project environment.

The exact Python package pins are in `requirements-pinned.txt`. Use the project environment: do not install a second CUDA/ROCm PyTorch stack for this CPU workflow.

## Arch / Omarchy

```bash
cd "$HOME/Documents/CNNP/PROJECT"
"NS-3 Simulation/scripts/install_arch.sh"   # installs system build prerequisites; review package-manager prompts
"NS-3 Simulation/scripts/build_ns3.sh"
"NS-3 Simulation/scripts/test.sh"
```

The installer invokes pacman and requires an enabled Arch repository/network. It does not install or replace the project venv.

## Ubuntu / Debian

```bash
cd "$HOME/Documents/CNNP/PROJECT"
sudo apt update
sudo apt install -y build-essential g++ python3.11 python3.11-venv python3-pip pkg-config
"NS-3 Simulation/scripts/install_ubuntu_debian.sh"
"NS-3 Simulation/scripts/build_ns3.sh"
"NS-3 Simulation/scripts/test.sh"
```

Availability of Python 3.11 packages depends on distribution release; use a supported repository or existing Python 3.11 environment. This path is documented, not tested in the current run.

## Windows 10/11

Use WSL2 with an Ubuntu distribution. Install prerequisites inside WSL following Ubuntu steps, then clone/open the repository within the WSL Linux filesystem for best I/O behavior. PowerShell convenience wrapper:

```powershell
cd $HOME\Documents\CNNP\PROJECT
.\"NS-3 Simulation\"\scripts\run.ps1 -Mode python -Seed 1603 -Duration 8
```

For native shell commands use WSL bash and quote the folder name. Native Windows compilation of the supplied ns-3.44 Linux wheel is unsupported. WSL2 procedure is documented but not tested here.

## macOS (Intel and Apple Silicon)

Install Xcode Command Line Tools and Homebrew, then Python 3.11, CMake and a C++20 toolchain. Create/use the repository Python 3.11 environment and install exact compatible project packages from `requirements-pinned.txt`. The included `build_ns3.sh` currently expects the Linux layout of the pip ns-3 wheel (`lib64` and GNU linker flags); macOS users must build ns-3 from source or adapt the linker flags/library directory for their installation. Python/replay mode may work with the Python dependencies, but integrated C++ ns-3 is not claimed until compiled and tested on that host. Intel and Apple Silicon paths are documented, not tested.

## Path portability

Scripts derive their own folder and repository paths from the script location. Quote every `NS-3 Simulation/...` path. Set `HOSPITAL_PYTHON` to override the default project `.venv/bin/python`. No username-specific absolute paths are embedded in scripts.

## Platform-specific Python packages

`requirements-pinned.txt` is the tested Omarchy/Linux set and includes the CPU-only PyTorch wheel and ns-3 3.44 Python distribution. On macOS use `requirements-portable.txt` plus the matching native PyTorch 2.7.1 wheel; do not use the Linux `+cpu` wheel tag on macOS. The packet C++ validator still requires building/adapting ns-3 from source on macOS. The common dependency list is pinned, but the Mac build has not been tested.
