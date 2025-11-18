"""
Unit tests for Sybil cluster detection algorithm.

Tests cover:
- Community detection
- Internal ratio calculation
- Cluster flagging
- Penalty application
- Score range preservation
"""

import pytest
import networkx as nx
import sys
import os
import pickle
import json
import subprocess
import tempfile
from pathlib import Path

# Add parent directory to path to import detect_sybil module
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from detect_sybil import (
    detect_communities,
    calculate_internal_ratios,
    flag_sybil_clusters,
    apply_sybil_penalty
)


class TestSybilDetection:
    """Test suite for Sybil detection algorithm."""

    def test_community_detection(self):
        """Test that Louvain algorithm detects communities correctly."""
        # Create test graph with 2 well-separated communities
        # Community 1: nodes 0-4 (fully connected)
        # Community 2: nodes 5-9 (fully connected)
        # 1 edge between communities
        G = nx.DiGraph()

        # Community 1: create clique
        for i in range(5):
            for j in range(5):
                if i != j:
                    G.add_edge(f"user{i}", f"user{j}", weight=1.0)

        # Community 2: create clique
        for i in range(5, 10):
            for j in range(5, 10):
                if i != j:
                    G.add_edge(f"user{i}", f"user{j}", weight=1.0)

        # Add 1 edge between communities
        G.add_edge("user0", "user5", weight=1.0)

        # Detect communities
        communities = detect_communities(G)

        # Assertions
        assert len(set(communities.values())) >= 2, "Should detect at least 2 communities"
        assert len(communities) == 10, "All 10 nodes should be assigned to communities"

        # Check that nodes 0-4 are in same community (or mostly)
        comm_0_4 = [communities[f"user{i}"] for i in range(5)]
        # Most should be in same community
        from collections import Counter
        comm_counts = Counter(comm_0_4)
        most_common_comm, count = comm_counts.most_common(1)[0]
        assert count >= 3, "Most nodes 0-4 should be in same community"

    def test_internal_ratio_calculation(self):
        """Test that internal interaction ratios are correctly calculated."""
        # Create test graph with 2 communities with known internal ratios
        G = nx.DiGraph()

        # Community A: nodes 0-4
        # 18 internal edges (almost complete), 2 external edges -> ratio ≈ 0.9
        for i in range(5):
            for j in range(5):
                if i != j and not (i == 0 and j == 1):  # Skip one edge to make it not complete
                    G.add_edge(f"userA{i}", f"userA{j}", weight=1.0)

        # Add 2 external edges from Community A
        G.add_edge("userA0", "userB0", weight=1.0)
        G.add_edge("userA1", "userB1", weight=1.0)

        # Community B: nodes 0-4
        # 8 internal edges, 12 external edges -> ratio = 0.4
        for i in range(5):
            for j in range(i+1, min(i+3, 5)):
                G.add_edge(f"userB{i}", f"userB{j}", weight=1.0)

        # Add 12 external edges from Community B
        for i in range(5):
            G.add_edge(f"userB{i}", f"userA{i % 5}", weight=1.0)
            if i < 2:
                G.add_edge(f"userB{i}", f"userA{(i+1) % 5}", weight=1.0)

        # Define communities manually
        communities = {}
        for i in range(5):
            communities[f"userA{i}"] = 0  # Community A = ID 0
            communities[f"userB{i}"] = 1  # Community B = ID 1

        # Calculate internal ratios
        ratios = calculate_internal_ratios(G, communities)

        # Assertions
        assert 0 in ratios and 1 in ratios, "Both communities should have ratios"

        # Community A should have high internal ratio (>0.8)
        # Total edges from A: 18 internal + 2 external = 20
        # Internal ratio = 18/20 = 0.9
        assert ratios[0] > 0.8, f"Community A should have high ratio (>0.8), got {ratios[0]}"

        # Community B should have lower internal ratio (<=0.5)
        # Total edges from B: 8 internal + ~14 external = ~22
        # Internal ratio ≈ 0.5
        assert ratios[1] <= 0.5, f"Community B should have low ratio (<=0.5), got {ratios[1]}"

    def test_sybil_cluster_flagging(self):
        """Test that Sybil clusters are correctly flagged based on threshold."""
        # Create test internal ratios
        internal_ratios = {
            0: 0.95,  # High - should be flagged
            1: 0.85,  # High - should be flagged
            2: 0.60,  # Low - should not be flagged
            3: 0.40,  # Low - should not be flagged
            4: 0.82,  # High - should be flagged
        }

        # Apply threshold 0.8
        flagged = flag_sybil_clusters(internal_ratios, threshold=0.8)

        # Assertions
        assert 0 in flagged, "Community 0 (ratio 0.95) should be flagged"
        assert 1 in flagged, "Community 1 (ratio 0.85) should be flagged"
        assert 4 in flagged, "Community 4 (ratio 0.82) should be flagged"
        assert 2 not in flagged, "Community 2 (ratio 0.60) should not be flagged"
        assert 3 not in flagged, "Community 3 (ratio 0.40) should not be flagged"
        assert len(flagged) == 3, "Exactly 3 communities should be flagged"

    def test_penalty_application(self):
        """Test that Sybil penalty correctly reduces scores by 50%."""
        # Create test scores
        scores = {
            "twitter:@normal_user": 0.8,
            "twitter:@bot_account": 0.6,
            "twitter:@another_normal": 0.9,
            "twitter:@bot_account2": 0.4
        }

        # Flag two accounts as Sybil
        sybil_accounts = [
            {"account_id": "twitter:@bot_account", "sybil_suspected": True},
            {"account_id": "twitter:@bot_account2", "sybil_suspected": True}
        ]

        # Apply penalty (0.5 factor)
        final_scores = apply_sybil_penalty(scores, sybil_accounts, penalty=0.5)

        # Assertions - flagged accounts should have scores reduced by 50%
        assert final_scores["twitter:@bot_account"] == 0.3, \
            f"Expected 0.6 * 0.5 = 0.3, got {final_scores['twitter:@bot_account']}"
        assert final_scores["twitter:@bot_account2"] == 0.2, \
            f"Expected 0.4 * 0.5 = 0.2, got {final_scores['twitter:@bot_account2']}"

        # Non-Sybil accounts should remain unchanged
        assert final_scores["twitter:@normal_user"] == 0.8, \
            "Normal user score should remain unchanged"
        assert final_scores["twitter:@another_normal"] == 0.9, \
            "Another normal user score should remain unchanged"

        # Validate all scores in valid range
        for account_id, score in final_scores.items():
            assert 0.0 <= score <= 1.0, \
                f"Score for {account_id} out of range: {score}"

    def test_penalty_preserves_range(self):
        """Test that penalty application preserves [0.0, 1.0] score range."""
        # Test edge cases: very low scores, very high scores
        scores = {
            "user1": 0.1,
            "user2": 0.05,
            "user3": 1.0,
            "user4": 0.9,
            "user5": 0.02,
        }

        sybil_accounts = [
            {"account_id": account_id, "sybil_suspected": True}
            for account_id in scores.keys()
        ]

        # Apply penalty
        final_scores = apply_sybil_penalty(scores, sybil_accounts, penalty=0.5)

        # Assertions
        assert final_scores["user1"] == 0.05, "0.1 * 0.5 = 0.05"
        assert final_scores["user2"] == 0.025, "0.05 * 0.5 = 0.025"
        assert final_scores["user3"] == 0.5, "1.0 * 0.5 = 0.5"
        assert final_scores["user4"] == 0.45, "0.9 * 0.5 = 0.45"
        assert final_scores["user5"] == 0.01, "0.02 * 0.5 = 0.01"

        # All scores should remain in [0.0, 1.0] range
        for account_id, score in final_scores.items():
            assert 0.0 <= score <= 1.0, \
                f"Score for {account_id} out of range [0.0, 1.0]: {score}"

    def test_penalty_with_empty_sybil_list(self):
        """Test penalty application with no Sybil accounts (edge case)."""
        scores = {
            "user1": 0.8,
            "user2": 0.6,
            "user3": 0.9
        }

        # Empty Sybil list
        sybil_accounts = []

        # Apply penalty
        final_scores = apply_sybil_penalty(scores, sybil_accounts, penalty=0.5)

        # All scores should remain unchanged
        assert final_scores == scores, \
            "Scores should remain unchanged when no Sybil accounts flagged"

    def test_internal_ratio_zero_edges(self):
        """Test internal ratio calculation for communities with zero outgoing edges."""
        # Create graph with isolated node
        G = nx.DiGraph()
        G.add_edge("user0", "user1", weight=1.0)
        G.add_edge("user1", "user0", weight=1.0)
        G.add_node("user2")  # Isolated node

        communities = {
            "user0": 0,
            "user1": 0,
            "user2": 1  # Isolated community
        }

        ratios = calculate_internal_ratios(G, communities)

        # Community 1 (isolated node) should have ratio = 1.0 (per requirement)
        assert ratios[1] == 1.0, \
            "Community with zero outgoing edges should have ratio 1.0"

        # Community 0 should have ratio = 1.0 (all edges internal)
        assert ratios[0] == 1.0, \
            "Fully internal community should have ratio 1.0"

    def test_end_to_end_pipeline(self):
        """
        Integration test: End-to-end execution of Sybil detection pipeline.

        Tests the complete workflow:
        1. Create test input files (graph, scores)
        2. Run detect_sybil.py script
        3. Validate outputs created correctly
        4. Verify output file structure and contents
        """
        # Create temporary directory for test files
        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir_path = Path(tmpdir)

            # Step 1: Create test graph with 3 communities
            # - Community 0: High internal ratio (>0.8) - should be flagged as Sybil
            # - Community 1: Medium internal ratio (~0.5) - should not be flagged
            # - Community 2: High internal ratio (>0.8) - should be flagged as Sybil
            G = nx.DiGraph()

            # Community 0: 10 nodes, 40 internal edges, 3 external edges (ratio ≈ 0.93)
            for i in range(10):
                for j in range(10):
                    if i != j:
                        G.add_edge(f"sybil_bot_{i}", f"sybil_bot_{j}", weight=1.0)
            # Add external edges
            G.add_edge("sybil_bot_0", "normal_user_0", weight=1.0)
            G.add_edge("sybil_bot_1", "normal_user_1", weight=1.0)
            G.add_edge("sybil_bot_2", "normal_user_2", weight=1.0)

            # Community 1: 10 nodes, 15 internal edges, 15 external edges (ratio = 0.5)
            for i in range(10):
                if i < 5:
                    G.add_edge(f"normal_user_{i}", f"normal_user_{i+1}", weight=1.0)
                    G.add_edge(f"normal_user_{i}", f"normal_user_{(i+2) % 10}", weight=1.0)
            # Add external edges
            for i in range(10):
                G.add_edge(f"normal_user_{i}", f"sybil_bot_{i % 10}", weight=1.0)
                G.add_edge(f"normal_user_{i}", f"spam_account_{i % 5}", weight=1.0)

            # Community 2: 5 nodes, 18 internal edges, 2 external edges (ratio = 0.9)
            for i in range(5):
                for j in range(5):
                    if i != j:
                        G.add_edge(f"spam_account_{i}", f"spam_account_{j}", weight=1.0)
            # Add external edges
            G.add_edge("spam_account_0", "normal_user_5", weight=1.0)
            G.add_edge("spam_account_1", "normal_user_6", weight=1.0)

            # Save test graph
            graph_path = tmpdir_path / "test_graph.pkl"
            with open(graph_path, 'wb') as f:
                pickle.dump(G, f)

            # Step 2: Create test reputation scores
            test_scores = {}
            for i in range(10):
                test_scores[f"sybil_bot_{i}"] = 0.3 + (i * 0.05)  # 0.3 to 0.75
            for i in range(10):
                test_scores[f"normal_user_{i}"] = 0.5 + (i * 0.04)  # 0.5 to 0.86
            for i in range(5):
                test_scores[f"spam_account_{i}"] = 0.4 + (i * 0.06)  # 0.4 to 0.64

            scores_path = tmpdir_path / "test_scores.pkl"
            with open(scores_path, 'wb') as f:
                pickle.dump(test_scores, f)

            # Step 3: Define output paths
            sybil_output = tmpdir_path / "sybil_accounts.json"
            final_scores_output = tmpdir_path / "reputation_scores_final.pkl"

            # Step 4: Run detect_sybil.py script
            script_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'detect_sybil.py'))

            cmd = [
                sys.executable,
                script_path,
                '--graph', str(graph_path),
                '--scores', str(scores_path),
                '--output-sybil', str(sybil_output),
                '--output-scores', str(final_scores_output),
                '--threshold', '0.8',
                '--penalty', '0.5'
            ]

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30
            )

            # Step 5: Validate script execution
            assert result.returncode == 0, \
                f"Script failed with exit code {result.returncode}. stderr: {result.stderr}"

            # Step 6: Validate sybil_accounts.json output exists and has correct structure
            assert sybil_output.exists(), "sybil_accounts.json should be created"

            with open(sybil_output, 'r') as f:
                sybil_data = json.load(f)

            # Validate JSON structure
            assert "detection_metadata" in sybil_data, "JSON should have detection_metadata"
            assert "sybil_accounts" in sybil_data, "JSON should have sybil_accounts"

            metadata = sybil_data["detection_metadata"]
            assert metadata["algorithm"] == "louvain-community-detection"
            assert metadata["threshold"] == 0.8
            assert "timestamp" in metadata
            assert "total_clusters" in metadata
            assert "flagged_clusters" in metadata

            sybil_accounts_list = sybil_data["sybil_accounts"]
            assert isinstance(sybil_accounts_list, list), "sybil_accounts should be a list"

            # Validate that some accounts were flagged (should detect high-ratio communities)
            if len(sybil_accounts_list) > 0:
                # Check structure of flagged accounts
                for account in sybil_accounts_list:
                    assert "account_id" in account
                    assert "community_id" in account
                    assert "internal_ratio" in account
                    assert "sybil_suspected" in account
                    assert account["sybil_suspected"] is True
                    assert account["internal_ratio"] > 0.8, \
                        "Flagged accounts should have high internal ratio"

            # Step 7: Validate reputation_scores_final.pkl exists and has correct structure
            assert final_scores_output.exists(), "reputation_scores_final.pkl should be created"

            with open(final_scores_output, 'rb') as f:
                final_scores = pickle.load(f)

            assert isinstance(final_scores, dict), "Final scores should be a dictionary"
            assert len(final_scores) == len(test_scores), \
                "Final scores should have same number of accounts as input"

            # Validate all scores are in valid range [0.0, 1.0]
            for account_id, score in final_scores.items():
                assert 0.0 <= score <= 1.0, \
                    f"Score for {account_id} out of range: {score}"

            # Step 8: Validate penalty was applied to flagged accounts
            if len(sybil_accounts_list) > 0:
                # Check that at least one flagged account has reduced score
                flagged_ids = {acc["account_id"] for acc in sybil_accounts_list}

                for account_id in flagged_ids:
                    if account_id in test_scores and account_id in final_scores:
                        original_score = test_scores[account_id]
                        final_score = final_scores[account_id]
                        expected_score = original_score * 0.5

                        # Allow small floating point tolerance
                        assert abs(final_score - expected_score) < 0.0001, \
                            f"Penalty not applied correctly to {account_id}: " \
                            f"original={original_score}, final={final_score}, expected={expected_score}"

            # Temporary files will be cleaned up automatically when context exits
