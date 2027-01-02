from decimal import Decimal

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.catalog.models import Category
from apps.catalog.storefront import visible_collections_for_section, visible_products


def _option_values(variant):
    category = variant.product.category
    selected = variant.option_values or {}
    values = []
    for option in category.option_schema:
        code = option["code"]
        value_code = selected.get(code)
        definition = (
            next(
                (value for value in option["values"] if value["code"] == value_code),
                None,
            )
            or {}
        )
        values.append(
            {
                "code": code,
                "label": option["label"],
                "value": {
                    "code": value_code,
                    "label": definition.get("label"),
                    "width_cm": definition.get("width_cm"),
                    "height_cm": definition.get("height_cm"),
                },
            }
        )
    return values


def _attributes(product):
    schema = product.category.attribute_schema
    values = product.attributes or {}
    return [
        {
            "code": entry["code"],
            "label": entry["label"],
            "type": entry["type"],
            "value": values[entry["code"]],
        }
        for entry in schema
        if entry["code"] in values
    ]


class OptionValueSerializer(serializers.Serializer):
    code = serializers.CharField()
    label = serializers.CharField()
    width_cm = serializers.FloatField(allow_null=True, required=False)
    height_cm = serializers.FloatField(allow_null=True, required=False)


class OptionSerializer(serializers.Serializer):
    code = serializers.CharField()
    label = serializers.CharField()
    values = OptionValueSerializer(many=True)


class CategorySerializer(serializers.Serializer):
    name = serializers.CharField()
    slug = serializers.CharField()
    sku_code = serializers.CharField()
    shape = serializers.CharField()
    options = OptionSerializer(source="option_schema", many=True)


class CategorySummarySerializer(serializers.Serializer):
    name = serializers.CharField()
    slug = serializers.CharField()


class SectionSummarySerializer(serializers.Serializer):
    name = serializers.CharField()
    slug = serializers.CharField()


class SectionSerializer(serializers.Serializer):
    name = serializers.CharField()
    slug = serializers.CharField()
    description = serializers.CharField()
    logo_url = serializers.CharField(allow_null=True)
    brand_colors = serializers.DictField()
    tiktok_url = serializers.CharField(allow_null=True)
    instagram_url = serializers.CharField(allow_null=True)


class CollectionSummarySerializer(serializers.Serializer):
    name = serializers.CharField()
    slug = serializers.CharField()
    description = serializers.CharField()


class StoreProfileSerializer(serializers.Serializer):
    name = serializers.CharField()
    slug = serializers.CharField()
    whatsapp_number = serializers.CharField(allow_null=True)


class StaffSectionSerializer(serializers.Serializer):
    name = serializers.CharField()
    slug = serializers.CharField()
    description = serializers.CharField()
    logo_url = serializers.CharField(allow_null=True)
    brand_colors = serializers.DictField()
    tiktok_url = serializers.CharField(allow_null=True)
    instagram_url = serializers.CharField(allow_null=True)
    is_active = serializers.BooleanField()


class StaffSupplierSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()


class StaffSupplierCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=200)


class VariantOptionSerializer(serializers.Serializer):
    code = serializers.CharField()
    label = serializers.CharField()
    value = OptionValueSerializer()


class AttributeSerializer(serializers.Serializer):
    code = serializers.CharField()
    label = serializers.CharField()
    type = serializers.CharField()
    value = serializers.JSONField()


class VariantSerializer(serializers.Serializer):
    sku = serializers.CharField()
    options = serializers.SerializerMethodField()
    price = serializers.DecimalField(max_digits=10, decimal_places=2)
    compare_at_price = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        allow_null=True,
    )

    @extend_schema_field(VariantOptionSerializer(many=True))
    def get_options(self, variant):
        return _option_values(variant)


class ProductImageSerializer(serializers.Serializer):
    url = serializers.CharField(source="media.public_url")
    thumbnail_url = serializers.CharField(source="media.thumbnail_url")
    medium_url = serializers.CharField(source="media.medium_url")
    role = serializers.CharField()
    position = serializers.IntegerField()
    alt_text = serializers.CharField(source="media.alt_text")
    width = serializers.IntegerField(source="media.width")
    height = serializers.IntegerField(source="media.height")
    variant = serializers.SerializerMethodField()

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_variant(self, image):
        return image.variant.sku if image.variant_id is not None else None


def _main_image(product):
    return next(
        (
            image
            for image in product.product_media.all()
            if image.role == "main" and image.is_active
        ),
        None,
    )


class ProductSummarySerializer(serializers.Serializer):
    name = serializers.CharField()
    slug = serializers.CharField()
    section = SectionSummarySerializer(source="category.section", read_only=True)
    main_image = serializers.SerializerMethodField()

    @extend_schema_field(ProductImageSerializer)
    def get_main_image(self, product):
        image = _main_image(product)
        return ProductImageSerializer(image).data if image is not None else None


class StaffVariantSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    sku = serializers.CharField()
    option_values = serializers.DictField()
    options = serializers.SerializerMethodField()
    price = serializers.DecimalField(max_digits=10, decimal_places=2)
    compare_at_price = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        allow_null=True,
    )
    cost = serializers.DecimalField(max_digits=10, decimal_places=2)
    is_active = serializers.BooleanField()

    @extend_schema_field(VariantOptionSerializer(many=True))
    def get_options(self, variant):
        return _option_values(variant)


class StaffProductSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    slug = serializers.CharField()
    category = CategorySummarySerializer()
    section = SectionSummarySerializer(source="category.section", read_only=True)
    is_active = serializers.BooleanField()
    is_published = serializers.BooleanField()
    needs_main_image = serializers.SerializerMethodField()
    main_image = serializers.SerializerMethodField()

    @extend_schema_field(serializers.BooleanField())
    def get_needs_main_image(self, product):
        return _main_image(product) is None

    @extend_schema_field(ProductImageSerializer)
    def get_main_image(self, product):
        image = _main_image(product)
        return ProductImageSerializer(image).data if image is not None else None


class StaffProductDetailSerializer(StaffProductSerializer):
    description = serializers.CharField()
    supplier = serializers.SerializerMethodField()
    attributes = serializers.SerializerMethodField()
    variants = serializers.SerializerMethodField()

    @extend_schema_field(StaffSupplierSerializer)
    def get_supplier(self, product):
        if product.design_id is None:
            return None
        return StaffSupplierSerializer(product.design.supplier).data

    @extend_schema_field(AttributeSerializer(many=True))
    def get_attributes(self, product):
        return _attributes(product)

    @extend_schema_field(StaffVariantSerializer(many=True))
    def get_variants(self, product):
        variants = sorted(
            (variant for variant in product.variants.all() if variant.is_active),
            key=lambda variant: variant.sku,
        )
        return StaffVariantSerializer(variants, many=True).data


class VariantLookupSerializer(VariantSerializer):
    product = ProductSummarySerializer()


class ProductSerializer(serializers.Serializer):
    name = serializers.CharField()
    slug = serializers.CharField()
    category = CategorySummarySerializer()
    section = SectionSummarySerializer(source="category.section", read_only=True)
    attributes = serializers.SerializerMethodField()
    variants = serializers.SerializerMethodField()

    @extend_schema_field(AttributeSerializer(many=True))
    def get_attributes(self, product):
        return _attributes(product)

    @extend_schema_field(VariantSerializer(many=True))
    def get_variants(self, product):
        variants = sorted(
            (variant for variant in product.variants.all() if variant.is_active),
            key=lambda variant: variant.sku,
        )
        return VariantSerializer(variants, many=True).data


class SectionDetailSerializer(SectionSerializer):
    collections = serializers.SerializerMethodField()
    products = serializers.SerializerMethodField()

    @extend_schema_field(CollectionSummarySerializer(many=True))
    def get_collections(self, section):
        return CollectionSummarySerializer(visible_collections_for_section(section), many=True).data

    @extend_schema_field(ProductSerializer(many=True))
    def get_products(self, section):
        products = (
            visible_products(section.store_id)
            .filter(category__section_id=section.pk)
            .order_by("-created_at", "-id")
        )
        return ProductSerializer(products, many=True).data


class ProductDetailSerializer(ProductSerializer):
    description = serializers.CharField()
    collections = serializers.SerializerMethodField()
    images = serializers.SerializerMethodField()

    @extend_schema_field(CollectionSummarySerializer(many=True))
    def get_collections(self, product):
        memberships = product.collection_memberships.all()
        return CollectionSummarySerializer(
            [membership.collection for membership in memberships], many=True
        ).data

    @extend_schema_field(ProductImageSerializer(many=True))
    def get_images(self, product):
        return ProductImageSerializer(product.product_media.all(), many=True).data


class StaffOptionValueSerializer(serializers.Serializer):
    code = serializers.CharField()
    label = serializers.CharField()
    pieces = serializers.IntegerField(required=False, allow_null=True)
    width_cm = serializers.FloatField(required=False, allow_null=True)
    height_cm = serializers.FloatField(required=False, allow_null=True)


class StaffOptionSerializer(serializers.Serializer):
    code = serializers.CharField()
    label = serializers.CharField()
    values = StaffOptionValueSerializer(many=True)


class StaffAttributeDefinitionSerializer(serializers.Serializer):
    code = serializers.CharField()
    label = serializers.CharField()
    type = serializers.CharField()
    choices = serializers.ListField(child=serializers.CharField())
    required = serializers.BooleanField()


class StaffCategorySerializer(serializers.Serializer):
    name = serializers.CharField()
    slug = serializers.CharField()
    sku_code = serializers.CharField()
    shape = serializers.CharField()
    section = SectionSummarySerializer()
    options = StaffOptionSerializer(source="option_schema", many=True)
    attributes = StaffAttributeDefinitionSerializer(source="attribute_schema", many=True)


class StaffCategoryCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=200)
    section = serializers.CharField(max_length=100)
    sku_code = serializers.RegexField(
        regex=r"^[A-Z]{3}$",
        error_messages={
            "invalid": "The SKU code must be exactly three uppercase letters A-Z.",
        },
    )
    shape = serializers.ChoiceField(choices=Category.Shape.choices)
    label_format = serializers.ChoiceField(choices=Category.LabelFormat.choices)
    options = StaffOptionSerializer(many=True, required=False, default=list)
    attributes = StaffAttributeDefinitionSerializer(many=True, required=False, default=list)


class StaffCategoryUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=200, required=False)
    section = serializers.CharField(max_length=100, required=False)

    def to_internal_value(self, data):
        if hasattr(data, "keys"):
            unknown = sorted(set(data.keys()) - {"name", "section"})
            if unknown:
                raise serializers.ValidationError(
                    {key: ["This field cannot be edited."] for key in unknown}
                )
        return super().to_internal_value(data)


class StaffVariantInputSerializer(serializers.Serializer):
    option_values = serializers.DictField(child=serializers.CharField())
    price = serializers.DecimalField(max_digits=10, decimal_places=2)
    compare_at_price = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        required=False,
        allow_null=True,
    )
    cost = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        required=False,
        default=Decimal("0.00"),
    )


class StaffProductCreateSerializer(serializers.Serializer):
    category = serializers.CharField()
    name = serializers.CharField(max_length=200)
    description = serializers.CharField(required=False, allow_blank=True, default="")
    attributes = serializers.DictField(required=False, default=dict)
    supplier = serializers.IntegerField(required=False, allow_null=True)
    variants = StaffVariantInputSerializer(many=True, allow_empty=False)


class StaffVariantUpdateSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    price = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        required=False,
    )
    compare_at_price = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        required=False,
        allow_null=True,
    )
    cost = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        required=False,
    )


class StaffProductUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=200, required=False)
    description = serializers.CharField(required=False, allow_blank=True)
    attributes = serializers.DictField(required=False)
    is_active = serializers.BooleanField(required=False)
    is_published = serializers.BooleanField(required=False)
    variants = StaffVariantUpdateSerializer(many=True, required=False)


class StaffProductsPublishSerializer(serializers.Serializer):
    product_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        allow_empty=False,
    )
    is_published = serializers.BooleanField(required=False, default=True)
