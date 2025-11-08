#!/usr/bin/env python3
"""
Knowledge Asset Publishing Script - Test Mode

Publishes a test Knowledge Asset to the OriginTrail DKG representing
a sample account with basic reputation metadata.

Usage:
    python publish_test_asset.py           # Publish to DKG
    python publish_test_asset.py --mock    # Save to local file (mock mode)
"""

import json
import sys
import logging
import argparse
import time
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any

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


def build_knowledge_asset(account_id: str, platform: str, score: float) -> Dict[str, Any]:
    """
    Construct JSON-LD Knowledge Asset with reputation data and provenance.

    Args:
        account_id: Account identifier in format 'platform:username'
        platform: Platform name (twitter, reddit, tiktok, youtube)
        score: Reputation score (0.0 to 1.0)

    Returns:
        JSON-LD Knowledge Asset dictionary

    Raises:
        ValueError: If score is out of range or platform is invalid
    """
    # Validate inputs
    VALID_PLATFORMS = {'twitter', 'reddit', 'tiktok', 'youtube'}
    if platform not in VALID_PLATFORMS:
        raise ValueError(f"Invalid platform '{platform}'. Must be one of: {VALID_PLATFORMS}")

    if not 0.0 <= score <= 1.0:
        raise ValueError(f"Invalid score {score}. Must be between 0.0 and 1.0")

    # Generate ISO 8601 timestamp
    timestamp = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')

    # Determine confidence level based on score
    if score > 0.7:
        confidence = "high"
    elif score >= 0.4:
        confidence = "medium"
    else:
        confidence = "low"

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
            "sybil_suspected": False,
            "algorithm_version": "test",
            "calculated_at": timestamp,
            "source_dataset": "guardian-social-graph-2025"
        },
        "provenance": {
            "prov:wasGeneratedBy": "TrustRank PageRank Engine (Test Mode)",
            "prov:wasDerivedFrom": "Guardian Social Graph Dataset",
            "prov:generatedAtTime": timestamp
        }
    }

    return knowledge_asset


def validate_json_ld(asset: Dict[str, Any]) -> bool:
    """
    Validate JSON-LD structure using PyLD expansion.

    Args:
        asset: JSON-LD Knowledge Asset to validate

    Returns:
        True if validation passes

    Raises:
        Exception if validation fails
    """
    try:
        expanded = jsonld.expand(asset)
        if not expanded:
            raise ValueError("Expanded JSON-LD is empty")
        logging.info("JSON-LD validation passed")
        return True
    except Exception as e:
        logging.error(f"JSON-LD validation failed: {e}")
        raise


def publish_to_dkg(asset: Dict[str, Any], endpoint: str = "http://localhost:8900/api/knowledge-assets", timeout: int = 10) -> str:
    """
    Publish Knowledge Asset to DKG Edge Node.

    Args:
        asset: JSON-LD Knowledge Asset to publish
        endpoint: DKG API endpoint URL
        timeout: Request timeout in seconds

    Returns:
        UAI (Universal Asset Identifier) of published asset

    Raises:
        requests.exceptions.ConnectionError: DKG node unreachable
        requests.exceptions.Timeout: Request timeout
        requests.exceptions.HTTPError: HTTP error response
    """
    headers = {"Content-Type": "application/json"}

    logging.info(f"Publishing to DKG at {endpoint}")

    try:
        response = requests.post(
            endpoint,
            json=asset,
            headers=headers,
            timeout=timeout
        )

        # Check for HTTP errors
        response.raise_for_status()

        # Parse response
        result = response.json()
        uai = result.get("UAI", "unknown")

        logging.info(f"Knowledge Asset published successfully")
        logging.info(f"UAI: {uai}")
        logging.info(f"View asset in DKG UI: http://localhost:8900/explore/{uai}")

        return uai

    except requests.exceptions.ConnectionError:
        logging.error("DKG node unreachable at http://localhost:8900")
        logging.error("Ensure DKG Edge Node is running (see dkg-node/README.md)")
        raise
    except requests.exceptions.Timeout:
        logging.error(f"Request timeout after {timeout} seconds")
        raise
    except requests.exceptions.HTTPError as e:
        logging.error(f"HTTP error: {e}")
        logging.error(f"Response: {e.response.text if e.response else 'No response'}")
        raise
    except Exception as e:
        logging.error(f"Unexpected error during publishing: {e}")
        raise


def save_to_mock_file(asset: Dict[str, Any], account_id: str) -> str:
    """
    Save Knowledge Asset to local file (mock mode).

    Args:
        asset: JSON-LD Knowledge Asset to save
        account_id: Account identifier (used for filename)

    Returns:
        File path where asset was saved
    """
    # Get project root (parent of graph-analysis directory)
    project_root = Path(__file__).resolve().parent.parent
    mock_dir = project_root / "mock-data" / "mock-knowledge-assets"

    # Create mock directory if it doesn't exist
    mock_dir.mkdir(parents=True, exist_ok=True)

    # Generate filename: replace colons with underscores
    filename = account_id.replace(":", "_") + ".json"
    filepath = mock_dir / filename

    # Write JSON with pretty-printing
    with open(filepath, 'w') as f:
        json.dump(asset, f, indent=2)

    logging.info(f"Saved Knowledge Asset to {filepath}")

    return str(filepath)


def main():
    """Main execution function"""

    # Parse command-line arguments
    parser = argparse.ArgumentParser(
        description="Publish test Knowledge Asset to OriginTrail DKG"
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Mock mode: save to local file instead of publishing to DKG"
    )
    args = parser.parse_args()

    # Start timing
    start_time = time.time()

    # Log mode
    mode = "Mock Mode" if args.mock else "Test Mode"
    logging.info(f"Starting Knowledge Asset publishing ({mode})")

    # Test account data
    account_id = "twitter:@test_user"
    platform = "twitter"
    test_score = 0.75

    try:
        # Build Knowledge Asset
        logging.info(f"Building Knowledge Asset for account: {account_id}")
        asset = build_knowledge_asset(account_id, platform, test_score)

        # Validate JSON-LD
        validate_json_ld(asset)

        # Publish or save to mock file
        if args.mock:
            logging.info("Mock mode enabled: Saving to file instead of publishing to DKG")
            filepath = save_to_mock_file(asset, account_id)
            print(f"\n✅ SUCCESS: Test Knowledge Asset saved to mock file (Mock Mode)")
            print(f"File: {filepath}")
        else:
            uai = publish_to_dkg(asset)
            print(f"\n✅ SUCCESS: Test Knowledge Asset published to DKG")
            print(f"UAI: {uai}")

        # Log execution time
        elapsed = time.time() - start_time
        logging.info(f"Publishing completed in {elapsed:.2f} seconds")

        # Validate performance requirement
        if elapsed > 10:
            logging.error(f"Publishing took {elapsed:.2f}s (>10s requirement)")
            sys.exit(1)
        elif elapsed > 5:
            logging.warning(f"Publishing took {elapsed:.2f}s (slower than expected)")

    except Exception as e:
        logging.error(f"Failed to publish Knowledge Asset: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
