"""The OWASP baseline stays closed: no root SSH, no public data ports."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def _text(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_ssh_refuses_a_direct_root_login():
    config = _text("deploy/ssh/sshd_config")
    assert "PermitRootLogin no" in config
    assert "AllowUsers brasaland" in config


def test_ops_user_is_not_root_and_splits_directories():
    script = _text("deploy/user/create-brasaland-ops.sh")
    assert "useradd" in script
    assert "--uid 1000" in script
    assert "brasaland" in script
    assert "/opt/brasaland/app" in script and "-m 755" in script
    assert "/opt/brasaland/logs" in script and "-m 750" in script
    assert "/opt/brasaland/secrets" in script and "-m 700" in script
    assert "USER brasaland" in _text("services/Dockerfile")
    assert "USER brasaland" in _text("uis/Dockerfile")


def test_firewall_allows_only_ssh_and_https():
    rules = _text("deploy/firewall/brasaland-ufw.sh")
    assert "ufw default deny incoming" in rules
    assert 'ufw allow 22/tcp' in rules
    assert 'ufw allow 443/tcp' in rules
    for port in ("6379", "6333", "5555", "8765", "5432", "8000", "3000", "3001"):
        assert f"ufw deny {port}/tcp" in rules
    published = [
        line.strip()
        for line in _text("docker-compose.yml").splitlines()
        if ":" in line and line.strip().startswith("- ")
    ]
    assert "127.0.0.1:6379:6379" in _text("docker-compose.yml")
    assert "127.0.0.1:6333:6333" in _text("docker-compose.yml")
    assert "127.0.0.1:5555:5555" in _text("docker-compose.yml")
    assert '"6379:6379"' not in _text("docker-compose.yml")
    assert '"6333:6333"' not in _text("docker-compose.yml")
    assert '"5555:5555"' not in _text("docker-compose.yml")
    assert published


def test_agent_cannot_write_inventory_or_change_points():
    graph = _text("services/agent/graph.py")
    server = _text("mcps/brasaland_tools/server.py")
    assert 'call_tool("read_inventory"' in graph
    assert "write_inventory" not in graph
    assert "raise ToolFailure(403, READ_ONLY)" in server


def test_api_keys_are_not_a_tracked_env_file():
    ignore = _text(".gitignore")
    assert ".env" in ignore.splitlines()
    assert not (ROOT / "docs").joinpath("security").joinpath(".env").exists()
