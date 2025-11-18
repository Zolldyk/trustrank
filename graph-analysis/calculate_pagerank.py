#!/usr/bin/env python3
"""
Token-Weighted PageRank Calculator

Calculates reputation scores using PageRank algorithm with edge weights
modified by source account token stakes. Higher stake = stronger influence.

Algorithm:
1. Load NetworkX graph (nodes=accounts, edges=relationships)
2. Load token stake weights from JSON
3. Apply token weights: edge_weight *= stake_weight of source account
4. Run PageRank with damping factor 0.85 (standard from Brin & Page, 1998)
5. Normalize scores to [0.0, 1.0] range using min-max scaling

Usage:
    python calculate_pagerank.py --graph path/to/graph.pkl --stakes path/to/stakes.json
"""

import argparse
import json
import logging
import pickle
import statistics
import sys
import time
from typing import Dict, Any

import networkx as nx


# Configure logging with ISO 8601 timestamp format
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%dT%H:%M:%SZ'
)


def parse_arguments() -> argparse.Namespace:
    """Parse command-line arguments"""
    parser = argparse.ArgumentParser(
        description='Calculate token-weighted PageRank reputation scores'
    )
    parser.add_argument(
        '--graph',
        type=str,
        default='mock-data/guardian_graph.pkl',
        help='Path to NetworkX graph pickle file (default: mock-data/guardian_graph.pkl)'
    )
    parser.add_argument(
        '--stakes',
        type=str,
        default='mock-data/token-stakes.json',
        help='Path to token stakes JSON file (default: mock-data/token-stakes.json)'
    )
    parser.add_argument(
        '--output',
        type=str,
        default='mock-data/reputation_scores.pkl',
        help='Path to output pickle file (default: mock-data/reputation_scores.pkl)'
    )
    parser.add_argument(
        '--damping',
        type=float,
        default=0.85,
        help='Damping factor for PageRank (default: 0.85)'
    )
    parser.add_argument(
        '--max-iter',
        type=int,
        default=100,
        help='Maximum iterations for PageRank convergence (default: 100)'
    )
    parser.add_argument(
        '--tolerance',
        type=float,
        default=1e-6,
        help='Convergence tolerance for PageRank (default: 1e-6)'
    )

    return parser.parse_args()


def load_graph(graph_path: str) -> nx.DiGraph:
    """
    Load NetworkX graph from pickle file

    Args:
        graph_path: Path to pickle file containing NetworkX DiGraph

    Returns:
        NetworkX DiGraph object

    Raises:
        FileNotFoundError: If graph file doesn't exist
        Exception: If file is not a valid NetworkX DiGraph
    """
    try:
        logging.info(f"Loading graph from {graph_path}")
        with open(graph_path, 'rb') as f:
            graph = pickle.load(f)

        # Validate it's a NetworkX DiGraph
        if not isinstance(graph, nx.DiGraph):
            raise ValueError(f"Loaded object is not a NetworkX DiGraph (type: {type(graph)})")

        node_count = graph.number_of_nodes()
        edge_count = graph.number_of_edges()
        logging.info(f"Graph loaded successfully: {node_count} nodes, {edge_count} edges")

        return graph

    except FileNotFoundError:
        logging.error(f"Graph file not found: {graph_path}")
        sys.exit(1)
    except Exception as e:
        logging.error(f"Failed to load graph: {e}")
        sys.exit(1)


def load_stakes(stakes_path: str) -> Dict[str, float]:
    """
    Load token stake weights from JSON file

    Expected JSON format:
    [
        {
            "account_id": "platform:username",
            "stake_amount": 500,
            "verified": true,
            "stake_weight": 1.5
        },
        ...
    ]

    Args:
        stakes_path: Path to JSON file with stake data

    Returns:
        Dictionary mapping account_id to stake_weight {account_id: stake_weight}

    Raises:
        FileNotFoundError: If stakes file doesn't exist
        Exception: If JSON is malformed
    """
    try:
        logging.info(f"Loading stake weights from {stakes_path}")
        with open(stakes_path, 'r') as f:
            stakes_data = json.load(f)

        # Create dictionary mapping account_id to stake_weight
        stake_weights = {}
        for entry in stakes_data:
            account_id = entry.get('account_id')
            stake_weight = entry.get('stake_weight')

            if account_id and stake_weight is not None:
                stake_weights[account_id] = stake_weight

        # Log statistics
        staked_count = sum(1 for w in stake_weights.values() if w > 1.0)
        avg_weight = statistics.mean(stake_weights.values()) if stake_weights else 0.0

        logging.info(f"Loaded {len(stake_weights)} stake records")
        logging.info(f"Staked accounts: {staked_count} ({staked_count/len(stake_weights)*100:.1f}%)")
        logging.info(f"Average stake weight: {avg_weight:.3f}")

        return stake_weights

    except FileNotFoundError:
        logging.error(f"Stakes file not found: {stakes_path}")
        sys.exit(1)
    except json.JSONDecodeError as e:
        logging.error(f"Invalid JSON in stakes file: {e}")
        sys.exit(1)
    except Exception as e:
        logging.error(f"Failed to load stakes: {e}")
        sys.exit(1)


def apply_token_weights(graph: nx.DiGraph, stakes: Dict[str, float]) -> nx.DiGraph:
    """
    Apply token stake weights to graph edges

    Token weighting formula: edge_weight *= (1 + stake_amount/1000)
    - Unstaked account (stake=0): weight *= 1.0 (no change)
    - Medium stake (stake=500): weight *= 1.5 (50% amplification)
    - Max stake (stake=1000): weight *= 2.0 (100% amplification)

    Economic signal (token stake) weights graph topology (edges).
    Edges from staked accounts carry more influence in PageRank calculation.

    Args:
        graph: NetworkX DiGraph with edges
        stakes: Dictionary mapping account_id to stake_weight

    Returns:
        Modified graph with updated edge weights
    """
    logging.info("Applying token weights to graph edges")

    edges_modified = 0
    total_multiplier = 0.0

    for source, target, edge_data in graph.edges(data=True):
        # Get stake weight for source account (default 1.0 if unstaked)
        stake_weight = stakes.get(source, 1.0)

        # Get current edge weight (default 1.0 if not set)
        current_weight = edge_data.get('weight', 1.0)

        # Apply stake weight multiplier
        new_weight = current_weight * stake_weight
        graph[source][target]['weight'] = new_weight

        edges_modified += 1
        total_multiplier += stake_weight

    avg_multiplier = total_multiplier / edges_modified if edges_modified > 0 else 0.0

    logging.info(f"Modified {edges_modified} edges")
    logging.info(f"Average weight multiplier: {avg_multiplier:.3f}")

    return graph


def calculate_pagerank(
    graph: nx.DiGraph,
    damping: float,
    max_iter: int,
    tolerance: float,
    stakes: Dict[str, float] = None
) -> Dict[str, float]:
    """
    Calculate PageRank scores for all nodes in graph with personalization for staked accounts

    Damping factor 0.85 means:
    - 85% probability: surfer follows outgoing edge (graph topology)
    - 15% probability: surfer teleports to random node (prevents rank sinks)
    Value from: "The PageRank Citation Ranking" (Brin & Page, 1998)

    Personalization vector gives staked accounts higher initial probability,
    making them more likely to receive reputation flow.

    Args:
        graph: NetworkX DiGraph with weighted edges
        damping: Damping factor (alpha), typically 0.85
        max_iter: Maximum iterations for convergence
        tolerance: Convergence tolerance
        stakes: Dictionary mapping account_id to stake_weight (for personalization)

    Returns:
        Dictionary of {account_id: raw_pagerank_score}
    """
    logging.info(f"Calculating PageRank (damping={damping}, max_iter={max_iter}, tol={tolerance})")

    # Create personalization vector if stakes provided
    personalization = None
    if stakes:
        # Create personalization vector favoring staked accounts
        # Staked accounts get their stake_weight as personalization
        # Unstaked accounts get 1.0 (baseline)
        personalization_raw = {node: stakes.get(node, 1.0) for node in graph.nodes()}
        total_weight = sum(personalization_raw.values())
        personalization = {node: weight / total_weight for node, weight in personalization_raw.items()}

        # Log personalization stats
        staked_pers = sum(personalization[n] for n in graph.nodes() if stakes.get(n, 1.0) > 1.0)
        logging.info(f"Using personalization vector: staked accounts get {staked_pers*100:.1f}% of teleport probability")

    start_time = time.time()

    try:
        scores = nx.pagerank(
            graph,
            alpha=damping,
            personalization=personalization,
            weight='weight',
            max_iter=max_iter,
            tol=tolerance
        )

        elapsed = time.time() - start_time
        logging.info(f"PageRank calculation completed in {elapsed:.2f}s")

        return scores

    except nx.PowerIterationFailedConvergence:
        logging.warning(f"PageRank did not converge within {max_iter} iterations")
        # Return partial results
        scores = nx.pagerank(
            graph,
            alpha=damping,
            personalization=personalization,
            weight='weight',
            max_iter=max_iter,
            tol=tolerance
        )
        return scores


def normalize_scores(scores: Dict[str, float]) -> Dict[str, float]:
    """
    Normalize PageRank scores to [0.0, 1.0] range using min-max scaling

    Min-max normalization ensures scores span full 0.0-1.0 range for better
    distribution and consistent interpretation across different graph sizes.

    Formula: normalized = (score - min) / (max - min)

    Args:
        scores: Dictionary of raw PageRank scores

    Returns:
        Dictionary of normalized scores in [0.0, 1.0] range
    """
    logging.info("Normalizing scores to [0.0, 1.0] range")

    score_values = list(scores.values())
    min_score = min(score_values)
    max_score = max(score_values)

    logging.info(f"Raw score range: [{min_score:.6f}, {max_score:.6f}]")

    # Edge case: all scores identical (unlikely but possible)
    if min_score == max_score:
        logging.warning("All scores identical, returning 0.5 for all accounts")
        return {account: 0.5 for account in scores.keys()}

    # Apply min-max normalization
    normalized = {
        account: (score - min_score) / (max_score - min_score)
        for account, score in scores.items()
    }

    # Validate normalization
    norm_min = min(normalized.values())
    norm_max = max(normalized.values())
    logging.info(f"Normalized score range: [{norm_min:.6f}, {norm_max:.6f}]")

    return normalized


def calculate_statistics(scores: Dict[str, float]) -> Dict[str, float]:
    """
    Calculate statistical summary of reputation scores

    Args:
        scores: Dictionary of normalized reputation scores

    Returns:
        Dictionary with statistics: min, max, mean, median, std_dev
    """
    score_values = list(scores.values())

    stats = {
        'min': min(score_values),
        'max': max(score_values),
        'mean': statistics.mean(score_values),
        'median': statistics.median(score_values),
        'std_dev': statistics.stdev(score_values) if len(score_values) > 1 else 0.0
    }

    return stats


def export_scores(scores: Dict[str, float], output_path: str) -> None:
    """
    Export reputation scores to pickle file

    Args:
        scores: Dictionary of {account_id: reputation_score}
        output_path: Path to output pickle file

    Raises:
        Exception: If write operation fails
    """
    try:
        logging.info(f"Exporting {len(scores)} scores to {output_path}")

        with open(output_path, 'wb') as f:
            pickle.dump(scores, f)

        logging.info(f"Scores exported successfully to {output_path}")

    except Exception as e:
        logging.error(f"Failed to export scores: {e}")
        sys.exit(1)


def main():
    """Main execution workflow"""
    args = parse_arguments()

    # Start performance timer
    start_time = time.time()

    try:
        # 1. Load graph from pickle
        graph = load_graph(args.graph)

        # 2. Load stake weights from JSON
        stakes = load_stakes(args.stakes)

        # 3. Apply token weights to graph edges
        graph = apply_token_weights(graph, stakes)

        # 4. Calculate PageRank scores with personalization for staked accounts
        raw_scores = calculate_pagerank(
            graph,
            damping=args.damping,
            max_iter=args.max_iter,
            tolerance=args.tolerance,
            stakes=stakes
        )

        # 5. Normalize scores to [0.0, 1.0]
        normalized_scores = normalize_scores(raw_scores)

        # 6. Calculate statistics
        stats = calculate_statistics(normalized_scores)

        # 7. Export scores to pickle
        export_scores(normalized_scores, args.output)

        # 8. Print summary
        elapsed = time.time() - start_time

        print("\n" + "="*60)
        print("TOKEN-WEIGHTED PAGERANK SUMMARY")
        print("="*60)
        print(f"Total accounts processed: {len(normalized_scores)}")
        print(f"Min reputation score:     {stats['min']:.4f}")
        print(f"Max reputation score:     {stats['max']:.4f}")
        print(f"Mean reputation score:    {stats['mean']:.4f}")
        print(f"Median reputation score:  {stats['median']:.4f}")
        print(f"Standard deviation:       {stats['std_dev']:.4f}")
        print(f"Execution time:           {elapsed:.2f}s")
        print("="*60)

        # Validate NFR4: score distribution must show variance (std dev >0.1)
        if stats['std_dev'] <= 0.1:
            logging.error(f"NFR4 violated: std dev {stats['std_dev']:.4f} (must be >0.1)")
            logging.error("Score distribution shows insufficient variance")
            sys.exit(1)
        else:
            logging.info(f"✅ NFR4 validated: std dev {stats['std_dev']:.4f} > 0.1")

        # Validate NFR1: execution time <10 minutes (600s)
        if elapsed > 600:
            logging.error(f"NFR1 violated: {elapsed:.2f}s (must be <600s)")
            sys.exit(1)
        elif elapsed > 300:
            logging.warning(f"Performance slower than expected: {elapsed:.2f}s")
        else:
            logging.info(f"✅ NFR1 validated: execution time {elapsed:.2f}s < 600s")

        logging.info("✅ PageRank calculation completed successfully")
        sys.exit(0)

    except Exception as e:
        logging.error(f"Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()
