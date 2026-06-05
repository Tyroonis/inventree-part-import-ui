from __future__ import annotations

from rest_framework import serializers


class SearchRequestSerializer(serializers.Serializer):
    partnumbers = serializers.CharField(help_text="Part numbers (one per line)")
    suppliers = serializers.ListField(child=serializers.CharField(), required=False)


class PriceBreakSerializer(serializers.Serializer):
    quantity = serializers.IntegerField()
    unit_price = serializers.FloatField()


class SearchResultSerializer(serializers.Serializer):
    supplier = serializers.CharField()
    supplier_sku = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    mpn = serializers.CharField()
    manufacturer = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    description = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    datasheet_url = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    product_url = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    image_url = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    currency = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    stock = serializers.IntegerField(required=False, allow_null=True)
    min_order = serializers.IntegerField(required=False, allow_null=True)
    order_multiple = serializers.IntegerField(required=False, allow_null=True)
    pack_quantity = serializers.IntegerField(required=False, allow_null=True)
    packaging = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    digireel_fee = serializers.FloatField(required=False, allow_null=True)
    detailed_description = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    price_breaks = PriceBreakSerializer(many=True, required=False)
    category_hint = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    category_path = serializers.ListField(child=serializers.CharField(), required=False)
    attributes = serializers.DictField(required=False)


class SearchResponseSerializer(serializers.Serializer):
    ok = serializers.BooleanField()
    results = serializers.DictField(child=serializers.ListField(child=serializers.DictField()))
    errors = serializers.DictField(required=False)
    meta = serializers.DictField(required=False)


class ImportRequestSerializer(serializers.Serializer):
    primary = serializers.DictField(help_text="Primary selected search result (normalized format)")
    suppliers = serializers.ListField(
        child=serializers.DictField(),
        required=False,
        default=list,
        help_text="Additional supplier offers to create SupplierPart entries for",
    )
    category_id = serializers.IntegerField(required=True, allow_null=False)
    options = serializers.DictField(required=False, default=dict)


class ImportResponseSerializer(serializers.Serializer):
    ok = serializers.BooleanField()
    message = serializers.CharField()
    created_part_id = serializers.IntegerField(required=False, allow_null=True)
    warnings = serializers.ListField(child=serializers.CharField(), required=False)


class CategorySerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    path = serializers.CharField(required=False, allow_blank=True)
