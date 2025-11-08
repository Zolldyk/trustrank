"""
Unit tests for query_test_asset.py SPARQL query functionality

Tests cover:
- SPARQL query construction and syntax validation
- Account ID format validation
- Result parsing from SPARQL JSON responses
- Empty results handling (account not found)

Run tests with:
    pytest graph-analysis/tests/test_query.py -v
"""

import pytest
import sys
import os

# Add parent directory to path to import query_test_asset module
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from query_test_asset import (
    validate_account_id,
    build_sparql_query,
    parse_sparql_results
)


class TestAccountIdValidation:
    """Test account_id format validation"""

    def test_valid_twitter_account(self):
        """Test valid Twitter account ID format"""
        assert validate_account_id("twitter:@test_user") == True

    def test_valid_reddit_account(self):
        """Test valid Reddit account ID format"""
        assert validate_account_id("reddit:user123") == True

    def test_valid_tiktok_account(self):
        """Test valid TikTok account ID format"""
        assert validate_account_id("tiktok:@creator") == True

    def test_valid_youtube_account(self):
        """Test valid YouTube account ID format"""
        assert validate_account_id("youtube:@channel") == True

    def test_invalid_format_extra_colon(self):
        """Test invalid format with extra colon"""
        assert validate_account_id("invalid:format:extra") == False

    def test_invalid_format_sql_injection_attempt(self):
        """Test prevention of SQL injection-like patterns"""
        assert validate_account_id("twitter:@user; DROP TABLE--") == False

    def test_invalid_format_empty_string(self):
        """Test invalid empty string"""
        assert validate_account_id("") == False

    def test_invalid_platform(self):
        """Test invalid platform name"""
        assert validate_account_id("invalid_platform:@user") == False

    def test_valid_account_with_underscore(self):
        """Test valid account with underscore"""
        assert validate_account_id("twitter:@user_name") == True

    def test_valid_account_with_hyphen(self):
        """Test valid account with hyphen"""
        assert validate_account_id("twitter:@user-name") == True

    def test_valid_account_with_dot(self):
        """Test valid account with dot"""
        assert validate_account_id("twitter:@user.name") == True


class TestSparqlQueryConstruction:
    """Test SPARQL query construction and syntax"""

    def test_query_structure(self):
        """Validate SPARQL query has correct structure"""
        query = build_sparql_query("twitter:@test_user")

        # Verify query structure keywords
        assert "PREFIX schema:" in query
        assert "PREFIX prov:" in query
        assert "SELECT" in query
        assert "WHERE" in query
        assert "schema:account_id" in query
        assert "twitter:@test_user" in query

    def test_query_includes_all_required_fields(self):
        """Verify all required fields are in SELECT clause"""
        query = build_sparql_query("twitter:@test_user")

        # Verify all required fields are selected (AC 2)
        required_fields = [
            "?score",
            "?confidence",
            "?sybil",
            "?algorithm",
            "?timestamp",
            "?platform"
        ]
        for field in required_fields:
            assert field in query, f"Required field {field} missing from query"

    def test_query_account_id_parameterization(self):
        """Test that account_id is properly parameterized"""
        account_id = "reddit:user123"
        query = build_sparql_query(account_id)

        # Verify account_id is properly inserted
        assert account_id in query
        assert 'schema:account_id "reddit:user123"' in query

    def test_query_uses_schema_org_vocabulary(self):
        """Test that query uses Schema.org vocabulary"""
        query = build_sparql_query("twitter:@test_user")

        # Verify Schema.org prefix and usage
        assert "PREFIX schema: <https://schema.org/>" in query
        assert "schema:reputation_data" in query
        assert "schema:platform" in query
        assert "schema:score" in query

    def test_query_uses_prov_ontology(self):
        """Test that query includes PROV-O prefix"""
        query = build_sparql_query("twitter:@test_user")

        # Verify PROV-O prefix
        assert "PREFIX prov: <http://www.w3.org/ns/prov#>" in query


class TestParseSparqlResults:
    """Test SPARQL result parsing functionality"""

    def test_parse_valid_response(self):
        """Validate parsing of valid SPARQL JSON response"""
        # Mock SPARQL JSON response (successful query)
        mock_response = {
            "head": {
                "vars": ["score", "confidence", "sybil", "algorithm", "timestamp", "platform"]
            },
            "results": {
                "bindings": [
                    {
                        "score": {"type": "literal", "value": "0.75"},
                        "confidence": {"type": "literal", "value": "high"},
                        "sybil": {"type": "literal", "value": "false"},
                        "algorithm": {"type": "literal", "value": "test"},
                        "timestamp": {"type": "literal", "value": "2025-11-08T12:00:00Z"},
                        "platform": {"type": "literal", "value": "twitter"}
                    }
                ]
            }
        }

        result = parse_sparql_results(mock_response, "twitter:@test_user")

        # Verify result structure
        assert result is not None
        assert result["account_id"] == "twitter:@test_user"
        assert result["platform"] == "twitter"
        assert result["score"] == 0.75  # Should be parsed as float
        assert result["confidence"] == "high"
        assert result["sybil_suspected"] == False  # Should be parsed as bool
        assert result["algorithm_version"] == "test"
        assert result["calculated_at"] == "2025-11-08T12:00:00Z"

    def test_parse_score_as_float(self):
        """Verify score is parsed as float, not string"""
        mock_response = {
            "results": {
                "bindings": [
                    {
                        "score": {"type": "literal", "value": "0.85"},
                        "confidence": {"type": "literal", "value": "high"},
                        "sybil": {"type": "literal", "value": "false"},
                        "algorithm": {"type": "literal", "value": "test"},
                        "timestamp": {"type": "literal", "value": "2025-11-08T12:00:00Z"},
                        "platform": {"type": "literal", "value": "twitter"}
                    }
                ]
            }
        }

        result = parse_sparql_results(mock_response, "twitter:@test_user")

        # Verify score is float type
        assert isinstance(result["score"], float)
        assert result["score"] == 0.85

    def test_parse_sybil_suspected_as_bool_false(self):
        """Verify sybil_suspected is parsed as boolean (false)"""
        mock_response = {
            "results": {
                "bindings": [
                    {
                        "score": {"type": "literal", "value": "0.75"},
                        "confidence": {"type": "literal", "value": "high"},
                        "sybil": {"type": "literal", "value": "false"},
                        "algorithm": {"type": "literal", "value": "test"},
                        "timestamp": {"type": "literal", "value": "2025-11-08T12:00:00Z"},
                        "platform": {"type": "literal", "value": "twitter"}
                    }
                ]
            }
        }

        result = parse_sparql_results(mock_response, "twitter:@test_user")

        # Verify sybil_suspected is boolean type
        assert isinstance(result["sybil_suspected"], bool)
        assert result["sybil_suspected"] == False

    def test_parse_sybil_suspected_as_bool_true(self):
        """Verify sybil_suspected is parsed as boolean (true)"""
        mock_response = {
            "results": {
                "bindings": [
                    {
                        "score": {"type": "literal", "value": "0.15"},
                        "confidence": {"type": "literal", "value": "low"},
                        "sybil": {"type": "literal", "value": "true"},
                        "algorithm": {"type": "literal", "value": "test"},
                        "timestamp": {"type": "literal", "value": "2025-11-08T12:00:00Z"},
                        "platform": {"type": "literal", "value": "twitter"}
                    }
                ]
            }
        }

        result = parse_sparql_results(mock_response, "twitter:@test_user")

        # Verify sybil_suspected is boolean type
        assert isinstance(result["sybil_suspected"], bool)
        assert result["sybil_suspected"] == True


class TestEmptyResultsHandling:
    """Test handling of empty SPARQL results (account not found)"""

    def test_empty_results_returns_none(self):
        """Validate graceful handling of empty SPARQL results (AC 6)"""
        # Mock empty SPARQL response (account not found)
        empty_response = {
            "head": {
                "vars": ["score", "confidence", "sybil", "algorithm", "timestamp", "platform"]
            },
            "results": {
                "bindings": []
            }
        }

        result = parse_sparql_results(empty_response, "twitter:@unknown_user")

        # Should return None, not raise exception (AC 6)
        assert result is None

    def test_empty_results_no_exception(self):
        """Ensure no exceptions are raised for empty results"""
        empty_response = {
            "head": {
                "vars": ["score", "confidence", "sybil", "algorithm", "timestamp", "platform"]
            },
            "results": {
                "bindings": []
            }
        }

        # Should not raise any exception
        try:
            result = parse_sparql_results(empty_response, "twitter:@unknown_user")
            assert result is None
        except Exception as e:
            pytest.fail(f"parse_sparql_results raised exception for empty results: {e}")

    def test_missing_results_key(self):
        """Test handling of malformed response missing 'results' key"""
        malformed_response = {
            "head": {
                "vars": ["score", "confidence", "sybil", "algorithm", "timestamp", "platform"]
            }
            # Missing "results" key
        }

        result = parse_sparql_results(malformed_response, "twitter:@test_user")

        # Should return None for missing results
        assert result is None

    def test_missing_bindings_key(self):
        """Test handling of malformed response missing 'bindings' key"""
        malformed_response = {
            "head": {
                "vars": ["score", "confidence", "sybil", "algorithm", "timestamp", "platform"]
            },
            "results": {}
            # Missing "bindings" key
        }

        result = parse_sparql_results(malformed_response, "twitter:@test_user")

        # Should return None for missing bindings
        assert result is None


if __name__ == "__main__":
    # Run tests with verbose output
    pytest.main([__file__, "-v"])
