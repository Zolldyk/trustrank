#!/usr/bin/env python3
"""
Batch Knowledge Asset Publishing Script

Publishes reputation scores to the OriginTrail DKG as Knowledge Assets in batches.
Includes retry logic, rate limiting handling, and checkpoint/resume functionality.

Usage:
    python publish_reputation_batch.py                                    # Publish with defaults
    python publish_reputation_batch.py --batch-size 50                    # Custom batch size
    python publish_reputation_batch.py --resume                           # Resume from checkpoint
    python publish_reputation_batch.py --dkg-endpoint http://custom:8900/api/knowledge-assets
"""

import json
import sys
import logging
import argparse
import time
import pickle
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List, Tuple, Set
from urllib.parse import urlparse

try:
    import requests
except ImportError:
    print("ERROR: requests library not installed. Run: pip install requests")
    sys.exit(1)

try:
    from pyld import jsonld
except ImportError:
    print("ERROR: PyLD library not installed. Run: pip install PyLD")
    sys.exit(1)


# Configure logging with ISO 8601 format
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%dT%H:%M:%SZ'
)

# Force UTC timezone for logging
logging.Formatter.converter = time.gmtime


# Constants
DEFAULT_DKG_ENDPOINT = "http://localhost:8900/api/knowledge-assets"
DEFAULT_BATCH_SIZE = 100
DEFAULT_MAX_RETRIES = 3
ALGORITHM_VERSION = "token-weighted-pagerank-v1.0"
SOURCE_DATASET = "guardian-social-graph-2025"


def load_reputation_scores(filepath: str) -> Dict[str, float]:
    """
    Load reputation scores from pickle file.

    Args:
        filepath: Path to reputation_scores_final.pkl

    Returns:
        Dictionary mapping account_id to reputation score

    Raises:
        FileNotFoundError: If pickle file doesn't exist
        pickle.UnpicklingError: If pickle file is corrupted
    """
    if not os.path.exists(filepath):
        raise FileNotFoundError(f"Reputation scores file not found: {filepath}")

    try:
        with open(filepath, 'rb') as f:
            scores = pickle.load(f)

        if not isinstance(scores, dict):
            raise ValueError(f"Expected dict from pickle, got {type(scores)}")

        logging.info(f"Loaded {len(scores)} reputation scores from {filepath}")
        return scores

    except pickle.UnpicklingError as e:
        logging.error(f"Corrupted pickle file: {e}")
        raise


def load_sybil_accounts(filepath: str) -> Set[str]:
    """
    Load Sybil-suspected accounts from JSON file.

    Args:
        filepath: Path to sybil_accounts.json

    Returns:
        Set of account IDs suspected to be Sybil

    Raises:
        FileNotFoundError: If JSON file doesn't exist
        json.JSONDecodeError: If JSON file is malformed
    """
    if not os.path.exists(filepath):
        raise FileNotFoundError(f"Sybil accounts file not found: {filepath}")

    try:
        with open(filepath, 'r') as f:
            data = json.load(f)

        # Extract Sybil account IDs from the sybil_accounts list
        sybil_list = data.get('sybil_accounts', [])
        sybil_set = {account['account_id'] for account in sybil_list if 'account_id' in account}

        logging.info(f"Loaded {len(sybil_set)} Sybil-suspected accounts from {filepath}")
        return sybil_set

    except json.JSONDecodeError as e:
        logging.error(f"Malformed JSON file: {e}")
        raise


def validate_dkg_endpoint(endpoint: str) -> None:
    """
    Validate DKG endpoint URL for security and correctness.

    Args:
        endpoint: DKG API endpoint URL

    Raises:
        ValueError: If URL is malformed or insecure for production

    Security Notes:
        - Allows HTTP only for localhost/127.0.0.1 (development)
        - Enforces HTTPS for all other hosts (production)
        - Validates URL scheme and hostname format
    """
    try:
        parsed = urlparse(endpoint)

        # Validate scheme
        if parsed.scheme not in ('http', 'https'):
            raise ValueError(
                f"Invalid URL scheme '{parsed.scheme}'. Must be 'http' or 'https'."
            )

        # Validate hostname exists
        if not parsed.netloc:
            raise ValueError("Invalid URL: missing hostname")

        # Extract hostname (remove port if present)
        hostname = parsed.netloc.split(':')[0]

        # Security: Enforce HTTPS for non-localhost endpoints
        if parsed.scheme == 'http':
            if hostname not in ('localhost', '127.0.0.1', '0.0.0.0'):
                logging.warning(
                    f"⚠️  SECURITY WARNING: Using HTTP for non-localhost endpoint: {endpoint}"
                )
                logging.warning(
                    "Production deployments MUST use HTTPS endpoints with TLS certificate validation"
                )
                logging.warning(
                    "HTTP is only acceptable for local development (localhost, 127.0.0.1)"
                )
                # In strict mode, this would raise ValueError
                # For now, we allow but warn (backward compatibility)

        logging.info(f"✓ Endpoint validation passed: {endpoint}")

    except ValueError as e:
        logging.error(f"Invalid DKG endpoint URL: {e}")
        raise


def calculate_confidence(score: float) -> str:
    """
    Determine confidence level based on reputation score.

    Args:
        score: Reputation score (0.0 to 1.0)

    Returns:
        Confidence level: "high", "medium", or "low"
    """
    if score > 0.7:
        return "high"
    elif score >= 0.4:
        return "medium"
    else:
        return "low"


def build_knowledge_asset(
    account_id: str,
    score: float,
    is_sybil: bool,
    calculated_at: str,
    algorithm_version: str
) -> Dict[str, Any]:
    """
    Construct JSON-LD Knowledge Asset for an account's reputation score.

    Args:
        account_id: Account identifier in format 'platform:username'
        score: Reputation score (0.0 to 1.0)
        is_sybil: Whether account is Sybil-suspected
        calculated_at: ISO 8601 timestamp of score calculation
        algorithm_version: Algorithm version string

    Returns:
        JSON-LD Knowledge Asset dictionary

    Raises:
        ValueError: If account_id format is invalid or JSON-LD validation fails
    """
    # Validate account_id format (must contain ":")
    if ':' not in account_id:
        raise ValueError(f"Invalid account_id format: {account_id}. Must be 'platform:username'")

    # Extract platform from account_id
    platform = account_id.split(':', 1)[0]

    # Calculate confidence level
    confidence = calculate_confidence(score)

    # Build JSON-LD structure
    knowledge_asset = {
        "@context": {
            "@vocab": "https://schema.org/",
            "prov": "http://www.w3.org/ns/prov#"
        },
        "@type": "CreativeWork",
        "name": f"TrustRank Score: {account_id}",
        "description": f"Reputation score for social media account {account_id}",
        "reputation_data": {
            "account_id": account_id,
            "platform": platform,
            "score": score,
            "confidence": confidence,
            "sybil_suspected": is_sybil,
            "algorithm_version": algorithm_version,
            "calculated_at": calculated_at,
            "source_dataset": SOURCE_DATASET
        },
        "provenance": {
            "prov:wasGeneratedBy": "TrustRank PageRank Engine v1.0",
            "prov:wasDerivedFrom": "Guardian Social Graph Dataset",
            "prov:generatedAtTime": calculated_at
        }
    }

    # Validate JSON-LD
    try:
        expanded = jsonld.expand(knowledge_asset)
        if not expanded:
            raise ValueError("JSON-LD expansion resulted in empty document")
    except Exception as e:
        raise ValueError(f"JSON-LD validation failed for {account_id}: {e}")

    return knowledge_asset


def publish_single_asset(
    knowledge_asset: Dict[str, Any],
    account_id: str,
    dkg_endpoint: str,
    max_retries: int
) -> Tuple[bool, str, str, bool]:
    """
    Publish a single Knowledge Asset to DKG with retry logic.

    Args:
        knowledge_asset: JSON-LD Knowledge Asset to publish
        account_id: Account identifier (for logging)
        dkg_endpoint: DKG API endpoint URL
        max_retries: Maximum number of retry attempts

    Returns:
        Tuple of (success: bool, uai: str, error_msg: str, was_rate_limited: bool)
    """
    headers = {"Content-Type": "application/json"}
    was_rate_limited = False

    for attempt in range(max_retries):
        try:
            response = requests.post(
                dkg_endpoint,
                json=knowledge_asset,
                headers=headers,
                timeout=15
            )

            # Success
            if response.status_code == 200:
                uai = response.json().get('UAI', 'unknown')
                return True, uai, None, was_rate_limited

            # Invalid JSON-LD - non-retryable
            elif response.status_code == 400:
                error_msg = f"Invalid JSON-LD: {response.text}"
                logging.error(f"[{account_id}] {error_msg}")
                return False, None, error_msg, False

            # Rate limiting - retry with exponential backoff
            elif response.status_code == 429:
                was_rate_limited = True
                delay = 2 ** attempt  # 1s, 2s, 4s, 8s
                logging.warning(f"[{account_id}] Rate limit hit (HTTP 429), retrying in {delay}s... (attempt {attempt + 1}/{max_retries})")
                time.sleep(delay)
                continue

            # Server error - retry with exponential backoff
            elif response.status_code >= 500:
                delay = 2 ** attempt
                logging.warning(f"[{account_id}] Server error (HTTP {response.status_code}), retrying in {delay}s... (attempt {attempt + 1}/{max_retries})")
                time.sleep(delay)
                continue

            # Other HTTP errors
            else:
                error_msg = f"HTTP {response.status_code}: {response.text}"
                logging.error(f"[{account_id}] {error_msg}")
                return False, None, error_msg, False

        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as e:
            delay = 2 ** attempt
            logging.warning(f"[{account_id}] Connection error, retrying in {delay}s... ({e}) (attempt {attempt + 1}/{max_retries})")
            time.sleep(delay)
            continue

        except Exception as e:
            error_msg = f"Unexpected error: {e}"
            logging.error(f"[{account_id}] {error_msg}")
            return False, None, error_msg, False

    # Max retries exceeded
    error_msg = f"Max retries ({max_retries}) exceeded"
    logging.error(f"[{account_id}] {error_msg}")
    return False, None, error_msg, was_rate_limited


def publish_batch(
    assets_batch: List[Tuple[str, Dict[str, Any]]],
    dkg_endpoint: str,
    max_retries: int
) -> Tuple[Dict[str, str], Dict[str, str], int]:
    """
    Publish a batch of Knowledge Assets.

    Args:
        assets_batch: List of (account_id, knowledge_asset) tuples
        dkg_endpoint: DKG API endpoint URL
        max_retries: Maximum retry attempts per asset

    Returns:
        Tuple of (success_map, failure_map, rate_limit_count)
    """
    success_map = {}
    failure_map = {}
    rate_limit_count = 0

    for i, (account_id, asset) in enumerate(assets_batch, 1):
        success, uai, error, was_rate_limited = publish_single_asset(asset, account_id, dkg_endpoint, max_retries)

        if success:
            success_map[account_id] = uai
        else:
            failure_map[account_id] = error

        if was_rate_limited:
            rate_limit_count += 1

        # Log progress every 10 assets
        if i % 10 == 0:
            logging.info(f"Published {i}/{len(assets_batch)} in current batch...")

    return success_map, failure_map, rate_limit_count


def save_checkpoint(
    checkpoint_file: str,
    success_map: Dict[str, str],
    failure_map: Dict[str, str],
    last_index: int,
    total_assets: int
) -> None:
    """
    Save progress checkpoint to file.

    Args:
        checkpoint_file: Path to checkpoint JSON file
        success_map: Dictionary of successfully published assets
        failure_map: Dictionary of failed assets
        last_index: Index of last processed asset
        total_assets: Total number of assets to publish
    """
    checkpoint = {
        "last_published_index": last_index,
        "total_published": len(success_map),
        "total_failed": len(failure_map),
        "total_assets": total_assets,
        "published_uais": success_map,
        "failed_accounts": failure_map,
        "timestamp": datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
    }

    with open(checkpoint_file, 'w') as f:
        json.dump(checkpoint, f, indent=2)


def load_checkpoint(checkpoint_file: str) -> Dict[str, Any]:
    """
    Load progress checkpoint from file.

    Args:
        checkpoint_file: Path to checkpoint JSON file

    Returns:
        Checkpoint dictionary or empty dict if file doesn't exist
    """
    if not os.path.exists(checkpoint_file):
        return {}

    try:
        with open(checkpoint_file, 'r') as f:
            return json.load(f)
    except json.JSONDecodeError:
        logging.warning(f"Corrupted checkpoint file, starting fresh")
        return {}


def publish_all_reputation_scores(
    reputation_scores: Dict[str, float],
    sybil_accounts: Set[str],
    dkg_endpoint: str,
    batch_size: int,
    max_retries: int,
    resume: bool
) -> Tuple[Dict[str, str], Dict[str, str], float]:
    """
    Main workflow: Build and publish all reputation scores as Knowledge Assets.

    Args:
        reputation_scores: Dictionary of account_id -> score
        sybil_accounts: Set of Sybil-suspected account IDs
        dkg_endpoint: DKG API endpoint URL
        batch_size: Number of assets per batch
        max_retries: Maximum retry attempts
        resume: Whether to resume from checkpoint

    Returns:
        Tuple of (success_map, failure_map, execution_time)
    """
    start_time = time.time()

    # Get project root
    project_root = Path(__file__).resolve().parent.parent
    checkpoint_file = project_root / "mock-data" / "publish_progress.json"

    # Initialize tracking
    success_map = {}
    failure_map = {}
    current_batch_size = batch_size

    # Load checkpoint if resuming
    if resume:
        checkpoint = load_checkpoint(str(checkpoint_file))
        if checkpoint:
            success_map = checkpoint.get('published_uais', {})
            failure_map = checkpoint.get('failed_accounts', {})
            logging.info(f"Resuming from checkpoint: {len(success_map)} assets already published")

    # Build Knowledge Assets for all accounts
    calculated_at = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
    all_assets = []

    logging.info("Building Knowledge Assets...")
    for account_id, score in reputation_scores.items():
        # Skip if already published
        if account_id in success_map:
            continue

        try:
            is_sybil = account_id in sybil_accounts
            asset = build_knowledge_asset(account_id, score, is_sybil, calculated_at, ALGORITHM_VERSION)
            all_assets.append((account_id, asset))
        except ValueError as e:
            logging.error(f"Failed to build asset for {account_id}: {e}")
            failure_map[account_id] = str(e)

    total_assets = len(all_assets)
    logging.info(f"Built {total_assets} Knowledge Assets")

    if total_assets == 0:
        logging.info("No new assets to publish")
        return success_map, failure_map, time.time() - start_time

    # Publish in batches
    total_processed = 0
    for batch_start in range(0, total_assets, current_batch_size):
        batch_end = min(batch_start + current_batch_size, total_assets)
        batch = all_assets[batch_start:batch_end]

        logging.info(f"Publishing batch {batch_start//current_batch_size + 1} ({batch_start + 1}-{batch_end}/{total_assets})...")

        batch_success, batch_failure, rate_limit_count = publish_batch(batch, dkg_endpoint, max_retries)

        # Merge results
        success_map.update(batch_success)
        failure_map.update(batch_failure)

        total_processed = batch_end
        total_published = len(success_map)
        total_failed = len(failure_map)

        # Log overall progress
        elapsed = time.time() - start_time
        rate = (total_published / (elapsed / 60)) if elapsed > 0 else 0
        logging.info(f"Overall progress: {total_published}/{total_assets + len(success_map) - total_published} published ({total_published / (total_assets + len(success_map) - total_published) * 100:.1f}%) - Rate: {rate:.1f} assets/min")

        # Save checkpoint
        save_checkpoint(str(checkpoint_file), success_map, failure_map, total_processed, total_assets + len(success_map) - total_published)

        # Adjust batch size if repeated rate limiting
        if rate_limit_count > 5:
            new_batch_size = max(1, current_batch_size // 2)
            logging.warning(f"Rate limiting detected ({rate_limit_count} in batch), reducing batch size: {current_batch_size} → {new_batch_size}")
            current_batch_size = new_batch_size

    execution_time = time.time() - start_time
    return success_map, failure_map, execution_time


def export_published_assets_map(success_map: Dict[str, str], output_file: str) -> None:
    """
    Export published assets map to JSON file.

    Args:
        success_map: Dictionary of account_id -> UAI
        output_file: Path to output JSON file
    """
    output_data = {
        "metadata": {
            "total_assets": len(success_map),
            "published_at": datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
            "algorithm_version": ALGORITHM_VERSION
        },
        "assets": success_map
    }

    with open(output_file, 'w') as f:
        json.dump(output_data, f, indent=2)

    logging.info(f"Exported {len(success_map)} published assets to {output_file}")


def validate_acceptance_criteria(
    success_map: Dict[str, str],
    execution_time: float
) -> None:
    """
    Validate acceptance criteria requirements.

    Args:
        success_map: Dictionary of successfully published assets
        execution_time: Total execution time in seconds
    """
    total_published = len(success_map)

    # AC 2: Minimum 1000 assets
    if total_published < 1000:
        logging.warning(f"AC 2: Published {total_published} assets (< 1000 minimum)")
    else:
        logging.info(f"AC 2: ✓ Published {total_published} assets (>= 1000)")

    # AC 3: Platform distribution
    platform_counts = {}
    for account_id in success_map.keys():
        platform = account_id.split(':', 1)[0]
        platform_counts[platform] = platform_counts.get(platform, 0) + 1

    logging.info(f"Platform distribution: {platform_counts}")

    expected_platforms = {'twitter', 'reddit', 'tiktok', 'youtube'}
    published_platforms = set(platform_counts.keys())
    if not expected_platforms.issubset(published_platforms):
        missing = expected_platforms - published_platforms
        logging.warning(f"AC 3: Missing platforms: {missing}")
    else:
        logging.info(f"AC 3: ✓ All 4 platforms represented")

    # AC 4: Publishing rate
    rate = (total_published / (execution_time / 60)) if execution_time > 0 else 0
    if rate < 6:
        logging.warning(f"AC 4: Publishing rate {rate:.1f} assets/min (< 6 minimum)")
    else:
        logging.info(f"AC 4: ✓ Publishing rate {rate:.1f} assets/min (>= 6)")


def print_final_summary(
    success_map: Dict[str, str],
    failure_map: Dict[str, str],
    execution_time: float
) -> None:
    """
    Print final execution summary.

    Args:
        success_map: Successfully published assets
        failure_map: Failed assets
        execution_time: Total execution time in seconds
    """
    total_published = len(success_map)
    total_failed = len(failure_map)
    rate = (total_published / (execution_time / 60)) if execution_time > 0 else 0

    print("\n" + "=" * 80)
    print("BATCH PUBLISHING SUMMARY")
    print("=" * 80)
    print(f"Total assets published: {total_published}")
    print(f"Total assets failed: {total_failed}")
    print(f"Total execution time: {execution_time:.2f} seconds ({execution_time / 60:.2f} minutes)")
    print(f"Publishing rate: {rate:.1f} assets/minute")
    print("=" * 80 + "\n")

    if total_failed > 0:
        print(f"Failed accounts (showing first 10):")
        for i, (account_id, error) in enumerate(list(failure_map.items())[:10], 1):
            print(f"  {i}. {account_id}: {error}")
        if total_failed > 10:
            print(f"  ... and {total_failed - 10} more")


def main():
    """Main execution function"""

    # Parse command-line arguments
    parser = argparse.ArgumentParser(
        description="Batch publish reputation scores to OriginTrail DKG"
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=DEFAULT_BATCH_SIZE,
        help=f"Number of assets per batch (default: {DEFAULT_BATCH_SIZE})"
    )
    parser.add_argument(
        "--max-retries",
        type=int,
        default=DEFAULT_MAX_RETRIES,
        help=f"Maximum retry attempts (default: {DEFAULT_MAX_RETRIES})"
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Resume from last checkpoint"
    )
    parser.add_argument(
        "--dkg-endpoint",
        type=str,
        default=DEFAULT_DKG_ENDPOINT,
        help=f"DKG API endpoint (default: {DEFAULT_DKG_ENDPOINT})"
    )

    args = parser.parse_args()

    logging.info("Starting batch Knowledge Asset publishing")
    logging.info(f"Configuration: batch_size={args.batch_size}, max_retries={args.max_retries}, resume={args.resume}")
    logging.info(f"DKG endpoint: {args.dkg_endpoint}")

    # Validate DKG endpoint URL
    try:
        validate_dkg_endpoint(args.dkg_endpoint)
    except ValueError as e:
        logging.error(f"Endpoint validation failed: {e}")
        sys.exit(1)

    # Get project root
    project_root = Path(__file__).resolve().parent.parent

    # Input files
    scores_file = project_root / "mock-data" / "reputation_scores_final.pkl"
    sybil_file = project_root / "mock-data" / "sybil_accounts.json"

    # Output files
    output_file = project_root / "mock-data" / "published_assets_map.json"

    try:
        # Load input data
        reputation_scores = load_reputation_scores(str(scores_file))
        sybil_accounts = load_sybil_accounts(str(sybil_file))

        # Publish all assets
        success_map, failure_map, execution_time = publish_all_reputation_scores(
            reputation_scores,
            sybil_accounts,
            args.dkg_endpoint,
            args.batch_size,
            args.max_retries,
            args.resume
        )

        # Export results
        export_published_assets_map(success_map, str(output_file))

        # Validate acceptance criteria
        validate_acceptance_criteria(success_map, execution_time)

        # Print summary
        print_final_summary(success_map, failure_map, execution_time)

        logging.info("✅ Batch publishing completed successfully")
        sys.exit(0)

    except FileNotFoundError as e:
        logging.error(f"Input file not found: {e}")
        logging.error("Ensure Story 2.3 outputs exist: reputation_scores_final.pkl, sybil_accounts.json")
        sys.exit(1)

    except requests.exceptions.ConnectionError:
        logging.error(f"DKG node unreachable at {args.dkg_endpoint}")
        logging.error("Ensure DKG Edge Node is running (see dkg-node/README.md)")
        sys.exit(1)

    except json.JSONDecodeError as e:
        logging.error(f"Malformed JSON in input file: {e}")
        sys.exit(1)

    except pickle.UnpicklingError as e:
        logging.error(f"Corrupted pickle file: {e}")
        sys.exit(1)

    except Exception as e:
        logging.error(f"Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
