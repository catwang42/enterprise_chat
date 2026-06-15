# libsonnet: 1.20.0

local default = import 'defaults/defaults.jsonnet';

[
  {
    name: 'analytics-portal',
    group: [
      'ti-svc-analytics-portal-owner',
      'ti-svc-analytics-portal-editr',
      'Engineering-analytics-portal',
      'Engineering-analytics-databricks-svc',
      'ti-plf-analytics-portal-superadmin',
    ],
    pipeline: default.pipelines(self, type='k8s'),
    kubernetes: {
      gitlab_project_id: '30486',
    },
    rollout: {
      prd: {
        strategy: 'rolling',
        canary_percentages: '5-10-20',
        canary_analysis_durations: '10-10-10',
      },
    },

  },
]
