import shutil
import subprocess
import time

import psutil


def _run_cmd(cmd: list[str], timeout: int = 5) -> str:
    try:
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return (res.stdout or res.stderr).strip()
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        return f"error: {exc}"


def collect_metrics() -> dict:
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage("/")
    uptime_sec = int(time.time() - psutil.boot_time())
    hours, rem = divmod(uptime_sec, 3600)
    minutes = rem // 60

    load1, load5, load15 = (0.0, 0.0, 0.0)
    try:
        load1, load5, load15 = psutil.getloadavg()
    except (AttributeError, OSError):
        pass

    return {
        "cpu_percent": psutil.cpu_percent(interval=0.3),
        "load_avg": f"{load1:.2f} {load5:.2f} {load15:.2f}",
        "mem_percent": mem.percent,
        "mem_used_gb": round(mem.used / (1024**3), 2),
        "mem_total_gb": round(mem.total / (1024**3), 2),
        "disk_percent": disk.percent,
        "disk_used_gb": round(disk.used / (1024**3), 2),
        "disk_total_gb": round(disk.total / (1024**3), 2),
        "uptime": f"{hours}h {minutes}m",
    }


def format_status(metrics: dict, include_docker: bool = True) -> str:
    lines = [
        f"CPU: {metrics['cpu_percent']}% (load: {metrics['load_avg']})",
        (
            f"RAM: {metrics['mem_percent']}% "
            f"({metrics['mem_used_gb']}/{metrics['mem_total_gb']} GB)"
        ),
        (
            f"Disk /: {metrics['disk_percent']}% "
            f"({metrics['disk_used_gb']}/{metrics['disk_total_gb']} GB)"
        ),
        f"Uptime: {metrics['uptime']}",
    ]

    if include_docker and shutil.which("docker"):
        out = _run_cmd(
            ["docker", "ps", "--format", "{{.Names}}: {{.Status}}"]
        )
        if out and not out.startswith("error:"):
            lines.append("")
            lines.append("Docker:")
            lines.extend(out.splitlines()[:15])

    return "\n".join(lines)


def get_recent_errors(lines: int = 40) -> str:
    if shutil.which("journalctl"):
        out = _run_cmd(
            ["journalctl", "-p", "err", "-n", str(lines), "--no-pager"]
        )
        if out and not out.startswith("error:"):
            return out[-3500:]

    for path in ("/var/log/syslog", "/var/log/messages"):
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                tail = f.readlines()[-lines:]
            return "".join(tail)[-3500:]
        except OSError:
            continue

    return (
        "Не удалось прочитать системные логи "
        "(journalctl или /var/log/syslog недоступны)."
    )
