#!/bin/bash
# Quick launcher for development (macOS / Linux)
cd "$(dirname "$0")"
PYTHONPATH=src python3 -m jamiesapp "$@" || PYTHONPATH=src python3 run.py "$@"
