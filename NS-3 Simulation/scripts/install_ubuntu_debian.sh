#!/usr/bin/env bash
set -Eeuo pipefail
sudo apt-get update
sudo apt-get install -y build-essential g++ cmake pkg-config python3.11 python3.11-venv python3-pip libxml2-dev zlib1g-dev
