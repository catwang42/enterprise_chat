#!/usr/bin/env python3
"""
Multi-Server Analytics Portal Health Monitor

This script aggregates health metrics from multiple analytics-portal instances
and provides cluster-wide monitoring capabilities.

Usage:
    python cluster_monitor.py --servers server1:8000,server2:8000,server3:8000
    python cluster_monitor.py --config cluster_config.json
    python cluster_monitor.py --discovery-endpoint http://loadbalancer/api/resources/cluster-discovery
"""

import argparse
import asyncio
import json
import logging
import time
from typing import Dict, List, Optional

import aiohttp

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class ClusterHealthMonitor:
    """Monitor health across multiple analytics-portal instances."""

    def __init__(self, server_endpoints: List[str]):
        self.server_endpoints = server_endpoints
        self.session: Optional[aiohttp.ClientSession] = None

    async def __aenter__(self):
        self.session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=600)
        )
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()

    async def check_instance_health(self, endpoint: str) -> Dict:
        """Check health of a single instance."""
        try:
            async with self.session.get(f"{endpoint}/api/resources/health") as response:
                if response.status == 200:
                    data = await response.json()
                    data["endpoint"] = endpoint
                    data["reachable"] = True
                    return data
                return {
                    "endpoint": endpoint,
                    "reachable": False,
                    "error": f"HTTP {response.status}",
                    "status": "error"
                }
        except Exception as e:
            return {
                "endpoint": endpoint,
                "reachable": False,
                "error": str(e),
                "status": "error"
            }

    async def check_instance_memory_leaks(self, endpoint: str) -> Dict:
        """Check memory leak indicators for a single instance."""
        try:
            async with self.session.get(f"{endpoint}/api/resources/memory-leak-indicators") as response:
                if response.status == 200:
                    data = await response.json()
                    data["endpoint"] = endpoint
                    return data
                return {
                    "endpoint": endpoint,
                    "error": f"HTTP {response.status}",
                    "risk_level": "unknown"
                }
        except Exception as e:
            return {
                "endpoint": endpoint,
                "error": str(e),
                "risk_level": "unknown"
            }

    async def get_cluster_health(self) -> Dict:
        """Get comprehensive cluster health status."""
        # Collect health from all instances
        health_tasks = [
            self.check_instance_health(endpoint)
            for endpoint in self.server_endpoints
        ]

        leak_tasks = [
            self.check_instance_memory_leaks(endpoint)
            for endpoint in self.server_endpoints
        ]

        health_results = await asyncio.gather(*health_tasks, return_exceptions=True)
        leak_results = await asyncio.gather(*leak_tasks, return_exceptions=True)

        # Process results
        total_instances = len(self.server_endpoints)
        healthy_instances = 0
        reachable_instances = 0

        total_memory_mb = 0
        total_db_connections = 0
        total_redis_connections = 0

        high_risk_instances = 0
        medium_risk_instances = 0

        instance_details = []

        for i, health in enumerate(health_results):
            if isinstance(health, Exception):
                continue

            leak_data = leak_results[i] if i < len(leak_results) and not isinstance(leak_results[i], Exception) else {}

            if health.get("reachable", False):
                reachable_instances += 1

                if health.get("status") == "healthy":
                    healthy_instances += 1

                # Aggregate metrics
                if "process_memory" in health:
                    total_memory_mb += health["process_memory"].get("rss_mb", 0)

                if "database_connections" in health:
                    total_db_connections += health["database_connections"].get("checked_out", 0)

                # Risk assessment
                risk_level = leak_data.get("risk_level", "unknown")
                if risk_level == "high":
                    high_risk_instances += 1
                elif risk_level == "medium":
                    medium_risk_instances += 1

            # Combine health and leak data
            instance_info = {
                **health,
                "memory_leak_risk": leak_data.get("risk_level", "unknown"),
                "leak_indicators": leak_data.get("indicators", [])
            }
            instance_details.append(instance_info)

        # Determine overall cluster health
        if healthy_instances == total_instances:
            cluster_status = "healthy"
        elif healthy_instances >= total_instances * 0.75:
            cluster_status = "degraded"
        elif reachable_instances >= total_instances * 0.5:
            cluster_status = "critical"
        else:
            cluster_status = "down"

        # Determine memory leak risk
        if high_risk_instances > 0:
            cluster_memory_risk = "high"
        elif medium_risk_instances > 0:
            cluster_memory_risk = "medium"
        else:
            cluster_memory_risk = "low"

        return {
            "cluster_status": cluster_status,
            "cluster_memory_risk": cluster_memory_risk,
            "summary": {
                "total_instances": total_instances,
                "healthy_instances": healthy_instances,
                "reachable_instances": reachable_instances,
                "unreachable_instances": total_instances - reachable_instances,
                "high_risk_instances": high_risk_instances,
                "medium_risk_instances": medium_risk_instances
            },
            "aggregated_metrics": {
                "total_memory_mb": round(total_memory_mb, 1),
                "total_db_connections": total_db_connections,
                "average_memory_mb": round(total_memory_mb / max(reachable_instances, 1), 1),
                "average_db_connections": round(total_db_connections / max(reachable_instances, 1), 1)
            },
            "instances": instance_details,
            "timestamp": time.time(),
            "monitoring_metadata": {
                "script_version": "1.0.0",
                "collection_duration_seconds": 0  # Will be updated
            }
        }

    async def monitor_continuously(self, interval_seconds: int = 30):
        """Continuously monitor cluster health."""
        logger.info(f"Starting continuous monitoring every {interval_seconds} seconds...")

        while True:
            try:
                start_time = time.time()
                cluster_health = await self.get_cluster_health()

                # Update collection duration
                cluster_health["monitoring_metadata"]["collection_duration_seconds"] = round(
                    time.time() - start_time, 2
                )

                # Log summary
                summary = cluster_health["summary"]
                metrics = cluster_health["aggregated_metrics"]

                logger.info(
                    f"Cluster Status: {cluster_health['cluster_status']} | "
                    f"Memory Risk: {cluster_health['cluster_memory_risk']} | "
                    f"Healthy: {summary['healthy_instances']}/{summary['total_instances']} | "
                    f"Total Memory: {metrics['total_memory_mb']}MB | "
                    f"DB Connections: {metrics['total_db_connections']}"
                )

                # Alert on issues
                if cluster_health["cluster_status"] != "healthy":
                    logger.warning(f"⚠️  Cluster health degraded: {cluster_health['cluster_status']}")

                if cluster_health["cluster_memory_risk"] in ["medium", "high"]:
                    logger.warning(f"🧠 Memory leak risk detected: {cluster_health['cluster_memory_risk']}")

                # Output JSON for external processing
                print(json.dumps(cluster_health, indent=2))

            except Exception as e:
                logger.error(f"Monitoring error: {e}")

            await asyncio.sleep(interval_seconds)


def parse_server_list(servers_str: str) -> List[str]:
    """Parse comma-separated server list into endpoints."""
    servers = [s.strip() for s in servers_str.split(",")]
    endpoints = []

    for server in servers:
        if "://" not in server:
            server = f"http://{server}"
        endpoints.append(server)

    return endpoints


def load_config(config_path: str) -> List[str]:
    """Load server endpoints from config file."""
    with open(config_path) as f:
        config = json.load(f)

    return config.get("server_endpoints", [])


async def main():
    parser = argparse.ArgumentParser(description="Analytics Portal Cluster Health Monitor")
    parser.add_argument(
        "--servers",
        help="Comma-separated list of server endpoints (e.g., server1:8000,server2:8000)"
    )
    parser.add_argument(
        "--config",
        help="Path to JSON config file with server endpoints"
    )
    parser.add_argument(
        "--continuous",
        action="store_true",
        help="Run continuous monitoring"
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=30,
        help="Monitoring interval in seconds (default: 30)"
    )
    parser.add_argument(
        "--output",
        choices=["json", "summary"],
        default="summary",
        help="Output format"
    )

    args = parser.parse_args()

    # Determine server endpoints
    if args.servers:
        endpoints = parse_server_list(args.servers)
    elif args.config:
        endpoints = load_config(args.config)
    else:
        # Default for development
        endpoints = ["http://localhost:8000"]

    logger.info(f"Monitoring {len(endpoints)} server(s): {endpoints}")

    async with ClusterHealthMonitor(endpoints) as monitor:
        if args.continuous:
            await monitor.monitor_continuously(args.interval)
        else:
            # Single check
            start_time = time.time()
            cluster_health = await monitor.get_cluster_health()
            cluster_health["monitoring_metadata"]["collection_duration_seconds"] = round(
                time.time() - start_time, 2
            )

            if args.output == "json":
                print(json.dumps(cluster_health, indent=2))
            else:
                # Summary output
                summary = cluster_health["summary"]
                metrics = cluster_health["aggregated_metrics"]

                print("📊 Analytics Portal Cluster Health Report")
                print(f"{'='*50}")
                print(f"Cluster Status: {cluster_health['cluster_status']}")
                print(f"Memory Risk Level: {cluster_health['cluster_memory_risk']}")
                print()
                print("📈 Instance Summary:")
                print(f"  Total Instances: {summary['total_instances']}")
                print(f"  Healthy: {summary['healthy_instances']}")
                print(f"  Reachable: {summary['reachable_instances']}")
                print(f"  Unreachable: {summary['unreachable_instances']}")
                print()
                print("🧠 Memory Risk:")
                print(f"  High Risk: {summary['high_risk_instances']}")
                print(f"  Medium Risk: {summary['medium_risk_instances']}")
                print()
                print("📊 Aggregated Metrics:")
                print(f"  Total Memory: {metrics['total_memory_mb']} MB")
                print(f"  Average Memory: {metrics['average_memory_mb']} MB per instance")
                print(f"  Total DB Connections: {metrics['total_db_connections']}")
                print(f"  Average DB Connections: {metrics['average_db_connections']} per instance")


if __name__ == "__main__":
    asyncio.run(main())
