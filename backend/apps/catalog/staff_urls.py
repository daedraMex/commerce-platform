from django.urls import path

from apps.catalog.views import (
    StaffCategoryListView,
    StaffCategoryUpdateView,
    StaffProductDetailView,
    StaffProductListView,
    StaffProductPublishView,
    StaffProductVariantDeactivateView,
    StaffProductVariantView,
    StaffSectionListView,
    StaffSupplierListView,
)

urlpatterns = [
    path("sections/", StaffSectionListView.as_view(), name="staff-section-list"),
    path("categories/", StaffCategoryListView.as_view(), name="staff-category-list"),
    path(
        "categories/<int:pk>/",
        StaffCategoryUpdateView.as_view(),
        name="staff-category-detail",
    ),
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
