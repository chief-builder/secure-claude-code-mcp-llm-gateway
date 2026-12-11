#!/bin/sh
# Create a disposable CA and a server certificate in a new directory. The certificate
# is for 127.0.0.1, or for the host given as a second argument: a name or an IPv4 address.
set -eu
umask 077
tls_dir=${1:?Usage: sh make-lab-tls.sh /absolute/path/to/new-directory [host]}
host=${2:-127.0.0.1}
case $host in
  *[!A-Za-z0-9.-]*) echo "make-lab-tls.sh: the host is a name or an IPv4 address" >&2; exit 2 ;;
  *[!0-9.]*) san="DNS:$host" ;;
  *) san="IP:$host" ;;
esac
mkdir "$tls_dir"
cd "$tls_dir"
openssl req -x509 -newkey rsa:2048 -nodes -days 7 \
  -subj '/CN=Secure Claude Component 2A disposable CA' -keyout ca.key -out ca.pem
openssl req -new -newkey rsa:2048 -nodes -subj "/CN=$host" \
  -keyout server.key -out server.csr
printf '%s\n' "subjectAltName=$san" 'extendedKeyUsage=serverAuth' \
  'basicConstraints=critical,CA:FALSE' > server.ext
openssl x509 -req -in server.csr -CA ca.pem -CAkey ca.key -CAcreateserial \
  -out server.pem -days 7 -sha256 -extfile server.ext
rm ca.key ca.srl server.csr server.ext
