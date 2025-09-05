from django.db import models
import uuid
import os
import hashlib
from django.utils import timezone


def file_upload_path(instance, filename):
    """Generate file path for new file upload"""
    ext = filename.split(".")[-1]
    filename = f"{uuid.uuid4()}.{ext}"
    return os.path.join("uploads", filename)


class File(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    file = models.FileField(upload_to=file_upload_path)
    original_filename = models.CharField(
        max_length=255, db_index=True
    )  # Index for search
    file_type = models.CharField(max_length=100, db_index=True)  # Index for filtering
    size = models.BigIntegerField(db_index=True)  # Index for size filtering
    file_hash = models.CharField(
        max_length=64, db_index=True
    )  # SHA-256 hash (not unique to allow references)
    uploaded_at = models.DateTimeField(
        auto_now_add=True, db_index=True
    )  # Index for date filtering
    user_id = models.CharField(
        max_length=100, db_index=True, default="system"
    )  # User who uploaded the file
    original_file = models.ForeignKey(
        "self",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="references",
    )  # Reference to original file for duplicates

    class Meta:
        ordering = ["-uploaded_at"]
        indexes = [
            models.Index(fields=["original_filename"]),
            models.Index(fields=["file_type"]),
            models.Index(fields=["size"]),
            models.Index(fields=["uploaded_at"]),
            models.Index(
                fields=["original_filename", "file_type"]
            ),  # Composite index for common queries
            models.Index(
                fields=["uploaded_at", "file_type"]
            ),  # Composite index for date+type filtering
            models.Index(fields=["user_id"]),  # Index for user-specific queries
        ]

    def __str__(self):
        return self.original_filename

    def save(self, *args, **kwargs):
        """Override save to handle reference files."""
        if self.original_file and not self.pk:
            # This is a new reference file, don't save the actual file
            # Just save the metadata
            self.file = self.original_file.file
        super().save(*args, **kwargs)

    @property
    def reference_count(self):
        """Get the number of references to this file."""
        return self.references.count()

    @property
    def is_reference(self):
        """Check if this file is a reference to another file."""
        return self.original_file is not None

    @classmethod
    def calculate_file_hash(cls, file_obj):
        """Calculate SHA-256 hash of file content"""
        hash_sha256 = hashlib.sha256()
        for chunk in file_obj.chunks():
            hash_sha256.update(chunk)
        return hash_sha256.hexdigest()

    @classmethod
    def get_storage_savings(cls):
        """Calculate total storage savings from deduplication"""
        # Since we only store unique files, the savings are calculated
        # based on the total size of all unique files vs. what would be stored
        # if duplicates were also saved
        total_size = sum(cls.objects.values_list("size", flat=True))

        # For now, we'll return 0 since we're not tracking upload attempts
        # In a real system, you might want to track upload attempts separately
        return 0

    @classmethod
    def get_file_type_stats(cls):
        """Get statistics about file types for analytics"""
        from django.db.models import Count, Sum

        return (
            cls.objects.values("file_type")
            .annotate(count=Count("id"), total_size=Sum("size"))
            .order_by("-count")
        )

    @classmethod
    def get_size_distribution(cls):
        """Get file size distribution for analytics"""
        from django.db.models import Count

        size_ranges = [
            (0, 1024, "0-1KB"),
            (1024, 10240, "1-10KB"),
            (10240, 102400, "10-100KB"),
            (102400, 1048576, "100KB-1MB"),
            (1048576, 10485760, "1-10MB"),
            (10485760, float("inf"), "10MB+"),
        ]

        distribution = []
        for min_size, max_size, label in size_ranges:
            if max_size == float("inf"):
                count = cls.objects.filter(size__gte=min_size).count()
            else:
                count = cls.objects.filter(
                    size__gte=min_size, size__lt=max_size
                ).count()
            distribution.append({"range": label, "count": count})

        return distribution

    @classmethod
    def get_user_files(cls, user_id):
        """Get all files for a specific user."""
        return cls.objects.filter(user_id=user_id)

    @classmethod
    def get_user_storage_usage(cls, user_id):
        """Get total storage usage for a specific user."""
        return (
            cls.objects.filter(user_id=user_id).aggregate(
                total_size=models.Sum("size")
            )["total_size"]
            or 0
        )


class UserLimits(models.Model):
    """Model to store user-specific limits and usage tracking."""

    user_id = models.CharField(max_length=100, primary_key=True)
    storage_limit_mb = models.IntegerField(default=10)  # Default 10MB storage limit
    api_calls_per_second = models.IntegerField(default=2)  # Default 2 calls per second
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "User Limit"
        verbose_name_plural = "User Limits"

    def __str__(self):
        return f"Limits for user {self.user_id}"

    @classmethod
    def get_or_create_limits(cls, user_id):
        """Get user limits or create default limits if they don't exist."""
        limits, created = cls.objects.get_or_create(
            user_id=user_id,
            defaults={"storage_limit_mb": 10, "api_calls_per_second": 2},
        )
        return limits

    def get_storage_limit_bytes(self):
        """Get storage limit in bytes."""
        return self.storage_limit_mb * 1024 * 1024

    def get_storage_usage_bytes(self):
        """Get current storage usage in bytes."""
        return File.get_user_storage_usage(self.user_id)

    def get_storage_usage_mb(self):
        """Get current storage usage in MB."""
        return self.get_storage_usage_bytes() / (1024 * 1024)

    def get_storage_remaining_bytes(self):
        """Get remaining storage in bytes."""
        return max(0, self.get_storage_limit_bytes() - self.get_storage_usage_bytes())

    def get_storage_remaining_mb(self):
        """Get remaining storage in MB."""
        return self.get_storage_remaining_bytes() / (1024 * 1024)

    def get_usage_percentage(self):
        """Get storage usage as a percentage."""
        limit_bytes = self.get_storage_limit_bytes()
        if limit_bytes == 0:
            return 0
        return min(100, (self.get_storage_usage_bytes() / limit_bytes) * 100)

    def can_upload_file(self, file_size_bytes):
        """Check if user can upload a file of given size."""
        return self.get_storage_remaining_bytes() >= file_size_bytes

    @property
    def reference_count(self):
        """Get the number of references to this file."""
        return self.references.count()

    @property
    def is_reference(self):
        """Check if this file is a reference to another file."""
        return self.original_file is not None


class APICallLog(models.Model):
    """Model to track API calls for rate limiting."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user_id = models.CharField(max_length=100, db_index=True)
    endpoint = models.CharField(max_length=200)
    method = models.CharField(max_length=10)
    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)
    response_status = models.IntegerField()
    response_time_ms = models.IntegerField(null=True, blank=True)

    class Meta:
        ordering = ["-timestamp"]
        indexes = [
            models.Index(fields=["user_id", "timestamp"]),
            models.Index(fields=["timestamp"]),
        ]

    def __str__(self):
        return f"{self.method} {self.endpoint} by {self.user_id} at {self.timestamp}"

    @classmethod
    def log_api_call(
        cls, user_id, endpoint, method, response_status, response_time_ms=None
    ):
        """Log an API call."""
        return cls.objects.create(
            user_id=user_id,
            endpoint=endpoint,
            method=method,
            response_status=response_status,
            response_time_ms=response_time_ms,
        )

    @classmethod
    def get_user_calls_in_window(cls, user_id, window_seconds=60):
        """Get number of API calls by user in the specified time window."""
        cutoff_time = timezone.now() - timezone.timedelta(seconds=window_seconds)
        return cls.objects.filter(user_id=user_id, timestamp__gte=cutoff_time).count()

    @classmethod
    def get_user_calls_per_second(cls, user_id):
        """Get number of API calls by user in the last second."""
        return cls.get_user_calls_in_window(user_id, window_seconds=1)

    @classmethod
    def cleanup_old_logs(cls, days_to_keep=30, cutoff_date=None):
        """Clean up old API call logs to prevent database bloat."""
        if cutoff_date is None:
            cutoff_date = timezone.now() - timezone.timedelta(days=days_to_keep)
        deleted_count, _ = cls.objects.filter(timestamp__lt=cutoff_date).delete()
        return deleted_count
