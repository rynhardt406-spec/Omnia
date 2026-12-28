#!/bin/sh
# Starts Omnia from wherever this folder is.
cd "$(dirname "$(readlink -f "$0")")" && exec /usr/bin/python3 -m omnia "$@"
