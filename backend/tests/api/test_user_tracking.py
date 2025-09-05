"""
Tests for User Tracking and Limits System.

This module contains tests for:
- User-specific file operations
- API call tracking and rate limiting
- Storage limit enforcement
- User limits and usage tracking
"""

import time
from django.test import TestCase
from django.urls import reverse
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework import status
from rest_framework.test import APIClient
from django.utils import timezone

from files.models import File, UserLimits, APICallLog


class UserTrackingTestCase(TestCase):
    """Test cases for user tracking and limits functionality."""

    def setUp(self):
        """Set up test data."""
        self.client = APIClient()
        self.list_url = reverse("file-list")
        self.upload_url = reverse("file-list")
        self.storage_stats_url = reverse("file-storage-stats")
        self.user_limits_url = reverse("file-user-limits")

        # Test user IDs
        self.user1_id = "user123"
        self.user2_id = "user456"

        # Create test files for different users
        self.create_test_files()

    def create_test_files(self):
        """Create test files for different users."""
        # User 1 files
        file1 = SimpleUploadedFile(
            "user1_doc.pdf", b"User 1 PDF content", content_type="application/pdf"
        )
        self.user1_file1 = File.objects.create(
            file=file1,
            original_filename="user1_document.pdf",
            file_type="application/pdf",
            size=1024,
            file_hash="user1_hash1",
            user_id=self.user1_id,
        )

        file2 = SimpleUploadedFile(
            "user1_img.jpg", b"User 1 image content", content_type="image/jpeg"
        )
        self.user1_file2 = File.objects.create(
            file=file2,
            original_filename="user1_photo.jpg",
            file_type="image/jpeg",
            size=2048576,  # 2MB
            file_hash="user1_hash2",
            user_id=self.user1_id,
        )

        # User 2 files
        file3 = SimpleUploadedFile(
            "user2_doc.txt", b"User 2 text content", content_type="text/plain"
        )
        self.user2_file1 = File.objects.create(
            file=file3,
            original_filename="user2_notes.txt",
            file_type="text/plain",
            size=512,
            file_hash="user2_hash1",
            user_id=self.user2_id,
        )

    def test_user_specific_file_listing(self):
        """Test that users only see their own files."""
        # User 1 should only see their files
        response = self.client.get(self.list_url, HTTP_UserId=self.user1_id)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 2)

        file_ids = [file["id"] for file in response.data["results"]]
        self.assertIn(str(self.user1_file1.id), file_ids)
        self.assertIn(str(self.user1_file2.id), file_ids)
        self.assertNotIn(str(self.user2_file1.id), file_ids)

        # User 2 should only see their files
        response = self.client.get(self.list_url, HTTP_UserId=self.user2_id)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 1)

        file_ids = [file["id"] for file in response.data["results"]]
        self.assertIn(str(self.user2_file1.id), file_ids)
        self.assertNotIn(str(self.user1_file1.id), file_ids)
        self.assertNotIn(str(self.user1_file2.id), file_ids)

    def test_user_specific_search(self):
        """Test that search is user-specific."""
        # User 1 searches for "document"
        response = self.client.get(
            self.list_url, {"search": "document"}, HTTP_UserId=self.user1_id
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 1)
        self.assertEqual(
            response.data["results"][0]["original_filename"], "user1_document.pdf"
        )

        # User 2 searches for "notes"
        response = self.client.get(
            self.list_url, {"search": "notes"}, HTTP_UserId=self.user2_id
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 1)
        self.assertEqual(
            response.data["results"][0]["original_filename"], "user2_notes.txt"
        )

    def test_user_specific_file_types(self):
        """Test that file types endpoint is user-specific."""
        url = reverse("file-file-types")

        # User 1 file types
        response = self.client.get(url, HTTP_UserId=self.user1_id)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 2)
        self.assertIn("application/pdf", response.data)
        self.assertIn("image/jpeg", response.data)

        # User 2 file types
        response = self.client.get(url, HTTP_UserId=self.user2_id)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertIn("text/plain", response.data)

    def test_user_specific_search_suggestions(self):
        """Test that search suggestions are user-specific."""
        url = reverse("file-search-suggestions")

        # User 1 suggestions
        response = self.client.get(url, {"q": "user1"}, HTTP_UserId=self.user1_id)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 2)

        # User 2 suggestions
        response = self.client.get(url, {"q": "user2"}, HTTP_UserId=self.user2_id)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)

    def test_file_upload_with_user_id(self):
        """Test file upload with user ID."""
        file_content = b"Test file content for user upload"
        file_obj = SimpleUploadedFile(
            "test_upload.txt", file_content, content_type="text/plain"
        )

        response = self.client.post(
            self.upload_url, {"file": file_obj}, HTTP_UserId=self.user1_id
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["user_id"], self.user1_id)
        self.assertEqual(response.data["original_filename"], "test_upload.txt")
        self.assertFalse(response.data["is_reference"])

    def test_file_upload_without_user_id(self):
        """Test that file upload requires user ID."""
        file_content = b"Test file content"
        file_obj = SimpleUploadedFile(
            "test_upload.txt", file_content, content_type="text/plain"
        )

        response = self.client.post(self.upload_url, {"file": file_obj})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("UserId header is required", response.data["error"])

    def test_user_storage_stats(self):
        """Test user-specific storage statistics."""
        response = self.client.get(self.storage_stats_url, HTTP_UserId=self.user1_id)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["user_id"], self.user1_id)
        self.assertEqual(response.data["total_files"], 2)
        self.assertEqual(response.data["total_size_bytes"], 1024 + 2048576)
        self.assertIn("user_storage_limit_mb", response.data)
        self.assertIn("user_storage_used_mb", response.data)
        self.assertIn("user_storage_remaining_mb", response.data)
        self.assertIn("user_usage_percentage", response.data)

    def test_global_storage_stats(self):
        """Test global storage statistics when no user ID provided."""
        response = self.client.get(self.storage_stats_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["total_files"], 3)
        self.assertNotIn("user_id", response.data)
        self.assertNotIn("user_storage_limit_mb", response.data)

    def test_user_limits_endpoint(self):
        """Test user limits endpoint."""
        response = self.client.get(self.user_limits_url, HTTP_UserId=self.user1_id)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["user_id"], self.user1_id)

        # Check storage info
        self.assertIn("storage", response.data)
        storage = response.data["storage"]
        self.assertIn("limit_mb", storage)
        self.assertIn("used_mb", storage)
        self.assertIn("remaining_mb", storage)
        self.assertIn("usage_percentage", storage)

        # Check API usage info
        self.assertIn("api_usage", response.data)
        api_usage = response.data["api_usage"]
        self.assertIn("calls_per_second_limit", api_usage)
        self.assertIn("calls_per_second_current", api_usage)
        self.assertIn("calls_per_minute_current", api_usage)

    def test_user_limits_without_user_id(self):
        """Test that user limits endpoint requires user ID."""
        response = self.client.get(self.user_limits_url)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("UserId header is required", response.data["error"])

    def test_user_limits_creation(self):
        """Test that user limits are created automatically."""
        new_user_id = "new_user_789"

        # Check that limits don't exist initially
        self.assertFalse(UserLimits.objects.filter(user_id=new_user_id).exists())

        # Make a request to trigger limits creation
        response = self.client.get(self.user_limits_url, HTTP_UserId=new_user_id)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # Check that limits were created
        self.assertTrue(UserLimits.objects.filter(user_id=new_user_id).exists())
        user_limits = UserLimits.objects.get(user_id=new_user_id)
        self.assertEqual(user_limits.storage_limit_mb, 10)  # Default limit (updated)
        self.assertEqual(user_limits.api_calls_per_second, 2)  # Default limit (updated)

    def test_api_call_logging(self):
        """Test that API calls are logged."""
        # Make some API calls
        self.client.get(self.list_url, HTTP_UserId=self.user1_id)
        self.client.get(self.storage_stats_url, HTTP_UserId=self.user1_id)

        # Check that calls were logged
        logs = APICallLog.objects.filter(user_id=self.user1_id)
        self.assertEqual(logs.count(), 2)

        # Check log details
        list_log = logs.filter(endpoint="/api/files/").first()
        self.assertIsNotNone(list_log)
        self.assertEqual(list_log.method, "GET")
        self.assertEqual(list_log.response_status, 200)

        stats_log = logs.filter(endpoint="/api/files/storage_stats/").first()
        self.assertIsNotNone(stats_log)
        self.assertEqual(stats_log.method, "GET")
        self.assertEqual(stats_log.response_status, 200)

    def test_rate_limiting(self):
        """Test API rate limiting."""
        # Set a very low rate limit for testing
        user_limits = UserLimits.get_or_create_limits(self.user1_id)
        user_limits.api_calls_per_second = 2  # Allow 2 calls per second
        user_limits.save()

        # Make requests up to the limit
        response1 = self.client.get(self.list_url, HTTP_UserId=self.user1_id)
        self.assertEqual(response1.status_code, status.HTTP_200_OK)

        response2 = self.client.get(self.list_url, HTTP_UserId=self.user1_id)
        self.assertEqual(response2.status_code, status.HTTP_200_OK)

        # This should be rate limited (3rd call when limit is 2)
        response3 = self.client.get(self.list_url, HTTP_UserId=self.user1_id)
        self.assertEqual(response3.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        # For JsonResponse, we need to access the content differently
        response_data = response3.json()
        self.assertIn("Call Limit Reached", response_data["error"])

    def test_storage_limit_enforcement(self):
        """Test storage limit enforcement."""
        # Set a very low storage limit for testing
        user_limits = UserLimits.get_or_create_limits(self.user1_id)
        user_limits.storage_limit_mb = 1  # 1MB limit
        user_limits.save()

        # Try to upload a file larger than the limit
        large_content = b"x" * (2 * 1024 * 1024)  # 2MB file
        file_obj = SimpleUploadedFile(
            "large_file.txt", large_content, content_type="text/plain"
        )

        response = self.client.post(
            self.upload_url, {"file": file_obj}, HTTP_UserId=self.user1_id
        )

        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        response_data = response.json()
        self.assertIn("Storage Quota Exceeded", response_data["error"])

    def test_file_deletion_updates_storage(self):
        """Test that file deletion updates user storage usage."""
        # Get initial storage usage
        initial_usage = UserLimits.get_or_create_limits(
            self.user1_id
        ).get_storage_usage_mb()

        # Delete a file
        response = self.client.delete(
            reverse("file-detail", kwargs={"pk": self.user1_file1.id}),
            HTTP_UserId=self.user1_id,
        )

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

        # Check that storage usage decreased
        new_usage = UserLimits.get_or_create_limits(
            self.user1_id
        ).get_storage_usage_mb()
        self.assertLess(new_usage, initial_usage)

    def test_anonymous_user_access(self):
        """Test that anonymous users can access global endpoints."""
        # Anonymous users should see all files
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 3)  # All files from all users

        # Anonymous users should get global stats
        response = self.client.get(self.storage_stats_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertNotIn("user_id", response.data)

    def test_user_specific_filtering_combinations(self):
        """Test user-specific filtering with multiple criteria."""
        # User 1: Search for PDF files larger than 1KB
        response = self.client.get(
            self.list_url,
            {"search": "document", "file_type": "application/pdf", "min_size": 1000},
            HTTP_UserId=self.user1_id,
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 1)
        self.assertEqual(
            response.data["results"][0]["original_filename"], "user1_document.pdf"
        )

    def test_api_call_cleanup(self):
        """Test API call log cleanup functionality."""
        # Create two logs
        log1 = APICallLog.objects.create(
            user_id=self.user1_id,
            endpoint="/api/test/",
            method="GET",
            response_status=200,
        )

        log2 = APICallLog.objects.create(
            user_id=self.user1_id,
            endpoint="/api/test/",
            method="GET",
            response_status=200,
        )

        # Check initial count
        self.assertEqual(APICallLog.objects.count(), 2)

        # Clean up logs with a cutoff date that will delete one log
        # Set cutoff to a time between the two logs
        cutoff_date = log1.timestamp + (log2.timestamp - log1.timestamp) / 2
        deleted_count = APICallLog.cleanup_old_logs(cutoff_date=cutoff_date)

        # Check final count - should have deleted one log
        self.assertEqual(APICallLog.objects.count(), 1)
        self.assertEqual(deleted_count, 1)

        # Verify the newer log still exists
        self.assertTrue(APICallLog.objects.filter(id=log2.id).exists())
        self.assertFalse(APICallLog.objects.filter(id=log1.id).exists())
