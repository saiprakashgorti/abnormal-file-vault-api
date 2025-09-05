"""
Tests for Search & Filtering System.

This module contains tests for:
- Search functionality by filename
- File type filtering
- Size range filtering
- Date range filtering
- Combined filtering
- Performance optimization
- Search suggestions
- File type statistics
"""

import datetime
from django.test import TestCase
from django.urls import reverse
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework import status
from rest_framework.test import APIClient

from files.models import File


class SearchFilteringTestCase(TestCase):
    """Test cases for search and filtering functionality."""

    def setUp(self):
        """Set up test data."""
        self.client = APIClient()
        self.list_url = reverse("file-list")
        self.test_user_id = "test_user_456"

        # Set higher rate limit for testing
        from files.models import UserLimits

        user_limits = UserLimits.get_or_create_limits(self.test_user_id)
        user_limits.api_calls_per_second = 50  # High limit for testing
        user_limits.save()

        # Create test files with different characteristics
        self.test_files = []

        # File 1: PDF document
        file1 = SimpleUploadedFile(
            "document.pdf", b"PDF content", content_type="application/pdf"
        )
        self.file1 = File.objects.create(
            file=file1,
            original_filename="important_document.pdf",
            file_type="application/pdf",
            size=1024,
            file_hash="hash1",
            user_id=self.test_user_id,
        )
        self.test_files.append(self.file1)

        # File 2: Image file
        file2 = SimpleUploadedFile(
            "image.jpg", b"JPEG content", content_type="image/jpeg"
        )
        self.file2 = File.objects.create(
            file=file2,
            original_filename="vacation_photo.jpg",
            file_type="image/jpeg",
            size=2048576,  # 2MB
            file_hash="hash2",
            user_id=self.test_user_id,
        )
        self.test_files.append(self.file2)

        # File 3: Text file
        file3 = SimpleUploadedFile(
            "notes.txt", b"Text content", content_type="text/plain"
        )
        self.file3 = File.objects.create(
            file=file3,
            original_filename="meeting_notes.txt",
            file_type="text/plain",
            size=512,
            file_hash="hash3",
            user_id=self.test_user_id,
        )
        self.test_files.append(self.file3)

        # File 4: Large PDF
        file4 = SimpleUploadedFile(
            "manual.pdf", b"Large PDF content", content_type="application/pdf"
        )
        self.file4 = File.objects.create(
            file=file4,
            original_filename="user_manual.pdf",
            file_type="application/pdf",
            size=5242880,  # 5MB
            file_hash="hash4",
            user_id=self.test_user_id,
        )
        self.test_files.append(self.file4)

    def test_list_files_without_filters(self):
        """Test listing files without any filters."""
        response = self.client.get(self.list_url, HTTP_UserId=self.test_user_id)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 4)

        # Check that files are ordered by uploaded_at descending
        file_ids = [file["id"] for file in response.data["results"]]
        expected_order = [
            str(self.file4.id),
            str(self.file3.id),
            str(self.file2.id),
            str(self.file1.id),
        ]
        self.assertEqual(file_ids, expected_order)

    def test_search_by_filename(self):
        """Test searching files by filename."""
        # Search for "document"
        response = self.client.get(
            self.list_url, {"search": "document"}, HTTP_UserId=self.test_user_id
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            len(response.data["results"]), 1
        )  # Only important_document.pdf contains "document"

        filenames = [file["original_filename"] for file in response.data["results"]]
        self.assertIn("important_document.pdf", filenames)

        # Search for "pdf" (should find both PDF files)
        response = self.client.get(
            self.list_url, {"search": "pdf"}, HTTP_UserId=self.test_user_id
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            len(response.data["results"]), 2
        )  # Both PDF files contain "pdf"

        filenames = [file["original_filename"] for file in response.data["results"]]
        self.assertIn("important_document.pdf", filenames)
        self.assertIn("user_manual.pdf", filenames)

        # Search for "photo" (case-insensitive)
        response = self.client.get(
            self.list_url, {"search": "PHOTO"}, HTTP_UserId=self.test_user_id
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 1)
        self.assertEqual(
            response.data["results"][0]["original_filename"],
            "vacation_photo.jpg",
        )

    def test_filter_by_file_type(self):
        """Test filtering files by MIME type."""
        # Filter by PDF files
        response = self.client.get(
            self.list_url,
            {"file_type": "application/pdf"},
            HTTP_UserId=self.test_user_id,
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 2)

        file_types = [file["file_type"] for file in response.data["results"]]
        self.assertTrue(all(ft == "application/pdf" for ft in file_types))

        # Filter by image files
        response = self.client.get(
            self.list_url, {"file_type": "image/jpeg"}, HTTP_UserId=self.test_user_id
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 1)
        self.assertEqual(response.data["results"][0]["file_type"], "image/jpeg")

    def test_filter_by_size_range(self):
        """Test filtering files by size range."""
        # Filter by minimum size (1MB)
        response = self.client.get(
            self.list_url, {"min_size": 1048576}, HTTP_UserId=self.test_user_id
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 2)  # 2MB and 5MB files

        sizes = [file["size"] for file in response.data["results"]]
        self.assertTrue(all(size >= 1048576 for size in sizes))

        # Filter by maximum size (1MB)
        response = self.client.get(
            self.list_url, {"max_size": 1048576}, HTTP_UserId=self.test_user_id
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 2)  # 1KB and 512B files

        sizes = [file["size"] for file in response.data["results"]]
        self.assertTrue(all(size <= 1048576 for size in sizes))

        # Filter by size range (1MB to 3MB)
        response = self.client.get(
            self.list_url,
            {"min_size": 1048576, "max_size": 3145728},
            HTTP_UserId=self.test_user_id,
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 1)  # Only 2MB file
        self.assertEqual(response.data["results"][0]["size"], 2048576)

    def test_combined_filters(self):
        """Test combining multiple filters."""
        # Search for "document" AND filter by PDF type
        response = self.client.get(
            self.list_url,
            {"search": "document", "file_type": "application/pdf"},
            HTTP_UserId=self.test_user_id,
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 1)
        self.assertEqual(
            response.data["results"][0]["original_filename"], "important_document.pdf"
        )

        # Search for "pdf" AND filter by size range (1MB to 10MB)
        response = self.client.get(
            self.list_url,
            {"search": "pdf", "min_size": 1048576, "max_size": 10485760},
            HTTP_UserId=self.test_user_id,
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            len(response.data["results"]), 1
        )  # Only user_manual.pdf is both PDF and in size range
        self.assertEqual(
            response.data["results"][0]["original_filename"], "user_manual.pdf"
        )

        # Complex combination: search + type + size
        response = self.client.get(
            self.list_url,
            {"search": "manual", "file_type": "application/pdf", "min_size": 1048576},
            HTTP_UserId=self.test_user_id,
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 1)
        self.assertEqual(
            response.data["results"][0]["original_filename"], "user_manual.pdf"
        )

    def test_invalid_filter_parameters(self):
        """Test handling of invalid filter parameters."""
        # Invalid min_size
        response = self.client.get(
            self.list_url, {"min_size": "invalid"}, HTTP_UserId=self.test_user_id
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 4)  # Should return all files

        # Invalid max_size
        response = self.client.get(
            self.list_url, {"max_size": "not_a_number"}, HTTP_UserId=self.test_user_id
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 4)  # Should return all files

    def test_file_types_endpoint(self):
        """Test the file_types endpoint."""
        url = reverse("file-file-types")
        response = self.client.get(url, HTTP_UserId=self.test_user_id)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 3)  # 3 unique file types

        file_types = response.data
        self.assertIn("application/pdf", file_types)
        self.assertIn("image/jpeg", file_types)
        self.assertIn("text/plain", file_types)

    def test_search_suggestions_endpoint(self):
        """Test the search_suggestions endpoint."""
        url = reverse("file-search-suggestions")

        # Test with short query (should return empty)
        response = self.client.get(url, {"q": "a"}, HTTP_UserId=self.test_user_id)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 0)

        # Test with valid query
        response = self.client.get(
            url, {"q": "document"}, HTTP_UserId=self.test_user_id
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertIn("important_document.pdf", response.data)

        # Test with partial match
        response = self.client.get(url, {"q": "photo"}, HTTP_UserId=self.test_user_id)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertIn("vacation_photo.jpg", response.data)

        # Test with no query parameter
        response = self.client.get(url, HTTP_UserId=self.test_user_id)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 0)

    def test_empty_search_results(self):
        """Test search with no matching results."""
        # Search for non-existent file
        response = self.client.get(
            self.list_url, {"search": "nonexistent"}, HTTP_UserId=self.test_user_id
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 0)

        # Filter by non-existent file type
        response = self.client.get(
            self.list_url,
            {"file_type": "application/nonexistent"},
            HTTP_UserId=self.test_user_id,
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 0)

    def test_case_insensitive_search(self):
        """Test that search is case-insensitive."""
        # Search with uppercase
        response = self.client.get(
            self.list_url, {"search": "DOCUMENT"}, HTTP_UserId=self.test_user_id
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 1)

        # Search with mixed case
        response = self.client.get(
            self.list_url, {"search": "DoCuMeNt"}, HTTP_UserId=self.test_user_id
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 1)
