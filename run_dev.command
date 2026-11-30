#!/bin/bash
set -e
cd "$(dirname "$0")"

if [ ! -x ".venv/bin/python" ]; then
  echo "[ERROR] .venv not found. Run setup.command first."
  read -r -n 1 -s -p "Press any key to close..."
  echo
  exit 1
fi

if [[ -t 0 ]]; then
  set +e
  ".venv/bin/python" tools/dev.py "$@" 2>&1 | tee launcher.log
  result=${PIPESTATUS[0]}
  if [[ $result -ne 0 ]]; then
    read -r -p "启动失败，详情见 launcher.log。按回车关闭。"
  fi
  exit "$result"
fi

exec ".venv/bin/python" tools/dev.py "$@"
