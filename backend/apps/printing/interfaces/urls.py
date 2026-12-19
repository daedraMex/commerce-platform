from django.urls import path

from apps.printing.interfaces.views import (
    AgentHeartbeatView,
    AgentJobResultView,
    AgentNextJobView,
    StaffPrintJobCollectionView,
    StaffPrintJobDetailView,
)

urlpatterns = [
    path("jobs/", StaffPrintJobCollectionView.as_view(), name="staff-print-jobs"),
    path("jobs/<int:pk>/", StaffPrintJobDetailView.as_view(), name="staff-print-job-detail"),
    path("agent/jobs/next/", AgentNextJobView.as_view(), name="print-agent-next-job"),
    path(
        "agent/jobs/<int:pk>/result/",
        AgentJobResultView.as_view(),
        name="print-agent-job-result",
    ),
    path("agent/heartbeat/", AgentHeartbeatView.as_view(), name="print-agent-heartbeat"),
]
