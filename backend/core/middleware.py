"""
Middleware for API call tracking and rate limiting.
"""

import time
from django.http import JsonResponse
from django.utils import timezone
from rest_framework import status
from files.models import APICallLog, UserLimits


class APITrackingMiddleware:
    """Middleware to track API calls and enforce rate limits."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Start timing the request
        start_time = time.time()

        # Get user ID from header
        user_id = request.headers.get("UserId", "anonymous")

        # Check rate limits before processing request
        if not self._check_rate_limit(user_id):
            return JsonResponse(
                {
                    "error": "Call Limit Reached",
                    "message": "Call Limit Reached",
                    "user_id": user_id,
                },
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        # Process the request
        response = self.get_response(request)

        # Calculate response time
        response_time_ms = int((time.time() - start_time) * 1000)

        # Log the API call
        self._log_api_call(
            user_id=user_id,
            endpoint=request.path,
            method=request.method,
            response_status=response.status_code,
            response_time_ms=response_time_ms,
        )

        return response

    def _check_rate_limit(self, user_id):
        """Check if user has exceeded rate limits."""
        try:
            # Get user limits
            user_limits = UserLimits.get_or_create_limits(user_id)

            # Check calls per second
            calls_per_second = APICallLog.get_user_calls_per_second(user_id)

            if calls_per_second >= user_limits.api_calls_per_second:
                return False

            return True
        except Exception:
            # If there's an error checking limits, allow the request
            return True

    def _log_api_call(
        self, user_id, endpoint, method, response_status, response_time_ms
    ):
        """Log an API call to the database."""
        try:
            APICallLog.log_api_call(
                user_id=user_id,
                endpoint=endpoint,
                method=method,
                response_status=response_status,
                response_time_ms=response_time_ms,
            )
        except Exception:
            # If logging fails, don't break the request
            pass


class StorageLimitMiddleware:
    """Middleware to check storage limits before file uploads."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Only check storage limits for file uploads
        if request.method == "POST" and "/api/files/" in request.path:
            user_id = request.headers.get("UserId", "anonymous")

            # Check if this is a file upload (has file in request)
            if hasattr(request, "FILES") and request.FILES:
                # Only check storage limits if there are actual files with content
                files_with_content = [f for f in request.FILES.values() if f.size > 0]
                if files_with_content:
                    if not self._check_storage_limit(user_id, request.FILES):
                        return JsonResponse(
                            {
                                "error": "Storage Quota Exceeded",
                                "message": "Storage Quota Exceeded",
                                "user_id": user_id,
                            },
                            status=status.HTTP_429_TOO_MANY_REQUESTS,
                        )

        return self.get_response(request)

    def _check_storage_limit(self, user_id, files):
        """Check if user has sufficient storage space for file upload."""
        try:
            # Get user limits
            user_limits = UserLimits.get_or_create_limits(user_id)

            # Calculate total size of files being uploaded
            total_upload_size = sum(file.size for file in files.values())

            # Check if user can upload these files
            return user_limits.can_upload_file(total_upload_size)
        except Exception:
            # If there's an error checking limits, allow the upload
            return True
