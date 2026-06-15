#!/usr/bin/env bash

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CLUSTER_DIR="$(cd "${SCRIPT_DIR}/redis_cluster" && pwd)"
PORTS=(7000 7001 7002)
HOST="${REDIS_CLUSTER_HOST:-127.0.0.1}"

# Gracefully shut down each Redis instance if it's up
for port in "${PORTS[@]}"; do
  if redis-cli -h "${HOST}" -p "${port}" ping >/dev/null 2>&1; then
    # Clear cluster metadata and keys to allow a fresh cluster create next time
    redis-cli -h "${HOST}" -p "${port}" cluster reset hard >/dev/null 2>&1 || true
    redis-cli -h "${HOST}" -p "${port}" flushall >/dev/null 2>&1 || true
    redis-cli -h "${HOST}" -p "${port}" shutdown nosave
  fi
done

# Wait until all instances are down
for port in "${PORTS[@]}"; do
  for i in {1..50}; do
    if ! redis-cli -h "${HOST}" -p "${port}" ping >/dev/null 2>&1; then
      break
    fi
    sleep 0.1
  done
done

# Remove persisted state files if present
for port in "${PORTS[@]}"; do
  NODE_DIR="${CLUSTER_DIR}/${port}"
  rm -f "${NODE_DIR}/nodes.conf" "${NODE_DIR}/appendonly.aof" "${NODE_DIR}/dump.rdb" >/dev/null 2>&1 || true
done
