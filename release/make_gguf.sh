#!/usr/bin/env bash
# Untested. Requires a local llama.cpp build with Qwen3.5 hybrid conversion and runtime support.
set -euo pipefail
if (( $# < 2 || $# > 3 )); then
    echo "Usage: LLAMA_CPP_DIR=/path/to/llama.cpp bash make_gguf.sh HF_DIR OUT_DIR [LOCAL_BASE_DIR]" >&2
    exit 2
fi
: "${LLAMA_CPP_DIR:?Set LLAMA_CPP_DIR to the local llama.cpp checkout}"
converter="$LLAMA_CPP_DIR/convert_hf_to_gguf.py"
quantizer="${LLAMA_QUANTIZE:-$LLAMA_CPP_DIR/build/bin/llama-quantize}"
[[ -f "$converter" && -x "$quantizer" ]] || { echo "Missing llama.cpp converter or quantizer" >&2; exit 1; }
hf="$(cd "$1" && pwd)"
out="$2"
base="${3:-Qwen/Qwen3.5-4B}"
if [[ -e "$out" ]]; then
    echo "Use a new GGUF output directory" >&2
    exit 1
fi
export HF_HUB_OFFLINE=1
mkdir -p "$out"
source_dir="$hf"
if [[ -f "$hf/adapter_config.json" ]]; then
    source_dir="$out/merged"
    python "$hf/inference.py" "$hf" "$base" "$source_dir"
fi
[[ -f "$source_dir/config.json" ]] || { echo "Missing text model config" >&2; exit 1; }
python "$converter" "$source_dir" --outtype f16 --outfile "$out/orderpatch-f16.gguf"
for quant in Q8_0 Q6_K; do
    file="orderpatch-$quant.gguf"
    "$quantizer" "$out/orderpatch-f16.gguf" "$out/$file" "$quant"
    test -s "$out/$file"
    sed "s|^FROM .*|FROM ./$file|" "$hf/Modelfile" > "$out/Modelfile.$quant"
done
cp "$out/Modelfile.Q8_0" "$out/Modelfile"
