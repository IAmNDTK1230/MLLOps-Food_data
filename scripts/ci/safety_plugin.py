"""Prevent ordinary CI tests from contacting services or loading heavyweight SDKs."""

import importlib.abc
import os
import socket
import sys
from pathlib import Path

import pytest


class ModelImportGuard(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path, target=None):
        if fullname.split(".")[0] in {
            "torch",
            "transformers",
            "fastembed",
            "wandb",
            "boto3",
            "snowflake",
            "mlflow",
        }:
            raise ImportError("Model/cloud SDK loading is disabled in ordinary CI")
        return None


def pytest_sessionstart(session):
    sys.meta_path.insert(0, ModelImportGuard())
    root = Path(__file__).resolve().parents[2]

    def protected_io(event, args):
        if event in {"socket.connect", "socket.getaddrinfo"}:
            raise AssertionError("Network access is forbidden in ordinary CI tests")
        if event not in {"open", "sqlite3.connect"} or not isinstance(
            args[0], (str, bytes, os.PathLike)
        ):
            return
        name = os.fspath(args[0])
        name = name.decode() if isinstance(name, bytes) else name
        if name.startswith("file:"):
            from urllib.parse import urlsplit
            from urllib.request import url2pathname

            name = url2pathname(urlsplit(name).path)
        path = Path(name).resolve()
        if not path.is_relative_to(root):
            return
        rel = path.relative_to(root)
        if rel.parts and rel.parts[0] in {"data", "models", "database", "state", "outputs", "dist"}:
            if event == "open" and not (args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT)):
                raise FileNotFoundError("Runtime assets are absent in source-only CI")
            raise AssertionError(
                "Accepted runtime assets cannot be read or written by ordinary CI tests"
            )
        if path.name.startswith(".env") and not path.name.endswith(".example"):
            raise AssertionError("Private environment files cannot be read by ordinary CI tests")

    sys.addaudithook(protected_io)


@pytest.fixture(autouse=True)
def no_network(monkeypatch, tmp_path):
    def blocked(*args, **kwargs):
        raise AssertionError("Network access is forbidden in ordinary CI tests")

    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)
    # Match a source-only checkout even on a developer machine with accepted assets.
    # Direct opens remain denied by the audit hook; no real file is changed.
    root = Path(__file__).resolve().parents[2]
    real_exists = Path.exists

    def source_only_exists(path):
        resolved = path.resolve()
        if resolved.is_relative_to(root):
            rel = resolved.relative_to(root)
            if rel.parts and rel.parts[0] in {
                "data",
                "models",
                "database",
                "state",
                "outputs",
                "dist",
            }:
                return False
        return real_exists(path)

    monkeypatch.setattr(Path, "exists", source_only_exists)
    # SQLite C-level opens do not emit Python's file-open audit event. Redirect
    # existing imported telemetry aliases as well as future imports to a temp DB.
    from src.rag import monitoring

    original_record = monitoring.record

    def isolated_record(*args, **kwargs):
        kwargs.setdefault("path", tmp_path / "llmops.sqlite")
        return original_record(*args, **kwargs)

    for module in tuple(sys.modules.values()):
        namespace = getattr(module, "__dict__", {})
        if namespace.get("record") is original_record:
            monkeypatch.setattr(module, "record", isolated_record)
