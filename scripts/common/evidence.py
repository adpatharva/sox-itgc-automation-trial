"""Shared evidence engine: run folder, SHA-256 manifest, run summary."""
import datetime
import hashlib
import json
import os
import pathlib


def new_run_dir(control_id):
    """Create evidence/<YYYY-MM-DD>/<control_id>/ and return it with the actual UTC run time."""
    stamp = datetime.datetime.now(datetime.timezone.utc)
    run_dir = pathlib.Path("evidence") / stamp.strftime("%Y-%m-%d") / control_id
    run_dir.mkdir(parents=True, exist_ok=True)
    return run_dir, stamp


def write_manifest(run_dir, control_id, stamp, result, population, exceptions, run_mode):
    """Hash every evidence file and record who/what/when so the run is reproducible."""
    files = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(run_dir.iterdir())
        if p.is_file() and p.name != "MANIFEST.json"
    }
    run_id = os.getenv("GITHUB_RUN_ID")
    manifest = {
        "control_id": control_id,
        "result": result,
        "run_mode": run_mode,
        "population": population,
        "exceptions": exceptions,
        "run_time_utc": stamp.isoformat(timespec="seconds"),
        "commit": os.getenv("GITHUB_SHA", "local"),
        "workflow": os.getenv("GITHUB_WORKFLOW", "local"),
        "run_url": (
            f"{os.getenv('GITHUB_SERVER_URL')}/{os.getenv('GITHUB_REPOSITORY')}/actions/runs/{run_id}"
            if run_id else "local"
        ),
        "files_sha256": files,
    }
    (run_dir / "MANIFEST.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def write_step_summary(markdown):
    """Show results on the GitHub run Summary page (and in the console)."""
    print(markdown)
    path = os.getenv("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(markdown + "\n")
