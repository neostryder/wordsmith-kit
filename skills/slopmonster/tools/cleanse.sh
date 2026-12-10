#!/usr/bin/env bash
set -eu
HERE="$(cd "$(dirname "$0")" && pwd)"
case "${OSTYPE:-}" in
  msys*|cygwin*) default_python=python ;;
  *) default_python=python3 ;;
esac
exec "${PYTHON:-$default_python}" "$HERE/cleanse.py" "$@"
