# CLAUDE.md

Reference project demonstrating every major gRPC feature in Python. See
README.md for the full feature-to-file map; this file covers what you need
to work on the code.

## Commands

```bash
uv sync                            # install (editable; run after adding packages)
./scripts/generate_protos.sh       # REQUIRED after editing any proto/ file
./scripts/gen_certs.sh             # once, before TLS/mTLS demos
uv run pytest                      # full suite, in-process servers, ~2s
uv run python -m server.main       # dev server (see --help for tls/auth flags)
uv run python -m client.main       # all insecure demos against a running server
```

## Architecture notes

- `generated/` is protoc output, checked in. Never edit it by hand; edit
  `proto/` and regenerate. It's exposed as top-level packages (`common`,
  `inventory`, `streaming`) via the `[tool.setuptools.packages.find]`
  `where = [".", "generated"]` trick in pyproject.toml, so imports match the
  proto package names (`from inventory.v1 import inventory_pb2`).
- The server is async-only (`grpc.aio`). Sync appears only in
  `client/demos/sync_patterns.py`, deliberately.
- Server interceptors (`server/interceptors/`) skip non-app methods (health,
  reflection, channelz) via `wrapping.is_app_method`; keep that invariant or
  auth will lock out health probes.
- grpc.aio assigns each CLIENT interceptor instance to exactly one RPC-kind
  category (if/elif in grpc/aio/_channel.py), so client interceptors must be
  one class per kind — see `client/interceptors/auth.py`.
- Rich errors: build with helpers in `server/errors.py` (abort_rich unpacks
  a grpc.Status into aio's abort(), since aio has no abort_with_status).
- Tests create a fresh in-process server per test via `create_server(port=0)`
  in `tests/conftest.py`; don't hardcode ports anywhere in tests.
