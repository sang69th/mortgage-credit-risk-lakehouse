"""Repository checks run by GitHub Actions on every push.

1. No notebook has saved outputs (Freddie Mac data must never reach GitHub).
2. Every notebook starts with a title cell.
3. The job YAML is valid: every notebook it runs exists, every dependency is a real task.
4. No secrets or email addresses are written in the code.
"""
import glob
import json
import re
import sys

import yaml

problems = []

# 1 and 2: notebooks
notebooks = sorted(glob.glob("**/*.ipynb", recursive=True))
for path in notebooks:
    cells = json.load(open(path))["cells"]
    outputs = sum(len(c.get("outputs", [])) for c in cells if c["cell_type"] == "code")
    if outputs:
        problems.append(f"{path}: has {outputs} saved output(s). Clear all cell outputs before committing.")
    first = cells[0] if cells else None
    is_title = first is not None and (
        first["cell_type"] == "markdown"
        or "".join(first["source"]).lstrip().startswith("%md")
    )
    if not is_title and path.startswith("Notebooks/"):
        problems.append(f"{path}: first cell is not a title (markdown) cell.")
print(f"Checked {len(notebooks)} notebooks")

# 3: job definition
for path in glob.glob("resources/*.yml"):
    spec = yaml.safe_load(open(path))
    for job_name, job in spec["resources"]["jobs"].items():
        keys = {t["task_key"] for t in job["tasks"]}
        for t in job["tasks"]:
            nb = "resources/" + t["notebook_task"]["notebook_path"]
            nb = nb.replace("resources/../", "")
            if nb not in notebooks:
                problems.append(f"{path}: task {t['task_key']} runs {nb}, which does not exist.")
            for d in t.get("depends_on", []):
                if d["task_key"] not in keys:
                    problems.append(f"{path}: task {t['task_key']} depends on unknown task {d['task_key']}.")
        print(f"Checked job {job_name}: {len(keys)} tasks")

# 4: secrets and emails
patterns = {
    "Databricks token": r"dapi[0-9a-f]{32}",
    "email address": r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z.]{2,}",
    "API key": r"(?i)api_key\s*=\s*['\"][A-Za-z0-9]{16,}",
}
files = notebooks + glob.glob("**/*.yml", recursive=True) + glob.glob("**/*.py", recursive=True) + ["databricks.yml"]
for path in sorted(set(files)):
    text = open(path).read()
    for name, pattern in patterns.items():
        if re.search(pattern, text):
            problems.append(f"{path}: looks like it contains a {name}.")
print(f"Scanned {len(set(files))} files for secrets")

if problems:
    print("\nFAILED:")
    for p in problems:
        print(" -", p)
    sys.exit(1)
print("\nAll checks passed")
