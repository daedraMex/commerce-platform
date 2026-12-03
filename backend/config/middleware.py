from django.conf import settings
from django.http.request import split_domain_port


def _host_domain(host):
    domain, _ = split_domain_port(host)
    return domain.removesuffix(".")


class LabelHostMiddleware:
    """Route each request to the URLconf for its host (ADR-0035)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        label_host = getattr(settings, "LABEL_HOST", "")
        if label_host:
            if _host_domain(request.get_host()) == _host_domain(label_host):
                request.urlconf = "config.label_urls"
            else:
                request.urlconf = "config.base_urls"
        return self.get_response(request)
