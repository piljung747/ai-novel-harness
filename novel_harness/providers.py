"""Local CLI transports. No API keys in config, no shell interpolation."""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import json
import shutil
import subprocess
import tempfile
import time

ROLES = ("claude", "gemini", "codex")
STATIC_INSTRUCTION = "Follow the creative-writing task in stdin. Return the requested JSON object only. Do not use tools or access files."

class ProviderError(RuntimeError):
    pass

@dataclass(frozen=True)
class Response:
    provider: str
    requested_model: str | None
    text: str
    raw_output: str
    duration_ms: int


def executable(name: str, config: dict) -> str | None:
    candidate = str(config.get(name, {}).get("executable", name))
    return shutil.which(candidate)


def command(name: str, exe: str, model: str = "") -> list[str]:
    if name == "claude":
        args = [exe, "-p", STATIC_INSTRUCTION, "--output-format", "json", "--tools", "",
                "--strict-mcp-config", "--no-session-persistence"]
    elif name == "gemini":
        args = [exe, "-p", STATIC_INSTRUCTION, "--output-format", "json", "--approval-mode", "plan"]
    elif name == "codex":
        args = [exe, "exec", "--sandbox", "read-only", "--skip-git-repo-check"]
    else:
        raise ProviderError(f"Unsupported provider: {name}")
    if model:
        args.extend(["--model", model])
    if name == "codex":
        args.append("-")
    return args


def decode_output(name: str, stdout: str) -> str:
    if name == "codex":
        if not stdout.strip():
            raise ProviderError("Codex returned empty stdout")
        return stdout.strip()
    try:
        value = json.loads(stdout)
    except (ValueError, TypeError) as exc:
        raise ProviderError(f"{name}: CLI stdout is not valid JSON; check CLI version and authentication") from exc
    if not isinstance(value, dict) or value.get("error") or value.get("is_error"):
        raise ProviderError(f"{name}: provider reported an error")
    field = "result" if name == "claude" else "response"
    text = value.get(field)
    if not isinstance(text, str) or not text.strip():
        raise ProviderError(f"{name}: missing or empty {field} in CLI output")
    return text.strip()


def invoke(name: str, prompt: str, config: dict, timeout: int) -> Response:
    exe = executable(name, config)
    if not exe:
        raise ProviderError(f"{name} executable not found. Install and authenticate it on your computer.")
    model = str(config[name].get("model", "")).strip()
    started = time.monotonic()
    try:
        # Do not expose the project or director files through the working directory.
        # Stdin is used for all novel content; it is never an executable argument.
        with tempfile.TemporaryDirectory(prefix="novel-agent-") as temp:
            result = subprocess.run(
                command(name, exe, model), input=prompt, capture_output=True, encoding="utf-8",
                errors="replace", cwd=temp, timeout=timeout, shell=False, check=False,
            )
    except subprocess.TimeoutExpired as exc:
        raise ProviderError(f"{name}: timed out after {timeout}s. Resume to retry this step.") from exc
    except OSError as exc:
        raise ProviderError(f"{name}: CLI could not start ({type(exc).__name__})") from exc
    elapsed = int((time.monotonic() - started) * 1000)
    if result.returncode != 0:
        # Avoid echoing stderr: provider error messages can include private account context.
        raise ProviderError(f"{name}: CLI exited with code {result.returncode}. Check local login/CLI configuration.")
    output = decode_output(name, result.stdout)
    return Response(name, model or None, output, result.stdout, elapsed)
