"""
Unit tests for Knowledge Asset publishing functionality.

Tests cover:
- JSON-LD structure validation
- Knowledge Asset field validation
- Provenance metadata validation
- Mock mode file creation
"""

import pytest
import json
import os
import sys
from datetime import datetime

# Add parent directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from publish_test_asset import (
    build_knowledge_asset,
    validate_json_ld,
    save_to_mock_file
)

try:
    from pyld import jsonld
except ImportError:
    pytest.skip("PyLD not installed", allow_module_level=True)


class TestKnowledgeAssetStructure:
    """Test suite for Knowledge Asset JSON-LD structure"""

    def test_knowledge_asset_has_required_top_level_fields(self):
        """Validate Knowledge Asset has all required top-level JSON-LD fields"""

        # Build test asset
        asset = build_knowledge_asset(
            account_id="twitter:@test_user",
            platform="twitter",
            score=0.75
        )

        # Validate top-level fields
        assert "@context" in asset, "Must have @context"
        assert "@type" in asset, "Must have @type"
        assert asset["@type"] == "CreativeWork", "Type must be CreativeWork"
        assert "name" in asset, "Must have name"
        assert "description" in asset, "Must have description"
        assert "reputation_data" in asset, "Must have reputation_data"
        assert "provenance" in asset, "Must have provenance"

    def test_knowledge_asset_context_structure(self):
        """Validate @context has correct vocabulary definitions"""

        asset = build_knowledge_asset(
            account_id="twitter:@test_user",
            platform="twitter",
            score=0.75
        )

        context = asset["@context"]
        assert "@vocab" in context, "@context must have @vocab"
        assert context["@vocab"] == "https://schema.org/", "Must use Schema.org vocabulary"
        assert "prov" in context, "@context must have prov namespace"
        assert context["prov"] == "http://www.w3.org/ns/prov#", "Must use W3C PROV-O namespace"

    def test_reputation_data_has_all_required_fields(self):
        """Validate reputation_data object has all required fields"""

        asset = build_knowledge_asset(
            account_id="twitter:@test_user",
            platform="twitter",
            score=0.75
        )

        rep = asset["reputation_data"]

        # Validate all required fields are present
        assert "account_id" in rep, "Must have account_id"
        assert "platform" in rep, "Must have platform"
        assert "score" in rep, "Must have score"
        assert "confidence" in rep, "Must have confidence"
        assert "sybil_suspected" in rep, "Must have sybil_suspected"
        assert "algorithm_version" in rep, "Must have algorithm_version"
        assert "calculated_at" in rep, "Must have calculated_at"
        assert "source_dataset" in rep, "Must have source_dataset"

    def test_reputation_data_values(self):
        """Validate reputation_data field values are correct"""

        asset = build_knowledge_asset(
            account_id="twitter:@test_user",
            platform="twitter",
            score=0.75
        )

        rep = asset["reputation_data"]

        # Validate field values
        assert rep["account_id"] == "twitter:@test_user", "account_id must match input"
        assert rep["platform"] == "twitter", "platform must match input"
        assert rep["score"] == 0.75, "score must match input"
        assert rep["confidence"] == "high", "confidence should be 'high' for score 0.75"
        assert rep["sybil_suspected"] is False, "sybil_suspected must be False for test data"
        assert rep["algorithm_version"] == "test", "algorithm_version must be 'test'"
        assert rep["source_dataset"] == "guardian-social-graph-2025", "source_dataset must match expected value"

    def test_confidence_levels(self):
        """Validate confidence level calculation for different scores"""

        # Test high confidence (>0.7)
        asset_high = build_knowledge_asset("twitter:@user1", "twitter", 0.85)
        assert asset_high["reputation_data"]["confidence"] == "high"

        # Test medium confidence (0.4-0.7)
        asset_medium = build_knowledge_asset("twitter:@user2", "twitter", 0.55)
        assert asset_medium["reputation_data"]["confidence"] == "medium"

        # Test low confidence (<0.4)
        asset_low = build_knowledge_asset("twitter:@user3", "twitter", 0.25)
        assert asset_low["reputation_data"]["confidence"] == "low"

    def test_provenance_fields(self):
        """Validate provenance object has all required PROV-O fields"""

        asset = build_knowledge_asset(
            account_id="twitter:@test_user",
            platform="twitter",
            score=0.75
        )

        prov = asset["provenance"]

        # Validate PROV-O fields
        assert "prov:wasGeneratedBy" in prov, "Must have prov:wasGeneratedBy"
        assert "prov:wasDerivedFrom" in prov, "Must have prov:wasDerivedFrom"
        assert "prov:generatedAtTime" in prov, "Must have prov:generatedAtTime"

        # Validate values
        assert prov["prov:wasGeneratedBy"] == "TrustRank PageRank Engine (Test Mode)"
        assert prov["prov:wasDerivedFrom"] == "Guardian Social Graph Dataset"
        assert prov["prov:generatedAtTime"].endswith("Z"), "Timestamp must be in UTC (end with Z)"

    def test_timestamp_format(self):
        """Validate timestamps are in ISO 8601 format"""

        asset = build_knowledge_asset(
            account_id="twitter:@test_user",
            platform="twitter",
            score=0.75
        )

        # Check calculated_at timestamp
        calculated_at = asset["reputation_data"]["calculated_at"]
        assert calculated_at.endswith("Z"), "calculated_at must end with 'Z' (UTC)"

        # Validate it's a valid ISO 8601 timestamp by parsing it
        try:
            datetime.fromisoformat(calculated_at.replace('Z', '+00:00'))
        except ValueError:
            pytest.fail("calculated_at is not a valid ISO 8601 timestamp")

        # Check provenance timestamp
        generated_at = asset["provenance"]["prov:generatedAtTime"]
        assert generated_at.endswith("Z"), "generatedAtTime must end with 'Z' (UTC)"

        try:
            datetime.fromisoformat(generated_at.replace('Z', '+00:00'))
        except ValueError:
            pytest.fail("generatedAtTime is not a valid ISO 8601 timestamp")

    def test_name_format(self):
        """Validate name field follows expected format"""

        asset = build_knowledge_asset(
            account_id="twitter:@test_user",
            platform="twitter",
            score=0.75
        )

        assert asset["name"] == "TrustRank Score: twitter:@test_user"
        assert "TrustRank Score:" in asset["name"]


class TestJSONLDValidation:
    """Test suite for JSON-LD validation"""

    def test_json_ld_validation_passes(self):
        """Validate that constructed Knowledge Asset passes JSON-LD expansion"""

        asset = build_knowledge_asset(
            account_id="twitter:@test_user",
            platform="twitter",
            score=0.75
        )

        # This should not raise an exception
        try:
            result = validate_json_ld(asset)
            assert result is True
        except Exception as e:
            pytest.fail(f"JSON-LD validation failed: {e}")

    def test_json_ld_expands_without_errors(self):
        """Validate JSON-LD expansion produces non-empty result"""

        asset = build_knowledge_asset(
            account_id="twitter:@test_user",
            platform="twitter",
            score=0.75
        )

        try:
            expanded = jsonld.expand(asset)
            assert len(expanded) > 0, "Expanded JSON-LD should not be empty"
            assert isinstance(expanded, list), "Expanded JSON-LD should be a list"
        except Exception as e:
            pytest.fail(f"JSON-LD expansion failed: {e}")


class TestMockMode:
    """Test suite for mock mode file creation"""

    def test_mock_mode_file_creation(self):
        """Validate mock mode creates file with valid JSON"""

        mock_dir = "/Users/pc/dkg/mock-data/mock-knowledge-assets"
        test_file = f"{mock_dir}/twitter_@test_user.json"

        # Clean up test file if it exists
        if os.path.exists(test_file):
            os.remove(test_file)

        # Build asset and save to mock file
        asset = build_knowledge_asset("twitter:@test_user", "twitter", 0.75)
        filepath = save_to_mock_file(asset, "twitter:@test_user")

        # Verify file was created
        assert os.path.exists(test_file), "Mock file should be created"
        assert filepath == test_file, "Returned filepath should match expected path"

        # Verify file contains valid JSON
        with open(test_file, 'r') as f:
            loaded = json.load(f)
            assert loaded["reputation_data"]["account_id"] == "twitter:@test_user"
            assert loaded["@type"] == "CreativeWork"

        # Clean up
        os.remove(test_file)

    def test_mock_mode_creates_directory(self):
        """Validate mock mode creates directory if it doesn't exist"""

        mock_dir = "/Users/pc/dkg/mock-data/mock-knowledge-assets"

        # Directory should exist after save_to_mock_file call
        asset = build_knowledge_asset("twitter:@test_user2", "twitter", 0.65)
        filepath = save_to_mock_file(asset, "twitter:@test_user2")

        assert os.path.exists(mock_dir), "Mock directory should be created"
        assert os.path.isdir(mock_dir), "Mock path should be a directory"

        # Clean up
        if os.path.exists(filepath):
            os.remove(filepath)

    def test_mock_mode_filename_format(self):
        """Validate mock mode generates correct filename format"""

        # Test filename with colon replacement
        asset = build_knowledge_asset("twitter:@special_user", "twitter", 0.80)
        filepath = save_to_mock_file(asset, "twitter:@special_user")

        expected_filename = "twitter_@special_user.json"
        assert filepath.endswith(expected_filename), f"Filename should be {expected_filename}"

        # Verify file exists
        assert os.path.exists(filepath), "File should be created with correct name"

        # Clean up
        os.remove(filepath)

    def test_mock_mode_json_pretty_printing(self):
        """Validate mock mode writes JSON with pretty-printing"""

        mock_dir = "/Users/pc/dkg/mock-data/mock-knowledge-assets"
        test_file = f"{mock_dir}/twitter_@format_test.json"

        # Clean up test file if it exists
        if os.path.exists(test_file):
            os.remove(test_file)

        asset = build_knowledge_asset("twitter:@format_test", "twitter", 0.75)
        save_to_mock_file(asset, "twitter:@format_test")

        # Read file and check formatting
        with open(test_file, 'r') as f:
            content = f.read()
            # Check for indentation (pretty-printing)
            assert "  " in content, "JSON should be indented (pretty-printed)"
            assert "\n" in content, "JSON should have newlines"

        # Clean up
        os.remove(test_file)


class TestAccountIDFormat:
    """Test suite for account ID format consistency"""

    def test_account_id_format_consistency(self):
        """Validate account_id uses platform:username format"""

        test_cases = [
            ("twitter:@test_user", "twitter"),
            ("reddit:user123", "reddit"),
            ("tiktok:@creator", "tiktok"),
            ("youtube:@channel", "youtube")
        ]

        for account_id, platform in test_cases:
            asset = build_knowledge_asset(account_id, platform, 0.75)
            assert asset["reputation_data"]["account_id"] == account_id
            assert ":" in account_id, "account_id must contain colon separator"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
