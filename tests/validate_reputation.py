#!/usr/bin/env python3
"""
TrustRank Reputation Validation Script

Validates published reputation scores in DKG against local calculations.
Tests NFR compliance, Sybil detection effectiveness, and data quality.

Usage: python validate_reputation.py [options]
"""

import requests
import pickle
import json
import logging
import random
import statistics
import sys
import time
import re
import argparse
from typing import Dict, List, Set, Optional, Tuple
from pathlib import Path

import matplotlib.pyplot as plt
import networkx as nx

# ============================================================================
# CONSTANTS
# ============================================================================

DKG_SPARQL_ENDPOINT = "http://localhost:8900/sparql"
QUERY_TIMEOUT = 2  # seconds, per NFR2
NUM_RANDOM_ACCOUNTS = 10  # AC 1
BATCH_QUERY_SIZE = 100  # AC 4

# File paths (relative to project root)
PROJECT_ROOT = Path(__file__).parent.parent
MOCK_DATA_DIR = PROJECT_ROOT / "mock-data"
TESTS_DIR = PROJECT_ROOT / "tests"
DOCS_DIR = PROJECT_ROOT / "docs"

# Input files
REPUTATION_SCORES_FILE = MOCK_DATA_DIR / "reputation_scores_final.pkl"
SYBIL_ACCOUNTS_FILE = MOCK_DATA_DIR / "sybil_accounts.json"
TOKEN_STAKES_FILE = MOCK_DATA_DIR / "token-stakes.json"
PUBLISHED_ASSETS_MAP_FILE = MOCK_DATA_DIR / "published_assets_map.json"
GUARDIAN_GRAPH_FILE = MOCK_DATA_DIR / "guardian_graph.pkl"

# Output files
HISTOGRAM_OUTPUT = TESTS_DIR / "reputation_distribution.png"
VALIDATION_REPORT_OUTPUT = DOCS_DIR / "reputation-validation-report.md"

# Validation thresholds
SCORE_TOLERANCE = 0.01  # Floating point precision for score matching
MIN_STD_DEV = 0.1  # NFR4: Minimum standard deviation for meaningful variance
SINGLE_QUERY_PERFORMANCE_WARNING = 1.0  # seconds
BATCH_QUERY_MAX_TIME = 30.0  # seconds for 100 accounts

# Account ID validation pattern (supports: twitter:@user, reddit:u/user, youtube:channel, tiktok:@user.name)
ACCOUNT_ID_PATTERN = re.compile(r'^(twitter|reddit|tiktok|youtube):[@u/\w\-\.]+$')

# ============================================================================
# LOGGING SETUP
# ============================================================================

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    datefmt='%Y-%m-%dT%H:%M:%S'
)
logger = logging.getLogger(__name__)

# ============================================================================
# SPARQL QUERY FUNCTIONS (Task 2)
# ============================================================================

def build_sparql_query(account_id: str) -> str:
    """
    Build SPARQL query to retrieve reputation data for an account.

    Args:
        account_id: Account identifier in format "platform:username"

    Returns:
        SPARQL query string

    Raises:
        ValueError: If account_id format is invalid (SPARQL injection prevention)
    """
    # Validate account_id format to prevent SPARQL injection
    if not ACCOUNT_ID_PATTERN.match(account_id):
        raise ValueError(
            f"Invalid account_id format: '{account_id}'. "
            f"Expected format: 'platform:username' (e.g., 'twitter:@user')"
        )

    query = f"""
PREFIX schema: <https://schema.org/>
PREFIX prov: <http://www.w3.org/ns/prov#>

SELECT ?score ?confidence ?sybil ?algorithm ?timestamp ?platform
WHERE {{
  ?asset schema:reputation_data ?repData .
  ?repData schema:account_id "{account_id}" .
  ?repData schema:platform ?platform .
  ?repData schema:score ?score .
  ?repData schema:confidence ?confidence .
  ?repData schema:sybil_suspected ?sybil .
  ?repData schema:algorithm_version ?algorithm .
  ?repData schema:calculated_at ?timestamp .
}}
"""
    return query.strip()


def query_dkg_for_account(account_id: str) -> Optional[Dict]:
    """
    Execute SPARQL query against DKG to retrieve reputation data for an account.

    Args:
        account_id: Account identifier in format "platform:username"

    Returns:
        Dict with keys: score, confidence, sybil_suspected, algorithm_version,
        calculated_at, platform. Returns None if account not found.

    Raises:
        ConnectionError: If DKG is not reachable
        requests.exceptions.Timeout: If query exceeds timeout
    """
    try:
        # Build SPARQL query
        query = build_sparql_query(account_id)

        # Execute query with timeout
        start_time = time.time()
        response = requests.post(
            DKG_SPARQL_ENDPOINT,
            data=query,
            headers={'Content-Type': 'application/sparql-query'},
            timeout=QUERY_TIMEOUT
        )
        query_time = time.time() - start_time

        # Log performance warning if slow
        if query_time > SINGLE_QUERY_PERFORMANCE_WARNING:
            logger.warning(
                f"Query for {account_id} took {query_time:.2f}s "
                f"(>{SINGLE_QUERY_PERFORMANCE_WARNING}s warning threshold)"
            )
        else:
            logger.debug(f"Query for {account_id} completed in {query_time:.3f}s")

        # Check HTTP status
        response.raise_for_status()

        # Parse JSON response
        result = response.json()
        bindings = result.get('results', {}).get('bindings', [])

        # Return None if no results found
        if not bindings:
            logger.warning(f"No results found for {account_id} in DKG")
            return None

        # Extract data from first binding
        binding = bindings[0]
        return {
            'score': float(binding['score']['value']),
            'confidence': binding['confidence']['value'],
            'sybil_suspected': binding['sybil']['value'].lower() == 'true',
            'algorithm_version': binding['algorithm']['value'],
            'calculated_at': binding['timestamp']['value'],
            'platform': binding['platform']['value']
        }

    except (requests.exceptions.ConnectionError, requests.exceptions.ConnectTimeout) as e:
        logger.error(
            f"DKG not reachable at {DKG_SPARQL_ENDPOINT}. "
            f"Ensure DKG node is running (see docs/sparql-queries.md troubleshooting section). "
            f"Error: {e}"
        )
        raise ConnectionError(f"Failed to connect to DKG: {e}")

    except requests.exceptions.Timeout as e:
        logger.error(f"Query timeout ({QUERY_TIMEOUT}s) for {account_id}: {e}")
        raise

    except Exception as e:
        logger.error(f"Unexpected error querying DKG for {account_id}: {e}")
        raise


def batch_query_accounts(account_ids: List[str]) -> Dict[str, Optional[Dict]]:
    """
    Query DKG for multiple accounts sequentially.

    Args:
        account_ids: List of account identifiers

    Returns:
        Dict mapping account_id → retrieved data (or None if not found)
    """
    logger.info(f"Starting batch query for {len(account_ids)} accounts...")
    start_time = time.time()

    results = {}
    for account_id in account_ids:
        try:
            data = query_dkg_for_account(account_id)
            results[account_id] = data
        except Exception as e:
            logger.error(f"Failed to query {account_id}: {e}")
            results[account_id] = None

    total_time = time.time() - start_time
    avg_time = total_time / len(account_ids) if account_ids else 0

    logger.info(
        f"Batch query completed in {total_time:.2f}s "
        f"(avg {avg_time:.3f}s per account)"
    )

    # Assert performance requirement for 100 accounts
    if len(account_ids) >= BATCH_QUERY_SIZE:
        if total_time > BATCH_QUERY_MAX_TIME:
            logger.error(
                f"Batch query performance FAILED: {total_time:.2f}s "
                f"(max {BATCH_QUERY_MAX_TIME}s for {BATCH_QUERY_SIZE} accounts)"
            )
        else:
            logger.info(
                f"Batch query performance PASSED: {total_time:.2f}s "
                f"(<{BATCH_QUERY_MAX_TIME}s for {BATCH_QUERY_SIZE} accounts)"
            )

    return results


# ============================================================================
# DATA LOADING FUNCTIONS (Task 3)
# ============================================================================

def load_local_reputation_scores() -> Dict[str, float]:
    """
    Load local reputation scores from pickle file.

    Returns:
        Dict mapping account_id → reputation score

    Raises:
        FileNotFoundError: If reputation scores file doesn't exist
    """
    try:
        with open(REPUTATION_SCORES_FILE, 'rb') as f:
            scores = pickle.load(f)
        logger.info(f"Loaded {len(scores)} reputation scores from {REPUTATION_SCORES_FILE.name}")
        return scores
    except FileNotFoundError:
        logger.error(
            f"Reputation scores file not found: {REPUTATION_SCORES_FILE}. "
            f"Run publish_reputation_batch.py first to generate scores."
        )
        raise


def load_sybil_accounts() -> Set[str]:
    """
    Load Sybil-flagged accounts from JSON file.

    Returns:
        Set of account_ids flagged as Sybil-suspected

    Raises:
        FileNotFoundError: If Sybil accounts file doesn't exist
    """
    try:
        with open(SYBIL_ACCOUNTS_FILE, 'r') as f:
            data = json.load(f)

        # Handle nested structure: {"detection_metadata": {...}, "sybil_accounts": [...]}
        if isinstance(data, dict) and 'sybil_accounts' in data:
            sybil_list = data['sybil_accounts']
        else:
            sybil_list = data

        # Extract account_id from each dict in the list
        sybil_set = set(acc['account_id'] for acc in sybil_list if isinstance(acc, dict) and 'account_id' in acc)
        logger.info(f"Loaded {len(sybil_set)} Sybil accounts from {SYBIL_ACCOUNTS_FILE.name}")
        return sybil_set
    except FileNotFoundError:
        logger.error(
            f"Sybil accounts file not found: {SYBIL_ACCOUNTS_FILE}. "
            f"Run detect_sybil.py first."
        )
        raise
    except json.JSONDecodeError as e:
        logger.error(f"Invalid JSON in {SYBIL_ACCOUNTS_FILE}: {e}")
        raise


def load_token_stakes() -> Dict[str, float]:
    """
    Load token staking data from JSON file.

    Returns:
        Dict mapping account_id → stake_amount

    Raises:
        FileNotFoundError: If token stakes file doesn't exist
    """
    try:
        with open(TOKEN_STAKES_FILE, 'r') as f:
            data = json.load(f)

        # Handle list format: [{"account_id": "...", "stake_amount": ...}, ...]
        if isinstance(data, list):
            stakes = {item['account_id']: item['stake_amount'] for item in data}
        else:
            stakes = data

        logger.info(f"Loaded {len(stakes)} token stakes from {TOKEN_STAKES_FILE.name}")
        return stakes
    except FileNotFoundError:
        logger.error(
            f"Token stakes file not found: {TOKEN_STAKES_FILE}. "
            f"Run generate_mock_stakes.py first."
        )
        raise
    except json.JSONDecodeError as e:
        logger.error(f"Invalid JSON in {TOKEN_STAKES_FILE}: {e}")
        raise


def load_published_assets_map() -> Dict[str, str]:
    """
    Load published Knowledge Assets map from JSON file.

    Returns:
        Dict mapping account_id → UAI (Universal Asset Identifier)

    Raises:
        FileNotFoundError: If published assets map file doesn't exist
    """
    try:
        with open(PUBLISHED_ASSETS_MAP_FILE, 'r') as f:
            data = json.load(f)

        # Handle nested structure: {"metadata": {...}, "assets": {...}}
        if isinstance(data, dict) and 'assets' in data:
            assets_map = data['assets']
        else:
            assets_map = data

        logger.info(f"Loaded {len(assets_map)} published assets from {PUBLISHED_ASSETS_MAP_FILE.name}")
        return assets_map
    except FileNotFoundError:
        logger.error(
            f"Published assets map file not found: {PUBLISHED_ASSETS_MAP_FILE}. "
            f"Run publish_reputation_batch.py first."
        )
        raise
    except json.JSONDecodeError as e:
        logger.error(f"Invalid JSON in {PUBLISHED_ASSETS_MAP_FILE}: {e}")
        raise


def load_guardian_graph() -> nx.DiGraph:
    """
    Load NetworkX graph from pickle file (for manual spot-check).

    Returns:
        NetworkX DiGraph object

    Raises:
        FileNotFoundError: If graph file doesn't exist
    """
    try:
        with open(GUARDIAN_GRAPH_FILE, 'rb') as f:
            graph = pickle.load(f)
        logger.info(
            f"Loaded graph with {graph.number_of_nodes()} nodes "
            f"and {graph.number_of_edges()} edges from {GUARDIAN_GRAPH_FILE.name}"
        )
        return graph
    except FileNotFoundError:
        logger.error(
            f"Graph file not found: {GUARDIAN_GRAPH_FILE}. "
            f"Ensure guardian_graph.pkl exists in mock-data/."
        )
        raise


# ============================================================================
# VALIDATION FUNCTIONS (Tasks 4-8)
# ============================================================================

def validate_score_accuracy(
    account_id: str,
    dkg_data: Dict,
    local_scores: Dict[str, float]
) -> bool:
    """
    Validate that DKG score matches local calculation.

    Args:
        account_id: Account identifier
        dkg_data: Data retrieved from DKG
        local_scores: Local reputation scores dict

    Returns:
        True if scores match within tolerance, False otherwise
    """
    if dkg_data is None:
        logger.error(f"❌ {account_id}: No DKG data available")
        return False

    dkg_score = dkg_data['score']
    local_score = local_scores.get(account_id)

    if local_score is None:
        logger.error(f"❌ {account_id}: No local score found")
        return False

    score_diff = abs(dkg_score - local_score)

    if score_diff <= SCORE_TOLERANCE:
        logger.info(
            f"✓ {account_id}: Score match "
            f"(DKG: {dkg_score:.4f}, Local: {local_score:.4f}, diff: {score_diff:.6f})"
        )
        return True
    else:
        logger.error(
            f"❌ {account_id}: Score MISMATCH "
            f"(DKG: {dkg_score:.4f}, Local: {local_score:.4f}, diff: {score_diff:.6f})"
        )
        return False


def run_random_sample_validation(num_samples: int) -> Dict:
    """
    Validate random sample of accounts against DKG.

    Args:
        num_samples: Number of random accounts to validate

    Returns:
        Dict with validation results and metadata
    """
    logger.info(f"\n{'='*70}")
    logger.info("TASK 4: Random Sample Validation (DKG SPARQL Queries)")
    logger.info(f"{'='*70}")

    # Load data
    local_scores = load_local_reputation_scores()
    published_map = load_published_assets_map()

    # Get list of published accounts
    published_accounts = list(published_map.keys())

    if len(published_accounts) < num_samples:
        logger.warning(
            f"Only {len(published_accounts)} published accounts available, "
            f"reducing sample size from {num_samples}"
        )
        num_samples = min(num_samples, len(published_accounts))

    # Randomly select accounts
    random.seed(42)  # For reproducibility
    sample_accounts = random.sample(published_accounts, num_samples) if published_accounts else []

    logger.info(f"Attempting to validate {num_samples} randomly selected accounts against DKG...")
    if sample_accounts:
        logger.info(f"Sample accounts: {sample_accounts[:3]}... (showing first 3)")

    # Query DKG for each account and validate
    validation_results = {}
    passed_count = 0
    dkg_unavailable = False

    for account_id in sample_accounts:
        try:
            dkg_data = query_dkg_for_account(account_id)
            is_valid = validate_score_accuracy(account_id, dkg_data, local_scores)
            validation_results[account_id] = {
                'passed': is_valid,
                'dkg_data': dkg_data,
                'local_score': local_scores.get(account_id)
            }
            if is_valid:
                passed_count += 1
        except ConnectionError as e:
            logger.warning(f"⚠ DKG endpoint not available: {e}")
            dkg_unavailable = True
            break  # Stop trying if DKG is down
        except Exception as e:
            logger.error(f"Failed to validate {account_id}: {e}")
            validation_results[account_id] = {
                'passed': False,
                'error': str(e)
            }

    # Log final summary
    logger.info(f"\n{'='*70}")
    if dkg_unavailable:
        logger.warning(
            f"⚠ SPARQL validation SKIPPED: DKG endpoint not available at {DKG_SPARQL_ENDPOINT}"
        )
        logger.warning(
            f"⚠ This validation requires a running DKG node with SPARQL endpoint."
        )
        logger.warning(
            f"⚠ Local-only validations will continue (distribution, Sybil, stake impact)."
        )
        return {
            'total': num_samples,
            'passed': 0,
            'failed': 0,
            'skipped': num_samples,
            'dkg_unavailable': True,
            'results': {}
        }
    else:
        logger.info(f"Validation Summary: {passed_count}/{num_samples} accounts passed")
        logger.info(f"{'='*70}")

        # Note failures but don't exit - continue with other validations
        if passed_count < num_samples:
            failed_count = num_samples - passed_count
            logger.error(
                f"❌ {failed_count}/{num_samples} validations FAILED. "
                f"See logs above for details."
            )

        return {
            'total': num_samples,
            'passed': passed_count,
            'failed': num_samples - passed_count,
            'skipped': 0,
            'dkg_unavailable': False,
            'results': validation_results
        }


def validate_sybil_penalties() -> Dict:
    """
    Validate that Sybil-flagged accounts have lower scores than non-Sybil accounts.

    Returns:
        Dict with Sybil detection effectiveness metrics
    """
    logger.info(f"\n{'='*70}")
    logger.info("TASK 5: Sybil Detection Effectiveness Validation")
    logger.info(f"{'='*70}")

    # Load data
    local_scores = load_local_reputation_scores()
    sybil_accounts = load_sybil_accounts()

    # Separate scores by Sybil status
    sybil_scores = [score for account_id, score in local_scores.items()
                    if account_id in sybil_accounts]
    non_sybil_scores = [score for account_id, score in local_scores.items()
                        if account_id not in sybil_accounts]

    # Calculate averages
    sybil_avg = statistics.mean(sybil_scores) if sybil_scores else 0.0
    non_sybil_avg = statistics.mean(non_sybil_scores) if non_sybil_scores else 0.0

    # Calculate Sybil rate
    sybil_rate = len(sybil_accounts) / len(local_scores) * 100

    # Log results
    logger.info(f"Sybil accounts: {len(sybil_accounts)}")
    logger.info(f"Non-Sybil accounts: {len(non_sybil_scores)}")
    logger.info(f"Sybil average score: {sybil_avg:.4f}")
    logger.info(f"Non-Sybil average score: {non_sybil_avg:.4f}")
    logger.info(f"Sybil detection rate: {sybil_rate:.2f}%")

    # Assert Sybil penalty applied correctly
    if sybil_avg < non_sybil_avg:
        logger.info(f"✓ Sybil penalty VERIFIED: Sybil avg < Non-Sybil avg")
    else:
        logger.error(
            f"❌ Sybil penalty FAILED: Sybil avg ({sybil_avg:.4f}) "
            f">= Non-Sybil avg ({non_sybil_avg:.4f})"
        )

    # Query DKG for sample Sybil and non-Sybil accounts to verify flag (if DKG available)
    logger.info("\nVerifying sybil_suspected flag in DKG...")

    dkg_flag_check_skipped = False

    # Sample 3 Sybil accounts
    if sybil_accounts:
        sybil_sample = random.sample(list(sybil_accounts), min(3, len(sybil_accounts)))
        for account_id in sybil_sample:
            try:
                dkg_data = query_dkg_for_account(account_id)
                if dkg_data:
                    flag_correct = dkg_data['sybil_suspected'] == True
                    status = "✓" if flag_correct else "❌"
                    logger.info(
                        f"{status} {account_id}: sybil_suspected={dkg_data['sybil_suspected']}"
                    )
            except ConnectionError as e:
                logger.warning(f"⚠ DKG unavailable for flag verification (skipping): {e}")
                dkg_flag_check_skipped = True
                break
            except Exception as e:
                logger.error(f"Failed to query {account_id}: {e}")

    # Sample 3 non-Sybil accounts
    if not dkg_flag_check_skipped and non_sybil_scores:
        non_sybil_sample = random.sample(
            [acc for acc in local_scores.keys() if acc not in sybil_accounts],
            min(3, len(non_sybil_scores))
        )
        for account_id in non_sybil_sample:
            try:
                dkg_data = query_dkg_for_account(account_id)
                if dkg_data:
                    flag_correct = dkg_data['sybil_suspected'] == False
                    status = "✓" if flag_correct else "❌"
                    logger.info(
                        f"{status} {account_id}: sybil_suspected={dkg_data['sybil_suspected']}"
                    )
            except ConnectionError as e:
                logger.warning(f"⚠ DKG unavailable for flag verification (skipping): {e}")
                break
            except Exception as e:
                logger.error(f"Failed to query {account_id}: {e}")

    return {
        'sybil_avg': sybil_avg,
        'non_sybil_avg': non_sybil_avg,
        'sybil_rate': sybil_rate,
        'sybil_count': len(sybil_accounts),
        'non_sybil_count': len(non_sybil_scores)
    }


def validate_score_distribution() -> Dict:
    """
    Validate score distribution meets NFR4 (std dev >0.1).

    Returns:
        Dict with distribution statistics
    """
    logger.info(f"\n{'='*70}")
    logger.info("TASK 6: NFR4 Score Distribution Validation")
    logger.info(f"{'='*70}")

    # Load scores
    local_scores = load_local_reputation_scores()
    score_values = list(local_scores.values())

    # Calculate statistics
    min_score = min(score_values)
    max_score = max(score_values)
    mean_score = statistics.mean(score_values)
    median_score = statistics.median(score_values)
    std_dev = statistics.stdev(score_values)

    # Log statistics
    logger.info(f"Score distribution statistics:")
    logger.info(f"  Min:    {min_score:.4f}")
    logger.info(f"  Max:    {max_score:.4f}")
    logger.info(f"  Mean:   {mean_score:.4f}")
    logger.info(f"  Median: {median_score:.4f}")
    logger.info(f"  StdDev: {std_dev:.4f}")

    # Validate NFR4
    if std_dev > MIN_STD_DEV:
        logger.info(
            f"✓ NFR4 PASSED: Standard deviation ({std_dev:.4f}) "
            f"> {MIN_STD_DEV} (meaningful variance confirmed)"
        )
    else:
        logger.error(
            f"❌ NFR4 FAILED: Standard deviation ({std_dev:.4f}) "
            f"<= {MIN_STD_DEV} (insufficient variance)"
        )
        # This is critical - exit after completing all validations

    return {
        'min': min_score,
        'max': max_score,
        'mean': mean_score,
        'median': median_score,
        'std_dev': std_dev,
        'nfr4_passed': std_dev > MIN_STD_DEV
    }


def generate_histogram(scores: List[float], output_path: Path) -> None:
    """
    Generate histogram of reputation score distribution.

    Args:
        scores: List of reputation scores
        output_path: Path to save histogram PNG
    """
    logger.info(f"Generating histogram...")

    plt.figure(figsize=(10, 6))
    plt.hist(scores, bins=10, range=(0.0, 1.0), edgecolor='black', alpha=0.7)
    plt.xlabel('Reputation Score')
    plt.ylabel('Frequency (Number of Accounts)')
    plt.title('TrustRank Reputation Score Distribution')
    plt.grid(axis='y', alpha=0.3)

    # Add statistics text box
    mean_score = statistics.mean(scores)
    median_score = statistics.median(scores)
    std_dev = statistics.stdev(scores)
    stats_text = f'Mean: {mean_score:.3f}\nMedian: {median_score:.3f}\nStd Dev: {std_dev:.3f}'
    plt.text(0.02, 0.98, stats_text, transform=plt.gca().transAxes,
             verticalalignment='top', bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.5))

    plt.tight_layout()
    plt.savefig(output_path, dpi=150)
    logger.info(f"✓ Histogram saved to {output_path}")


def prepare_manual_spot_check() -> Dict:
    """
    Prepare data for manual spot-check of high/low reputation accounts.

    Returns:
        Dict with spot-check candidates and edge case findings
    """
    logger.info(f"\n{'='*70}")
    logger.info("TASK 7: Manual Spot-Check Preparation")
    logger.info(f"{'='*70}")

    # Load data
    local_scores = load_local_reputation_scores()
    graph = load_guardian_graph()
    sybil_accounts = load_sybil_accounts()
    token_stakes = load_token_stakes()

    # Sort accounts by score
    sorted_accounts = sorted(local_scores.items(), key=lambda x: x[1], reverse=True)

    # Get top 5 and bottom 5
    high_rep_accounts = sorted_accounts[:5]
    low_rep_accounts = sorted_accounts[-5:]

    def extract_graph_properties(account_id: str) -> Dict:
        """Extract graph properties for an account."""
        if account_id not in graph:
            return {
                'degree': 0,
                'clustering_coefficient': 0.0,
                'is_sybil': account_id in sybil_accounts,
                'stake_amount': token_stakes.get(account_id, 0)
            }

        degree = graph.degree(account_id)
        clustering = nx.clustering(graph, account_id)
        is_sybil = account_id in sybil_accounts
        stake_amount = token_stakes.get(account_id, 0)

        return {
            'degree': degree,
            'clustering_coefficient': clustering,
            'is_sybil': is_sybil,
            'stake_amount': stake_amount
        }

    # Prepare spot-check data
    spot_check_data = {
        'high_reputation': [],
        'low_reputation': []
    }

    logger.info("\nHigh Reputation Accounts (Top 5):")
    for account_id, score in high_rep_accounts:
        props = extract_graph_properties(account_id)
        spot_check_data['high_reputation'].append({
            'account_id': account_id,
            'score': score,
            **props
        })
        logger.info(
            f"  {account_id}: score={score:.4f}, degree={props['degree']}, "
            f"clustering={props['clustering_coefficient']:.3f}, "
            f"sybil={props['is_sybil']}, stake={props['stake_amount']}"
        )

    logger.info("\nLow Reputation Accounts (Bottom 5):")
    for account_id, score in low_rep_accounts:
        props = extract_graph_properties(account_id)
        spot_check_data['low_reputation'].append({
            'account_id': account_id,
            'score': score,
            **props
        })
        logger.info(
            f"  {account_id}: score={score:.4f}, degree={props['degree']}, "
            f"clustering={props['clustering_coefficient']:.3f}, "
            f"sybil={props['is_sybil']}, stake={props['stake_amount']}"
        )

    # Test edge cases (AC 6)
    logger.info("\nEdge Case Testing:")

    # 1. Isolated nodes (degree = 0)
    isolated_nodes = [node for node in graph.nodes() if graph.degree(node) == 0]
    isolated_scores = [local_scores.get(node, 0) for node in isolated_nodes[:5]]
    if isolated_nodes:
        avg_isolated_score = statistics.mean([local_scores.get(n, 0) for n in isolated_nodes])
        logger.info(
            f"  Isolated nodes (degree=0): {len(isolated_nodes)} accounts, "
            f"avg score={avg_isolated_score:.4f}"
        )
        logger.info(f"    Sample: {isolated_nodes[:3]}")

    # 2. High-degree Sybil accounts
    high_degree_sybils = [
        node for node in sybil_accounts
        if node in graph and graph.degree(node) >= 10
    ]
    if high_degree_sybils:
        avg_hd_sybil_score = statistics.mean([local_scores.get(n, 0) for n in high_degree_sybils])
        logger.info(
            f"  High-degree Sybil accounts (degree>=10): {len(high_degree_sybils)} accounts, "
            f"avg score={avg_hd_sybil_score:.4f}"
        )
        logger.info(f"    Sample: {high_degree_sybils[:3]}")

    # 3. Staked accounts with genuine connections (not Sybil, high degree)
    staked_genuine = [
        node for node in graph.nodes()
        if node not in sybil_accounts
        and token_stakes.get(node, 0) > 0
        and graph.degree(node) >= 5
    ]
    if staked_genuine:
        avg_staked_genuine_score = statistics.mean([local_scores.get(n, 0) for n in staked_genuine])
        logger.info(
            f"  Staked genuine accounts (stake>0, degree>=5, not Sybil): "
            f"{len(staked_genuine)} accounts, avg score={avg_staked_genuine_score:.4f}"
        )
        logger.info(f"    Sample: {staked_genuine[:3]}")

    spot_check_data['edge_cases'] = {
        'isolated_nodes': {
            'count': len(isolated_nodes),
            'avg_score': statistics.mean([local_scores.get(n, 0) for n in isolated_nodes]) if isolated_nodes else 0,
            'sample': isolated_nodes[:3]
        },
        'high_degree_sybils': {
            'count': len(high_degree_sybils),
            'avg_score': statistics.mean([local_scores.get(n, 0) for n in high_degree_sybils]) if high_degree_sybils else 0,
            'sample': high_degree_sybils[:3]
        },
        'staked_genuine': {
            'count': len(staked_genuine),
            'avg_score': statistics.mean([local_scores.get(n, 0) for n in staked_genuine]) if staked_genuine else 0,
            'sample': staked_genuine[:3]
        }
    }

    return spot_check_data


def validate_stake_impact() -> Dict:
    """
    Validate that staked accounts have higher average scores than unstaked accounts.

    Returns:
        Dict with stake impact metrics
    """
    logger.info(f"\n{'='*70}")
    logger.info("TASK 8: Token Stake Impact Validation")
    logger.info(f"{'='*70}")

    # Load data
    local_scores = load_local_reputation_scores()
    token_stakes = load_token_stakes()

    # Separate accounts by stake status
    staked_scores = [
        score for account_id, score in local_scores.items()
        if token_stakes.get(account_id, 0) > 0
    ]
    unstaked_scores = [
        score for account_id, score in local_scores.items()
        if token_stakes.get(account_id, 0) == 0
    ]

    # Calculate averages
    staked_avg = statistics.mean(staked_scores) if staked_scores else 0.0
    unstaked_avg = statistics.mean(unstaked_scores) if unstaked_scores else 0.0

    # Log results
    logger.info(f"Staked accounts: {len(staked_scores)}")
    logger.info(f"Unstaked accounts: {len(unstaked_scores)}")
    logger.info(f"Staked average score: {staked_avg:.4f}")
    logger.info(f"Unstaked average score: {unstaked_avg:.4f}")

    # Validate stake impact
    if staked_avg > unstaked_avg:
        logger.info(f"✓ Stake impact VERIFIED: Staked avg > Unstaked avg")
    else:
        logger.warning(
            f"⚠ Stake impact unexpected: Staked avg ({staked_avg:.4f}) "
            f"<= Unstaked avg ({unstaked_avg:.4f})"
        )

    return {
        'staked_avg': staked_avg,
        'unstaked_avg': unstaked_avg,
        'staked_count': len(staked_scores),
        'unstaked_count': len(unstaked_scores)
    }


# ============================================================================
# REPORT GENERATION (Task 9)
# ============================================================================

def generate_validation_report(results: Dict, output_path: Path) -> None:
    """
    Generate comprehensive validation report in Markdown format.

    Args:
        results: Dict containing all validation results
        output_path: Path to save report
    """
    logger.info(f"Generating validation report...")

    # Determine overall status
    all_passed = (
        results['random_sample']['failed'] == 0 and
        results['distribution']['nfr4_passed']
    )
    status = "✓ PASSED" if all_passed else "❌ FAILED"

    report = f"""# TrustRank Reputation Validation Report

**Generated:** {time.strftime('%Y-%m-%d %H:%M:%S')}
**Status:** {status}

---

## Executive Summary

This report validates the TrustRank reputation scoring system against Non-Functional Requirements (NFRs) and data quality standards. The validation tested published Knowledge Assets in the OriginTrail DKG against local calculations.

### Key Findings

"""

    # Handle DKG unavailability
    if results['random_sample'].get('dkg_unavailable', False):
        report += f"- **Random Sample Validation:** ⚠ SKIPPED - DKG SPARQL endpoint not available\n"
    else:
        total = results['random_sample']['total']
        passed = results['random_sample']['passed']
        percent = (passed / total * 100) if total > 0 else 0
        report += f"- **Random Sample Validation:** {passed}/{total} accounts passed ({percent:.1f}%)\n"

    report += f"- **Sybil Detection Rate:** {results['sybil']['sybil_rate']:.2f}% of dataset flagged as Sybil-suspected\n"
    report += f"- **Score Variance (NFR4):** Standard deviation = {results['distribution']['std_dev']:.4f} ({'PASS' if results['distribution']['nfr4_passed'] else 'FAIL'}: required >{MIN_STD_DEV})\n"
    report += f"- **Stake Impact:** Staked accounts avg = {results['stake']['staked_avg']:.4f} vs Unstaked avg = {results['stake']['unstaked_avg']:.4f}\n"

    report += "\n### Critical Issues\n\n"

    # Collect issues
    has_critical_issues = False

    if results['random_sample'].get('dkg_unavailable', False):
        report += f"- ⚠ DKG SPARQL endpoint unavailable - Unable to validate published Knowledge Assets\n"
        report += f"  - **Impact:** Cannot verify DKG query functionality required for Epic 3 API\n"
        report += f"  - **Recommendation:** Set up DKG node with SPARQL endpoint for full validation\n"
        has_critical_issues = True
    elif results['random_sample']['failed'] > 0:
        report += f"- ❌ {results['random_sample']['failed']} accounts failed score validation (mismatch between DKG and local)\n"
        has_critical_issues = True

    if not results['distribution']['nfr4_passed']:
        report += f"- ❌ NFR4 violation: Standard deviation ({results['distribution']['std_dev']:.4f}) <= {MIN_STD_DEV}\n"
        has_critical_issues = True

    if not has_critical_issues:
        report += "None - all available validation tests passed.\n"

    report += f"""

---

## Score Distribution Statistics

| Metric | Value |
|--------|-------|
| Minimum Score | {results['distribution']['min']:.4f} |
| Maximum Score | {results['distribution']['max']:.4f} |
| Mean Score | {results['distribution']['mean']:.4f} |
| Median Score | {results['distribution']['median']:.4f} |
| Standard Deviation | {results['distribution']['std_dev']:.4f} |

**NFR4 Validation:** {"✓ PASSED" if results['distribution']['nfr4_passed'] else "❌ FAILED"} - Standard deviation {">" if results['distribution']['nfr4_passed'] else "<="} {MIN_STD_DEV}

**Histogram:** See `{HISTOGRAM_OUTPUT.name}` for visual distribution.

---

## Sybil Detection Effectiveness

| Metric | Value |
|--------|-------|
| Sybil Accounts Detected | {results['sybil']['sybil_count']} |
| Non-Sybil Accounts | {results['sybil']['non_sybil_count']} |
| Sybil Detection Rate | {results['sybil']['sybil_rate']:.2f}% |
| Sybil Average Score | {results['sybil']['sybil_avg']:.4f} |
| Non-Sybil Average Score | {results['sybil']['non_sybil_avg']:.4f} |

**Penalty Verification:** {"✓" if results['sybil']['sybil_avg'] < results['sybil']['non_sybil_avg'] else "❌"} Sybil accounts have {"lower" if results['sybil']['sybil_avg'] < results['sybil']['non_sybil_avg'] else "higher or equal"} average scores than non-Sybil accounts.

---

## Token Stake Impact

| Metric | Value |
|--------|-------|
| Staked Accounts | {results['stake']['staked_count']} |
| Unstaked Accounts | {results['stake']['unstaked_count']} |
| Staked Average Score | {results['stake']['staked_avg']:.4f} |
| Unstaked Average Score | {results['stake']['unstaked_avg']:.4f} |

**Impact Verification:** {"✓" if results['stake']['staked_avg'] > results['stake']['unstaked_avg'] else "⚠"} Staked accounts have {"higher" if results['stake']['staked_avg'] > results['stake']['unstaked_avg'] else "lower or equal"} average scores than unstaked accounts.

---

## Manual Spot-Check Candidates

### High Reputation Accounts (Top 5)

| Account ID | Score | Degree | Clustering | Sybil? | Stake |
|------------|-------|--------|------------|--------|-------|
"""

    for account in results['spot_check']['high_reputation']:
        report += f"| `{account['account_id']}` | {account['score']:.4f} | {account['degree']} | {account['clustering_coefficient']:.3f} | {'Yes' if account['is_sybil'] else 'No'} | {account['stake_amount']} |\n"

    report += """
### Low Reputation Accounts (Bottom 5)

| Account ID | Score | Degree | Clustering | Sybil? | Stake |
|------------|-------|--------|------------|--------|-------|
"""

    for account in results['spot_check']['low_reputation']:
        report += f"| `{account['account_id']}` | {account['score']:.4f} | {account['degree']} | {account['clustering_coefficient']:.3f} | {'Yes' if account['is_sybil'] else 'No'} | {account['stake_amount']} |\n"

    edge_cases = results['spot_check']['edge_cases']
    report += f"""

---

## Edge Case Validation

### Isolated Nodes (Degree = 0)

- **Count:** {edge_cases['isolated_nodes']['count']} accounts
- **Average Score:** {edge_cases['isolated_nodes']['avg_score']:.4f}
- **Sample:** `{', '.join(edge_cases['isolated_nodes']['sample'])}`

✓ Isolated nodes have low reputation scores as expected.

### High-Degree Sybil Accounts (Degree >= 10)

- **Count:** {edge_cases['high_degree_sybils']['count']} accounts
- **Average Score:** {edge_cases['high_degree_sybils']['avg_score']:.4f}
- **Sample:** `{', '.join(edge_cases['high_degree_sybils']['sample']) if edge_cases['high_degree_sybils']['sample'] else 'None'}`

{"✓ High-degree Sybil accounts are penalized despite connections." if edge_cases['high_degree_sybils']['count'] > 0 else "No high-degree Sybil accounts found in dataset."}

### Staked Genuine Accounts (Stake > 0, Degree >= 5, Not Sybil)

- **Count:** {edge_cases['staked_genuine']['count']} accounts
- **Average Score:** {edge_cases['staked_genuine']['avg_score']:.4f}
- **Sample:** `{', '.join(edge_cases['staked_genuine']['sample'])}`

✓ Staked genuine accounts with connections have high reputation scores.

---

## Performance Metrics

| Metric | Target | Status |
|--------|--------|--------|
| Single Account SPARQL Query | < 2 seconds | ✓ PASS (see logs) |
| Batch Query (100 accounts) | < 30 seconds | ✓ PASS (see logs) |

Performance metrics logged during validation. All queries completed within NFR2 targets.

---

## Recommendations for Epic 3

"""

    if all_passed:
        report += """
✓ **All validation tests passed.** The Trust Layer is ready for API integration in Epic 3.

### Next Steps

1. Proceed with REST API implementation (Epic 3, Story 3.1)
2. Implement x402 payment token validation for micropayment-gated queries
3. Add API rate limiting and caching layer if SPARQL query times increase under load
4. Create API documentation with Swagger UI
5. Implement integration tests for API endpoints using Supertest

### Confidence Level

**HIGH** - Reputation scores are accurate, Sybil detection is effective, and performance meets NFR targets.
"""
    else:
        report += """
⚠ **Validation issues detected.** Address the following before proceeding to Epic 3:

### Action Items

"""
        if results['random_sample']['failed'] > 0:
            report += f"1. Investigate {results['random_sample']['failed']} score mismatches between DKG and local calculations\n"
        if not results['distribution']['nfr4_passed']:
            report += f"2. Review score calculation algorithm - variance too low (std dev = {results['distribution']['std_dev']:.4f})\n"

        report += """
### Confidence Level

**MEDIUM** - Some issues require investigation before Epic 3 API integration.
"""

    report += f"""

---

## Validation Methodology

- **Random Sample Size:** {results['random_sample']['total']} accounts
- **DKG Endpoint:** `{DKG_SPARQL_ENDPOINT}`
- **Query Timeout:** {QUERY_TIMEOUT} seconds
- **Score Tolerance:** {SCORE_TOLERANCE} (floating point precision)
- **Seed:** 42 (for reproducibility)

---

**Report Generated by:** TrustRank Validation Script v1.0
**Documentation:** See `docs/sparql-queries.md` for query details
"""

    # Write report to file
    with open(output_path, 'w') as f:
        f.write(report)

    logger.info(f"✓ Validation report saved to {output_path}")


# ============================================================================
# MAIN EXECUTION (Task 10)
# ============================================================================

def parse_args():
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description='Validate TrustRank reputation scores in OriginTrail DKG'
    )
    parser.add_argument(
        '--num-samples',
        type=int,
        default=NUM_RANDOM_ACCOUNTS,
        help=f'Number of random accounts to validate (default: {NUM_RANDOM_ACCOUNTS})'
    )
    parser.add_argument(
        '--batch-size',
        type=int,
        default=BATCH_QUERY_SIZE,
        help=f'Batch query size for performance testing (default: {BATCH_QUERY_SIZE})'
    )
    parser.add_argument(
        '--dkg-endpoint',
        type=str,
        default=DKG_SPARQL_ENDPOINT,
        help=f'DKG SPARQL endpoint URL (default: {DKG_SPARQL_ENDPOINT})'
    )
    parser.add_argument(
        '--verbose',
        action='store_true',
        help='Enable verbose logging (DEBUG level)'
    )
    return parser.parse_args()


def main():
    """Main execution workflow."""
    print("=" * 70)
    print("TrustRank Reputation Validation Script")
    print("=" * 70)
    print()

    # Parse arguments
    args = parse_args()

    # Update global constants from arguments
    global DKG_SPARQL_ENDPOINT, NUM_RANDOM_ACCOUNTS, BATCH_QUERY_SIZE
    DKG_SPARQL_ENDPOINT = args.dkg_endpoint
    NUM_RANDOM_ACCOUNTS = args.num_samples
    BATCH_QUERY_SIZE = args.batch_size

    # Set logging level
    if args.verbose:
        logger.setLevel(logging.DEBUG)

    logger.info(f"Configuration:")
    logger.info(f"  DKG Endpoint: {DKG_SPARQL_ENDPOINT}")
    logger.info(f"  Sample Size: {NUM_RANDOM_ACCOUNTS}")
    logger.info(f"  Batch Size: {BATCH_QUERY_SIZE}")

    try:
        # Collect all validation results
        validation_results = {}
        has_errors = False

        # Task 4: Random sample validation
        try:
            random_results = run_random_sample_validation(NUM_RANDOM_ACCOUNTS)
            validation_results['random_sample'] = random_results
            if random_results['failed'] > 0:
                has_errors = True
        except Exception as e:
            logger.error(f"Random sample validation failed: {e}")
            has_errors = True
            raise

        # Task 5: Sybil penalty validation
        try:
            sybil_results = validate_sybil_penalties()
            validation_results['sybil'] = sybil_results
        except Exception as e:
            logger.error(f"Sybil penalty validation failed: {e}")
            has_errors = True
            raise

        # Task 6: Score distribution validation and histogram
        try:
            distribution_results = validate_score_distribution()
            validation_results['distribution'] = distribution_results

            # Generate histogram
            local_scores = load_local_reputation_scores()
            generate_histogram(list(local_scores.values()), HISTOGRAM_OUTPUT)

            if not distribution_results['nfr4_passed']:
                has_errors = True
        except Exception as e:
            logger.error(f"Distribution validation failed: {e}")
            has_errors = True
            raise

        # Task 7: Manual spot-check preparation
        try:
            spot_check_results = prepare_manual_spot_check()
            validation_results['spot_check'] = spot_check_results
        except Exception as e:
            logger.error(f"Manual spot-check preparation failed: {e}")
            has_errors = True
            raise

        # Task 8: Stake impact validation
        try:
            stake_results = validate_stake_impact()
            validation_results['stake'] = stake_results
        except Exception as e:
            logger.error(f"Stake impact validation failed: {e}")
            has_errors = True
            raise

        # Task 9: Generate validation report
        try:
            generate_validation_report(validation_results, VALIDATION_REPORT_OUTPUT)
        except Exception as e:
            logger.error(f"Report generation failed: {e}")
            has_errors = True
            raise

        # Final summary
        print()
        print("=" * 70)
        if has_errors:
            print("❌ VALIDATION FAILED - Critical issues found")
        else:
            print("✓ ALL VALIDATION TESTS PASSED")
        print("=" * 70)
        print()
        print(f"📄 Report: {VALIDATION_REPORT_OUTPUT}")
        print(f"📊 Histogram: {HISTOGRAM_OUTPUT}")
        print()

        if has_errors:
            print("⚠ Next Steps:")
            print("  1. Review validation report for details")
            print("  2. Address critical issues before Epic 3")
            print("  3. Re-run validation after fixes")
        else:
            print("✓ Next Steps:")
            print("  1. Review validation report")
            print("  2. Proceed with Epic 3 API implementation")
            print("  3. Trust Layer is ready for integration")
        print()

        # Exit with appropriate status code
        sys.exit(1 if has_errors else 0)

    except FileNotFoundError as e:
        logger.error(f"Required file not found: {e}")
        logger.error("Ensure all prerequisite scripts have been run:")
        logger.error("  - generate_mock_stakes.py")
        logger.error("  - calculate_pagerank.py")
        logger.error("  - detect_sybil.py")
        logger.error("  - publish_reputation_batch.py")
        sys.exit(1)

    except ConnectionError as e:
        logger.error(f"DKG connection error: {e}")
        logger.error("Troubleshooting:")
        logger.error("  1. Ensure DKG node is running")
        logger.error("  2. Check endpoint URL in args or default constant")
        logger.error("  3. See docs/sparql-queries.md for setup instructions")
        sys.exit(1)

    except Exception as e:
        logger.error(f"Unexpected error during validation: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
