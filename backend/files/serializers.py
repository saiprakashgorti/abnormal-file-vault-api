from rest_framework import serializers
from .models import File


class FileReferenceField(serializers.Field):
    """Custom field to handle file references."""

    def to_representation(self, value):
        """Convert File instance to UUID string."""
        if value:
            return str(value.id)
        return None

    def to_internal_value(self, data):
        """Convert UUID string to File instance."""
        if data is None:
            return None
        try:
            return File.objects.get(id=data)
        except File.DoesNotExist:
            raise serializers.ValidationError(f"File with id {data} does not exist.")


class FileSerializer(serializers.ModelSerializer):
    reference_count = serializers.ReadOnlyField()
    is_reference = serializers.ReadOnlyField()
    original_file = FileReferenceField(required=False, allow_null=True)

    class Meta:
        model = File
        fields = [
            "id",
            "file",
            "original_filename",
            "file_type",
            "size",
            "file_hash",
            "uploaded_at",
            "user_id",
            "reference_count",
            "is_reference",
            "original_file",
        ]
        read_only_fields = ["id", "uploaded_at"]
