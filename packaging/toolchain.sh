# Rust and Windows build tools without Visual Studio, for Git Bash:  source packaging/toolchain.sh
# Skip this file on a PC that has Rust and the Visual Studio C++ Build Tools installed.
# Expects in $SPECTRA_TOOLCHAIN: rust/{cargo,rustup}, llvm/, xwin/{crt,sdk} (made by "xwin splat").
# Nothing is written to the system: the settings end with the terminal.
root="${SPECTRA_TOOLCHAIN:-D:/dev}"
export CARGO_HOME="$root/rust/cargo" RUSTUP_HOME="$root/rust/rustup"
export CARGO_TARGET_X86_64_PC_WINDOWS_MSVC_LINKER="$root/llvm/bin/lld-link.exe"
export LIB="$root/xwin/crt/lib/x86_64;$root/xwin/sdk/lib/ucrt/x86_64;$root/xwin/sdk/lib/um/x86_64"
export INCLUDE="$root/xwin/crt/include;$root/xwin/sdk/include/ucrt;$root/xwin/sdk/include/um;$root/xwin/sdk/include/shared"
export CC_x86_64_pc_windows_msvc="$root/llvm/bin/clang-cl.exe"
export CXX_x86_64_pc_windows_msvc="$CC_x86_64_pc_windows_msvc"
export AR_x86_64_pc_windows_msvc="$root/llvm/bin/llvm-lib.exe"
export RC_x86_64_pc_windows_msvc="$root/llvm/bin/llvm-rc.exe"
# This PC runs out of memory before it runs out of processors.
export CARGO_BUILD_JOBS="${CARGO_BUILD_JOBS:-4}"
PATH="$(cygpath -u "$root/rust/cargo/bin"):$(cygpath -u "$root/llvm/bin"):$PATH"
