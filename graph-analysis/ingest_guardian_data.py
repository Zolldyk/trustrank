#!/usr/bin/env python3
"""
Guardian Dataset Ingestion Script

Loads Guardian dataset from CSV files into NetworkX DiGraph structure.
Serializes graph to disk for use by graph algorithms.

Usage:
    python ingest_guardian_data.py
"""

import csv
import logging
import sys
import time
import pickle
from pathlib import Path
from datetime import datetime
import networkx as nx


# Configure logging with ISO 8601 timestamp format
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%dT%H:%M:%SZ'
)

# Configure datetime to use UTC
logging.Formatter.converter = time.gmtime

# File paths
BASE_DIR = Path(__file__).parent.parent
ACCOUNTS_CSV = BASE_DIR / 'mock-data' / 'guardian-dataset' / 'accounts.csv'
RELATIONSHIPS_CSV = BASE_DIR / 'mock-data' / 'guardian-dataset' / 'relationships.csv'
OUTPUT_GRAPH = BASE_DIR / 'mock-data' / 'guardian_graph.pkl'

# Valid platforms
VALID_PLATFORMS = {'twitter', 'reddit', 'tiktok', 'youtube'}


def validate_account_id(account_id):
    """
    Validate account_id format: platform:username

    Args:
        account_id: Account identifier string

    Returns:
        bool: True if valid, False otherwise
    """
    if not account_id or ':' not in account_id:
        return False

    parts = account_id.split(':', 1)
    if len(parts) != 2:
        return False

    platform, username = parts
    return platform in VALID_PLATFORMS and len(username) > 0


def load_accounts(graph):
    """
    Load accounts from CSV and add as nodes to graph.

    Args:
        graph: NetworkX DiGraph object

    Returns:
        tuple: (nodes_added, errors_count)
    """
    logging.info(f"Loading accounts from {ACCOUNTS_CSV}")

    if not ACCOUNTS_CSV.exists():
        logging.error(f"Accounts file not found: {ACCOUNTS_CSV}")
        sys.exit(1)

    nodes_added = 0
    errors_skipped = 0
    seen_accounts = set()

    try:
        with open(ACCOUNTS_CSV, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)

            for row_num, row in enumerate(reader, start=2):  # Start at 2 (header is row 1)
                account_id = row.get('account_id', '').strip()
                platform = row.get('platform', '').strip()
                username = row.get('username', '').strip()
                followers_count = row.get('followers_count', '').strip()

                # Validate account_id format
                if not validate_account_id(account_id):
                    logging.warning(f"Row {row_num}: Malformed account_id '{account_id}' (not in platform:username format), skipping")
                    errors_skipped += 1
                    continue

                # Validate platform
                if platform not in VALID_PLATFORMS:
                    logging.warning(f"Row {row_num}: Invalid platform '{platform}' for account_id '{account_id}', skipping")
                    errors_skipped += 1
                    continue

                # Check for duplicate account_id
                if account_id in seen_accounts:
                    logging.warning(f"Row {row_num}: Duplicate account_id '{account_id}', skipping")
                    errors_skipped += 1
                    continue

                seen_accounts.add(account_id)

                # Parse optional followers_count
                followers = None
                if followers_count:
                    try:
                        followers = int(followers_count)
                    except ValueError:
                        logging.warning(f"Row {row_num}: Invalid followers_count '{followers_count}' for account_id '{account_id}', setting to None")
                        followers = None

                # Add node with attributes
                graph.add_node(
                    account_id,
                    account_id=account_id,
                    platform=platform,
                    username=username,
                    followers_count=followers
                )
                nodes_added += 1

        logging.info(f"Loaded {nodes_added} accounts")
        if errors_skipped > 0:
            logging.warning(f"Skipped {errors_skipped} accounts due to validation errors")

        return nodes_added, errors_skipped

    except FileNotFoundError as e:
        logging.error(f"Accounts file not found: {e}")
        sys.exit(1)
    except Exception as e:
        logging.error(f"Error reading accounts file: {e}")
        sys.exit(1)


def load_relationships(graph):
    """
    Load relationships from CSV and add as edges to graph.

    Args:
        graph: NetworkX DiGraph object with nodes already added

    Returns:
        tuple: (edges_added, errors_count)
    """
    logging.info(f"Loading relationships from {RELATIONSHIPS_CSV}")

    if not RELATIONSHIPS_CSV.exists():
        logging.error(f"Relationships file not found: {RELATIONSHIPS_CSV}")
        sys.exit(1)

    edges_added = 0
    errors_skipped = 0
    self_loops_skipped = 0
    missing_nodes_skipped = 0

    try:
        with open(RELATIONSHIPS_CSV, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)

            for row_num, row in enumerate(reader, start=2):  # Start at 2 (header is row 1)
                from_account_id = row.get('from_account_id', '').strip()
                to_account_id = row.get('to_account_id', '').strip()
                relationship_type = row.get('relationship_type', '').strip()

                # Check for self-loops
                if from_account_id == to_account_id:
                    logging.warning(f"Row {row_num}: Self-loop relationship detected (from={from_account_id}), skipping")
                    self_loops_skipped += 1
                    continue

                # Check if both nodes exist in graph
                if not graph.has_node(from_account_id):
                    logging.warning(f"Row {row_num}: Source node '{from_account_id}' does not exist, skipping edge")
                    missing_nodes_skipped += 1
                    continue

                if not graph.has_node(to_account_id):
                    logging.warning(f"Row {row_num}: Target node '{to_account_id}' does not exist, skipping edge")
                    missing_nodes_skipped += 1
                    continue

                # Add directed edge with attributes
                graph.add_edge(
                    from_account_id,
                    to_account_id,
                    relationship_type=relationship_type,
                    weight=1.0
                )
                edges_added += 1

        logging.info(f"Loaded {edges_added} relationships")
        if self_loops_skipped > 0:
            logging.warning(f"Skipped {self_loops_skipped} self-loop relationships")
        if missing_nodes_skipped > 0:
            logging.warning(f"Skipped {missing_nodes_skipped} edges with non-existent nodes")

        return edges_added, (self_loops_skipped + missing_nodes_skipped)

    except FileNotFoundError as e:
        logging.error(f"Relationships file not found: {e}")
        sys.exit(1)
    except Exception as e:
        logging.error(f"Error reading relationships file: {e}")
        sys.exit(1)


def serialize_graph(graph):
    """
    Serialize NetworkX graph to disk using pickle.

    Args:
        graph: NetworkX DiGraph object
    """
    logging.info(f"Serializing graph to {OUTPUT_GRAPH}")

    try:
        # Ensure output directory exists
        OUTPUT_GRAPH.parent.mkdir(parents=True, exist_ok=True)

        # Serialize graph
        with open(OUTPUT_GRAPH, 'wb') as f:
            pickle.dump(graph, f, protocol=pickle.HIGHEST_PROTOCOL)

        # Get file size
        file_size_bytes = OUTPUT_GRAPH.stat().st_size
        file_size_mb = file_size_bytes / (1024 * 1024)

        logging.info(f"Graph saved successfully (size: {file_size_mb:.2f} MB)")

    except Exception as e:
        logging.error(f"Error serializing graph: {e}")
        sys.exit(1)


def print_summary(graph, execution_time):
    """
    Print summary statistics about the graph.

    Args:
        graph: NetworkX DiGraph object
        execution_time: Execution time in seconds
    """
    num_nodes = graph.number_of_nodes()
    num_edges = graph.number_of_edges()

    # Calculate average degree
    avg_degree = (num_edges / num_nodes) if num_nodes > 0 else 0

    print("\n=== SUMMARY STATISTICS ===")
    print(f"Total Nodes: {num_nodes}")
    print(f"Total Edges: {num_edges}")
    print(f"Average Degree: {avg_degree:.2f}")
    print(f"Execution Time: {execution_time:.2f} seconds")

    # Validation: FR1 requirement (minimum 1,000 accounts)
    print("\n✅ VALIDATION PASSED:" if num_nodes >= 1000 else "\n❌ VALIDATION FAILED:")
    print(f"- Minimum 1,000 accounts: {'✅' if num_nodes >= 1000 else '❌'} ({num_nodes} nodes)")

    if num_nodes < 1000:
        logging.error(f"Validation failed: Graph has {num_nodes} nodes, minimum 1,000 required (FR1)")
        sys.exit(1)


def main():
    """Main execution function."""
    logging.info("Starting Guardian dataset ingestion")
    start_time = time.time()

    # Create NetworkX DiGraph
    graph = nx.DiGraph()

    # Load accounts as nodes
    nodes_added, account_errors = load_accounts(graph)

    # Load relationships as edges
    edges_added, edge_errors = load_relationships(graph)

    # Serialize graph to disk
    serialize_graph(graph)

    # Calculate execution time
    end_time = time.time()
    execution_time = end_time - start_time

    # Print summary statistics and validate
    print_summary(graph, execution_time)

    logging.info("Guardian dataset ingestion completed successfully")


if __name__ == '__main__':
    main()
