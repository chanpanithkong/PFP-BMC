#!/bin/bash
# Unpacks the private files of the newest backup inside this container and serves them.
set -eu
latest=$(ls -d /backups/*Z | tail -n 1)
mkdir -p /restored
tar -C /restored -xzf "$latest/objects.tar.gz"
exec minio server /restored
