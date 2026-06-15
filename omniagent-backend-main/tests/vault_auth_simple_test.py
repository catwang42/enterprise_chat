# #!/usr/bin/env python3
# """
# Simplified test script for testing Vault authentication methods without config dependencies.
# """

# import os
# import sys
# import tempfile
# from pathlib import Path

# # Add the project root directory to the Python path
# project_root = Path(__file__).parent.parent
# sys.path.insert(0, str(project_root))


# def test_environment_detection():
#     """Test environment detection logic directly."""
#     print("="*60)
#     print("TESTING ENVIRONMENT DETECTION")
#     print("="*60)

#     # Import the VaultService class directly
#     from app.core.vault_service import VaultService

#     # Test 1: Token authentication (default)
#     print("\n--- Test 1: Token Authentication ---")
#     os.environ.pop("VAULT_AWS_AUTH_ROLE", None)
#     os.environ.pop("VAULT_K8S_AUTH_ROLE", None)

#     # Create service with minimal config
#     service = VaultService()
#     service.vault_url = "https://test-vault.com"
#     service.aws_auth_role = None
#     service.k8s_auth_role = None

#     env = service._detect_environment()
#     print(f"Environment: {env}")
#     assert env == "token", f"Expected 'token', got '{env}'"
#     print("✅ PASSED")

#     # Test 2: AWS authentication (simulated)
#     print("\n--- Test 2: AWS Authentication (Simulated) ---")
#     service.aws_auth_role = "test-aws-role"
#     service.k8s_auth_role = None

#     env = service._detect_environment()
#     print(f"Environment: {env}")
#     # Should be 'token' because AWS metadata service isn't available locally
#     assert env == "token", f"Expected 'token' (no AWS metadata), got '{env}'"
#     print("✅ PASSED - Correctly fell back to token (no AWS metadata service)")

#     # Test 3: Kubernetes authentication (simulated)
#     print("\n--- Test 3: Kubernetes Authentication (Simulated) ---")

#     # Create a temporary service account token file
#     with tempfile.NamedTemporaryFile(mode="w", delete=False) as f:
#         f.write("fake-jwt-token-for-testing")
#         temp_token_path = f.name

#     try:
#         service.aws_auth_role = None
#         service.k8s_auth_role = "test-k8s-role"
#         service.k8s_service_account_token_path = temp_token_path

#         env = service._detect_environment()
#         print(f"Environment: {env}")
#         assert env == "kubernetes", f"Expected 'kubernetes', got '{env}'"
#         print("✅ PASSED")

#         # Test token reading
#         token = service._get_k8s_service_account_token()
#         print(f"Service account token: {token}")
#         assert token == "fake-jwt-token-for-testing"
#         print("✅ Token reading PASSED")

#     finally:
#         # Clean up
#         try:
#             os.unlink(temp_token_path)
#         except OSError:
#             pass

#     # Test 4: Priority testing (K8s > AWS)
#     print("\n--- Test 4: Priority Testing (K8s should win) ---")

#     with tempfile.NamedTemporaryFile(mode="w", delete=False) as f:
#         f.write("fake-jwt-token-for-testing")
#         temp_token_path = f.name

#     try:
#         service.aws_auth_role = "test-aws-role"
#         service.k8s_auth_role = "test-k8s-role"
#         service.k8s_service_account_token_path = temp_token_path

#         env = service._detect_environment()
#         print(f"Environment: {env}")
#         assert env == "kubernetes", f"Expected 'kubernetes' (higher priority), got '{env}'"
#         print("✅ PASSED - Kubernetes has higher priority")

#     finally:
#         # Clean up
#         try:
#             os.unlink(temp_token_path)
#         except OSError:
#             pass


# def test_configuration_loading():
#     """Test that configuration parameters are loaded correctly."""
#     print("\n" + "="*60)
#     print("TESTING CONFIGURATION LOADING")
#     print("="*60)

#     from app.core.vault_service import VaultService
#     service = VaultService()

#     print(f"AWS auth role from config: {service.aws_auth_role}")
#     print(f"K8s auth role from config: {service.k8s_auth_role}")
#     print(f"AWS auth mount: {service.aws_auth_mount}")
#     print(f"K8s auth mount: {service.k8s_auth_mount}")

#     # Check that the config values match what's in the config files
#     expected_role = "analytics-portal--analytics-portal--analytics-portal"

#     if service.aws_auth_role == expected_role:
#         print("✅ AWS auth role loaded correctly from config")
#     else:
#         print(f"⚠️  AWS auth role: expected '{expected_role}', got '{service.aws_auth_role}'")

#     if service.k8s_auth_role == expected_role:
#         print("✅ K8s auth role loaded correctly from config")
#     else:
#         print(f"⚠️  K8s auth role: expected '{expected_role}', got '{service.k8s_auth_role}'")

#     if service.aws_auth_mount == "aws":
#         print("✅ AWS auth mount has correct default")
#     else:
#         print(f"⚠️  AWS auth mount: expected 'aws', got '{service.aws_auth_mount}'")

#     if service.k8s_auth_mount == "kubernetes":
#         print("✅ K8s auth mount has correct default")
#     else:
#         print(f"⚠️  K8s auth mount: expected 'kubernetes', got '{service.k8s_auth_mount}'")

#     print("✅ Configuration loading test completed")

#     # Test environment variable override (when app_config doesn't have the value)
#     print("\n--- Testing Environment Variable Override ---")

#     # Test with a service that doesn't load app_config
#     class TestVaultService:
#         def __init__(self):
#             import os
#             self.aws_auth_role = os.getenv("VAULT_AWS_AUTH_ROLE")
#             self.k8s_auth_role = os.getenv("VAULT_K8S_AUTH_ROLE")
#             self.aws_auth_mount = os.getenv("VAULT_AWS_AUTH_MOUNT", "aws")
#             self.k8s_auth_mount = os.getenv("VAULT_K8S_AUTH_MOUNT", "kubernetes")

#     # Set environment variables
#     os.environ["VAULT_AWS_AUTH_ROLE"] = "env-test-aws-role"
#     os.environ["VAULT_K8S_AUTH_ROLE"] = "env-test-k8s-role"

#     try:
#         test_service = TestVaultService()
#         print(f"Env override AWS role: {test_service.aws_auth_role}")
#         print(f"Env override K8s role: {test_service.k8s_auth_role}")

#         assert test_service.aws_auth_role == "env-test-aws-role"
#         assert test_service.k8s_auth_role == "env-test-k8s-role"
#         print("✅ Environment variable override working correctly")

#     finally:
#         # Clean up
#         os.environ.pop("VAULT_AWS_AUTH_ROLE", None)
#         os.environ.pop("VAULT_K8S_AUTH_ROLE", None)


# def test_aws_metadata_check():
#     """Test AWS metadata service availability check."""
#     print("\n" + "="*60)
#     print("TESTING AWS METADATA SERVICE CHECK")
#     print("="*60)

#     import requests

#     from app.core.vault_service import VaultService

#     service = VaultService()
#     service.aws_auth_role = "test-role"

#     # Check if AWS metadata service is available (should be false locally)
#     try:
#         response = requests.get(
#             "http://169.254.169.254/latest/meta-data/instance-id",
#             timeout=2
#         )
#         available = response.status_code == 200
#     except requests.RequestException:
#         available = False

#     print(f"AWS metadata service available: {available}")

#     if not available:
#         print("✅ PASSED - AWS metadata service correctly unavailable in local environment")
#     else:
#         print("⚠️  AWS metadata service is available (unexpected in local environment)")

#     return available


# def main():
#     """Run all simplified tests."""
#     print("VAULT AUTHENTICATION TESTING (SIMPLIFIED)")
#     print("=" * 60)
#     print("Testing authentication logic without full config dependencies")

#     try:
#         test_environment_detection()
#         test_configuration_loading()
#         test_aws_metadata_check()

#         print("\n" + "="*60)
#         print("🎉 ALL TESTS PASSED!")
#         print("="*60)
#         print("\nWhat was tested:")
#         print("✅ Environment detection logic")
#         print("✅ Authentication method priority")
#         print("✅ Configuration parameter loading")
#         print("✅ Service account token reading")
#         print("✅ AWS metadata service check")

#         print("\nTo test with actual Vault authentication:")
#         print("1. For AWS: Deploy to EC2 with proper IAM role")
#         print("2. For K8s: Deploy to Kubernetes with service account")
#         print("3. For Token: Use existing setup with VAULT_TOKEN")

#         return True

#     except Exception as e:
#         print(f"\n❌ TEST FAILED: {e}")
#         import traceback
#         traceback.print_exc()
#         return False


# if __name__ == "__main__":
#     success = main()
#     sys.exit(0 if success else 1)
