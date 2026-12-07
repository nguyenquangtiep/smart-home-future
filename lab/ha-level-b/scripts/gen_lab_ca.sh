#!/usr/bin/env sh
# Creates a lab-only CA and a server certificate for SMARTHOME_LAB_HA_HOST. Output goes to
# SMARTHOME_LAB_SECRETS_DIR, which must lie OUTSIDE this repository. Private keys are never
# written inside the repository tree.
set -eu
: "${SMARTHOME_LAB_SECRETS_DIR:?set SMARTHOME_LAB_SECRETS_DIR to a directory outside the repository}"
: "${SMARTHOME_LAB_HA_HOST:=ha.lab.test}"

repo_root=$(cd "$(dirname "$0")/../../.." && pwd)
case "$(cd "$SMARTHOME_LAB_SECRETS_DIR" 2>/dev/null && pwd || echo "$SMARTHOME_LAB_SECRETS_DIR")" in
  "$repo_root"|"$repo_root"/*) echo "refused: secrets directory is inside the repository" >&2; exit 2 ;;
esac

mkdir -p "$SMARTHOME_LAB_SECRETS_DIR/tls"
cd "$SMARTHOME_LAB_SECRETS_DIR/tls"
umask 077

openssl req -x509 -newkey rsa:2048 -nodes -days 30 -subj "/CN=Smart Home Future Lab CA" \
  -keyout ca.key -out ca.crt
openssl req -newkey rsa:2048 -nodes -subj "/CN=$SMARTHOME_LAB_HA_HOST" \
  -keyout server.key -out server.csr
printf 'subjectAltName=DNS:%s,DNS:shf.lab.test\nextendedKeyUsage=serverAuth\n' "$SMARTHOME_LAB_HA_HOST" > server.ext
openssl x509 -req -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial -days 30 \
  -extfile server.ext -out server.crt
rm -f server.csr server.ext
# Public certificates are readable by the containers that verify them; private keys stay 0600.
chmod 644 ca.crt server.crt
echo "lab CA written to $SMARTHOME_LAB_SECRETS_DIR/tls (private keys stay outside the repository)"
