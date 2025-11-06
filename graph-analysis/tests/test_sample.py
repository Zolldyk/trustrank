"""Sample test to validate pytest installation."""

import networkx as nx


def test_pytest_installation():
    """Test that pytest is working correctly."""
    assert True, "pytest is installed and working"


def test_networkx_installation():
    """Test that NetworkX is installed and can create a simple graph."""
    G = nx.Graph()
    G.add_edge(1, 2)
    G.add_edge(2, 3)
    assert len(G.nodes()) == 3, "Graph should have 3 nodes"
    assert len(G.edges()) == 2, "Graph should have 2 edges"


def test_simple_pagerank():
    """Test that NetworkX PageRank algorithm works."""
    G = nx.DiGraph()
    G.add_edges_from([(1, 2), (2, 3), (3, 1)])
    ranks = nx.pagerank(G)
    assert len(ranks) == 3, "PageRank should return scores for all nodes"
    assert all(0 <= score <= 1 for score in ranks.values()), "PageRank scores should be between 0 and 1"
