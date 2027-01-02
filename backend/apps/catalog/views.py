from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import (
    Case,
    Exists,
    IntegerField,
    OuterRef,
    Prefetch,
    Subquery,
    Value,
    When,
)
from drf_spectacular.utils import OpenApiExample, OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.catalog.models import (
    Category,
    Collection,
    CollectionProduct,
    Product,
    ProductMedia,
    ProductVariant,
    Section,
    Supplier,
)
from apps.catalog.permissions import CanManageCatalog, CanManageCategories
from apps.catalog.serializers import (
    CategorySerializer,
    CollectionSummarySerializer,
    ProductDetailSerializer,
    ProductSerializer,
    SectionDetailSerializer,
    SectionSerializer,
    StaffCategoryCreateSerializer,
    StaffCategorySerializer,
    StaffCategoryUpdateSerializer,
    StaffProductCreateSerializer,
    StaffProductDetailSerializer,
    StaffProductSerializer,
    StaffProductsPublishSerializer,
    StaffProductUpdateSerializer,
    StaffSectionSerializer,
    StaffSupplierCreateSerializer,
    StaffSupplierSerializer,
    StaffVariantInputSerializer,
    StoreProfileSerializer,
    VariantLookupSerializer,
)
from apps.catalog.staff import (
    add_variant,
    create_category,
    create_product,
    create_supplier,
    deactivate_variant,
    set_products_published,
    update_category,
    update_product,
    update_variant_prices,
)
from apps.catalog.storefront import (
    active_variants,
    visible_products,
    visible_sections,
)
from apps.shared.domain.whatsapp import normalize_whatsapp_number
from apps.shared.interfaces.views import StoreScopedMixin
from apps.stores.services import get_store_by_slug
from config.schema import problem_response

STORE_HEADER_PARAMETER = OpenApiParameter(
    "X-Store",
    location=OpenApiParameter.HEADER,
    required=True,
    description="Slug of the store the request is scoped to, such as home.",
)

CATEGORY_EXAMPLE = OpenApiExample(
    "Frazada",
    value={
        "name": "Frazada",
        "slug": "frazada",
        "sku_code": "FRZ",
        "shape": "rectangle",
        "options": [
            {
                "code": "size",
                "label": "Size",
                "values": [
                    {
                        "code": "IND",
                        "label": "Individual / Personal / Viajera",
                        "width_cm": 110.0,
                        "height_cm": 160.0,
                    },
                    {
                        "code": "MAT",
                        "label": "Matrimonial",
                        "width_cm": 210.0,
                        "height_cm": 160.0,
                    },
                ],
            }
        ],
    },
    response_only=True,
)

STORE_ERRORS = problem_response(
    400,
    ("store_header_missing", "The X-Store header is required."),
    ("store_header_invalid", "The X-Store header is not a valid store slug."),
    ("store_not_found", "No active store matches the X-Store header."),
)


COLLECTION_EXAMPLE = OpenApiExample(
    "Halloween 2026",
    value={
        "name": "Halloween 2026",
        "slug": "halloween-2026",
        "description": "Blankets and pillows for the season.",
    },
    response_only=True,
)


STORE_PROFILE_EXAMPLE = OpenApiExample(
    "Store profile",
    value={
        "name": "Home",
        "slug": "home",
        "whatsapp_number": "5215512345678",
    },
    response_only=True,
)

SECTION_EXAMPLE = {
    "name": "Kawaii",
    "slug": "kawaii",
    "description": "Stationery, stickers and notebooks.",
    "logo_url": "https://media.example.com/brands/kawaii.png",
    "brand_colors": {"primary": "#ff8fb1", "accent": "#fff0f5"},
    "tiktok_url": "https://www.tiktok.com/@kawaii",
    "instagram_url": "https://www.instagram.com/kawaii",
}

SECTION_PAGE_EXAMPLE = OpenApiExample(
    "Kawaii section",
    value=SECTION_EXAMPLE,
    response_only=True,
)

SECTION_PRODUCT_EXAMPLE = {
    "name": "Kawaii notebook",
    "slug": "kawaii-notebook",
    "category": {"name": "Notebook", "slug": "notebook"},
    "section": {"name": "Kawaii", "slug": "kawaii"},
    "attributes": [
        {
            "code": "material",
            "label": "Material",
            "type": "text",
            "value": "Paper",
        }
    ],
    "variants": [
        {
            "sku": "NTB-00001",
            "options": [],
            "price": "25.00",
            "compare_at_price": None,
        }
    ],
}

SECTION_DETAIL_EXAMPLE = OpenApiExample(
    "Kawaii section detail",
    value={
        **SECTION_EXAMPLE,
        "collections": [COLLECTION_EXAMPLE.value],
        "products": [SECTION_PRODUCT_EXAMPLE],
    },
    response_only=True,
)


@extend_schema(
    parameters=[STORE_HEADER_PARAMETER],
    responses={
        200: OpenApiResponse(
            response=StoreProfileSerializer,
            description="The store's profile and its resolved WhatsApp number.",
            examples=[STORE_PROFILE_EXAMPLE],
        ),
        **STORE_ERRORS,
    },
)
class StoreProfileView(StoreScopedMixin, APIView):
    permission_classes = [AllowAny]

    def get(self, request, **kwargs):
        store = get_store_by_slug(request.store.slug)
        if store is None:
            raise NotFound("No active store matches the X-Store header.")
        number = store.whatsapp_number or settings.LABEL_WHATSAPP_NUMBER
        profile = StoreProfileSerializer(
            {
                "name": store.name,
                "slug": store.slug,
                "whatsapp_number": normalize_whatsapp_number(number) or None,
            }
        )
        return Response(profile.data)


@extend_schema(
    parameters=[STORE_HEADER_PARAMETER],
    responses={
        200: OpenApiResponse(
            response=SectionSerializer(many=True),
            description="The store's publicly visible sections in name order.",
            examples=[SECTION_PAGE_EXAMPLE],
        ),
        **STORE_ERRORS,
    },
)
class SectionListView(StoreScopedMixin, generics.ListAPIView):
    permission_classes = [AllowAny]
    pagination_class = None
    serializer_class = SectionSerializer
    queryset = Section.objects.none()

    def get_queryset(self):
        return visible_sections(self.request.store.id).order_by("name")


@extend_schema(
    parameters=[STORE_HEADER_PARAMETER],
    responses={
        200: OpenApiResponse(
            response=SectionDetailSerializer,
            description=(
                "One publicly visible section with its active collections containing a "
                "publicly visible product of the section and its publicly visible products."
            ),
            examples=[SECTION_DETAIL_EXAMPLE],
        ),
        **STORE_ERRORS,
        **problem_response(404, ("not_found", "No visible section matches this slug.")),
    },
)
class SectionDetailView(StoreScopedMixin, APIView):
    permission_classes = [AllowAny]

    def get(self, request, slug, **kwargs):
        section = visible_sections(request.store.id).filter(slug=slug).first()
        if section is None:
            raise NotFound("No visible section matches this slug.")
        return Response(SectionDetailSerializer(section).data)


@extend_schema(
    parameters=[STORE_HEADER_PARAMETER],
    responses={
        200: OpenApiResponse(
            response=CollectionSummarySerializer(many=True),
            description="The store's active collections in name order.",
            examples=[COLLECTION_EXAMPLE],
        ),
        **STORE_ERRORS,
    },
)
class CollectionListView(StoreScopedMixin, generics.ListAPIView):
    permission_classes = [AllowAny]
    pagination_class = None
    serializer_class = CollectionSummarySerializer
    queryset = Collection.objects.none()

    def get_queryset(self):
        return Collection.objects.filter(
            store_id=self.request.store.id,
            is_active=True,
        ).order_by("name")


@extend_schema(
    parameters=[STORE_HEADER_PARAMETER],
    responses={
        200: OpenApiResponse(
            response=CategorySerializer(many=True),
            description="The store's active categories and their option definitions.",
            examples=[CATEGORY_EXAMPLE],
        ),
        **STORE_ERRORS,
    },
)
class CategoryListView(StoreScopedMixin, generics.ListAPIView):
    permission_classes = [AllowAny]
    pagination_class = None
    serializer_class = CategorySerializer
    queryset = Category.objects.none()

    def get_queryset(self):
        return (
            Category.objects.filter(
                store_id=self.request.store.id,
                is_active=True,
                section__is_active=True,
            )
            .select_related("section")
            .order_by("name")
        )


CATEGORY_PARAMETER = OpenApiParameter(
    "category",
    location=OpenApiParameter.QUERY,
    required=False,
    description="Only products in the category with this slug.",
)

SECTION_PARAMETER = OpenApiParameter(
    "section",
    location=OpenApiParameter.QUERY,
    required=False,
    description="Only products whose category belongs to the section with this slug.",
    examples=[
        OpenApiExample(
            "Kawaii",
            value="kawaii",
            request_only=True,
        )
    ],
)

SEARCH_PARAMETER = OpenApiParameter(
    "search",
    location=OpenApiParameter.QUERY,
    required=False,
    description="Only products whose name contains this text, ignoring case and accents.",
)

COLLECTION_PARAMETER = OpenApiParameter(
    "collection",
    location=OpenApiParameter.QUERY,
    required=False,
    description=(
        "Only products in the active collection with this slug, in the collection's curated order."
    ),
    examples=[
        OpenApiExample(
            "Halloween 2026",
            value="halloween-2026",
            request_only=True,
        )
    ],
)

PRODUCT_EXAMPLE = {
    "name": "Frazada Térmica",
    "slug": "frazada-termica",
    "category": {"name": "Frazada", "slug": "frazada"},
    "section": {"name": "Abrigadita", "slug": "abrigadita"},
    "attributes": [
        {
            "code": "material",
            "label": "Material",
            "type": "text",
            "value": "Flannel premier",
        }
    ],
    "variants": [
        {
            "sku": "FRZ-00012-MAT",
            "options": [
                {
                    "code": "size",
                    "label": "Size",
                    "value": {
                        "code": "MAT",
                        "label": "Matrimonial",
                        "width_cm": 210.0,
                        "height_cm": 160.0,
                    },
                }
            ],
            "price": "499.00",
            "compare_at_price": "699.00",
        }
    ],
}

PRODUCT_PAGE_EXAMPLE = OpenApiExample(
    "Product page",
    value=PRODUCT_EXAMPLE,
    response_only=True,
)


def product_images(store_id):
    """The store's product images, with the main image first."""
    return (
        ProductMedia.objects.active()
        .filter(media__store_id=store_id)
        .select_related("media", "variant")
        .annotate(
            role_order=Case(
                When(role=ProductMedia.Role.MAIN, then=Value(0)),
                default=Value(1),
                output_field=IntegerField(),
            )
        )
        .order_by("product_id", "role_order", "position", "pk")
    )


def main_product_images():
    """The main image of each product, for a summary that shows one."""
    return (
        ProductMedia.objects.active()
        .filter(role=ProductMedia.Role.MAIN)
        .select_related("media", "variant")
    )


def with_active_collections(queryset, store_id):
    """Prefetch the store's active collections that a product detail returns."""
    memberships = CollectionProduct.objects.visible_in_store(store_id)
    return queryset.prefetch_related(Prefetch("collection_memberships", queryset=memberships))


def with_images(queryset, store_id):
    """Prefetch the store's images that a product detail returns."""
    return queryset.prefetch_related(Prefetch("product_media", queryset=product_images(store_id)))


@extend_schema(
    parameters=[
        STORE_HEADER_PARAMETER,
        CATEGORY_PARAMETER,
        SECTION_PARAMETER,
        COLLECTION_PARAMETER,
        SEARCH_PARAMETER,
    ],
    responses={
        200: OpenApiResponse(
            response=ProductSerializer(many=True),
            description=(
                "A page of the store's visible products, newest first or in the "
                "collection's curated order."
            ),
            examples=[PRODUCT_PAGE_EXAMPLE],
        ),
        **STORE_ERRORS,
    },
)
class ProductListView(StoreScopedMixin, generics.ListAPIView):
    permission_classes = [AllowAny]
    serializer_class = ProductSerializer
    queryset = Product.objects.none()

    def get_queryset(self):
        store_id = self.request.store.id
        queryset = visible_products(store_id)

        category = self.request.query_params.get("category")
        if category:
            queryset = queryset.filter(category__slug=category)

        section = self.request.query_params.get("section")
        if section:
            queryset = queryset.filter(category__section__slug=section)

        search = self.request.query_params.get("search")
        if search:
            queryset = queryset.filter(name__unaccent__icontains=search)

        collection = self.request.query_params.get("collection")
        if collection:
            positions = CollectionProduct.objects.filter(
                product_id=OuterRef("pk"),
                collection__store_id=store_id,
                collection__slug=collection,
                collection__is_active=True,
            ).values("position")[:1]
            queryset = (
                queryset.annotate(
                    collection_position=Subquery(positions, output_field=IntegerField())
                )
                .filter(collection_position__isnull=False)
                .order_by("collection_position", "id")
            )
            return queryset

        return queryset.order_by("-created_at", "-id")


PRODUCT_IMAGE_EXAMPLE = {
    "url": "https://media.example.com/stores/1/media/abc123.jpg",
    "thumbnail_url": "https://media.example.com/stores/1/media/renditions/abc123-320w-v1.webp",
    "medium_url": "https://media.example.com/stores/1/media/renditions/abc123-800w-v1.webp",
    "role": "main",
    "position": 1,
    "alt_text": "Blue flannel blanket with a moon pattern",
    "width": 1200,
    "height": 800,
    "variant": None,
}

PRODUCT_DETAIL_EXAMPLE = OpenApiExample(
    "Product detail",
    value={
        **PRODUCT_EXAMPLE,
        "description": "Sublimated flannel blanket.",
        "collections": [
            {
                "name": "Halloween 2026",
                "slug": "halloween-2026",
                "description": "Blankets and pillows for the season.",
            }
        ],
        "images": [PRODUCT_IMAGE_EXAMPLE],
    },
    response_only=True,
)


@extend_schema(
    parameters=[STORE_HEADER_PARAMETER],
    responses={
        200: OpenApiResponse(
            response=ProductDetailSerializer,
            description=(
                "One visible product with its attributes, active collections and active variants."
            ),
            examples=[PRODUCT_DETAIL_EXAMPLE],
        ),
        **STORE_ERRORS,
        **problem_response(404, ("not_found", "No visible product matches this slug.")),
    },
)
class ProductDetailView(StoreScopedMixin, generics.RetrieveAPIView):
    permission_classes = [AllowAny]
    serializer_class = ProductDetailSerializer
    lookup_field = "slug"
    queryset = Product.objects.none()

    def get_queryset(self):
        store_id = self.request.store.id
        return with_images(with_active_collections(visible_products(store_id), store_id), store_id)

    def get_object(self):
        product = self.get_queryset().filter(slug=self.kwargs["slug"]).first()
        if product is None:
            raise NotFound("No visible product matches this slug.")
        return product


SKU_PARAMETER = OpenApiParameter(
    "sku",
    location=OpenApiParameter.PATH,
    required=True,
    description="Variant SKU, matched ignoring case.",
)

VARIANT_LOOKUP_EXAMPLE = OpenApiExample(
    "Matrimonial blanket",
    value={
        "sku": "FRZ-00012-MAT",
        "options": PRODUCT_EXAMPLE["variants"][0]["options"],
        "price": "499.00",
        "compare_at_price": "699.00",
        "product": {
            "name": "Frazada Térmica",
            "slug": "frazada-termica",
            "section": {"name": "Abrigadita", "slug": "abrigadita"},
            "main_image": PRODUCT_IMAGE_EXAMPLE,
        },
    },
    response_only=True,
)


@extend_schema(
    parameters=[STORE_HEADER_PARAMETER, SKU_PARAMETER],
    responses={
        200: OpenApiResponse(
            response=VariantLookupSerializer,
            description="The visible variant and a summary of its product.",
            examples=[VARIANT_LOOKUP_EXAMPLE],
        ),
        **STORE_ERRORS,
        **problem_response(404, ("not_found", "No visible variant matches this SKU.")),
    },
)
class VariantLookupView(StoreScopedMixin, generics.RetrieveAPIView):
    permission_classes = [AllowAny]
    serializer_class = VariantLookupSerializer
    lookup_url_kwarg = "sku"
    queryset = ProductVariant.objects.none()

    def get_queryset(self):
        return (
            active_variants()
            .filter(
                store_id=self.request.store.id,
                product__is_active=True,
                product__category__is_active=True,
            )
            .prefetch_related(Prefetch("product__product_media", queryset=main_product_images()))
        )

    def get_object(self):
        sku = self.kwargs["sku"]
        variant = self.get_queryset().filter(sku__iexact=sku).first()
        if variant is None:
            raise NotFound("No visible variant matches this SKU.")
        return variant


NEEDS_MAIN_IMAGE_PARAMETER = OpenApiParameter(
    "needs_main_image",
    location=OpenApiParameter.QUERY,
    required=False,
    type=bool,
    description=(
        "With true, only products without an active main image; with false, only products with one."
    ),
)

STAFF_SECTION_PARAMETER = OpenApiParameter(
    "section",
    location=OpenApiParameter.QUERY,
    required=False,
    description="Only products whose category belongs to the section with this slug.",
)

INCLUDE_INACTIVE_PARAMETER = OpenApiParameter(
    "include_inactive",
    location=OpenApiParameter.QUERY,
    required=False,
    type=bool,
    description=(
        "With true, also return inactive products. It is omitted by the photo workflow, "
        "which only works on active products."
    ),
)

STAFF_PRODUCT_PAGE_EXAMPLE = OpenApiExample(
    "Staff product page",
    value={
        "id": 12,
        "name": "Frazada Térmica",
        "slug": "frazada-termica",
        "category": {"name": "Frazada", "slug": "frazada"},
        "section": {"name": "Abrigadita", "slug": "abrigadita"},
        "is_active": True,
        "is_published": True,
        "needs_main_image": False,
        "main_image": PRODUCT_IMAGE_EXAMPLE,
    },
    response_only=True,
)

STAFF_PRODUCT_DETAIL_EXAMPLE = OpenApiExample(
    "Staff product detail",
    value={
        **STAFF_PRODUCT_PAGE_EXAMPLE.value,
        "description": "Sublimated flannel blanket.",
        "attributes": [
            {
                "code": "material",
                "label": "Material",
                "type": "text",
                "value": "Flannel premier",
            }
        ],
        "variants": [
            {
                "id": 31,
                "sku": "FRZ-00001-IND",
                "option_values": {"size": "IND"},
                "options": PRODUCT_EXAMPLE["variants"][0]["options"],
                "price": "399.00",
                "compare_at_price": None,
                "cost": "200.00",
                "is_active": True,
            },
            {
                "id": 32,
                "sku": "FRZ-00001-MAT",
                "option_values": {"size": "MAT"},
                "options": PRODUCT_EXAMPLE["variants"][0]["options"],
                "price": "499.00",
                "compare_at_price": "699.00",
                "cost": "200.00",
                "is_active": True,
            },
        ],
    },
    response_only=True,
)


def has_active_main_image():
    """A product's active main image, as an Exists subquery for filtering."""
    return Exists(
        ProductMedia.objects.filter(
            product_id=OuterRef("pk"),
            role=ProductMedia.Role.MAIN,
            is_active=True,
        )
    )


def staff_products(store_id, *, include_inactive=False):
    """The store's products with the active main image the staff screens show.

    The photo workflow works on active products only, so inactive products are
    returned only when a caller asks for them.
    """
    queryset = Product.objects.filter(store_id=store_id)
    if not include_inactive:
        queryset = queryset.filter(is_active=True)
    return queryset.select_related("category__section", "design__supplier").prefetch_related(
        Prefetch(
            "product_media",
            queryset=main_product_images().filter(media__store_id=store_id),
        )
    )


def _include_inactive(request):
    raw = request.query_params.get("include_inactive")
    if raw is None:
        return False
    normalized = raw.lower()
    if normalized == "true":
        return True
    if normalized == "false":
        return False
    raise ValidationError({"include_inactive": ["Use true or false."]})


STAFF_PRODUCT_ERRORS = {
    **STORE_ERRORS,
    **problem_response(
        401,
        ("not_authenticated", "Authentication credentials were not provided."),
        ("token_invalid", "Given token not valid for any token type"),
    ),
    **problem_response(
        403,
        ("permission_denied", CanManageCatalog.message),
    ),
}

STAFF_WRITE_ERRORS = {
    **problem_response(
        400,
        ("store_header_missing", "The X-Store header is required."),
        ("store_header_invalid", "The X-Store header is not a valid store slug."),
        ("store_not_found", "No active store matches the X-Store header."),
        ("validation_error", "Validation failed."),
    ),
    **problem_response(
        401,
        ("not_authenticated", "Authentication credentials were not provided."),
        ("token_invalid", "Given token not valid for any token type"),
    ),
    **problem_response(
        403,
        ("permission_denied", CanManageCatalog.message),
    ),
}

STAFF_CATEGORY_EXAMPLE = {
    "name": "Llavero Demon Slayer",
    "slug": "llavero-demon-slayer",
    "sku_code": "LDS",
    "shape": "contour",
    "section": {"name": "Charmy", "slug": "charmy"},
    "options": [
        {
            "code": "presentation",
            "label": "Presentation",
            "values": [
                {"code": "PZA", "label": "Piece", "pieces": 1},
                {"code": "MDC", "label": "Half dozen", "pieces": 6},
            ],
        },
        {
            "code": "character",
            "label": "Character",
            "values": [
                {"code": "TANJIRO", "label": "Tanjiro"},
                {"code": "MIX", "label": "Assorted"},
            ],
        },
    ],
    "attributes": [
        {
            "code": "material",
            "label": "Material",
            "type": "text",
            "choices": [],
            "required": True,
        }
    ],
}

STAFF_CATEGORY_PAGE_EXAMPLE = OpenApiExample(
    "Keychain category",
    value=[STAFF_CATEGORY_EXAMPLE],
    response_only=True,
)

STAFF_CATEGORY_CREATE_EXAMPLE = OpenApiExample(
    "Keychain category",
    value=STAFF_CATEGORY_EXAMPLE,
    response_only=True,
)

STAFF_CATEGORY_WRITE_ERRORS = {
    **problem_response(
        400,
        ("store_header_missing", "The X-Store header is required."),
        ("store_header_invalid", "The X-Store header is not a valid store slug."),
        ("store_not_found", "No active store matches the X-Store header."),
        ("validation_error", "Validation failed."),
        (
            "category_sku_code_taken",
            "Another category of this store already uses this SKU code.",
        ),
        (
            "category_name_taken",
            "A category with this name or slug already exists in this store.",
        ),
    ),
    **problem_response(
        401,
        ("not_authenticated", "Authentication credentials were not provided."),
        ("token_invalid", "Given token not valid for any token type"),
    ),
    **problem_response(
        403,
        ("permission_denied", CanManageCategories.message),
    ),
}


@extend_schema(
    parameters=[STORE_HEADER_PARAMETER],
    responses={
        200: OpenApiResponse(
            response=StaffCategorySerializer(many=True),
            description=(
                "The store's active categories with the option values, pieces and attributes "
                "the product entry screen needs."
            ),
            examples=[STAFF_CATEGORY_PAGE_EXAMPLE],
        ),
        **STAFF_PRODUCT_ERRORS,
    },
)
class StaffCategoryListView(StoreScopedMixin, generics.ListCreateAPIView):
    store_permission_classes = [CanManageCatalog]
    pagination_class = None
    serializer_class = StaffCategorySerializer
    queryset = Category.objects.none()

    def check_store_permissions(self, request):
        # Listing needs catalog.manage; creating a category is owner-only.
        self.store_permission_classes = (
            [CanManageCategories] if request.method == "POST" else [CanManageCatalog]
        )
        super().check_store_permissions(request)

    def get_queryset(self):
        return (
            Category.objects.filter(
                store_id=self.request.store.id,
                is_active=True,
            )
            .select_related("section")
            .order_by("name")
        )

    @extend_schema(
        parameters=[STORE_HEADER_PARAMETER],
        request=StaffCategoryCreateSerializer,
        responses={
            201: OpenApiResponse(
                response=StaffCategorySerializer,
                description="The category was created.",
                examples=[STAFF_CATEGORY_CREATE_EXAMPLE],
            ),
            **STAFF_CATEGORY_WRITE_ERRORS,
        },
    )
    def post(self, request, *args, **kwargs):
        serializer = StaffCategoryCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            category = create_category(request.store, **serializer.validated_data)
        except DjangoValidationError as error:
            raise _staff_validation_error(error) from error
        return Response(
            StaffCategorySerializer(category).data,
            status=status.HTTP_201_CREATED,
        )


STAFF_SECTIONS_EXAMPLE = OpenApiExample(
    "Chirgo sections",
    value=[
        {
            "name": "Kawaii",
            "slug": "kawaii",
            "description": "Stationery, stickers and notebooks.",
            "logo_url": "https://media.example.com/brands/kawaii.png",
            "brand_colors": {"primary": "#ff8fb1"},
            "tiktok_url": "https://www.tiktok.com/@kawaii",
            "instagram_url": "https://www.instagram.com/kawaii",
            "is_active": True,
        }
    ],
    response_only=True,
)


@extend_schema(
    parameters=[STORE_HEADER_PARAMETER],
    responses={
        200: OpenApiResponse(
            response=StaffSectionSerializer(many=True),
            description="The store's sections, active and inactive, in name order.",
            examples=[STAFF_SECTIONS_EXAMPLE],
        ),
        **STAFF_PRODUCT_ERRORS,
    },
)
class StaffSectionListView(StoreScopedMixin, generics.ListAPIView):
    store_permission_classes = [CanManageCatalog]
    pagination_class = None
    serializer_class = StaffSectionSerializer
    queryset = Section.objects.none()

    def get_queryset(self):
        return Section.objects.filter(store_id=self.request.store.id).order_by("name")


@extend_schema(
    parameters=[STORE_HEADER_PARAMETER],
    request=StaffCategoryUpdateSerializer,
    responses={
        200: OpenApiResponse(
            response=StaffCategorySerializer,
            description="The edited category with its section summary.",
            examples=[STAFF_CATEGORY_CREATE_EXAMPLE],
        ),
        **STAFF_CATEGORY_WRITE_ERRORS,
        **problem_response(404, ("not_found", "No category matches this id in this store.")),
    },
)
class StaffCategoryUpdateView(StoreScopedMixin, APIView):
    store_permission_classes = [CanManageCategories]

    def patch(self, request, pk, **kwargs):
        category = (
            Category.objects.filter(store_id=request.store.id, pk=pk)
            .select_related("section")
            .first()
        )
        if category is None:
            raise NotFound("No category matches this id in this store.")
        serializer = StaffCategoryUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            category = update_category(request.store, category, **serializer.validated_data)
        except DjangoValidationError as error:
            raise _staff_validation_error(error) from error
        return Response(StaffCategorySerializer(category).data)


STAFF_SUPPLIERS_EXAMPLE = OpenApiExample(
    "Home suppliers",
    value=[
        {"id": 3, "name": "Beka"},
        {"id": 7, "name": "El Camen"},
        {"id": 9, "name": "Por definir"},
    ],
    response_only=True,
)


STAFF_SUPPLIER_WRITE_ERRORS = {
    **{
        key: value
        for key, value in STAFF_WRITE_ERRORS.items()
        if key[0] != status.HTTP_400_BAD_REQUEST
    },
    **problem_response(
        400,
        ("store_header_missing", "The X-Store header is required."),
        ("store_header_invalid", "The X-Store header is not a valid store slug."),
        ("store_not_found", "No active store matches the X-Store header."),
        ("validation_error", "Validation failed."),
        ("supplier_name_reserved", 'The supplier name "Por definir" is reserved.'),
    ),
}


@extend_schema(
    parameters=[STORE_HEADER_PARAMETER],
    responses={
        200: OpenApiResponse(
            response=StaffSupplierSerializer(many=True),
            description="The store's active suppliers in name order.",
            examples=[STAFF_SUPPLIERS_EXAMPLE],
        ),
        **STAFF_PRODUCT_ERRORS,
    },
)
class StaffSupplierListView(StoreScopedMixin, generics.ListCreateAPIView):
    store_permission_classes = [CanManageCatalog]
    pagination_class = None
    serializer_class = StaffSupplierSerializer
    queryset = Supplier.objects.none()

    def get_queryset(self):
        return Supplier.objects.filter(
            store_id=self.request.store.id,
            is_active=True,
        ).order_by("name")

    @extend_schema(
        parameters=[STORE_HEADER_PARAMETER],
        request=StaffSupplierCreateSerializer,
        responses={
            201: OpenApiResponse(
                response=StaffSupplierSerializer,
                description="The supplier was created.",
            ),
            200: OpenApiResponse(
                response=StaffSupplierSerializer,
                description=(
                    "The store already had an active supplier with this name (ignoring "
                    "case and spacing), or an inactive one was reactivated."
                ),
            ),
            **STAFF_SUPPLIER_WRITE_ERRORS,
        },
    )
    def post(self, request, *args, **kwargs):
        serializer = StaffSupplierCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            supplier, created = create_supplier(request.store, **serializer.validated_data)
        except DjangoValidationError as error:
            raise _staff_validation_error(error) from error
        return Response(
            StaffSupplierSerializer(supplier).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


def _staff_detail(product):
    return StaffProductDetailSerializer(_staff_product_query(product.store_id, product.pk)).data


def _staff_product_query(store_id, product_id, *, include_inactive=True):
    return staff_products(store_id, include_inactive=include_inactive).filter(pk=product_id).first()


def _staff_validation_error(error):
    if hasattr(error, "message_dict"):
        return ValidationError(error.message_dict)
    return ValidationError(error.messages)


@extend_schema(
    parameters=[
        STORE_HEADER_PARAMETER,
        CATEGORY_PARAMETER,
        STAFF_SECTION_PARAMETER,
        SEARCH_PARAMETER,
        NEEDS_MAIN_IMAGE_PARAMETER,
        INCLUDE_INACTIVE_PARAMETER,
    ],
    responses={
        200: OpenApiResponse(
            response=StaffProductSerializer(many=True),
            description=(
                "A page of the store's products with their active main image. Only active "
                "products are returned unless include_inactive is true."
            ),
            examples=[STAFF_PRODUCT_PAGE_EXAMPLE],
        ),
        **STAFF_PRODUCT_ERRORS,
    },
)
class StaffProductListView(StoreScopedMixin, generics.ListCreateAPIView):
    store_permission_classes = [CanManageCatalog]
    serializer_class = StaffProductSerializer
    queryset = Product.objects.none()

    def get_queryset(self):
        store_id = self.request.store.id
        queryset = staff_products(
            store_id,
            include_inactive=_include_inactive(self.request),
        )

        category = self.request.query_params.get("category")
        if category:
            queryset = queryset.filter(category__slug=category)

        section = self.request.query_params.get("section")
        if section:
            queryset = queryset.filter(category__section__slug=section)

        search = self.request.query_params.get("search")
        if search:
            queryset = queryset.filter(name__unaccent__icontains=search)

        needs_main_image = self.request.query_params.get("needs_main_image")
        if needs_main_image is not None:
            normalized = needs_main_image.lower()
            if normalized == "true":
                queryset = queryset.filter(~has_active_main_image())
            elif normalized == "false":
                queryset = queryset.filter(has_active_main_image())
            else:
                raise ValidationError({"needs_main_image": ["Use true or false."]})

        return queryset.order_by("name", "id")

    @extend_schema(
        request=StaffProductCreateSerializer,
        responses={
            201: OpenApiResponse(
                response=StaffProductDetailSerializer,
                description=(
                    "The created product with its generated variant SKUs, ready for its photos."
                ),
                examples=[STAFF_PRODUCT_DETAIL_EXAMPLE],
            ),
            **STAFF_WRITE_ERRORS,
        },
    )
    def post(self, request, *args, **kwargs):
        serializer = StaffProductCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            product = create_product(request.store, **serializer.validated_data)
        except DjangoValidationError as error:
            raise _staff_validation_error(error) from error
        return Response(_staff_detail(product), status=status.HTTP_201_CREATED)


STAFF_PRODUCTS_PUBLISH_EXAMPLE = OpenApiExample(
    "Published products",
    value=STAFF_PRODUCT_PAGE_EXAMPLE.value,
    response_only=True,
)


@extend_schema(
    parameters=[STORE_HEADER_PARAMETER],
    request=StaffProductsPublishSerializer,
    responses={
        200: OpenApiResponse(
            response=StaffProductSerializer(many=True),
            description=(
                "The products after publishing or unpublishing them in one action. A product "
                "cannot be published without an approved cover."
            ),
            examples=[STAFF_PRODUCTS_PUBLISH_EXAMPLE],
        ),
        **STAFF_WRITE_ERRORS,
        **problem_response(
            404,
            ("not_found", "No product matches this id in this store."),
        ),
    },
)
class StaffProductPublishView(StoreScopedMixin, APIView):
    store_permission_classes = [CanManageCatalog]

    def post(self, request, **kwargs):
        serializer = StaffProductsPublishSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            products = set_products_published(
                request.store,
                serializer.validated_data["product_ids"],
                is_published=serializer.validated_data["is_published"],
            )
        except DjangoValidationError as error:
            raise _staff_validation_error(error) from error

        ordered_ids = [product.pk for product in products]
        by_id = {
            product.pk: product
            for product in staff_products(request.store.id, include_inactive=True).filter(
                pk__in=ordered_ids
            )
        }
        ordered = [by_id[product_id] for product_id in ordered_ids]
        return Response(StaffProductSerializer(ordered, many=True).data)


@extend_schema(
    parameters=[STORE_HEADER_PARAMETER, INCLUDE_INACTIVE_PARAMETER],
    responses={
        200: OpenApiResponse(
            response=StaffProductDetailSerializer,
            description=(
                "One of the store's products with its active main image and its active "
                "variants. An inactive product needs include_inactive=true."
            ),
            examples=[STAFF_PRODUCT_DETAIL_EXAMPLE],
        ),
        **STAFF_PRODUCT_ERRORS,
        **problem_response(
            404,
            ("not_found", "No product matches this id in this store."),
        ),
    },
)
class StaffProductDetailView(StoreScopedMixin, generics.RetrieveAPIView):
    store_permission_classes = [CanManageCatalog]
    serializer_class = StaffProductDetailSerializer
    queryset = Product.objects.none()

    def get_queryset(self):
        return staff_products(
            self.request.store.id,
            include_inactive=_include_inactive(self.request),
        )

    def get_object(self):
        product = self.get_queryset().filter(pk=self.kwargs["pk"]).first()
        if product is None:
            raise NotFound("No product matches this id in this store.")
        return product

    def _editable_product(self):
        product = (
            staff_products(self.request.store.id, include_inactive=True)
            .filter(pk=self.kwargs["pk"])
            .first()
        )
        if product is None:
            raise NotFound("No product matches this id in this store.")
        return product

    @extend_schema(
        request=StaffProductUpdateSerializer,
        responses={
            200: OpenApiResponse(
                response=StaffProductDetailSerializer,
                description="The edited product with its active variants and generated SKUs.",
                examples=[STAFF_PRODUCT_DETAIL_EXAMPLE],
            ),
            **STAFF_WRITE_ERRORS,
            **problem_response(404, ("not_found", "No product matches this id in this store.")),
        },
    )
    def patch(self, request, *args, **kwargs):
        product = self._editable_product()
        serializer = StaffProductUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        variants = data.pop("variants", None)
        try:
            with transaction.atomic():
                update_product(self.request.store, product, **data)
                if variants is not None:
                    update_variant_prices(self.request.store, product, variants)
        except DjangoValidationError as error:
            raise _staff_validation_error(error) from error
        return Response(_staff_detail(product))


class StaffProductVariantView(StoreScopedMixin, APIView):
    store_permission_classes = [CanManageCatalog]

    def _editable_product(self, pk):
        product = staff_products(self.request.store.id, include_inactive=True).filter(pk=pk).first()
        if product is None:
            raise NotFound("No product matches this id in this store.")
        return product

    @extend_schema(
        request=StaffVariantInputSerializer,
        responses={
            201: OpenApiResponse(
                response=StaffProductDetailSerializer,
                description="The product with the added variant and its generated SKU.",
                examples=[STAFF_PRODUCT_DETAIL_EXAMPLE],
            ),
            **STAFF_WRITE_ERRORS,
            **problem_response(404, ("not_found", "No product matches this id in this store.")),
        },
    )
    def post(self, request, pk, **kwargs):
        product = self._editable_product(pk)
        serializer = StaffVariantInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            add_variant(self.request.store, product, serializer.validated_data)
        except DjangoValidationError as error:
            raise _staff_validation_error(error) from error
        return Response(_staff_detail(product), status=status.HTTP_201_CREATED)


class StaffProductVariantDeactivateView(StoreScopedMixin, APIView):
    store_permission_classes = [CanManageCatalog]

    @extend_schema(
        request=None,
        responses={
            200: OpenApiResponse(
                response=StaffProductDetailSerializer,
                description="The product without the deactivated variant in its active list.",
                examples=[STAFF_PRODUCT_DETAIL_EXAMPLE],
            ),
            **STAFF_WRITE_ERRORS,
            **problem_response(
                404,
                ("not_found", "No product or variant matches this id in this store."),
            ),
        },
    )
    def post(self, request, pk, variant_id, **kwargs):
        product = staff_products(self.request.store.id, include_inactive=True).filter(pk=pk).first()
        if product is None:
            raise NotFound("No product matches this id in this store.")
        try:
            deactivate_variant(self.request.store, product, variant_id)
        except DjangoValidationError as error:
            raise _staff_validation_error(error) from error
        return Response(_staff_detail(product))
