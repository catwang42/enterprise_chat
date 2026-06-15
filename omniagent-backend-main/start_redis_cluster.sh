#!/usr/bin/env bash

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CLUSTER_DIR="$(cd "${SCRIPT_DIR}/redis_cluster" && pwd)"
PORTS=(7000 7001 7002)
HOST="${REDIS_CLUSTER_HOST:-127.0.0.1}"

for port in "${PORTS[@]}"; do
  cd "${CLUSTER_DIR}/${port}" && redis-server redis.conf --daemonize yes
done

# Wait until all instances are ready
for port in "${PORTS[@]}"; do
  until redis-cli -h "${HOST}" -p "${port}" ping >/dev/null 2>&1; do
    sleep 0.2
  done
done

# Order matters: first node becomes master when using --cluster-replicas 0 (no replicas)
NODES=()
for port in "${PORTS[@]}"; do
  NODES+=("${HOST}:${port}")
done
redis-cli --cluster create "${NODES[@]}" --cluster-replicas 0 --cluster-yes
