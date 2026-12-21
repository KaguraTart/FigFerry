"""Generate per-machine configuration examples without editing host preferences."""

import json
import shutil
import sys
from pathlib import Path

HOSTS = {
    "claude": ".mcp.json",
    "kimi": "mcp.json",
    "opencode": "opencode.json",
    "minimax": "mcp.json",
    "qoder": ".mcp.json",
    "workbuddy": ".mcp.json",
    "dsh": "cordis.patch.yml",
    "dsh-headless": "figferry.patch.yml",
    "doubao": "stdio-template.json",
}


def config(host, workspace, powerpoint=False, default_format=None):
    args = [
        "-I",
        "-m",
        "figferry",
        "serve",
        "--workspace",
        str(Path(workspace).resolve(strict=True)),
        "--client",
        host,
    ]
    if powerpoint:
        args.append("--powerpoint")
    if default_format:
        args.extend(["--format", default_format])
    server = {"command": sys.executable, "args": args}
    if host == "opencode":
        return {
            "mcp": {
                "figferry": {"type": "local", "command": [sys.executable, *args], "enabled": True}
            }
        }
    if host == "dsh-headless":
        return [
            {
                "insert": [
                    {
                        "id": "mcp-figferry",
                        "name": "@deepseek-ai/dsh-mcp-client",
                        "config": {
                            **server,
                            "serverName": "figferry",
                            "transport": "stdio",
                            "failOnStartupError": True,
                            "toolCallTimeoutMs": 120000,
                        },
                    }
                ]
            }
        ]
    if host == "dsh":
        return [
            {
                "id": "mcp-manager",
                "config": {
                    "servers": {"figferry": {**server, "transport": "stdio", "enabled": True}}
                },
            }
        ]
    return {"mcpServers": {"figferry": server}}


def bundle(target, workspace, powerpoint=False, default_format=None):
    target = Path(target)
    target.mkdir(parents=True, exist_ok=False)
    for host, name in HOSTS.items():
        folder = target / host
        shutil.copytree(Path(__file__).parent / "skills", folder / "skills")
        (folder / name).write_text(
            json.dumps(
                config(host, workspace, powerpoint, default_format), ensure_ascii=False, indent=2
            ),
            encoding="utf-8",
        )
    return {"folder": str(target.absolute()), "templates": list(HOSTS)}
