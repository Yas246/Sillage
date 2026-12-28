#!/bin/sh
# Reconstruit les bibliothèques statiques de transcribe.cpp pour macOS 15,
# avec les mêmes options que la caisse Rust `transcribe-cpp-sys` (Metal).
#
#   sh speech/vendor/build.sh
#
# Source, dans l'ordre : TRANSCRIBE_SRC, le registre cargo, la caisse
# publiée sur crates.io (empreinte vérifiée). Il faut cmake et les outils Xcode.
set -eu

VERSION=0.6.0
SHA256=7f20aca77f01e07a7080ee850286b03518e65514b7478348287d2c7a7c69473e
TARGET=15.0

HERE=$(cd "$(dirname "$0")" && pwd)
WORK=$(mktemp -d "${TMPDIR:-/tmp}/transcribe-build.XXXXXX")
trap 'rm -rf "$WORK"' EXIT INT TERM

SRC=${TRANSCRIBE_SRC:-}
if [ -z "$SRC" ]; then
    for d in "${CARGO_HOME:-$HOME/.cargo}"/registry/src/*/transcribe-cpp-sys-$VERSION; do
        if [ -f "$d/CMakeLists.txt" ]; then SRC=$d; break; fi
    done
fi
if [ -z "$SRC" ]; then
    mkdir "$WORK/dl" "$WORK/crate"
    curl -fsSL "https://static.crates.io/crates/transcribe-cpp-sys/transcribe-cpp-sys-$VERSION.crate" \
        -o "$WORK/dl/src.crate"
    echo "$SHA256  $WORK/dl/src.crate" | shasum -a 256 -c - >/dev/null
    tar -xzf "$WORK/dl/src.crate" -C "$WORK/crate"
    SRC="$WORK/crate/transcribe-cpp-sys-$VERSION"
fi
echo "source : $SRC"

# GGML_NATIVE=OFF : sinon une construction sur M2 ou plus récent plante sur M1.
# GGML_METAL_EMBED_LIBRARY : les noyaux Metal sont dans la bibliothèque.
MACOSX_DEPLOYMENT_TARGET=$TARGET cmake -S "$SRC" -B "$WORK/build" \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_OSX_DEPLOYMENT_TARGET=$TARGET \
    -DCMAKE_OSX_ARCHITECTURES=arm64 \
    -DCMAKE_INSTALL_LIBDIR=lib \
    -DTRANSCRIBE_INSTALL=ON \
    -DTRANSCRIBE_BUILD_TESTS=OFF \
    -DTRANSCRIBE_BUILD_EXAMPLES=OFF \
    -DTRANSCRIBE_BUILD_TOOLS=OFF \
    -DTRANSCRIBE_BUILD_SHARED=OFF \
    -DTRANSCRIBE_METAL=ON \
    -DGGML_METAL_EMBED_LIBRARY=ON \
    -DGGML_NATIVE=OFF \
    -DTRANSCRIBE_USE_OPENMP=OFF \
    -DTRANSCRIBE_USE_SYSTEM_BLAS=OFF >"$WORK/configure.log" 2>&1 ||
    { tail -40 "$WORK/configure.log" >&2; exit 1; }
MACOSX_DEPLOYMENT_TARGET=$TARGET cmake --build "$WORK/build" --parallel "${JOBS:-8}" \
    >"$WORK/build.log" 2>&1 || { tail -60 "$WORK/build.log" >&2; exit 1; }
cmake --install "$WORK/build" --prefix "$WORK/prefix" >"$WORK/install.log" 2>&1 ||
    { tail -40 "$WORK/install.log" >&2; exit 1; }

# Le manifeste donne la liste des bibliothèques à lier : si elle change avec la
# version, package.blood doit suivre.
echo "manifeste :"
cat "$WORK/prefix/lib/transcribe-link.json"
echo

mkdir -p "$HERE/lib" "$HERE/include"
rm -f "$HERE"/lib/*.a
cp "$WORK"/prefix/lib/*.a "$HERE/lib/"
rm -rf "$HERE/include/transcribe" "$HERE/include/transcribe.h"
cp "$WORK/prefix/include/transcribe.h" "$HERE/include/"
cp -R "$WORK/prefix/include/transcribe" "$HERE/include/"

for a in "$HERE"/lib/*.a; do
    bad=$(otool -l "$a" | awk '$1 == "minos" && $2 != "'"$TARGET"'" { n++ } END { print n + 0 }')
    if [ "$bad" != 0 ]; then
        echo "erreur : $a contient $bad objet(s) hors macOS $TARGET" >&2
        exit 1
    fi
    echo "$(basename "$a") : macOS $TARGET"
done
