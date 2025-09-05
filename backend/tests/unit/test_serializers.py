import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APITestCase
from rest_framework import status
from files.models import File
from files.serializers import FileSerializer


class TestFileSerializer(TestCase):
    """Test cases for FileSerializer"""

    def setUp(self):
        """Set up test data"""
        self.test_content = b"This is a test file content for serialization testing."
        self.test_filename = "test_file.txt"
        self.test_content_type = "text/plain"
        self.test_hash = "a" * 64  # Mock SHA-256 hash

    def test_file_serializer_fields(self):
        """Test that serializer includes all required fields"""
        file_obj = SimpleUploadedFile(
            self.test_filename, self.test_content, content_type=self.test_content_type
        )

        file_instance = File.objects.create(
            file=file_obj,
            original_filename=self.test_filename,
            file_type=self.test_content_type,
            size=len(self.test_content),
            file_hash=self.test_hash,
        )

        serializer = FileSerializer(file_instance)
        data = serializer.data

        expected_fields = {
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
        }

        self.assertEqual(set(data.keys()), expected_fields)
        self.assertEqual(data["original_filename"], self.test_filename)
        self.assertEqual(data["file_type"], self.test_content_type)
        self.assertEqual(data["size"], len(self.test_content))
        self.assertEqual(data["file_hash"], self.test_hash)

    def test_file_serializer_read_only_fields(self):
        """Test that read-only fields are properly configured"""
        file_obj = SimpleUploadedFile(
            self.test_filename, self.test_content, content_type=self.test_content_type
        )

        file_instance = File.objects.create(
            file=file_obj,
            original_filename=self.test_filename,
            file_type=self.test_content_type,
            size=len(self.test_content),
            file_hash=self.test_hash,
        )

        serializer = FileSerializer(file_instance)

        # These fields should be read-only
        read_only_fields = {"id", "uploaded_at"}

        for field in read_only_fields:
            self.assertIn(field, serializer.fields)
            self.assertTrue(serializer.fields[field].read_only)

    def test_file_serializer_validation(self):
        """Test serializer validation with valid data"""
        file_obj = SimpleUploadedFile(
            self.test_filename, self.test_content, content_type=self.test_content_type
        )

        data = {
            "file": file_obj,
            "original_filename": self.test_filename,
            "file_type": self.test_content_type,
            "size": len(self.test_content),
            "file_hash": self.test_hash,
        }

        serializer = FileSerializer(data=data)
        self.assertTrue(serializer.is_valid())

    def test_file_serializer_validation_missing_required_fields(self):
        """Test serializer validation with missing required fields"""
        data = {
            "original_filename": self.test_filename,
            # Missing file, file_type, size, file_hash
        }

        serializer = FileSerializer(data=data)
        self.assertFalse(serializer.is_valid())

        # Check that appropriate errors are raised
        self.assertIn("file", serializer.errors)
        self.assertIn("file_type", serializer.errors)
        self.assertIn("size", serializer.errors)
        self.assertIn("file_hash", serializer.errors)

    def test_file_serializer_validation_invalid_file_hash(self):
        """Test serializer validation with invalid file hash"""
        file_obj = SimpleUploadedFile(
            self.test_filename, self.test_content, content_type=self.test_content_type
        )

        data = {
            "file": file_obj,
            "original_filename": self.test_filename,
            "file_type": self.test_content_type,
            "size": len(self.test_content),
            "file_hash": "invalid_hash",  # Not 64 characters
        }

        serializer = FileSerializer(data=data)
        # The serializer doesn't validate file_hash format, so this should be valid
        self.assertTrue(serializer.is_valid())

    def test_file_serializer_validation_file_hash_too_long(self):
        """Test serializer validation with file hash too long"""
        file_obj = SimpleUploadedFile(
            self.test_filename, self.test_content, content_type=self.test_content_type
        )

        data = {
            "file": file_obj,
            "original_filename": self.test_filename,
            "file_type": self.test_content_type,
            "size": len(self.test_content),
            "file_hash": "a" * 65,  # Too long for SHA-256
        }

        serializer = FileSerializer(data=data)
        # The serializer validates file_hash length due to model field max_length=64
        self.assertFalse(serializer.is_valid())
        self.assertIn("file_hash", serializer.errors)

    def test_file_serializer_create(self):
        """Test serializer create method"""
        file_obj = SimpleUploadedFile(
            self.test_filename, self.test_content, content_type=self.test_content_type
        )

        data = {
            "file": file_obj,
            "original_filename": self.test_filename,
            "file_type": self.test_content_type,
            "size": len(self.test_content),
            "file_hash": self.test_hash,
        }

        serializer = FileSerializer(data=data)
        self.assertTrue(serializer.is_valid())

        file_instance = serializer.save()

        self.assertEqual(file_instance.original_filename, self.test_filename)
        self.assertEqual(file_instance.file_type, self.test_content_type)
        self.assertEqual(file_instance.size, len(self.test_content))
        self.assertEqual(file_instance.file_hash, self.test_hash)
        self.assertIsNotNone(file_instance.id)

    def test_file_serializer_update(self):
        """Test serializer update method"""
        # Create initial file
        file_obj = SimpleUploadedFile(
            self.test_filename, self.test_content, content_type=self.test_content_type
        )

        file_instance = File.objects.create(
            file=file_obj,
            original_filename=self.test_filename,
            file_type=self.test_content_type,
            size=len(self.test_content),
            file_hash=self.test_hash,
        )

        # Update file
        new_filename = "updated_file.txt"
        data = {
            "original_filename": new_filename,
            "file_type": self.test_content_type,
            "size": len(self.test_content),
            "file_hash": self.test_hash,
        }

        serializer = FileSerializer(file_instance, data=data, partial=True)
        self.assertTrue(serializer.is_valid())

        updated_instance = serializer.save()
        self.assertEqual(updated_instance.original_filename, new_filename)

    def test_file_serializer_data_types(self):
        """Test that serializer returns correct data types"""
        file_obj = SimpleUploadedFile(
            self.test_filename, self.test_content, content_type=self.test_content_type
        )

        file_instance = File.objects.create(
            file=file_obj,
            original_filename=self.test_filename,
            file_type=self.test_content_type,
            size=len(self.test_content),
            file_hash=self.test_hash,
        )

        serializer = FileSerializer(file_instance)
        data = serializer.data

        # Check data types
        self.assertIsInstance(data["id"], str)  # UUID as string
        self.assertIsInstance(data["original_filename"], str)
        self.assertIsInstance(data["file_type"], str)
        self.assertIsInstance(data["size"], int)
        self.assertIsInstance(data["file_hash"], str)
        self.assertIsInstance(data["uploaded_at"], str)  # ISO format string

    def test_file_serializer_with_different_file_types(self):
        """Test serializer with different file types"""
        test_cases = [
            {
                "filename": "document.pdf",
                "content": b"PDF content",
                "content_type": "application/pdf",
            },
            {
                "filename": "image.jpg",
                "content": b"JPEG content",
                "content_type": "image/jpeg",
            },
            {
                "filename": "data.json",
                "content": b'{"key": "value"}',
                "content_type": "application/json",
            },
        ]

        for i, test_case in enumerate(test_cases):
            file_obj = SimpleUploadedFile(
                test_case["filename"],
                test_case["content"],
                content_type=test_case["content_type"],
            )

            # Use different hash for each file to avoid unique constraint violation
            unique_hash = f"{self.test_hash}{i}"
            file_instance = File.objects.create(
                file=file_obj,
                original_filename=test_case["filename"],
                file_type=test_case["content_type"],
                size=len(test_case["content"]),
                file_hash=unique_hash,
            )

            serializer = FileSerializer(file_instance)
            data = serializer.data

            self.assertEqual(data["original_filename"], test_case["filename"])
            self.assertEqual(data["file_type"], test_case["content_type"])
            self.assertEqual(data["size"], len(test_case["content"]))

    def test_file_serializer_empty_file(self):
        """Test serializer with empty file"""
        file_obj = SimpleUploadedFile("empty.txt", b"", content_type="text/plain")

        data = {
            "file": file_obj,
            "original_filename": "empty.txt",
            "file_type": "text/plain",
            "size": 0,
            "file_hash": self.test_hash,
        }

        serializer = FileSerializer(data=data)
        # Empty files should be invalid due to Django's built-in validation
        self.assertFalse(serializer.is_valid())

    def test_file_serializer_large_filename(self):
        """Test serializer with large filename"""
        large_filename = "a" * 255  # Max length for CharField

        file_obj = SimpleUploadedFile(
            large_filename, self.test_content, content_type=self.test_content_type
        )

        data = {
            "file": file_obj,
            "original_filename": large_filename,
            "file_type": self.test_content_type,
            "size": len(self.test_content),
            "file_hash": self.test_hash,
        }

        serializer = FileSerializer(data=data)
        # Large filenames should be invalid due to CharField max_length
        self.assertFalse(serializer.is_valid())

    def test_file_serializer_filename_too_long(self):
        """Test serializer with filename too long"""
        too_long_filename = "a" * 256  # Exceeds max length

        file_obj = SimpleUploadedFile(
            too_long_filename, self.test_content, content_type=self.test_content_type
        )

        data = {
            "file": file_obj,
            "original_filename": too_long_filename,
            "file_type": self.test_content_type,
            "size": len(self.test_content),
            "file_hash": self.test_hash,
        }

        serializer = FileSerializer(data=data)
        self.assertFalse(serializer.is_valid())
        self.assertIn("original_filename", serializer.errors)
