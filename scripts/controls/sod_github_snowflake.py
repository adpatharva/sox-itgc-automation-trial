"""ITGC-SOD-001: Developers with GitHub write access must not hold Snowflake production roles."""
import csv
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from common.evidence import new_run_dir, write_manifest, write_step_summary  # noqa: E402

RUN_MODE = os.getenv("RUN_MODE", "dry")


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def main():
    # Prod must never silently fall back to sample data
    if RUN_MODE != "dry":
        sys.exit("ERROR: prod mode is not wired to live sources yet. Refusing to use sample data in prod.")

    cfg = json.loads((ROOT / "config" / "sod_config.json").read_text(encoding="utf-8"))
    control_id = cfg["control_id"]
    fixtures = ROOT / "tests" / "fixtures"

    collaborators = read_csv(fixtures / "github_collaborators.csv")
    grants = read_csv(fixtures / "snowflake_grants.csv")

    run_dir, stamp = new_run_dir(control_id)

    # 1. Keep raw extracts so the test can be re-performed later
    for name in ("github_collaborators.csv", "snowflake_grants.csv"):
        (run_dir / name).write_bytes((fixtures / name).read_bytes())

    # 2. Population = everyone with developer-level GitHub access
    developers = [c for c in collaborators if c["permission"] in cfg["developer_permissions"]]
    prod_roles = set(cfg["prod_roles"])

    # 3. Test every developer (full population, not a sample)
    exceptions = []
    for dev in developers:
        sf_user = cfg["identity_map"].get(dev["github_login"])
        if sf_user is None:
            exceptions.append({**dev, "snowflake_user": "", "prod_roles": "",
                               "reason": "No identity mapping - cannot test"})
            continue
        held = sorted({g["role"] for g in grants if g["user_name"] == sf_user} & prod_roles)
        if held:
            exceptions.append({**dev, "snowflake_user": sf_user, "prod_roles": ";".join(held),
                               "reason": "Write access + Snowflake prod role"})

    # 4. Save results
    fields = ["github_login", "repo", "permission", "snowflake_user", "prod_roles", "reason"]
    with open(run_dir / "exceptions.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(exceptions)

    result = "EXCEPTION" if exceptions else "PASS"
    write_manifest(run_dir, control_id, stamp, result, len(developers), len(exceptions), RUN_MODE)

    # 5. Run summary for the reviewer
    lines = [
        f"## {control_id} - {result}",
        cfg["description"],
        "",
        f"Run mode: **{RUN_MODE}** | Population: **{len(developers)}** | Exceptions: **{len(exceptions)}** "
        f"| Run time (UTC): {stamp:%Y-%m-%d %H:%M:%S}",
        "",
    ]
    if exceptions:
        lines += ["| GitHub login | Repo | Permission | Snowflake user | Prod roles | Reason |",
                  "|---|---|---|---|---|---|"]
        lines += [f"| {e['github_login']} | {e['repo']} | {e['permission']} | {e['snowflake_user']} "
                  f"| {e['prod_roles']} | {e['reason']} |" for e in exceptions]
    write_step_summary("\n".join(lines))
    # Exceptions are a RESULT, not a failure - the run still exits successfully


if __name__ == "__main__":
    main()
