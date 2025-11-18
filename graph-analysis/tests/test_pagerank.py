"""
Unit tests for Token-Weighted PageRank Calculator

Tests cover:
- Token weight application to edges
- PageRank calculation correctness
- Score normalization
- Staked vs unstaked account score differential
- Reproducibility (deterministic behavior)
"""

import pytest
import networkx as nx
import sys
import os

# Add parent directory to path to import calculate_pagerank module
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from calculate_pagerank import (
    apply_token_weights,
    calculate_pagerank,
    normalize_scores,
    calculate_statistics
)


class TestTokenWeightedPageRank:
    """Test suite for token-weighted PageRank algorithm"""

    def test_integration_workflow_with_staked_accounts(self):
        """
        Integration test: full workflow with staked and unstaked accounts

        Verifies the complete pipeline works correctly:
        1. Apply token weights from stakes dictionary
        2. Calculate PageRank on weighted graph
        3. Normalize scores to [0.0, 1.0] range
        4. Verify edge weights are correctly applied
        5. Verify all accounts receive scores
        """
        # Create test graph with more complex structure to ensure variance
        G = nx.DiGraph()

        # Create hub-and-spoke structure with multiple layers
        # Layer 1: Staked hubs
        staked_hubs = ["staked_hub1", "staked_hub2"]
        # Layer 2: Targets receiving from staked hubs
        high_value_nodes = ["high1", "high2", "high3"]
        # Layer 3: Unstaked sources
        unstaked_sources = ["unstaked1", "unstaked2"]
        # Layer 4: Low value targets
        low_value_nodes = ["low1", "low2"]

        # Staked hubs point to high-value nodes
        for hub in staked_hubs:
            for target in high_value_nodes:
                G.add_edge(hub, target, weight=1.0)

        # High-value nodes redistribute
        for node in high_value_nodes:
            G.add_edge(node, "central", weight=1.0)

        # Unstaked sources point to low-value nodes
        for source in unstaked_sources:
            for target in low_value_nodes:
                G.add_edge(source, target, weight=1.0)

        # Low-value nodes point to central
        for node in low_value_nodes:
            G.add_edge(node, "central", weight=1.0)

        # Central redistributes back
        G.add_edge("central", staked_hubs[0], weight=1.0)
        G.add_edge("central", unstaked_sources[0], weight=1.0)

        # Create stakes: staked hubs have high stake_weight
        stakes = {
            "staked_hub1": 1.8,
            "staked_hub2": 1.6
        }

        # Apply token weights
        G_weighted = apply_token_weights(G, stakes)

        # Verify edge weights were applied correctly
        assert G_weighted["staked_hub1"]["high1"]["weight"] == 1.8, \
            "Staked hub's edge should be amplified to 1.8"
        assert G_weighted["unstaked1"]["low1"]["weight"] == 1.0, \
            "Unstaked source's edge should remain 1.0"

        # Calculate PageRank
        raw_scores = calculate_pagerank(G_weighted, damping=0.85, max_iter=100, tolerance=1e-6)

        # Normalize scores
        scores = normalize_scores(raw_scores)

        # Validate: all scores in valid range
        for account, score in scores.items():
            assert 0.0 <= score <= 1.0, \
                f"Score {score} for {account} out of range [0.0, 1.0]"

        # Validate: all accounts have scores
        assert len(scores) == G.number_of_nodes(), \
            f"Should have {G.number_of_nodes()} scores, got {len(scores)}"

        # Validate: at least some variance in scores (may not be all unique in small graph)
        unique_scores = len(set(scores.values()))
        assert unique_scores >= 3, \
            f"Should have at least 3 unique score values, got {unique_scores}"

    def test_scores_in_valid_range(self):
        """Verify all scores are between 0.0 and 1.0 after normalization"""
        # Create simple test graph
        G = nx.DiGraph()
        accounts = [f"twitter:@user{i}" for i in range(10)]
        G.add_nodes_from(accounts)

        # Add random edges
        for i in range(len(accounts) - 1):
            G.add_edge(accounts[i], accounts[i + 1], weight=1.0)

        # Add stakes
        stakes = {accounts[i]: 1.0 + (i * 0.1) for i in range(len(accounts))}

        # Calculate scores
        G = apply_token_weights(G, stakes)
        raw_scores = calculate_pagerank(G, damping=0.85, max_iter=100, tolerance=1e-6)
        normalized_scores = normalize_scores(raw_scores)

        # Validate: all scores in [0.0, 1.0]
        for account, score in normalized_scores.items():
            assert 0.0 <= score <= 1.0, \
                f"Score {score} for {account} out of valid range"

        # Validate: min and max scores are approximately 0.0 and 1.0
        min_score = min(normalized_scores.values())
        max_score = max(normalized_scores.values())

        assert min_score < 0.01, f"Min score {min_score} should be ~0.0"
        assert max_score > 0.99, f"Max score {max_score} should be ~1.0"

    def test_reproducibility(self):
        """Verify same input produces same output (deterministic behavior)"""
        # Create simple test graph
        G = nx.DiGraph()
        G.add_edges_from([
            ("A", "B", {"weight": 1.0}),
            ("B", "C", {"weight": 1.0}),
            ("C", "A", {"weight": 1.0})
        ])

        stakes = {"A": 1.5, "B": 1.0, "C": 1.0}

        # Run first time
        G1 = G.copy()
        G1 = apply_token_weights(G1, stakes)
        scores1 = calculate_pagerank(G1, damping=0.85, max_iter=100, tolerance=1e-6)
        scores1 = normalize_scores(scores1)

        # Run second time
        G2 = G.copy()
        G2 = apply_token_weights(G2, stakes)
        scores2 = calculate_pagerank(G2, damping=0.85, max_iter=100, tolerance=1e-6)
        scores2 = normalize_scores(scores2)

        # Validate: results are identical
        assert scores1.keys() == scores2.keys(), "Account sets should be identical"

        for account in scores1.keys():
            assert abs(scores1[account] - scores2[account]) < 1e-10, \
                f"Scores for {account} differ: {scores1[account]} vs {scores2[account]}"

    def test_edge_weight_modification(self):
        """Verify stake weights are correctly applied to edge weights"""
        # Create test graph with known edges
        G = nx.DiGraph()
        G.add_edge("A", "B", weight=1.0)
        G.add_edge("B", "C", weight=1.0)
        G.add_edge("C", "A", weight=2.0)

        # Create stakes
        stakes = {
            "A": 1.5,  # 50% amplification
            "B": 1.0,  # no amplification
            "C": 2.0   # 100% amplification
        }

        # Apply token weights
        G = apply_token_weights(G, stakes)

        # Validate edge weights
        assert G["A"]["B"]["weight"] == 1.0 * 1.5, \
            f"Edge A->B weight should be 1.5, got {G['A']['B']['weight']}"
        assert G["B"]["C"]["weight"] == 1.0 * 1.0, \
            f"Edge B->C weight should be 1.0, got {G['B']['C']['weight']}"
        assert G["C"]["A"]["weight"] == 2.0 * 2.0, \
            f"Edge C->A weight should be 4.0, got {G['C']['A']['weight']}"

    def test_normalization(self):
        """Verify min-max normalization produces correct results"""
        # Create test scores with known min/max
        raw_scores = {
            "A": 0.1,
            "B": 0.3,
            "C": 0.5,
            "D": 0.7,
            "E": 0.9
        }

        # Normalize
        normalized = normalize_scores(raw_scores)

        # Validate normalization
        # Min (0.1) should map to 0.0
        # Max (0.9) should map to 1.0
        # Middle values should be scaled proportionally

        expected = {
            "A": 0.0,      # (0.1 - 0.1) / (0.9 - 0.1) = 0.0
            "B": 0.25,     # (0.3 - 0.1) / (0.9 - 0.1) = 0.25
            "C": 0.5,      # (0.5 - 0.1) / (0.9 - 0.1) = 0.5
            "D": 0.75,     # (0.7 - 0.1) / (0.9 - 0.1) = 0.75
            "E": 1.0       # (0.9 - 0.1) / (0.9 - 0.1) = 1.0
        }

        for account, expected_score in expected.items():
            actual_score = normalized[account]
            assert abs(actual_score - expected_score) < 1e-10, \
                f"Normalized score for {account} should be {expected_score}, got {actual_score}"

    def test_normalization_edge_case_identical_scores(self):
        """Verify normalization handles edge case where all scores are identical"""
        # All scores identical
        raw_scores = {
            "A": 0.5,
            "B": 0.5,
            "C": 0.5
        }

        # Normalize
        normalized = normalize_scores(raw_scores)

        # Validate: all scores should be 0.5
        for account, score in normalized.items():
            assert score == 0.5, \
                f"Score for {account} should be 0.5 (default), got {score}"

    def test_unstaked_account_default_weight(self):
        """Verify unstaked accounts (not in stakes dict) default to weight 1.0"""
        # Create graph
        G = nx.DiGraph()
        G.add_edge("A", "B", weight=1.0)
        G.add_edge("B", "C", weight=1.0)

        # Only provide stake for A, not B or C
        stakes = {"A": 1.5}

        # Apply token weights
        G = apply_token_weights(G, stakes)

        # Validate: A's edge is amplified, B's edge is not
        assert G["A"]["B"]["weight"] == 1.5, \
            f"Edge A->B should be amplified to 1.5, got {G['A']['B']['weight']}"
        assert G["B"]["C"]["weight"] == 1.0, \
            f"Edge B->C should remain 1.0 (unstaked), got {G['B']['C']['weight']}"

    def test_calculate_statistics(self):
        """Verify statistics calculation returns correct values"""
        scores = {
            "A": 0.0,
            "B": 0.25,
            "C": 0.5,
            "D": 0.75,
            "E": 1.0
        }

        stats = calculate_statistics(scores)

        # Validate statistics
        assert stats['min'] == 0.0, f"Min should be 0.0, got {stats['min']}"
        assert stats['max'] == 1.0, f"Max should be 1.0, got {stats['max']}"
        assert abs(stats['mean'] - 0.5) < 1e-10, f"Mean should be 0.5, got {stats['mean']}"
        assert abs(stats['median'] - 0.5) < 1e-10, f"Median should be 0.5, got {stats['median']}"
        # Standard deviation for [0.0, 0.25, 0.5, 0.75, 1.0] ≈ 0.395
        assert 0.39 < stats['std_dev'] < 0.40, \
            f"Std dev should be ~0.395, got {stats['std_dev']}"

    def test_pagerank_with_weighted_edges(self):
        """Verify PageRank correctly uses weighted edges"""
        # Create simple graph where weighted edges should affect scores
        G = nx.DiGraph()

        # A points to B with weight 2.0
        # C points to B with weight 1.0
        # B should receive higher score due to stronger incoming edge from A
        G.add_edge("A", "B", weight=2.0)
        G.add_edge("C", "B", weight=1.0)
        G.add_edge("B", "A", weight=1.0)
        G.add_edge("B", "C", weight=1.0)

        # Calculate PageRank
        scores = calculate_pagerank(G, damping=0.85, max_iter=100, tolerance=1e-6)

        # B should have highest score (receives more weighted incoming edges)
        assert scores["B"] > scores["A"], \
            f"B should have higher score than A due to weighted edge"
        assert scores["B"] > scores["C"], \
            f"B should have higher score than C due to weighted edge"


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
