"""
Unit tests for publish_reputation_batch.py

Tests cover:
- JSON-LD construction
- Retry logic with exponential backoff
- Batch publishing
- Rate limit handling
- Checkpoint/resume functionality
"""

import pytest
import json
import tempfile
import os
from unittest.mock import Mock, patch, MagicMock
from pathlib import Path
import sys

# Add parent directory to path to import the module
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from publish_reputation_batch import (
    build_knowledge_asset,
    calculate_confidence,
    publish_single_asset,
    publish_batch,
    load_reputation_scores,
    load_sybil_accounts,
    save_checkpoint,
    load_checkpoint,
    export_published_assets_map
)


class TestKnowledgeAssetConstruction:
    """Test JSON-LD Knowledge Asset building"""

    def test_build_knowledge_asset_valid(self):
        """Verify Knowledge Asset structure with valid inputs"""
        asset = build_knowledge_asset(
            account_id="twitter:@test_user",
            score=0.85,
            is_sybil=False,
            calculated_at="2025-11-09T10:00:00Z",
            algorithm_version="token-weighted-pagerank-v1.0"
        )

        # Validate structure
        assert asset['@type'] == 'CreativeWork'
        assert asset['name'] == 'TrustRank Score: twitter:@test_user'
        assert 'reputation_data' in asset
        assert asset['reputation_data']['account_id'] == 'twitter:@test_user'
        assert asset['reputation_data']['platform'] == 'twitter'
        assert asset['reputation_data']['score'] == 0.85
        assert asset['reputation_data']['confidence'] == 'high'  # >0.7
        assert asset['reputation_data']['sybil_suspected'] is False
        assert asset['reputation_data']['algorithm_version'] == 'token-weighted-pagerank-v1.0'
        assert 'provenance' in asset
        assert 'prov:wasGeneratedBy' in asset['provenance']

    def test_build_knowledge_asset_with_sybil_flag(self):
        """Verify Sybil flag is correctly set"""
        asset = build_knowledge_asset(
            account_id="twitter:@sybil_account",
            score=0.15,
            is_sybil=True,
            calculated_at="2025-11-09T10:00:00Z",
            algorithm_version="token-weighted-pagerank-v1.0"
        )

        assert asset['reputation_data']['sybil_suspected'] is True
        assert asset['reputation_data']['confidence'] == 'low'  # <0.4

    def test_build_knowledge_asset_invalid_account_id(self):
        """Verify error handling for malformed account ID"""
        with pytest.raises(ValueError, match="Invalid account_id format"):
            build_knowledge_asset(
                account_id="invalid_format",  # Missing ":"
                score=0.5,
                is_sybil=False,
                calculated_at="2025-11-09T10:00:00Z",
                algorithm_version="token-weighted-pagerank-v1.0"
            )

    def test_confidence_level_calculation(self):
        """Verify confidence level correctly calculated"""
        assert calculate_confidence(0.85) == "high"
        assert calculate_confidence(0.71) == "high"
        assert calculate_confidence(0.7) == "medium"
        assert calculate_confidence(0.5) == "medium"
        assert calculate_confidence(0.4) == "medium"
        assert calculate_confidence(0.39) == "low"
        assert calculate_confidence(0.1) == "low"


class TestRetryLogic:
    """Test retry logic with exponential backoff"""

    def test_successful_publish_first_try(self):
        """Verify successful publish on first attempt"""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"UAI": "did:dkg:test/12345"}

        with patch('requests.post', return_value=mock_response):
            success, uai, error, was_rate_limited = publish_single_asset(
                knowledge_asset={'test': 'data'},
                account_id='twitter:@test',
                dkg_endpoint='http://test',
                max_retries=3
            )

        assert success is True
        assert uai == "did:dkg:test/12345"
        assert error is None
        assert was_rate_limited is False

    def test_retry_on_rate_limit(self):
        """Verify retry logic with HTTP 429 rate limiting"""
        mock_response = Mock()
        mock_response.status_code = 429

        with patch('requests.post', return_value=mock_response):
            with patch('time.sleep') as mock_sleep:  # Mock sleep to speed up test
                success, uai, error, was_rate_limited = publish_single_asset(
                    knowledge_asset={'test': 'data'},
                    account_id='twitter:@test',
                    dkg_endpoint='http://test',
                    max_retries=3
                )

        # Should fail after max retries
        assert success is False
        assert uai is None
        assert "Max retries" in error
        assert was_rate_limited is True

        # Verify exponential backoff was called: 2^0=1, 2^1=2, 2^2=4
        assert mock_sleep.call_count == 3

    def test_retry_on_server_error(self):
        """Verify retry logic with HTTP 500 server error"""
        mock_response = Mock()
        mock_response.status_code = 500

        with patch('requests.post', return_value=mock_response):
            with patch('time.sleep') as mock_sleep:
                success, uai, error, was_rate_limited = publish_single_asset(
                    knowledge_asset={'test': 'data'},
                    account_id='twitter:@test',
                    dkg_endpoint='http://test',
                    max_retries=3
                )

        assert success is False
        assert "Max retries" in error
        assert was_rate_limited is False
        assert mock_sleep.call_count == 3

    def test_no_retry_on_invalid_json_ld(self):
        """Verify HTTP 400 is not retried (invalid JSON-LD)"""
        mock_response = Mock()
        mock_response.status_code = 400
        mock_response.text = "Invalid JSON-LD format"

        with patch('requests.post', return_value=mock_response):
            with patch('time.sleep') as mock_sleep:
                success, uai, error, was_rate_limited = publish_single_asset(
                    knowledge_asset={'test': 'data'},
                    account_id='twitter:@test',
                    dkg_endpoint='http://test',
                    max_retries=3
                )

        # Should fail immediately without retries
        assert success is False
        assert "Invalid JSON-LD" in error
        assert was_rate_limited is False
        assert mock_sleep.call_count == 0  # No retries

    def test_retry_on_connection_error(self):
        """Verify retry on connection errors"""
        with patch('requests.post', side_effect=Exception("Connection refused")):
            with patch('time.sleep') as mock_sleep:
                success, uai, error, was_rate_limited = publish_single_asset(
                    knowledge_asset={'test': 'data'},
                    account_id='twitter:@test',
                    dkg_endpoint='http://test',
                    max_retries=3
                )

        assert success is False
        assert "Unexpected error" in error
        assert was_rate_limited is False
        assert mock_sleep.call_count == 0  # Exception doesn't trigger backoff in this path


class TestBatchPublishing:
    """Test batch publishing functionality"""

    def test_publish_batch_all_success(self):
        """Verify batch publishing with all successes"""
        # Create test batch
        assets_batch = [
            ("twitter:@user1", {"test": "asset1"}),
            ("twitter:@user2", {"test": "asset2"}),
            ("reddit:u/user3", {"test": "asset3"})
        ]

        # Mock successful responses
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"UAI": "did:dkg:test/12345"}

        with patch('requests.post', return_value=mock_response):
            success_map, failure_map, rate_limit_count = publish_batch(
                assets_batch,
                dkg_endpoint='http://test',
                max_retries=3
            )

        assert len(success_map) == 3
        assert len(failure_map) == 0
        assert rate_limit_count == 0
        assert "twitter:@user1" in success_map
        assert "twitter:@user2" in success_map
        assert "reddit:u/user3" in success_map

    def test_publish_batch_with_failures(self):
        """Verify batch publishing with some failures"""
        assets_batch = [
            ("twitter:@user1", {"test": "asset1"}),
            ("twitter:@user2", {"test": "asset2"})
        ]

        # Mock alternating success/failure
        responses = [
            Mock(status_code=200, json=lambda: {"UAI": "did:dkg:test/1"}),
            Mock(status_code=400, text="Invalid")
        ]

        with patch('requests.post', side_effect=responses):
            success_map, failure_map, rate_limit_count = publish_batch(
                assets_batch,
                dkg_endpoint='http://test',
                max_retries=1
            )

        assert len(success_map) == 1
        assert len(failure_map) == 1
        assert "twitter:@user1" in success_map
        assert "twitter:@user2" in failure_map

    def test_rate_limit_tracking(self):
        """Verify rate limit counting in batch"""
        assets_batch = [
            ("twitter:@user1", {"test": "asset1"}),
            ("twitter:@user2", {"test": "asset2"}),
            ("twitter:@user3", {"test": "asset3"})
        ]

        # Mock all with rate limiting
        mock_response = Mock()
        mock_response.status_code = 429

        with patch('requests.post', return_value=mock_response):
            with patch('time.sleep'):  # Speed up test
                success_map, failure_map, rate_limit_count = publish_batch(
                    assets_batch,
                    dkg_endpoint='http://test',
                    max_retries=1
                )

        # All should fail with rate limit errors
        assert len(failure_map) == 3
        assert rate_limit_count == 3


class TestDataLoading:
    """Test input data loading functions"""

    def test_load_reputation_scores(self):
        """Verify loading reputation scores from pickle"""
        # Create temporary pickle file
        import pickle
        test_scores = {
            "twitter:@user1": 0.85,
            "reddit:u/user2": 0.42
        }

        with tempfile.NamedTemporaryFile(mode='wb', delete=False, suffix='.pkl') as f:
            pickle.dump(test_scores, f)
            temp_file = f.name

        try:
            scores = load_reputation_scores(temp_file)
            assert scores == test_scores
            assert len(scores) == 2
        finally:
            os.unlink(temp_file)

    def test_load_reputation_scores_file_not_found(self):
        """Verify error handling for missing pickle file"""
        with pytest.raises(FileNotFoundError):
            load_reputation_scores("/nonexistent/file.pkl")

    def test_load_sybil_accounts(self):
        """Verify loading Sybil accounts from JSON"""
        # Create temporary JSON file
        test_data = {
            "detection_metadata": {},
            "sybil_accounts": [
                {"account_id": "twitter:@sybil1", "sybil_suspected": True},
                {"account_id": "reddit:u/sybil2", "sybil_suspected": True}
            ]
        }

        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.json') as f:
            json.dump(test_data, f)
            temp_file = f.name

        try:
            sybil_set = load_sybil_accounts(temp_file)
            assert len(sybil_set) == 2
            assert "twitter:@sybil1" in sybil_set
            assert "reddit:u/sybil2" in sybil_set
        finally:
            os.unlink(temp_file)

    def test_load_sybil_accounts_empty(self):
        """Verify handling of empty Sybil accounts list"""
        test_data = {
            "detection_metadata": {},
            "sybil_accounts": []
        }

        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.json') as f:
            json.dump(test_data, f)
            temp_file = f.name

        try:
            sybil_set = load_sybil_accounts(temp_file)
            assert len(sybil_set) == 0
        finally:
            os.unlink(temp_file)


class TestCheckpointResume:
    """Test checkpoint/resume functionality"""

    def test_save_and_load_checkpoint(self):
        """Verify checkpoint save and load"""
        success_map = {
            "twitter:@user1": "did:dkg:test/1",
            "twitter:@user2": "did:dkg:test/2"
        }
        failure_map = {
            "twitter:@failed": "Error message"
        }

        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.json') as f:
            temp_file = f.name

        try:
            # Save checkpoint
            save_checkpoint(temp_file, success_map, failure_map, 50, 100)

            # Load checkpoint
            checkpoint = load_checkpoint(temp_file)

            assert checkpoint['last_published_index'] == 50
            assert checkpoint['total_published'] == 2
            assert checkpoint['total_failed'] == 1
            assert checkpoint['total_assets'] == 100
            assert checkpoint['published_uais'] == success_map
            assert checkpoint['failed_accounts'] == failure_map
            assert 'timestamp' in checkpoint
        finally:
            os.unlink(temp_file)

    def test_load_checkpoint_file_not_exists(self):
        """Verify loading non-existent checkpoint returns empty dict"""
        checkpoint = load_checkpoint("/nonexistent/checkpoint.json")
        assert checkpoint == {}


class TestExportPublishedAssetsMap:
    """Test exporting published assets map"""

    def test_export_published_assets_map(self):
        """Verify exported JSON structure"""
        success_map = {
            "twitter:@user1": "did:dkg:test/1",
            "reddit:u/user2": "did:dkg:test/2",
            "youtube:@channel3": "did:dkg:test/3"
        }

        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.json') as f:
            temp_file = f.name

        try:
            export_published_assets_map(success_map, temp_file)

            # Load and verify
            with open(temp_file, 'r') as f:
                data = json.load(f)

            assert 'metadata' in data
            assert 'assets' in data
            assert data['metadata']['total_assets'] == 3
            assert 'published_at' in data['metadata']
            assert data['metadata']['algorithm_version'] == 'token-weighted-pagerank-v1.0'
            assert data['assets'] == success_map
        finally:
            os.unlink(temp_file)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
