# #!/usr/bin/env python3
# """Integration test script for Vault authentication methods."""

# import os
# import sys
# from pathlib import Path

# # Add the project root directory to the Python path
# project_root = Path(__file__).parent.parent
# sys.path.insert(0, str(project_root))

# from app.core.config import logger
# from app.core.vault_service import vault_service


# def test_vault_authentication():
#     """Test Vault authentication and show which method is being used."""
#     print("=" * 60)
#     print("VAULT AUTHENTICATION TEST")
#     print("=" * 60)

#     try:
#         # Test environment detection
#         environment = vault_service._detect_environment()
#         print(f"Detected environment: {environment}")

#         # Show configuration
#         print("\nVault Configuration:")
#         print(f"  URL: {vault_service.vault_url}")
#         print(f"  Mount Point: {vault_service.mount_point}")
#         print(f"  AWS Auth Role: {vault_service.aws_auth_role}")
#         print(f"  AWS Auth Mount: {vault_service.aws_auth_mount}")
#         print(f"  K8s Auth Role: {vault_service.k8s_auth_role}")
#         print(f"  K8s Auth Mount: {vault_service.k8s_auth_mount}")

#         # Check if service account token exists (Kubernetes)
#         k8s_token_exists = os.path.exists(vault_service.k8s_service_account_token_path)
#         print("\nEnvironment Checks:")
#         print(f"  Kubernetes service account token exists: {k8s_token_exists}")

#         # Check AWS metadata service availability
#         aws_metadata_available = False
#         try:
#             import requests
#             response = requests.get(
#                 "http://169.254.169.254/latest/meta-data/instance-id",
#                 timeout=2
#             )
#             aws_metadata_available = response.status_code == 200
#         except requests.RequestException:
#             pass
#         print(f"  AWS metadata service available: {aws_metadata_available}")

#         # Test Vault health check
#         print(f"\n{'-' * 30}")
#         print("HEALTH CHECK")
#         print(f"{'-' * 30}")

#         health_result = vault_service.health_check()
#         print(f"Status: {health_result['status']}")
#         print(f"Authentication method: {health_result['auth_method']}")
#         print(f"Authenticated: {health_result['authenticated']}")

#         # Test listing secrets
#         print(f"\n{'-' * 30}")
#         print("LISTING SECRETS")
#         print(f"{'-' * 30}")

#         secrets_list = vault_service.list_secrets(path="service/")
#         print(f"Found {len(secrets_list.secrets)} secrets in service/ path:")
#         for secret in secrets_list.secrets[:5]:  # Show first 5 secrets
#             print(f"  - {secret}")
#         if len(secrets_list.secrets) > 5:
#             print(f"  ... and {len(secrets_list.secrets) - 5} more")

#         print(f"\n{'-' * 60}")
#         print("TEST COMPLETED SUCCESSFULLY!")
#         print(f"{'-' * 60}")

#     except Exception as e:
#         print(f"\n{'-' * 60}")
#         print("TEST FAILED!")
#         print(f"Error: {e}")
#         print(f"{'-' * 60}")
#         logger.exception("Vault authentication test failed")
#         return False

#     return True


# def main():
#     """Main function."""
#     success = test_vault_authentication()
#     sys.exit(0 if success else 1)


# if __name__ == "__main__":
#     main()
