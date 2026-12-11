"""Staff and print agent endpoints of the printing module (ADR-0040)."""

from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.printing.application.claim_next_job import ClaimNextJob, ClaimNextJobCommand
from apps.printing.application.create_label_job import CreateLabelJob, CreateLabelJobCommand
from apps.printing.application.get_print_job import GetPrintJob, GetPrintJobCommand
from apps.printing.application.record_heartbeat import RecordHeartbeat, RecordHeartbeatCommand
from apps.printing.application.report_job_result import ReportJobResult, ReportJobResultCommand
from apps.printing.domain.errors import InvalidPrinterRole
from apps.printing.domain.job import PrinterRole
from apps.printing.interfaces.authentication import AgentTokenAuthentication
from apps.printing.interfaces.serializers import (
    AgentHeartbeatSerializer,
    AgentJobSerializer,
    AgentResultSerializer,
    CreateLabelJobSerializer,
    PrintJobSerializer,
)
from apps.shared.interfaces.views import StoreScopedMixin
from config.dependencies import (
    get_authorizer,
    get_catalog_service,
    get_label_renderer,
    get_print_job_repository,
)
from config.schema import problem_response

STORE_HEADER_PARAMETER = OpenApiParameter(
    "X-Store",
    location=OpenApiParameter.HEADER,
    required=True,
    description="Slug of the store the request is scoped to, such as home.",
)

AUTH_ERRORS = problem_response(
    401,
    ("not_authenticated", "Authentication credentials were not provided."),
    ("token_invalid", "Given token not valid for any token type"),
)

STAFF_ERRORS = {
    **problem_response(
        400,
        ("store_header_missing", "The X-Store header is required."),
        ("store_header_invalid", "The X-Store header is not a valid store slug."),
        ("store_not_found", "No active store matches the X-Store header."),
        ("validation_error", "Validation failed."),
    ),
    **AUTH_ERRORS,
    **problem_response(
        403,
        ("permission_denied", "You do not have permission to manage the catalog."),
    ),
    **problem_response(
        404,
        ("not_found", "No variant matches this id in this store."),
        ("print_job_not_found", "No print job matches this id in this store."),
    ),
}


def _create_label_job():
    return CreateLabelJob(
        repository=get_print_job_repository(),
        catalog=get_catalog_service(),
        renderer=get_label_renderer(),
        authorizer=get_authorizer(),
    )


def _get_print_job():
    return GetPrintJob(
        repository=get_print_job_repository(),
        authorizer=get_authorizer(),
    )


def _claim_next_job():
    return ClaimNextJob(repository=get_print_job_repository())


def _report_job_result():
    return ReportJobResult(repository=get_print_job_repository())


def _record_heartbeat():
    return RecordHeartbeat(repository=get_print_job_repository())


def _invalid_agent_body():
    from config.exceptions import problem_details_response

    return problem_details_response(
        status.HTTP_422_UNPROCESSABLE_ENTITY,
        code="validation_error",
        detail="Validation failed.",
    )


@extend_schema(
    parameters=[STORE_HEADER_PARAMETER],
    request=CreateLabelJobSerializer,
    responses={
        201: PrintJobSerializer,
        **STAFF_ERRORS,
    },
)
class StaffPrintJobCollectionView(StoreScopedMixin, APIView):
    """Create one rendered label job for a variant of the request's store."""

    def post(self, request, *args, **kwargs):
        serializer = CreateLabelJobSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        job = _create_label_job()(
            CreateLabelJobCommand(
                store=request.store,
                user_id=request.user.id,
                variant_id=serializer.validated_data["variant"],
                copies=serializer.validated_data["copies"],
            )
        )
        return Response(PrintJobSerializer(job).data, status=status.HTTP_201_CREATED)


@extend_schema(
    parameters=[STORE_HEADER_PARAMETER],
    responses={
        200: PrintJobSerializer,
        **STAFF_ERRORS,
    },
)
class StaffPrintJobDetailView(StoreScopedMixin, APIView):
    """Read one print job of the request's store."""

    def get(self, request, pk, *args, **kwargs):
        job = _get_print_job()(
            GetPrintJobCommand(
                store=request.store,
                user_id=request.user.id,
                job_id=pk,
            )
        )
        return Response(PrintJobSerializer(job).data)


def _parse_role(request) -> PrinterRole:
    value = request.query_params.get("role")
    if not value:
        raise InvalidPrinterRole("The role query parameter is required.")
    try:
        return PrinterRole(value)
    except ValueError as error:
        raise InvalidPrinterRole("The role is not a known printer role.") from error


@extend_schema(exclude=True)
class AgentNextJobView(APIView):
    """Atomically claim the oldest pending job for the token's store and role."""

    authentication_classes = [AgentTokenAuthentication]
    permission_classes = [AllowAny]

    def get(self, request, *args, **kwargs):
        role = _parse_role(request)
        job = _claim_next_job()(
            ClaimNextJobCommand(
                store_id=request.agent.store_id,
                token_id=request.agent.token_id,
                role=role,
                now=timezone.now(),
            )
        )
        if job is None:
            return Response(status=status.HTTP_204_NO_CONTENT)
        return Response(AgentJobSerializer(job).data)


@extend_schema(exclude=True)
class AgentJobResultView(APIView):
    """Report printed or failed for a job claimed by this agent."""

    authentication_classes = [AgentTokenAuthentication]
    permission_classes = [AllowAny]

    def post(self, request, pk, *args, **kwargs):
        serializer = AgentResultSerializer(data=request.data)
        if not serializer.is_valid():
            return _invalid_agent_body()
        job = _report_job_result()(
            ReportJobResultCommand(
                store_id=request.agent.store_id,
                token_id=request.agent.token_id,
                job_id=pk,
                status=serializer.validated_data["status"],
                error_code=serializer.validated_data.get("error_code", ""),
                now=timezone.now(),
            )
        )
        return Response(PrintJobSerializer(job).data)


@extend_schema(exclude=True)
class AgentHeartbeatView(APIView):
    """Record the printer roles whose devices the agent reports present."""

    authentication_classes = [AgentTokenAuthentication]
    permission_classes = [AllowAny]

    def post(self, request, *args, **kwargs):
        serializer = AgentHeartbeatSerializer(data=request.data)
        if not serializer.is_valid():
            return _invalid_agent_body()
        now = timezone.now()
        statuses = _record_heartbeat()(
            RecordHeartbeatCommand(
                store_id=request.agent.store_id,
                roles=[PrinterRole(role) for role in serializer.validated_data["roles"]],
                now=now,
            )
        )
        return Response(
            [
                {
                    "role": role_status.role.value,
                    "last_seen_at": role_status.last_seen_at,
                    "online": role_status.is_online(now),
                }
                for role_status in statuses
            ]
        )
