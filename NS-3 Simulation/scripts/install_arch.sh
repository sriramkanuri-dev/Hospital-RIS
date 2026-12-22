#!/usr/bin/env bash
set -Eeuo pipefail
sudo pacman -Syu --needed base-devel gcc cmake pkgconf python python-pip python-virtualenv libxml2 zlib
