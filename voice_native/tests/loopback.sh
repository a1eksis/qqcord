#!/bin/sh
# Run in a disposable QQ application with no Discord credentials.
set -eu
umask 077
lib=$(cd "$1" && pwd)
fixture=$(cd "$2" && pwd)
root=$(cd "$(dirname "$0")/../.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export LD_LIBRARY_PATH="$lib:$fixture" DYLD_LIBRARY_PATH="$lib:$fixture"
export QQ_HOME="$work/qq" QQ_CACHE="$work/packages" QQ_CACHE_DIR="$work/cache"
cd "$root/voice_native"
qq build -t native -L "$lib" -L "$fixture" -l external_sender -o "$work/sender" tests/interop.qq

cd "$work"
mkdir -p qqcord voice_native app/src
cp -R "$root/src" "$root/qq.toml" qqcord/
cp -R "$root/voice_native/src" "$root/voice_native/qq.toml" voice_native/
cp "$root/voice_native/tests/peer.qq" app/src/main.qq
# Override only the TCP destination in this copy. Keep hostname and certificate validation.
sed 's/tls_net.dial_webpki(host,port,bundle)/tls_net.dial_webpki(host,port,bundle,"127.0.0.1")/' \
  "$root/src/_gateway_ws.qq" > qqcord/src/_gateway_ws.qq
grep -Fq 'dial_webpki(host,port,bundle,"127.0.0.1")' qqcord/src/_gateway_ws.qq
cat > app/qq.toml <<'EOF'
name = "voice_check"
version = "0.1.0"
src = "src"
entry = "src/main.qq"
[deps]
qqcord = { path = "../qqcord" }
voice_native = { path = "../voice_native" }
[allow-unsafe]
voice_native = ["extern", "trust", "mem"]
EOF
(cd app && qq sync && qq sync --locked && qq pkg-verify && qq build -t native -L "$lib" -o ../peer)

openssl req -new -x509 -nodes -days 1 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 \
  -keyout ca.key -out ca.pem -subj '/CN=Local voice test' \
  -addext "basicConstraints=critical,CA:TRUE" -addext "keyUsage=critical,keyCertSign,cRLSign"
openssl req -new -nodes -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 \
  -keyout server.key -out server.csr -subj '/CN=loop.discord.media'
cat > server.cfg <<'EOF'
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature
extendedKeyUsage=serverAuth
subjectAltName=DNS:loop.discord.media
EOF
openssl x509 -req -in server.csr -CA ca.pem -CAkey ca.key -CAcreateserial -days 1 \
  -out server.pem -extfile server.cfg
node "$root/voice_native/tests/loopback.cjs"
