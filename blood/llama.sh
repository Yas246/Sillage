#!/bin/bash
# Construit le `llama-server` livré dans l'app : un seul fichier, sans Homebrew,
# pour tout Mac à puce Apple dès macOS 15. `bundle.sh` le lance s'il manque.
#
#   ./llama.sh        construit build/llama-server
#
# La version est fixée : les mesures de `pilot/trial_tests.blood` valent pour elle.
set -euo pipefail

cd "$(dirname "$0")"
root="$PWD"
tag="b12359"
commit="b1b770d"

work="$(mktemp -d "${TMPDIR:-/tmp}/flash-llama.XXXXXX")"
trap 'rm -rf "$work"' EXIT
trap 'exit 130' INT TERM

git -c advice.detachedHead=false clone -q --depth 1 --branch "$tag" https://github.com/ggml-org/llama.cpp "$work/src"
found="$(git -C "$work/src" rev-parse --short=7 HEAD)"
[ "$found" = "$commit" ] || { echo "llama.cpp $tag a changé : $found au lieu de $commit" >&2; exit 1; }

cmake -S "$work/src" -B "$work/build" \
    -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF \
    -DCMAKE_OSX_DEPLOYMENT_TARGET=15.0 -DCMAKE_OSX_ARCHITECTURES=arm64 \
    -DGGML_NATIVE=OFF -DGGML_METAL=ON -DGGML_METAL_EMBED_LIBRARY=ON -DGGML_OPENMP=OFF \
    -DLLAMA_OPENSSL=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF \
    -DLLAMA_BUILD_UI=OFF -DLLAMA_USE_PREBUILT_UI=OFF >/dev/null
cmake --build "$work/build" --target llama-server -j "$(sysctl -n hw.perflevel0.physicalcpu)" >/dev/null

# Rien d'autre que le système : sinon l'app ne marcherait que sur ce Mac.
if otool -L "$work/build/bin/llama-server" | tail -n +2 | grep -vE '^\s+(/usr/lib|/System/Library)/'; then
    echo "llama-server dépend d'une bibliothèque absente des autres Mac" >&2
    exit 1
fi

mkdir -p "$root/build"
strip -x "$work/build/bin/llama-server"
cp "$work/build/bin/llama-server" "$root/build/llama-server"
cp "$work/src/LICENSE" "$root/build/llama.cpp-LICENSE"
echo "$root/build/llama-server"
