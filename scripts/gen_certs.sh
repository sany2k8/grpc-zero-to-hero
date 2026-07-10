#!/usr/bin/env bash
# Generates a local CA, a server certificate (TLS), and a client certificate
# (mTLS) into certs/. Self-signed, for local development only.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p certs
cd certs

# 1. Certificate authority. Both sides trust this CA rather than each other's
#    certs directly, which mirrors how real deployments work.
openssl genrsa -out ca.key 4096 2>/dev/null
openssl req -x509 -new -nodes -key ca.key -sha256 -days 365 \
    -subj "/CN=grpc-zero-to-hero-ca" -out ca.crt

# 2. Server certificate. The SAN list must contain every name clients will
#    dial: localhost for local runs, "server" for docker-compose.
openssl genrsa -out server.key 2048 2>/dev/null
openssl req -new -key server.key -subj "/CN=localhost" -out server.csr
cat > server.ext <<'EOF'
subjectAltName = DNS:localhost, DNS:server, IP:127.0.0.1
EOF
openssl x509 -req -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial \
    -days 365 -sha256 -extfile server.ext -out server.crt 2>/dev/null

# 3. Client certificate, presented by clients when the server runs with
#    --mtls and verified against the same CA.
openssl genrsa -out client.key 2048 2>/dev/null
openssl req -new -key client.key -subj "/CN=demo-client" -out client.csr
openssl x509 -req -in client.csr -CA ca.crt -CAkey ca.key -CAcreateserial \
    -days 365 -sha256 -out client.crt 2>/dev/null

rm -f server.csr client.csr server.ext
echo "Wrote certs/: ca.crt ca.key server.crt server.key client.crt client.key"
