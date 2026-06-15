# #!/usr/bin/env python3
# """
# Test script for testing different Vault authentication methods locally.
# This script simulates different environments by setting environment variables.
# """

# import os
# import sys
# import tempfile
# from pathlib import Path

# # Add the project root directory to the Python path
# project_root = Path(__file__).parent.parent
# sys.path.insert(0, str(project_root))



# def test_token_authentication():
#     """Test token-based authentication (current default)."""
#     print("\n" + "="*60)
#     print("TESTING TOKEN AUTHENTICATION")
#     print("="*60)

#     # Clear any auth role environment variables to force token auth
#     os.environ.pop("VAULT_AWS_AUTH_ROLE", None)
#     os.environ.pop("VAULT_K8S_AUTH_ROLE", None)

#     # Reimport vault_service to get fresh instance
#     from app.core.vault_service import VaultService
#     service = VaultService()

#     try:
#         environment = service._detect_environment()
#         print(f"Detected environment: {environment}")

#         if environment == "token":
#             print("✅ Token authentication detected correctly")

#             # Test health check
#             health = service.health_check()
#             print(f"✅ Health check passed: {health['auth_method']}")
#             return True
#         print(f"❌ Expected 'token' but got '{environment}'")
#         return False

#     except Exception as e:
#         print(f"❌ Token authentication test failed: {e}")
#         return False


# def test_kubernetes_authentication_simulation():
#     """Test Kubernetes authentication by simulating the environment."""
#     print("\n" + "="*60)
#     print("TESTING KUBERNETES AUTHENTICATION (SIMULATED)")
#     print("="*60)

#     # Create a temporary service account token file
#     with tempfile.NamedTemporaryFile(mode="w", delete=False) as f:
#         f.write("fake-jwt-token-for-testing")
#         temp_token_path = f.name

#     try:
#         # Set environment variables to simulate Kubernetes
#         os.environ["VAULT_K8S_AUTH_ROLE"] = "test-k8s-role"

#         # Create a new service instance with the temporary token path
#         from app.core.vault_service import VaultService
#         service = VaultService()
#         # Override the token path for testing
#         service.k8s_service_account_token_path = temp_token_path

#         environment = service._detect_environment()
#         print(f"Detected environment: {environment}")

#         if environment == "kubernetes":
#             print("✅ Kubernetes authentication detected correctly")
#             print(f"✅ Service account token path: {temp_token_path}")
#             print(f"✅ K8s auth role: {service.k8s_auth_role}")

#             # Test token reading
#             try:
#                 token = service._get_k8s_service_account_token()
#                 print(f"✅ Successfully read service account token: {token[:20]}...")
#                 return True
#             except Exception as e:
#                 print(f"❌ Failed to read service account token: {e}")
#                 return False
#         else:
#             print(f"❌ Expected 'kubernetes' but got '{environment}'")
#             return False

#     except Exception as e:
#         print(f"❌ Kubernetes authentication test failed: {e}")
#         return False
#     finally:
#         # Clean up
#         os.environ.pop("VAULT_K8S_AUTH_ROLE", None)
#         try:
#             os.unlink(temp_token_path)
#         except OSError:
#             pass


# def test_aws_authentication_simulation():
#     """Test AWS authentication by simulating the environment."""
#     print("\n" + "="*60)
#     print("TESTING AWS AUTHENTICATION (SIMULATED)")
#     print("="*60)

#     try:
#         # Set environment variables to simulate AWS
#         os.environ["VAULT_AWS_AUTH_ROLE"] = "test-aws-role"

#         from app.core.vault_service import VaultService
#         service = VaultService()

#         print(f"AWS auth role configured: {service.aws_auth_role}")
#         print("Note: AWS metadata service not available locally")

#         # Test environment detection (should fall back to token since no metadata service)
#         environment = service._detect_environment()
#         print(f"Detected environment: {environment}")

#         if environment == "token":
#             print("✅ Correctly fell back to token auth (no AWS metadata service)")
#             return True
#         if environment == "aws":
#             print("⚠️  AWS environment detected (unexpected in local environment)")
#             return True
#         print(f"❌ Unexpected environment: {environment}")
#         return False

#     except Exception as e:
#         print(f"❌ AWS authentication test failed: {e}")
#         return False
#     finally:
#         # Clean up
#         os.environ.pop("VAULT_AWS_AUTH_ROLE", None)


# def test_environment_priority():
#     """Test the priority order of authentication methods."""
#     print("\n" + "="*60)
#     print("TESTING AUTHENTICATION PRIORITY")
#     print("="*60)

#     # Create temporary service account token
#     with tempfile.NamedTemporaryFile(mode="w", delete=False) as f:
#         f.write("fake-jwt-token-for-testing")
#         temp_token_path = f.name

#     try:
#         # Set both auth methods
#         os.environ["VAULT_K8S_AUTH_ROLE"] = "test-k8s-role"
#         os.environ["VAULT_AWS_AUTH_ROLE"] = "test-aws-role"

#         from app.core.vault_service import VaultService
#         service = VaultService()
#         service.k8s_service_account_token_path = temp_token_path

#         environment = service._detect_environment()
#         print(f"Detected environment: {environment}")

#         if environment == "kubernetes":
#             print("✅ Kubernetes has higher priority than AWS (correct)")
#             return True
#         print(f"❌ Expected 'kubernetes' but got '{environment}'")
#         return False

#     except Exception as e:
#         print(f"❌ Priority test failed: {e}")
#         return False
#     finally:
#         # Clean up
#         os.environ.pop("VAULT_K8S_AUTH_ROLE", None)
#         os.environ.pop("VAULT_AWS_AUTH_ROLE", None)
#         try:
#             os.unlink(temp_token_path)
#         except OSError:
#             pass


# def main():
#     """Run all authentication tests."""
#     print("VAULT AUTHENTICATION METHOD TESTING")
#     print("=" * 60)
#     print("This script tests different authentication methods locally")
#     print("by simulating various environment conditions.")

#     tests = [
#         ("Token Authentication", test_token_authentication),
#         ("Kubernetes Authentication (Simulated)", test_kubernetes_authentication_simulation),
#         ("AWS Authentication (Simulated)", test_aws_authentication_simulation),
#         ("Authentication Priority", test_environment_priority),
#     ]

#     results = []
#     for test_name, test_func in tests:
#         try:
#             result = test_func()
#             results.append((test_name, result))
#         except Exception as e:
#             print(f"❌ {test_name} failed with exception: {e}")
#             results.append((test_name, False))

#     # Summary
#     print("\n" + "="*60)
#     print("TEST SUMMARY")
#     print("="*60)

#     passed = 0
#     for test_name, result in results:
#         status = "✅ PASSED" if result else "❌ FAILED"
#         print(f"{test_name}: {status}")
#         if result:
#             passed += 1

#     print(f"\nPassed: {passed}/{len(results)} tests")

#     if passed == len(results):
#         print("🎉 All tests passed!")
#         sys.exit(0)
#     else:
#         print("⚠️  Some tests failed")
#         sys.exit(1)


# if __name__ == "__main__":
#     main()
