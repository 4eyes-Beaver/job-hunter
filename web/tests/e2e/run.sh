#!/usr/bin/env bash
set -euo pipefail
cd /workspace/ui_build/demo/hunter
/workspace/ui_redesign/.venv/bin/python /workspace/ui_redesign/tools/seed_db.py database/jobs.sqlite
cd /workspace/ui_build/e2e
/workspace/ui_redesign/.venv/bin/python verify.py
