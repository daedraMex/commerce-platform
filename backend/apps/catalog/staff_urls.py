from django.urls import path

from apps.catalog.views import (
    StaffCategoryListView,
    StaffProductDetailView,
    StaffProductListView,
    StaffProductPublishView,
    StaffProductVariantDeactivateView,
    StaffProductVariantView,
    StaffSupplierListView,
)

urlpatterns = [
    path("categories/", StaffCategoryListView.as_view(), name="staff-category-list"),
    path("suppliers/", StaffSupplierListView.as_view(), name="staff-supplier-list"),
    path("products/", StaffProductListView.as_view(), name="staff-product-list"),
    path(
        "products/publish/",
        StaffProductPublishView.as_view(),
        name="staff-product-publish",
    ),
    path(
        "products/<int:pk>/",
        StaffProductDetailView.as_view(),
        name="staff-product-detail",
    ),
    path(
        "products/<int:pk>/variants/",
        StaffProductVariantView.as_view(),
        name="staff-product-variant",
    ),
    path(
        "products/<int:pk>/variants/<int:variant_id>/deactivate/",
        StaffProductVariantDeactivateView.as_view(),
        name="staff-product-variant-deactivate",
    ),
]
