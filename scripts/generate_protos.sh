#!/usr/bin/env bash
# Regenerates Python code from the .proto files into generated/.
# Run from anywhere; requires `uv sync` to have been run once.
set -euo pipefail
cd "$(dirname "$0")/.."

rm -rf generated
mkdir -p generated

# grpc_tools bundles the well-known-type protos, so google/protobuf/*.proto
# imports resolve without an extra --proto_path.
uv run python -m grpc_tools.protoc \
    --proto_path=proto \
    --python_out=generated \
    --grpc_python_out=generated \
    --pyi_out=generated \
    $(find proto -name '*.proto')

# Turn the output directories into regular importable packages.
find generated -mindepth 1 -type d -exec touch {}/__init__.py \;

echo "Generated code written to generated/"
