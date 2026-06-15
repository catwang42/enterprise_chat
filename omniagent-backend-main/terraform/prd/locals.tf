locals {
  pod_security_group_id = "sg-1234567890abcdef0" # obtained from Managed EKS team during service onboarding; use this to whitelist at various upstream dependencies e.g. DB
  lb_security_group_id = "sg-0fe1ab48bbb0db832" # obtained from Managed EKS team during service onboarding
  service_name = "analytics-portal"
  short_env = "prd"
}
