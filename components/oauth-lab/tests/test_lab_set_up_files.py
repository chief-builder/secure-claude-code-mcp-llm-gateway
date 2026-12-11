"""The certificate script and Keycloak's compose file take a host other than 127.0.0.1."""

import ipaddress
import re
import subprocess
from pathlib import Path

import pytest
from cryptography import x509

HERE = Path(__file__).parents[1]
SCRIPT = HERE / "make-lab-tls.sh"


def names(folder, *host):
    subprocess.run(["sh", str(SCRIPT), str(folder), *host], check=True, capture_output=True, timeout=60)
    assert sorted(path.name for path in folder.iterdir()) == ["ca.pem", "server.key", "server.pem"]
    certificate = x509.load_pem_x509_certificate((folder / "server.pem").read_bytes())
    return list(certificate.extensions.get_extension_for_class(x509.SubjectAlternativeName).value)


def test_the_certificate_is_for_loopback_when_no_host_is_given(tmp_path):
    assert names(tmp_path / "tls") == [x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]


@pytest.mark.parametrize(("host", "expected"), [
    ("localhost", x509.DNSName("localhost")), ("lab.example.test", x509.DNSName("lab.example.test")),
    ("127.0.0.1", x509.IPAddress(ipaddress.ip_address("127.0.0.1"))),
])
def test_the_certificate_is_for_the_host_given(tmp_path, host, expected):
    assert names(tmp_path / "tls", host) == [expected]


@pytest.mark.parametrize("host", ["a b", "a,IP:10.0.0.1", "a/b", "$(id)", "a\nb"])
def test_a_host_that_is_not_a_name_or_an_address_is_refused_and_nothing_is_made(tmp_path, host):
    result = subprocess.run(["sh", str(SCRIPT), str(tmp_path / "tls"), host], capture_output=True, timeout=60)
    assert result.returncode == 2 and not (tmp_path / "tls").exists()


def test_keycloaks_address_comes_from_the_environment_and_its_port_stays_on_loopback():
    text = (HERE / "compose.yaml").read_text()
    assert "--hostname=https://${LAB_KEYCLOAK_HOST:-127.0.0.1}:${LAB_KEYCLOAK_PORT:-8080}" in text
    assert re.findall(r'^\s+- "(.*):8443"$', text, re.M) == ["127.0.0.1:${LAB_KEYCLOAK_PORT:-8080}"]
