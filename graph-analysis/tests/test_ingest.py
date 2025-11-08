"""
Unit tests for Guardian dataset ingestion.

Tests validate that the NetworkX graph has been constructed correctly
with expected node and edge counts from the dataset.
"""

import pytest
import pickle
from pathlib import Path
import networkx as nx


# Path to serialized graph
BASE_DIR = Path(__file__).parent.parent.parent
GRAPH_PATH = BASE_DIR / 'mock-data' / 'guardian_graph.pkl'


def test_graph_construction():
    """Validate NetworkX graph has correct node/edge counts from dataset"""

    # Ensure the graph file exists
    assert GRAPH_PATH.exists(), f"Graph file does not exist at {GRAPH_PATH}"

    # Load serialized graph
    with open(GRAPH_PATH, 'rb') as f:
        graph = pickle.load(f)

    # Validate graph type
    assert isinstance(graph, nx.DiGraph), "Graph must be a directed graph (DiGraph)"

    # Validate node count (1,500 accounts in accounts.csv)
    # Note: May be slightly less if invalid records were skipped
    num_nodes = graph.number_of_nodes()
    assert num_nodes >= 1000, f"Must have at least 1,000 nodes (FR1), got {num_nodes}"
    assert num_nodes <= 1500, f"Should not exceed dataset size of 1,500, got {num_nodes}"

    # Validate edge count (6,818 relationships in relationships.csv)
    # Note: May be slightly less if invalid edges were skipped
    num_edges = graph.number_of_edges()
    assert num_edges > 0, "Graph must have edges"
    assert num_edges <= 6818, f"Should not exceed dataset size of 6,818, got {num_edges}"

    # Validate node attributes exist
    sample_nodes = list(graph.nodes(data=True))
    assert len(sample_nodes) > 0, "Graph should have at least one node"

    # Check first node has required attributes
    node_id, node_attrs = sample_nodes[0]
    assert 'account_id' in node_attrs, "Nodes must have account_id attribute"
    assert 'platform' in node_attrs, "Nodes must have platform attribute"

    # Validate account_id format (platform:username)
    account_id = node_attrs['account_id']
    assert ':' in account_id, f"account_id must be in format 'platform:username', got '{account_id}'"

    # Validate platform is one of the allowed values
    platform = node_attrs['platform']
    valid_platforms = {'twitter', 'reddit', 'tiktok', 'youtube'}
    assert platform in valid_platforms, f"Platform must be one of {valid_platforms}, got '{platform}'"


def test_graph_edges():
    """Validate graph edges have required attributes"""

    # Load serialized graph
    with open(GRAPH_PATH, 'rb') as f:
        graph = pickle.load(f)

    # Get sample edges
    sample_edges = list(graph.edges(data=True))
    assert len(sample_edges) > 0, "Graph should have at least one edge"

    # Check edge attributes
    source, target, edge_attrs = sample_edges[0]

    # Validate edge has attributes
    assert 'relationship_type' in edge_attrs, "Edges must have relationship_type attribute"
    assert 'weight' in edge_attrs, "Edges must have weight attribute"

    # Validate weight is numeric
    weight = edge_attrs['weight']
    assert isinstance(weight, (int, float)), f"Weight must be numeric, got {type(weight)}"
    assert weight > 0, f"Weight must be positive, got {weight}"


def test_graph_statistics():
    """Validate graph statistics match expected ranges"""

    # Load serialized graph
    with open(GRAPH_PATH, 'rb') as f:
        graph = pickle.load(f)

    num_nodes = graph.number_of_nodes()
    num_edges = graph.number_of_edges()

    # Calculate average degree
    avg_degree = num_edges / num_nodes if num_nodes > 0 else 0

    # Average degree should be reasonable (not 0 or extremely high)
    assert avg_degree > 0, "Average degree should be greater than 0"
    assert avg_degree < 100, f"Average degree seems too high: {avg_degree}"

    # Validate graph is connected or has reasonable structure
    # At least some nodes should have connections
    nodes_with_edges = sum(1 for node in graph.nodes() if graph.degree(node) > 0)
    assert nodes_with_edges > 0, "Graph should have at least some connected nodes"


def test_no_self_loops():
    """Validate graph has no self-loops"""

    # Load serialized graph
    with open(GRAPH_PATH, 'rb') as f:
        graph = pickle.load(f)

    # Check for self-loops
    self_loops = list(nx.selfloop_edges(graph))
    assert len(self_loops) == 0, f"Graph should not have self-loops, found {len(self_loops)}"
