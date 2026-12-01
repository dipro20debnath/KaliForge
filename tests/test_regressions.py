"""Regression tests for bugs found while running KaliForge as a normal user."""
import ssl
from pathlib import Path

from core import net
from core.ai_assistant import AIAssistant
from core.permission_manager import PermissionManager
from core.scope_manager import ScopeManager
from tools.catalog import Catalog


# --- scope: a CIDR target inside an in-scope CIDR ------------------------------
def test_cidr_target_inside_scope_cidr():
    scope = ScopeManager()
    scope.add("172.17.0.0/24")
    assert scope.in_scope("172.17.0.0/24")
    assert scope.in_scope("172.17.0.0/25")
    assert scope.in_scope("172.17.0.128/26")
    assert not scope.in_scope("172.17.0.0/16")      # wider than the scope
    assert not scope.in_scope("10.0.0.0/24")


def test_cidr_target_against_ip_and_range_entries():
    scope = ScopeManager()
    scope.add("10.0.0.5")
    scope.add("10.0.1.0-10.0.1.255")
    assert scope.in_scope("10.0.0.5/32")
    assert not scope.in_scope("10.0.0.0/30")
    assert scope.in_scope("10.0.1.0/24")
    assert not scope.in_scope("10.0.0.0/23")


class _Settings:
    _d = {"security.scope_mode": "warn", "security.require_scope_for_lab_only": True,
          "security.confirm_destructive": True, "security.confirm_sudo": True}

    def get(self, key, default=None):
        return self._d.get(key, default)


def test_ping_sweep_of_scoped_network_needs_no_out_of_scope_ack():
    scope = ScopeManager()
    scope.add("192.168.56.0/24")
    decision = PermissionManager(_Settings(), scope).evaluate("nmap -sn 192.168.56.0/24")
    assert decision.allowed
    assert decision.out_of_scope == []


# --- AI assistant: the README example must produce a suggestion ----------------
def test_ai_offline_live_hosts_plural():
    ai = AIAssistant(catalog=Catalog())
    for prompt in ("find live hosts on 192.168.56.0/24",
                   "discover hosts in 192.168.56.0/24",
                   "find alive host on 192.168.56.0/24"):
        commands = [s.command for s in ai.ask(prompt).suggestions]
        assert "nmap -sn 192.168.56.0/24" in commands, prompt


# --- HTTPS: an unreadable CA path must not break every network feature ---------
def test_ssl_context_survives_unreadable_ca_path(monkeypatch):
    def deny(self, *args, **kwargs):
        raise PermissionError(13, "Permission denied", str(self))

    monkeypatch.setenv("SSL_CERT_FILE", "/root/somewhere/ca-bundle.crt")
    monkeypatch.delenv("REQUESTS_CA_BUNDLE", raising=False)
    monkeypatch.setattr(Path, "is_file", deny)
    monkeypatch.setattr(Path, "exists", deny)
    assert isinstance(net._ssl_context(), ssl.SSLContext)


def test_ssl_context_has_no_hardcoded_dev_paths():
    source = Path(net.__file__).read_text()
    assert "/root/" not in source
