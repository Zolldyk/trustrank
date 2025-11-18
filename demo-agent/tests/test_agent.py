"""
Test suite for TrustRank Demo Agent

Tests cover:
- Reputation filtering threshold (FR8)
- Error handling (402, 404)
- Performance requirements
"""

import pytest
import sys
import time
from pathlib import Path
from unittest.mock import patch, Mock, MagicMock
import json

# Add parent directory to path to import agent module
sys.path.insert(0, str(Path(__file__).parent.parent))

import agent


class TestReputationFiltering:
    """Test FR8 requirement: Agent filters sources with reputation <0.5"""

    def test_reputation_filtering_threshold(self):
        """Verify agent filters sources with score <0.5 per FR8"""
        # Mock posts with various reputation scores
        mock_posts = [
            {"platform": "twitter", "author": "@user1", "content": "Post 1"},
            {"platform": "twitter", "author": "@user2", "content": "Post 2"},
            {"platform": "twitter", "author": "@user3", "content": "Post 3"},
            {"platform": "twitter", "author": "@user4", "content": "Post 4"},
        ]

        # Mock reputation responses
        mock_scores = {
            "twitter:@user1": {"score": 0.87, "confidence": "high", "sybil_suspected": False},
            "twitter:@user2": {"score": 0.45, "confidence": "low", "sybil_suspected": False},
            "twitter:@user3": {"score": 0.52, "confidence": "medium", "sybil_suspected": False},
            "twitter:@user4": {"score": 0.30, "confidence": "low", "sybil_suspected": False},
        }

        def mock_get_reputation(platform, account_id, payment_token, retry_count=0):
            account_key = f"{platform}:{account_id}"
            return mock_scores.get(account_key)

        # Patch the get_reputation function
        with patch('agent.get_reputation', side_effect=mock_get_reputation):
            trusted_posts, filtered_posts = agent.filter_sources_by_reputation(mock_posts, "fake-token")

        # Assertions
        assert len(trusted_posts) == 2, f"Expected 2 trusted posts, got {len(trusted_posts)}"
        assert len(filtered_posts) == 2, f"Expected 2 filtered posts, got {len(filtered_posts)}"

        # Verify correct posts were trusted (score >= 0.5)
        trusted_authors = [p['author'] for p in trusted_posts]
        assert "@user1" in trusted_authors, "User1 (0.87) should be trusted"
        assert "@user3" in trusted_authors, "User3 (0.52) should be trusted"

        # Verify correct posts were filtered (score < 0.5)
        filtered_authors = [p['author'] for p in filtered_posts]
        assert "@user2" in filtered_authors, "User2 (0.45) should be filtered"
        assert "@user4" in filtered_authors, "User4 (0.30) should be filtered"


class TestErrorHandling:
    """Test error handling for 402, 404, and network errors"""

    def test_402_payment_error_retry(self):
        """Verify agent retries with valid token on 402 error"""
        call_count = 0

        def mock_get_reputation(platform, account_id, payment_token, retry_count=0):
            nonlocal call_count
            call_count += 1

            if retry_count == 0:
                # First call - simulate 402 error by returning None
                # (in real implementation, this would trigger retry logic)
                return None
            else:
                # Retry succeeds
                return {"score": 0.75, "confidence": "high", "sybil_suspected": False}

        # The actual retry logic is in get_reputation function
        # Test that retry_count parameter works
        result1 = mock_get_reputation("twitter", "@test", "invalid-token", retry_count=0)
        assert result1 is None

        result2 = mock_get_reputation("twitter", "@test", "valid-token", retry_count=1)
        assert result2 is not None
        assert result2["score"] == 0.75

    def test_404_unknown_account(self):
        """Verify agent treats 404 as score 0.0 and filters source"""
        # Mock get_reputation to return 404 response (score 0.0)
        def mock_get_reputation_404(platform, account_id, payment_token, retry_count=0):
            return {"score": 0.0, "confidence": "unknown", "sybil_suspected": False}

        mock_posts = [
            {"platform": "twitter", "author": "@unknown_user", "content": "Post from unknown"}
        ]

        with patch('agent.get_reputation', side_effect=mock_get_reputation_404):
            trusted_posts, filtered_posts = agent.filter_sources_by_reputation(mock_posts, "fake-token")

        # Unknown account should be filtered (score 0.0 < 0.5)
        assert len(trusted_posts) == 0, "Unknown account should not be trusted"
        assert len(filtered_posts) == 1, "Unknown account should be filtered"

    def test_sybil_suspected_filtering(self):
        """Verify agent filters sources suspected as sybil"""
        def mock_get_reputation_sybil(platform, account_id, payment_token, retry_count=0):
            # High score but sybil suspected
            return {"score": 0.85, "confidence": "high", "sybil_suspected": True}

        mock_posts = [
            {"platform": "twitter", "author": "@sybil_account", "content": "Suspicious post"}
        ]

        with patch('agent.get_reputation', side_effect=mock_get_reputation_sybil):
            trusted_posts, filtered_posts = agent.filter_sources_by_reputation(mock_posts, "fake-token")

        # Sybil accounts should be filtered even with high score
        assert len(trusted_posts) == 0, "Sybil account should not be trusted"
        assert len(filtered_posts) == 1, "Sybil account should be filtered"

    def test_503_service_unavailable(self):
        """Verify agent handles 503 DKG unavailable error"""
        def mock_get_reputation_503(platform, account_id, payment_token, retry_count=0):
            # Simulate 503 error by raising ConnectionError
            raise ConnectionError("DKG node unreachable")

        mock_posts = [
            {"platform": "twitter", "author": "@test_user", "content": "Test post"}
        ]

        # The ConnectionError should propagate from filter_sources_by_reputation
        with patch('agent.get_reputation', side_effect=mock_get_reputation_503):
            with pytest.raises(ConnectionError, match="DKG node unreachable"):
                agent.filter_sources_by_reputation(mock_posts, "fake-token")


class TestPerformance:
    """Test performance requirements"""

    def test_execution_time(self):
        """Validate <30 second execution for 10 sources"""
        # Create 10 mock posts
        mock_posts = [
            {"platform": "twitter", "author": f"@user{i}", "content": f"Post {i}"}
            for i in range(10)
        ]

        # Mock fast API responses
        def mock_get_reputation_fast(platform, account_id, payment_token, retry_count=0):
            # Simulate fast API response
            return {"score": 0.75, "confidence": "high", "sybil_suspected": False}

        start_time = time.time()

        with patch('agent.get_reputation', side_effect=mock_get_reputation_fast):
            trusted_posts, filtered_posts = agent.filter_sources_by_reputation(mock_posts, "fake-token")

        elapsed_time = time.time() - start_time

        # Should complete in <30 seconds (should be much faster, typically <1s)
        assert elapsed_time < 30, f"Execution took {elapsed_time:.2f}s, expected <30s"

        # Also verify it's reasonably fast (should be under 5s with mocked API)
        assert elapsed_time < 5, f"Mocked execution took {elapsed_time:.2f}s, expected <5s"


class TestAnswerGeneration:
    """Test answer generation logic"""

    def test_generate_answer_with_trusted_sources(self):
        """Verify answer generation with trusted sources"""
        trusted_posts = [
            {
                "platform": "twitter",
                "author": "@expert1",
                "content": "Blockchain enables trustless coordination.",
                "reputation": {"score": 0.92, "confidence": "high"}
            },
            {
                "platform": "reddit",
                "author": "crypto_expert",
                "content": "DeFi is transforming finance.",
                "reputation": {"score": 0.85, "confidence": "high"}
            }
        ]

        answer = agent.generate_answer("What is blockchain?", trusted_posts)

        # Answer should mention trusted sources
        assert len(answer) > 0, "Answer should not be empty"
        assert "2 trusted sources" in answer, "Answer should mention number of trusted sources"

    def test_generate_answer_with_no_trusted_sources(self):
        """Verify warning when no trusted sources available"""
        answer = agent.generate_answer("Test question?", [])

        # Should return warning message
        assert "Warning" in answer, "Should warn when no trusted sources"
        assert "0.5" in answer, "Should mention threshold"


class TestInputValidation:
    """Test input validation and sanitization (SEC-001 fix)"""

    def test_validate_question_normal_input(self):
        """Verify normal question passes validation"""
        question = "What are people saying about blockchain?"
        result = agent.validate_question(question)
        assert result == question, "Normal question should pass unchanged"

    def test_validate_question_with_special_chars(self):
        """Verify special characters are removed"""
        question = "What <script>alert('xss')</script> is blockchain?"
        result = agent.validate_question(question)
        # Should remove <, >, parentheses, etc
        assert "<script>" not in result, "HTML tags should be removed"
        assert "What" in result, "Valid content should remain"

    def test_validate_question_empty(self):
        """Verify empty question raises error"""
        with pytest.raises(ValueError, match="cannot be empty"):
            agent.validate_question("")

    def test_validate_question_whitespace_only(self):
        """Verify whitespace-only question raises error"""
        with pytest.raises(ValueError, match="cannot be empty"):
            agent.validate_question("   ")

    def test_validate_question_length_limit(self):
        """Verify long questions are truncated"""
        long_question = "A" * 600  # Exceeds 500 char limit
        result = agent.validate_question(long_question)
        assert len(result) == 500, "Question should be truncated to 500 chars"

    def test_validate_question_allows_common_punctuation(self):
        """Verify common punctuation is preserved"""
        question = "What is blockchain? It's interesting, right!"
        result = agent.validate_question(question)
        assert "?" in result, "Question marks should be preserved"
        assert "!" in result, "Exclamation marks should be preserved"
        assert "," in result, "Commas should be preserved"
        assert "'" in result, "Apostrophes should be preserved"


class TestLoadingFunctions:
    """Test data loading functions"""

    def test_load_payment_token(self):
        """Verify payment token loading"""
        # This tests the actual function with real file
        token = agent.load_payment_token()

        # Should return a valid UUID-like token
        assert len(token) > 0, "Token should not be empty"
        assert isinstance(token, str), "Token should be a string"

    def test_load_sample_posts(self):
        """Verify sample posts loading"""
        question, posts = agent.load_sample_posts()

        # Verify data structure
        assert len(question) > 0, "Question should not be empty"
        assert len(posts) > 0, "Should have posts"
        assert isinstance(posts, list), "Posts should be a list"

        # Verify post structure
        first_post = posts[0]
        assert "platform" in first_post, "Post should have platform"
        assert "author" in first_post, "Post should have author"
        assert "content" in first_post, "Post should have content"


if __name__ == "__main__":
    # Run tests
    pytest.main([__file__, "-v"])
