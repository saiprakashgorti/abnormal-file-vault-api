from django.shortcuts import render
from django.db import transaction
from django.db.models import Q
from django.utils.dateparse import parse_datetime
from rest_framework import viewsets, status
from rest_framework.response import Response
from rest_framework.decorators import action
from .models import File, UserLimits, APICallLog
from .serializers import FileSerializer

# Create your views here.


class FileViewSet(viewsets.ModelViewSet):
    queryset = File.objects.all()
    serializer_class = FileSerializer

    def get_queryset(self):
        """
        Override get_queryset to add search and filtering capabilities.

        Query Parameters:
        - search: Search by filename (case-insensitive)
        - file_type: Filter by MIME type
        - min_size, max_size: Filter by file size in bytes
        - start_date, end_date: Filter by upload date/time (ISO 8601 format)
        """
        # Get user ID from request headers
        user_id = self.request.headers.get("UserId")

        # Start with user-specific files
        if user_id:
            queryset = File.objects.filter(user_id=user_id)
        else:
            queryset = File.objects.all()

        # Search by filename (case-insensitive)
        search = self.request.query_params.get("search", None)
        if search:
            queryset = queryset.filter(original_filename__icontains=search)

        # Filter by file type
        file_type = self.request.query_params.get("file_type", None)
        if file_type:
            queryset = queryset.filter(file_type=file_type)

        # Filter by file size range
        min_size = self.request.query_params.get("min_size", None)
        if min_size:
            try:
                min_size = int(min_size)
                queryset = queryset.filter(size__gte=min_size)
            except (ValueError, TypeError):
                pass  # Ignore invalid min_size values

        max_size = self.request.query_params.get("max_size", None)
        if max_size:
            try:
                max_size = int(max_size)
                queryset = queryset.filter(size__lte=max_size)
            except (ValueError, TypeError):
                pass  # Ignore invalid max_size values

        # Filter by upload date range
        start_date = self.request.query_params.get("start_date", None)
        if start_date:
            try:
                start_datetime = parse_datetime(start_date)
                if start_datetime:
                    queryset = queryset.filter(uploaded_at__gte=start_datetime)
            except (ValueError, TypeError):
                pass  # Ignore invalid start_date values

        end_date = self.request.query_params.get("end_date", None)
        if end_date:
            try:
                end_datetime = parse_datetime(end_date)
                if end_datetime:
                    queryset = queryset.filter(uploaded_at__lte=end_datetime)
            except (ValueError, TypeError):
                pass  # Ignore invalid end_date values

        return queryset

    def create(self, request, *args, **kwargs):
        file_obj = request.FILES.get("file")
        if not file_obj:
            return Response(
                {"error": "No file provided"}, status=status.HTTP_400_BAD_REQUEST
            )

        # Get user ID from request headers
        user_id = request.headers.get("UserId")
        if not user_id:
            return Response(
                {"error": "UserId header is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Calculate file hash for deduplication
        file_hash = File.calculate_file_hash(file_obj)

        # Reset file pointer after hash calculation
        file_obj.seek(0)

        # Check if file with same hash already exists
        existing_file = File.objects.filter(file_hash=file_hash).first()

        if existing_file:
            # Create a reference to the existing file
            reference_data = {
                "file": file_obj,  # Will be overridden by the model's save method
                "original_filename": file_obj.name,
                "file_type": file_obj.content_type,
                "size": file_obj.size,
                "file_hash": file_hash,
                "user_id": user_id,
                "original_file": str(existing_file.id),
            }

            # Create reference entry using serializer
            serializer = self.get_serializer(data=reference_data)
            serializer.is_valid(raise_exception=True)
            reference_instance = serializer.save()

            return Response(serializer.data, status=status.HTTP_201_CREATED)

        # Reset file pointer for saving
        file_obj.seek(0)

        data = {
            "file": file_obj,
            "original_filename": file_obj.name,
            "file_type": file_obj.content_type,
            "size": file_obj.size,
            "file_hash": file_hash,
            "user_id": user_id,
        }

        serializer = self.get_serializer(data=data)
        serializer.is_valid(raise_exception=True)

        with transaction.atomic():
            # Save the file
            file_instance = serializer.save()

            # Update user's storage usage tracking
            self._update_user_storage_usage(user_id, file_obj.size, operation="add")

        headers = self.get_success_headers(serializer.data)
        return Response(
            serializer.data, status=status.HTTP_201_CREATED, headers=headers
        )

    def destroy(self, request, *args, **kwargs):
        """Override destroy to update user storage when file is deleted."""
        instance = self.get_object()
        user_id = instance.user_id
        file_size = instance.size

        # Delete the file
        result = super().destroy(request, *args, **kwargs)

        # Update user's storage usage
        if result.status_code == status.HTTP_204_NO_CONTENT:
            self._update_user_storage_usage(user_id, file_size, operation="remove")

        return result

    def _update_user_storage_usage(self, user_id, file_size, operation="add"):
        """Update user's storage usage tracking."""
        try:
            # This method can be used to track storage usage changes
            # For now, we'll just log the operation
            pass
        except Exception:
            # If tracking fails, don't break the operation
            pass

    @action(detail=False, methods=["get"])
    def storage_stats(self, request):
        """Get storage statistics including deduplication savings"""
        user_id = request.headers.get("UserId")

        if user_id:
            # User-specific stats
            user_files = File.objects.filter(user_id=user_id)
            total_files = user_files.count()
            unique_files = user_files.values("file_hash").distinct().count()
            total_size = sum(user_files.values_list("size", flat=True))
            storage_savings = 0  # Simplified for user-specific view

            # Get user storage info
            user_limits = UserLimits.get_or_create_limits(user_id)

            stats = {
                "user_id": user_id,
                "total_files": total_files,
                "unique_files": unique_files,
                "duplicate_files": total_files - unique_files,
                "total_size_bytes": total_size,
                "storage_savings_bytes": storage_savings,
                "storage_savings_mb": round(storage_savings / (1024 * 1024), 2),
                "deduplication_ratio": round(
                    (storage_savings / total_size * 100) if total_size > 0 else 0, 2
                ),
                "user_storage_limit_mb": user_limits.storage_limit_mb,
                "user_storage_used_mb": round(user_limits.get_storage_usage_mb(), 2),
                "user_storage_remaining_mb": round(
                    user_limits.get_storage_remaining_mb(), 2
                ),
                "user_usage_percentage": round(user_limits.get_usage_percentage(), 2),
            }
        else:
            # Global stats
            total_files = File.objects.count()
            unique_files = File.objects.values("file_hash").distinct().count()
            total_size = sum(File.objects.values_list("size", flat=True))
            storage_savings = File.get_storage_savings()

            stats = {
                "total_files": total_files,
                "unique_files": unique_files,
                "duplicate_files": total_files - unique_files,
                "total_size_bytes": total_size,
                "storage_savings_bytes": storage_savings,
                "storage_savings_mb": round(storage_savings / (1024 * 1024), 2),
                "deduplication_ratio": round(
                    (storage_savings / total_size * 100) if total_size > 0 else 0, 2
                ),
            }

        return Response(stats, status=status.HTTP_200_OK)

    @action(detail=False, methods=["get"])
    def file_types(self, request):
        """Get list of available file types for filtering"""
        user_id = request.headers.get("UserId")

        if user_id:
            # User-specific file types
            file_types = (
                File.objects.filter(user_id=user_id)
                .values_list("file_type", flat=True)
                .distinct()
                .order_by("file_type")
            )
        else:
            # All file types
            file_types = (
                File.objects.values_list("file_type", flat=True)
                .distinct()
                .order_by("file_type")
            )

        return Response(list(file_types), status=status.HTTP_200_OK)

    @action(detail=False, methods=["get"])
    def search_suggestions(self, request):
        """Get search suggestions based on partial filename input"""
        query = self.request.query_params.get("q", "")
        if not query or len(query) < 2:
            return Response([], status=status.HTTP_200_OK)

        user_id = request.headers.get("UserId")

        if user_id:
            # User-specific suggestions
            suggestions = (
                File.objects.filter(user_id=user_id, original_filename__icontains=query)
                .values_list("original_filename", flat=True)
                .distinct()[:10]
            )
        else:
            # All suggestions
            suggestions = (
                File.objects.filter(original_filename__icontains=query)
                .values_list("original_filename", flat=True)
                .distinct()[:10]
            )

        return Response(list(suggestions), status=status.HTTP_200_OK)

    @action(detail=False, methods=["get"])
    def user_limits(self, request):
        """Get user's current limits and usage information"""
        user_id = request.headers.get("UserId")

        if not user_id:
            return Response(
                {"error": "UserId header is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Get storage info
        user_limits = UserLimits.get_or_create_limits(user_id)

        # Get API usage info
        api_calls_per_second = APICallLog.get_user_calls_per_second(user_id)
        api_calls_per_minute = APICallLog.get_user_calls_in_window(
            user_id, window_seconds=60
        )

        limits_info = {
            "user_id": user_id,
            "storage": {
                "limit_mb": user_limits.storage_limit_mb,
                "used_mb": round(user_limits.get_storage_usage_mb(), 2),
                "remaining_mb": round(user_limits.get_storage_remaining_mb(), 2),
                "usage_percentage": round(user_limits.get_usage_percentage(), 2),
            },
            "api_usage": {
                "calls_per_second_limit": user_limits.api_calls_per_second,
                "calls_per_second_current": api_calls_per_second,
                "calls_per_minute_current": api_calls_per_minute,
            },
        }

        return Response(limits_info, status=status.HTTP_200_OK)
