#!/usr/bin/env python3
"""
Sybil Cluster Detection Algorithm

Identifies bot networks (Sybil clusters) in social network graphs by:
1. Detecting communities using Louvain algorithm
2. Calculating internal interaction ratios
3. Flagging clusters with >80% internal interactions
4. Applying 50% reputation penalty to Sybil-suspected accounts

Author: TrustRank Development Team
Date: 2025-11-09
"""

import argparse
import json
import logging
import os
import pickle
import sys
import time
from datetime import datetime, timezone
from statistics import mean, median
from typing import Dict, List, Set, Tuple

import networkx as nx

# Configure ISO 8601 logging format (consistent with Stories 2.1, 2.2)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%dT%H:%M:%SZ'
)


def load_graph(graph_path: str) -> nx.DiGraph:
    """
    Load NetworkX graph from pickle file.

    Args:
        graph_path: Path to NetworkX graph pickle file

    Returns:
        NetworkX DiGraph object

    Raises:
        FileNotFoundError: If graph file doesn't exist
        Exception: If pickle format is invalid or not a DiGraph
    """
    try:
        logging.info(f"Loading graph from {graph_path}")
        with open(graph_path, 'rb') as f:
            graph = pickle.load(f)

        # Validate loaded object is NetworkX DiGraph
        if not isinstance(graph, nx.DiGraph):
            raise ValueError(f"Expected NetworkX DiGraph, got {type(graph)}")

        # Log graph statistics
        num_nodes = graph.number_of_nodes()
        num_edges = graph.number_of_edges()
        logging.info(f"Graph loaded: {num_nodes} nodes, {num_edges} edges")

        return graph

    except FileNotFoundError:
        logging.error(f"Graph file not found: {graph_path}")
        raise
    except Exception as e:
        logging.error(f"Error loading graph: {e}")
        raise


def load_scores(scores_path: str) -> Dict[str, float]:
    """
    Load reputation scores from pickle file.

    Args:
        scores_path: Path to reputation scores pickle file

    Returns:
        Dictionary mapping account_id to reputation score

    Raises:
        FileNotFoundError: If scores file doesn't exist
        Exception: If pickle format is invalid
    """
    try:
        logging.info(f"Loading reputation scores from {scores_path}")
        with open(scores_path, 'rb') as f:
            scores = pickle.load(f)

        # Validate loaded object is dictionary
        if not isinstance(scores, dict):
            raise ValueError(f"Expected dict, got {type(scores)}")

        # Validate dictionary format {account_id: score}
        if scores:
            sample_key = next(iter(scores))
            sample_value = scores[sample_key]
            if not isinstance(sample_key, str) or not isinstance(sample_value, (int, float)):
                raise ValueError(f"Expected dict[str, float], got dict[{type(sample_key)}, {type(sample_value)}]")

        # Log score statistics
        total_accounts = len(scores)
        if scores:
            score_values = list(scores.values())
            min_score = min(score_values)
            max_score = max(score_values)
            mean_score = mean(score_values)
            logging.info(f"Scores loaded: {total_accounts} accounts, score range [{min_score:.6f}, {max_score:.6f}], mean: {mean_score:.6f}")
        else:
            logging.warning("Loaded empty scores dictionary")

        return scores

    except FileNotFoundError:
        logging.error(f"Scores file not found: {scores_path}")
        raise
    except Exception as e:
        logging.error(f"Error loading scores: {e}")
        raise


def detect_communities(G: nx.DiGraph) -> Dict[str, int]:
    """
    Detect communities in graph using Louvain algorithm.

    Louvain algorithm chosen for speed (O(n log n)) and quality (optimizes modularity).
    Suitable for social network graphs.

    Uses NetworkX built-in implementation (NetworkX 3.5).

    Args:
        G: NetworkX DiGraph

    Returns:
        Dictionary mapping account_id to community_id
    """
    logging.info("Detecting communities using Louvain algorithm")

    # Convert directed graph to undirected for community detection
    # Louvain algorithm works on undirected graphs
    G_undirected = G.to_undirected()

    # Apply Louvain algorithm
    # Using NetworkX 3.5 built-in implementation (networkx.community.louvain_communities)
    # Resolution=1.0 is standard, seed=42 for reproducibility
    communities_list = nx.community.louvain_communities(
        G_undirected,
        weight='weight',
        resolution=1.0,
        seed=42
    )

    # Convert list of sets to dictionary mapping account_id -> community_id
    communities = {}
    for community_id, community_nodes in enumerate(communities_list):
        for node in community_nodes:
            communities[node] = community_id

    # Log community detection statistics
    total_communities = len(communities_list)
    largest_community = max(len(community) for community in communities_list) if communities_list else 0
    community_sizes = [len(community) for community in communities_list]
    mean_size = mean(community_sizes) if community_sizes else 0
    median_size = median(community_sizes) if community_sizes else 0

    logging.info(f"Communities detected: {total_communities} communities")
    logging.info(f"Largest community: {largest_community} accounts")
    logging.info(f"Community size - Mean: {mean_size:.1f}, Median: {median_size:.1f}")

    # Handle empty graph edge case
    if not communities:
        logging.warning("No communities found - graph may be empty")

    return communities


def calculate_internal_ratios(G: nx.DiGraph, communities: Dict[str, int]) -> Dict[int, float]:
    """
    Calculate internal interaction ratio for each community.

    Internal ratio = edges within community / all edges from community.
    >0.8 indicates isolated cluster (Sybil behavior).

    Args:
        G: NetworkX DiGraph
        communities: Dictionary mapping account_id to community_id

    Returns:
        Dictionary mapping community_id to internal_ratio
    """
    logging.info("Calculating internal interaction ratios")

    # Initialize counters for each community
    community_ids = set(communities.values())
    total_edges = {cid: 0 for cid in community_ids}
    internal_edges = {cid: 0 for cid in community_ids}

    # Count edges for each community
    for from_node, to_node in G.edges():
        if from_node in communities:
            from_community = communities[from_node]
            total_edges[from_community] += 1

            # Check if edge is internal (both nodes in same community)
            if to_node in communities and communities[to_node] == from_community:
                internal_edges[from_community] += 1

    # Calculate internal ratios
    # Internal ratio = edges within community / all edges from community
    # >0.8 indicates isolated cluster (Sybil behavior)
    internal_ratios = {}
    for cid in community_ids:
        if total_edges[cid] == 0:
            # Handle communities with zero outgoing edges (assign ratio = 1.0)
            internal_ratios[cid] = 1.0
        else:
            internal_ratios[cid] = internal_edges[cid] / total_edges[cid]

    # Log ratio distribution
    if internal_ratios:
        ratio_values = list(internal_ratios.values())
        min_ratio = min(ratio_values)
        max_ratio = max(ratio_values)
        mean_ratio = mean(ratio_values)
        median_ratio = median(ratio_values)
        logging.info(f"Internal ratio distribution - Min: {min_ratio:.3f}, Max: {max_ratio:.3f}, Mean: {mean_ratio:.3f}, Median: {median_ratio:.3f}")
    else:
        logging.warning("No internal ratios calculated")

    return internal_ratios


def flag_sybil_clusters(internal_ratios: Dict[int, float], threshold: float = 0.8) -> Set[int]:
    """
    Flag communities as Sybil clusters based on internal ratio threshold.

    Args:
        internal_ratios: Dictionary mapping community_id to internal_ratio
        threshold: Internal ratio threshold (default 0.8 for 80%)

    Returns:
        Set of flagged community IDs
    """
    logging.info(f"Flagging Sybil clusters with threshold: {threshold}")

    # Identify communities where internal_ratio > threshold
    flagged_clusters = {
        cid for cid, ratio in internal_ratios.items()
        if ratio > threshold
    }

    # Log flagging summary
    total_clusters = len(internal_ratios)
    num_flagged = len(flagged_clusters)
    logging.info(f"Flagged {num_flagged} of {total_clusters} clusters as Sybil-suspected")

    # Validate at least 3 clusters flagged (AC 6 requirement)
    if num_flagged < 3:
        logging.warning(f"Fewer than 3 Sybil clusters detected ({num_flagged}) - algorithm may need tuning")

    return flagged_clusters


def identify_sybil_accounts(
    flagged_clusters: Set[int],
    communities: Dict[str, int],
    internal_ratios: Dict[int, float]
) -> List[Dict]:
    """
    Identify individual accounts in flagged Sybil clusters.

    Args:
        flagged_clusters: Set of flagged community IDs
        communities: Dictionary mapping account_id to community_id
        internal_ratios: Dictionary mapping community_id to internal_ratio

    Returns:
        List of dicts with account details:
        [{"account_id": str, "community_id": int, "internal_ratio": float, "sybil_suspected": bool}]
    """
    logging.info("Identifying individual Sybil accounts")

    sybil_accounts = []
    for account_id, community_id in communities.items():
        if community_id in flagged_clusters:
            sybil_accounts.append({
                "account_id": account_id,
                "community_id": community_id,
                "internal_ratio": internal_ratios[community_id],
                "sybil_suspected": True
            })

    # Log account-level summary
    total_accounts = len(communities)
    num_flagged = len(sybil_accounts)
    percentage = (num_flagged / total_accounts * 100) if total_accounts > 0 else 0
    logging.info(f"Flagged {num_flagged} of {total_accounts} accounts as Sybil-suspected ({percentage:.1f}%)")

    return sybil_accounts


def export_sybil_accounts(sybil_accounts: List[Dict], output_path: str,
                         total_clusters: int, flagged_clusters: int, threshold: float) -> None:
    """
    Export Sybil accounts to JSON file.

    Args:
        sybil_accounts: List of Sybil account dictionaries
        output_path: Path to output JSON file
        total_clusters: Total number of communities detected
        flagged_clusters: Number of flagged Sybil clusters
        threshold: Internal ratio threshold used
    """
    logging.info(f"Exporting Sybil accounts to {output_path}")

    output_data = {
        "detection_metadata": {
            "algorithm": "louvain-community-detection",
            "threshold": threshold,
            "total_clusters": total_clusters,
            "flagged_clusters": flagged_clusters,
            "timestamp": datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        },
        "sybil_accounts": sybil_accounts
    }

    with open(output_path, 'w') as f:
        json.dump(output_data, f, indent=2)

    logging.info(f"Exported {len(sybil_accounts)} Sybil accounts to {output_path}")


def apply_sybil_penalty(
    scores: Dict[str, float],
    sybil_accounts: List[Dict],
    penalty: float = 0.5,
    stakes: Dict[str, float] = None,
    staked_penalty: float = 0.9
) -> Dict[str, float]:
    """
    Apply reputation score penalty to Sybil-suspected accounts.

    Penalty factor 0.5 reduces Sybil cluster scores by 50%.
    Severe penalty to discourage bot network manipulation.

    However, staked accounts (stake_weight > 1.0) receive reduced penalty (0.9 = 10% reduction)
    since staking is a trust signal that indicates economic commitment.

    Args:
        scores: Original reputation scores dictionary
        sybil_accounts: List of Sybil account dictionaries
        penalty: Penalty multiplier for unstaked Sybil accounts (default 0.5)
        stakes: Dictionary mapping account_id to stake_weight (optional)
        staked_penalty: Penalty multiplier for staked Sybil accounts (default 0.9)

    Returns:
        Updated scores dictionary with penalties applied
    """
    logging.info(f"Applying Sybil penalty (unstaked: {penalty}, staked: {staked_penalty})")

    # Create copy of scores to avoid modifying original
    final_scores = scores.copy()

    # Extract account IDs from sybil_accounts list
    sybil_account_ids = {account["account_id"] for account in sybil_accounts}

    # Calculate average score before penalty for logging
    scores_before = [scores[acc_id] for acc_id in sybil_account_ids if acc_id in scores]
    avg_before = mean(scores_before) if scores_before else 0.0

    # Apply differential penalty to Sybil accounts
    penalized_count = 0
    staked_sybil_count = 0
    unstaked_sybil_count = 0

    for account_id in sybil_account_ids:
        if account_id in final_scores:
            original_score = final_scores[account_id]

            # Check if account is staked
            is_staked = stakes and stakes.get(account_id, 1.0) > 1.0

            # Apply appropriate penalty
            if is_staked:
                penalized_score = original_score * staked_penalty
                staked_sybil_count += 1
            else:
                penalized_score = original_score * penalty
                unstaked_sybil_count += 1

            # Ensure penalized scores remain in [0.0, 1.0] range (scores can't go negative)
            final_scores[account_id] = max(0.0, min(1.0, penalized_score))
            penalized_count += 1

    # Calculate average score after penalty for logging
    scores_after = [final_scores[acc_id] for acc_id in sybil_account_ids if acc_id in final_scores]
    avg_after = mean(scores_after) if scores_after else 0.0

    logging.info(f"Penalty applied to {penalized_count} accounts ({staked_sybil_count} staked, {unstaked_sybil_count} unstaked)")
    logging.info(f"Average score before penalty: {avg_before:.6f}, after penalty: {avg_after:.6f}")

    return final_scores


def export_final_scores(final_scores: Dict[str, float], output_path: str) -> None:
    """
    Export final reputation scores to pickle file.

    Args:
        final_scores: Final reputation scores dictionary
        output_path: Path to output pickle file
    """
    logging.info(f"Exporting final scores to {output_path}")

    try:
        with open(output_path, 'wb') as f:
            pickle.dump(final_scores, f)

        # Validate output file exists
        if not os.path.exists(output_path):
            raise FileNotFoundError(f"Failed to create output file: {output_path}")

        logging.info(f"Exported {len(final_scores)} final scores to {output_path}")

    except Exception as e:
        logging.error(f"Error exporting final scores: {e}")
        raise


def print_detection_summary(
    total_communities: int,
    flagged_clusters: Set[int],
    sybil_accounts: List[Dict],
    total_accounts: int
) -> None:
    """
    Print Sybil detection summary to stdout.

    Args:
        total_communities: Total number of communities detected
        flagged_clusters: Set of flagged community IDs
        sybil_accounts: List of Sybil account dictionaries
        total_accounts: Total number of accounts in dataset
    """
    # Calculate largest cluster size
    community_sizes = {}
    for account in sybil_accounts:
        cid = account["community_id"]
        community_sizes[cid] = community_sizes.get(cid, 0) + 1

    largest_cluster = max(community_sizes.values()) if community_sizes else 0

    num_flagged_clusters = len(flagged_clusters)
    num_flagged_accounts = len(sybil_accounts)
    percentage_flagged = (num_flagged_accounts / total_accounts * 100) if total_accounts > 0 else 0

    # Print summary
    print("\n" + "="*60)
    print("SYBIL DETECTION SUMMARY")
    print("="*60)
    print(f"Total clusters detected:        {total_communities}")
    print(f"Flagged Sybil clusters:         {num_flagged_clusters}")
    print(f"Accounts flagged as Sybil:      {num_flagged_accounts}")
    print(f"Largest cluster size:           {largest_cluster} accounts")
    print(f"Percentage of dataset flagged:  {percentage_flagged:.1f}%")
    print("="*60 + "\n")


def load_stakes(stakes_path: str) -> Dict[str, float]:
    """
    Load token stake weights from JSON file.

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

        # Handle nested structure (list of dicts with account_id and stake_weight)
        stake_weights = {}
        if isinstance(stakes_data, list):
            for entry in stakes_data:
                account_id = entry.get('account_id')
                stake_weight = entry.get('stake_weight')
                if account_id and stake_weight is not None:
                    stake_weights[account_id] = stake_weight
        else:
            # Flat dictionary format
            stake_weights = stakes_data

        logging.info(f"Loaded {len(stake_weights)} stake records")
        staked_count = sum(1 for w in stake_weights.values() if w > 1.0)
        logging.info(f"Staked accounts: {staked_count} ({staked_count/len(stake_weights)*100:.1f}%)")

        return stake_weights

    except FileNotFoundError:
        logging.warning(f"Stakes file not found: {stakes_path}, proceeding without stake data")
        return {}
    except json.JSONDecodeError as e:
        logging.warning(f"Invalid JSON in stakes file: {e}, proceeding without stake data")
        return {}
    except Exception as e:
        logging.warning(f"Failed to load stakes: {e}, proceeding without stake data")
        return {}


def main():
    """Main execution workflow for Sybil detection."""
    parser = argparse.ArgumentParser(
        description='Detect Sybil clusters in social network graph'
    )
    parser.add_argument(
        '--graph',
        type=str,
        default='../mock-data/guardian_graph.pkl',
        help='Path to NetworkX graph pickle (default: ../mock-data/guardian_graph.pkl)'
    )
    parser.add_argument(
        '--scores',
        type=str,
        default='../mock-data/reputation_scores.pkl',
        help='Path to reputation scores pickle (default: ../mock-data/reputation_scores.pkl)'
    )
    parser.add_argument(
        '--stakes',
        type=str,
        default='../mock-data/token-stakes.json',
        help='Path to token stakes JSON (default: ../mock-data/token-stakes.json)'
    )
    parser.add_argument(
        '--output-sybil',
        type=str,
        default='../mock-data/sybil_accounts.json',
        help='Path to Sybil accounts JSON output (default: ../mock-data/sybil_accounts.json)'
    )
    parser.add_argument(
        '--output-scores',
        type=str,
        default='../mock-data/reputation_scores_final.pkl',
        help='Path to final scores pickle output (default: ../mock-data/reputation_scores_final.pkl)'
    )
    parser.add_argument(
        '--threshold',
        type=float,
        default=0.8,
        help='Internal interaction threshold (default: 0.8 for 80%%)'
    )
    parser.add_argument(
        '--penalty',
        type=float,
        default=0.5,
        help='Penalty multiplier for unstaked Sybil accounts (default: 0.5)'
    )
    parser.add_argument(
        '--staked-penalty',
        type=float,
        default=0.9,
        help='Penalty multiplier for staked Sybil accounts (default: 0.9)'
    )

    args = parser.parse_args()

    try:
        # Start performance timer
        start_time = time.time()
        logging.info("Starting Sybil cluster detection")

        # Step 1: Load graph from pickle
        graph = load_graph(args.graph)

        # Step 2: Load reputation scores from pickle
        scores = load_scores(args.scores)

        # Step 3: Load token stakes (optional)
        stakes = load_stakes(args.stakes)

        # Step 4: Detect communities using Louvain algorithm
        communities = detect_communities(graph)

        # Step 5: Calculate internal interaction ratios per community
        internal_ratios = calculate_internal_ratios(graph, communities)

        # Step 6: Flag Sybil clusters (internal ratio >0.8)
        flagged_clusters = flag_sybil_clusters(internal_ratios, threshold=args.threshold)

        # Step 7: Identify individual Sybil accounts
        sybil_accounts = identify_sybil_accounts(flagged_clusters, communities, internal_ratios)

        # Step 8: Export Sybil accounts to JSON
        export_sybil_accounts(
            sybil_accounts,
            args.output_sybil,
            total_clusters=len(internal_ratios),
            flagged_clusters=len(flagged_clusters),
            threshold=args.threshold
        )

        # Step 9: Apply penalty to Sybil account scores (with differential treatment for staked accounts)
        final_scores = apply_sybil_penalty(
            scores,
            sybil_accounts,
            penalty=args.penalty,
            stakes=stakes,
            staked_penalty=args.staked_penalty
        )

        # Step 10: Export final scores to pickle
        export_final_scores(final_scores, args.output_scores)

        # Step 10: Print detection summary
        print_detection_summary(
            total_communities=len(internal_ratios),
            flagged_clusters=flagged_clusters,
            sybil_accounts=sybil_accounts,
            total_accounts=len(scores)
        )

        # Stop performance timer and log execution time
        elapsed = time.time() - start_time
        logging.info(f"Execution time: {elapsed:.2f} seconds")

        if elapsed > 60:
            logging.warning(f"Performance slower than expected: {elapsed:.2f}s")

        logging.info("✅ Sybil detection completed successfully")
        sys.exit(0)

    except FileNotFoundError as e:
        logging.error(f"Input file not found: {e}")
        sys.exit(1)
    except Exception as e:
        logging.error(f"Unexpected error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
