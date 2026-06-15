locals {
  pod_security_group_id = "sg-1234567890abcdef1" # obtained from Managed EKS team during service onboarding; use this to whitelist at various upstream dependencies e.g. DB
  lb_security_group_id = "sg-0ac0c999b01b5cf47" # obtained from Managed EKS team during service onboarding
  service_name = "analytics-portal"
  short_env = "stg"
}
