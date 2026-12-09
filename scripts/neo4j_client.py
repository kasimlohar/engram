#!/usr/bin/env python3
"""Minimal zero-dependency HTTP Cypher client for Neo4j 5."""

from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any


class Neo4jError(RuntimeError):
    """Raised when Neo4j is unreachable or returns a Cypher error."""


@dataclass(frozen=True)
class Neo4jConfig:
    http_url: str
    user: str
    password: str
    database: str

    @classmethod
    def from_env(cls) -> "Neo4jConfig":
        http_url = os.environ.get("NEO4J_HTTP_URL", "http://127.0.0.1:7474").rstrip("/")
        database = os.environ.get("NEO4J_DATABASE", "neo4j").strip() or "neo4j"
        user = os.environ.get("NEO4J_USER", "")
        password = os.environ.get("NEO4J_PASSWORD", "")
        if not user or not password:
            auth_env = os.environ.get("NEO4J_AUTH", "")
            if "/" in auth_env:
                auth_user, auth_pass = auth_env.split("/", 1)
                user = user or auth_user
                password = password or auth_pass
        return cls(
            http_url=http_url,
            user=user or "neo4j",
            password=password or "engram-local",
            database=database,
        )


class Neo4jClient:
    """Thin client over Neo4j's HTTP transactional Cypher endpoint."""

    def __init__(self, config: Neo4jConfig | None = None, timeout: float = 30.0) -> None:
        self.config = config or Neo4jConfig.from_env()
        self.timeout = timeout
        token = base64.b64encode(
            f"{self.config.user}:{self.config.password}".encode("utf-8")
        ).decode("ascii")
        self._auth_header = f"Basic {token}"
        self._endpoint = f"{self.config.http_url}/db/{self.config.database}/tx/commit"

    def run_batch(
        self, statements: list[tuple[str, dict[str, Any] | None]]
    ) -> list[list[dict[str, Any]]]:
        payload = {
            "statements": [
                {"statement": stmt, "parameters": params or {}}
                for stmt, params in statements
            ]
        }
        body = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            self._endpoint,
            data=body,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "Authorization": self._auth_header,
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise Neo4jError(f"Neo4j HTTP {exc.code} at {self._endpoint}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise Neo4jError(
                f"Cannot reach Neo4j at {self._endpoint}: {exc.reason}"
            ) from exc

        data = json.loads(raw)
        errors = data.get("errors") or []
        if errors:
            messages = "; ".join(
                f"{err.get('code', 'Error')}: {err.get('message', '')}" for err in errors
            )
            raise Neo4jError(f"Neo4j Cypher error: {messages}")

        parsed_results: list[list[dict[str, Any]]] = []
        for result in data.get("results", []):
            columns = result.get("columns", [])
            rows: list[dict[str, Any]] = []
            for entry in result.get("data", []):
                values = entry.get("row", [])
                rows.append(dict(zip(columns, values)))
            parsed_results.append(rows)
        return parsed_results

    def query(
        self, statement: str, params: dict[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        results = self.run_batch([(statement, params)])
        return results[0] if results else []

    def ping(self) -> bool:
        rows = self.query("RETURN 1 AS ok")
        return bool(rows and rows[0].get("ok") == 1)
