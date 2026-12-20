#!/usr/bin/env python3
"""Safe monitor mode discovery and application for Savana OS."""
import json
import math
import os
import re
import tempfile
import shutil
import subprocess


def _run(argv, timeout=15):
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, check=False)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, str(exc)


def parse_xrandr_modes(output):
    displays, current = [], None
    for line in output.splitlines():
        if line and not line[0].isspace():
            match = re.match(r"^(\S+)\s+(connected|disconnected)\b(.*)$", line)
            if match:
                if current and current["connected"]:
                    displays.append(current)
                current = {"name": match.group(1), "connected": match.group(2) == "connected",
                           "primary": bool(re.search(r"\bprimary\b", match.group(3))),
                           "current": None, "modes": []}
            else:
                if current and current["connected"]:
                    displays.append(current)
                current = None
            continue
        if not current or not current["connected"]:
            continue
        match = re.match(r"^\s+(\d{3,5}x\d{3,5})\s+(.+)$", line)
        if not match:
            continue
        for token in match.group(2).split():
            rate = re.match(r"^(\d+(?:\.\d+)?)([*+]*)$", token)
            if not rate:
                continue
            mode = {"size": match.group(1), "refresh": round(float(rate.group(1)), 3)}
            if mode not in current["modes"]:
                current["modes"].append(mode)
            if "*" in rate.group(2):
                current["current"] = mode
    if current and current["connected"]:
        displays.append(current)
    return displays


def parse_wlr_modes(output):
    displays, current, in_modes = [], None, False
    for line in output.splitlines():
        header = re.match(r"^Output\s+(\S+)(?:\s+.*)?$", line)
        if header:
            if current and current["connected"]:
                displays.append(current)
            current = {"name": header.group(1), "connected": False, "primary": False,
                       "current": None, "modes": []}
            in_modes = False
            continue
        if current is None:
            continue
        stripped = line.strip()
        if stripped.startswith("Enabled:"):
            current["connected"] = stripped.split(":", 1)[1].strip().lower() == "yes"
        elif stripped == "Modes:":
            in_modes = True
        elif in_modes:
            match = re.match(r"^(\d{3,5}x\d{3,5})\s+px,\s+(\d+(?:\.\d+)?)\s+Hz(.*)$", stripped)
            if match:
                mode = {"size": match.group(1), "refresh": round(float(match.group(2)), 3)}
                if mode not in current["modes"]:
                    current["modes"].append(mode)
                if "current" in match.group(3):
                    current["current"] = mode
            elif stripped:
                in_modes = False
    if current and current["connected"]:
        displays.append(current)
    return displays


def display_info(env=None, which=None, runner=None):
    env = os.environ if env is None else env
    which = shutil.which if which is None else which
    runner = _run if runner is None else runner
    session = env.get("XDG_SESSION_TYPE", "").lower()
    if session == "wayland" or (env.get("WAYLAND_DISPLAY") and not env.get("DISPLAY")):
        if not which("wlr-randr"):
            return {"supported": False, "backend": "wayland", "outputs": [],
                    "err": "O utilitário wlr-randr não está instalado."}
        code, output = runner(["wlr-randr"])
        backend = "wlr-randr"
        displays = parse_wlr_modes(output) if code == 0 else []
    elif env.get("DISPLAY") and which("xrandr"):
        code, output = runner(["xrandr", "--query"])
        backend = "xrandr"
        displays = parse_xrandr_modes(output) if code == 0 else []
    else:
        return {"supported": False, "backend": "none", "outputs": [],
                "err": "Não foi possível identificar um gerenciador de vídeo compatível nesta sessão."}
    if code != 0:
        return {"supported": False, "backend": backend, "outputs": [],
                "err": output.strip() or "Falha ao consultar monitores."}
    return {"supported": bool(displays), "backend": backend, "outputs": displays,
            "err": None if displays else "Nenhum monitor conectado com modos disponíveis."}


def display_apply(output, size, refresh, env=None, which=None, runner=None):
    env = os.environ if env is None else env
    which = shutil.which if which is None else which
    runner = _run if runner is None else runner
    if not isinstance(output, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,80}", output):
        return {"ok": False, "err": "Identificador de monitor inválido."}
    if not isinstance(size, str) or not re.fullmatch(r"\d{3,5}x\d{3,5}", size):
        return {"ok": False, "err": "Resolução inválida."}
    try:
        rate = round(float(refresh), 3)
    except (TypeError, ValueError):
        return {"ok": False, "err": "Frequência inválida."}
    if not math.isfinite(rate) or rate <= 0 or rate > 1000:
        return {"ok": False, "err": "Frequência fora do intervalo permitido."}
    info = display_info(env=env, which=which, runner=runner)
    if not info["supported"]:
        return {"ok": False, "err": info["err"]}
    display = next((item for item in info["outputs"] if item["name"] == output), None)
    selected = {"size": size, "refresh": rate}
    if not display or selected not in display["modes"]:
        return {"ok": False, "err": "O modo solicitado não é suportado por este monitor."}
    previous = display.get("current")
    if previous == selected:
        return {"ok": True, "unchanged": True, "display": info}
    if info["backend"] == "wlr-randr":
        mode_arg = "%s@%sHz" % (size, ("%.3f" % rate).rstrip("0").rstrip("."))
        command = ["wlr-randr", "--output", output, "--mode", mode_arg]
    else:
        command = ["xrandr", "--output", output, "--mode", size, "--rate", str(rate)]
    code, message = runner(command)
    after = display_info(env=env, which=which, runner=runner)
    updated = next((item for item in after.get("outputs", []) if item["name"] == output), None)
    if code == 0 and updated and updated.get("current") == selected:
        return {"ok": True, "display": after}
    rollback = "não necessário"
    if previous:
        if info["backend"] == "wlr-randr":
            old_rate = ("%.3f" % previous["refresh"]).rstrip("0").rstrip(".")
            restore = ["wlr-randr", "--output", output, "--mode",
                       "%s@%sHz" % (previous["size"], old_rate)]
        else:
            restore = ["xrandr", "--output", output, "--mode", previous["size"],
                       "--rate", str(previous["refresh"])]
        restore_code, _ = runner(restore)
        rollback = "restaurado" if restore_code == 0 else "falhou; verifique a configuração do monitor"
    return {"ok": False, "err": message.strip() or "O modo não foi confirmado pelo sistema.",
            "rollback": rollback, "display": after}



def _profile_path(path=None):
    if path:
        return os.path.abspath(path)
    config_home = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(config_home, "savana", "display.json")


def save_display_profile(output, size, refresh, path=None):
    """Atomically save a validated monitor mode with owner-only file permissions."""
    if not isinstance(output, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,80}", output):
        return False
    if not isinstance(size, str) or not re.fullmatch(r"\d{3,5}x\d{3,5}", size):
        return False
    try:
        rate = float(refresh)
    except (TypeError, ValueError):
        return False
    if not math.isfinite(rate) or rate <= 0 or rate > 1000:
        return False

    target = _profile_path(path)
    directory = os.path.dirname(target)
    temporary = None
    try:
        os.makedirs(directory, mode=0o700, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix=".display-", dir=directory)
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump({"output": output, "size": size, "refresh": round(rate, 3)}, stream)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
        return True
    except OSError:
        if temporary:
            try:
                os.unlink(temporary)
            except OSError:
                pass
        return False


def load_display_profile(path=None):
    """Return a validated saved monitor mode, or None when absent/invalid."""
    try:
        with open(_profile_path(path), "r", encoding="utf-8") as stream:
            profile = json.load(stream)
        output, size, refresh = profile.get("output"), profile.get("size"), profile.get("refresh")
        if not isinstance(output, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,80}", output):
            return None
        if not isinstance(size, str) or not re.fullmatch(r"\d{3,5}x\d{3,5}", size):
            return None
        rate = float(refresh)
        if not math.isfinite(rate) or rate <= 0 or rate > 1000:
            return None
        return {"output": output, "size": size, "refresh": round(rate, 3)}
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def restore_display_profile(path=None, env=None, which=None, runner=None):
    """Apply a saved mode only when the connected monitor still advertises it."""
    profile = load_display_profile(path)
    if profile is None:
        return {"ok": False, "skipped": True, "err": "Nenhuma preferência de tela válida foi salva."}
    return display_apply(
        profile["output"], profile["size"], profile["refresh"],
        env=env, which=which, runner=runner
    )
