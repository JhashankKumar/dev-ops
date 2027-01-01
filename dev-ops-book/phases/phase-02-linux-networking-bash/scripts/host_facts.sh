#!/usr/bin/env bash
set -Eeuo pipefail

required_commands=(hostname uname df free)
for command_name in "${required_commands[@]}"; do
  if ! command -v "$command_name" >/dev/null 2>&1; then
    printf 'ERROR: required command not found: %s\n' "$command_name" >&2
    exit 127
  fi
done

printf 'Host: %s\n' "$(hostname)"
printf 'Kernel: %s\n' "$(uname -srm)"
printf 'Root filesystem:\n'
df -hP /
printf 'Memory:\n'
free -h
