"""Docker command executor with a content-addressed record/replay cache.

Every container run the pipeline makes (intake suite runs, reconciliation test runs,
mutants, decoys, gates) goes through `Executor.run`. The request (image recipe tag, script,
input files, network flag, collected outputs) is hashed; the result is stored in
`cache/exec/<sha256>.json`. Modes:

- ``live``: reuse a cached result when present, otherwise run in Docker and record it;
- ``fresh``: always run in Docker and overwrite the record (``--revalidate``);
- ``replay``: cached results only; a missing record is an error, never a silent run.

Replay is what lets `make reproduce` regenerate tasks byte-for-byte without Docker.
"""

from __future__ import annotations

import gzip
import json
import shutil
import subprocess
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel

from taskforge.hashing import canonical_json, sha256_json, sha256_text

EXEC_MODES = ("live", "fresh", "replay")
TAIL_CHARS = 20_000


class ExecCacheMiss(RuntimeError):
    """Replay mode needed a container run that was never recorded."""


@dataclass(frozen=True)
class ExecRequest:
    image: str
    script: str
    files: dict[str, str] = field(default_factory=dict)
    collect: tuple[str, ...] = ()
    network: bool = False
    timeout_sec: int = 900
    label: str = ""
    repeat: int = 0

    def key_material(self) -> dict[str, object]:
        return {
            "v": 1,
            "image": self.image,
            "script": self.script,
            "files": {k: sha256_text(v) for k, v in sorted(self.files.items())},
            "collect": list(self.collect),
            "network": self.network,
            "repeat": self.repeat,
        }

    @property
    def key(self) -> str:
        return sha256_json(self.key_material())


class ExecResult(BaseModel):
    key: str
    label: str = ""
    exit_code: int
    timed_out: bool = False
    stdout: str = ""
    stderr: str = ""
    outputs: dict[str, str] = {}
    duration_sec: float = 0.0

    @property
    def ok(self) -> bool:
        return self.exit_code == 0 and not self.timed_out


def _tail(text: str) -> str:
    return text if len(text) <= TAIL_CHARS else "...[truncated]...\n" + text[-TAIL_CHARS:]


class ImageRegistry:
    """Knows how to build each image tag the executor may be asked to run."""

    def __init__(self) -> None:
        self._builders: dict[str, Callable[[], None]] = {}

    def register(self, tag: str, builder: Callable[[], None]) -> None:
        self._builders[tag] = builder

    def ensure(self, tag: str) -> None:
        probe = subprocess.run(
            ["docker", "image", "inspect", tag], capture_output=True, text=True, check=False
        )
        if probe.returncode == 0:
            return
        builder = self._builders.get(tag)
        if builder is None:
            raise RuntimeError(f"image {tag} is not built and no builder is registered")
        builder()


class Executor:
    def __init__(
        self,
        cache_dir: Path,
        mode: str = "live",
        images: ImageRegistry | None = None,
        tmp_root: Path | None = None,
    ) -> None:
        if mode not in EXEC_MODES:
            raise ValueError(f"exec mode must be one of {EXEC_MODES}, got {mode!r}")
        self.cache_dir = cache_dir / "exec"
        self.mode = mode
        self.images = images or ImageRegistry()
        self.tmp_root = tmp_root
        self.live_runs = 0
        self.cache_hits = 0
        self.used_keys: set[str] = set()

    def _path(self, key: str) -> Path:
        return self.cache_dir / f"{key}.json.gz"

    def lookup(self, request: ExecRequest) -> ExecResult | None:
        path = self._path(request.key)
        if path.is_file():
            data = json.loads(gzip.decompress(path.read_bytes()).decode("utf-8"))
            return ExecResult.model_validate(data)
        return None

    def _store(self, result: ExecResult) -> None:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        raw = json.dumps(result.model_dump(), sort_keys=True, indent=1).encode("utf-8")
        self._path(result.key).write_bytes(gzip.compress(raw, mtime=0))

    def run(self, request: ExecRequest) -> ExecResult:
        key = request.key
        self.used_keys.add(key)
        if self.mode != "fresh":
            cached = self.lookup(request)
            if cached is not None:
                self.cache_hits += 1
                return cached
        if self.mode == "replay":
            raise ExecCacheMiss(
                f"replay mode: no recorded container run for {request.label or 'request'} "
                f"(key {key[:16]}); re-run live with Docker to record it"
            )
        result = self._run_docker(request)
        self._store(result)
        self.live_runs += 1
        return result

    def _run_docker(self, request: ExecRequest) -> ExecResult:
        self.images.ensure(request.image)
        if self.tmp_root is not None:
            self.tmp_root.mkdir(parents=True, exist_ok=True)
        tmp = Path(tempfile.mkdtemp(prefix="tfexec-", dir=self.tmp_root))
        try:
            (tmp / "in").mkdir()
            (tmp / "out").mkdir()
            for rel, content in request.files.items():
                target = tmp / "in" / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content, encoding="utf-8")
            (tmp / "run.sh").write_text(request.script, encoding="utf-8")
            cmd = ["docker", "run", "--rm", "-v", f"{tmp.resolve()}:/tf"]
            if not request.network:
                cmd += ["--network", "none"]
            cmd += [request.image, "bash", "/tf/run.sh"]
            start = time.monotonic()
            timed_out = False
            try:
                proc = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    timeout=request.timeout_sec,
                    check=False,
                    errors="replace",
                )
                exit_code, stdout, stderr = proc.returncode, proc.stdout, proc.stderr
            except subprocess.TimeoutExpired as exc:
                timed_out = True
                exit_code = 124
                stdout = (
                    exc.stdout.decode(errors="replace") if isinstance(exc.stdout, bytes) else ""
                )
                stderr = "timed out"
            duration = time.monotonic() - start
            outputs: dict[str, str] = {}
            for rel in request.collect:
                path = tmp / "out" / rel
                if path.is_file():
                    outputs[rel] = path.read_text(encoding="utf-8", errors="replace")
            return ExecResult(
                key=request.key,
                label=request.label,
                exit_code=exit_code,
                timed_out=timed_out,
                stdout=_tail(stdout),
                stderr=_tail(stderr),
                outputs=outputs,
                duration_sec=round(duration, 2),
            )
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


def describe(request: ExecRequest) -> str:
    """Short human-readable description of a request (for logs)."""
    return f"{request.label or 'exec'} on {request.image} ({canonical_json(request.collect)})"
