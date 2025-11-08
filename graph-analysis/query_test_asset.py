#!/usr/bin/env python3
"""
SPARQL Query Script for Knowledge Asset Retrieval

This script queries the OriginTrail DKG SPARQL endpoint to retrieve
reputation data for a specific account_id.

Usage:
    python query_test_asset.py [--account-id twitter:@test_user]

Requirements:
    - SPARQLWrapper 2.0+
    - requests 2.31+
    - DKG Edge Node running at http://localhost:8900
"""

import sys
import time
import logging
import argparse
import re
from SPARQLWrapper import SPARQLWrapper, JSON
from SPARQLWrapper.SPARQLExceptions import EndPointNotFound, QueryBadFormed


# Configure logging with ISO 8601 format
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%dT%H:%M:%SZ'
)

# DKG SPARQL endpoint
SPARQL_ENDPOINT = "http://localhost:8900/sparql"


def validate_account_id(account_id: str) -> bool:
    """
    Validate account_id format to prevent SPARQL injection.

    Args:
        account_id: Account identifier in format platform:username

    Returns:
        bool: True if valid format, False otherwise
    """
    # Format: platform:username (allow alphanumeric, @, _, -, .)
    pattern = r'^(twitter|reddit|tiktok|youtube):[@\w\-\.]+$'
    return bool(re.match(pattern, account_id))


def build_sparql_query(account_id: str) -> str:
    """
    Construct SPARQL query for retrieving reputation data.

    Args:
        account_id: Account identifier to query (e.g., twitter:@test_user)

    Returns:
        str: SPARQL query string
    """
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
    return query


def execute_sparql_query(account_id: str) -> dict:
    """
    Execute SPARQL query against DKG endpoint.

    Args:
        account_id: Account identifier to query

    Returns:
        dict: SPARQL JSON response or None if connection failed

    Raises:
        EndPointNotFound: If DKG endpoint is unreachable
        QueryBadFormed: If SPARQL query syntax is invalid
        Exception: For timeout or other errors
    """
    logging.info(f"Starting SPARQL query for account: {account_id}")
    logging.info(f"Executing SPARQL query against {SPARQL_ENDPOINT}")

    # Build and execute query
    sparql = SPARQLWrapper(SPARQL_ENDPOINT)
    query = build_sparql_query(account_id)

    sparql.setQuery(query)
    sparql.setReturnFormat(JSON)
    sparql.setTimeout(2)  # AC 3: <2 seconds timeout

    # Execute query and measure performance
    start_time = time.time()
    results = sparql.query().convert()
    elapsed = time.time() - start_time

    logging.info(f"Query completed in {elapsed:.2f} seconds")

    # Performance validation (AC 3)
    if elapsed > 2:
        logging.error(f"Query took {elapsed:.2f}s (exceeds 2s requirement)")
        raise Exception(f"Query timeout: {elapsed:.2f}s > 2s")
    elif elapsed > 1:
        logging.warning(f"Query took {elapsed:.2f}s (slower than optimal)")

    return results


def parse_sparql_results(results: dict, account_id: str) -> dict:
    """
    Parse SPARQL JSON response and extract reputation data.

    Args:
        results: SPARQL JSON response
        account_id: Account identifier being queried

    Returns:
        dict: Structured reputation data or None if not found
    """
    bindings = results.get("results", {}).get("bindings", [])

    # Handle empty results (AC 6: account not found)
    if not bindings:
        return None

    # Extract first result (should only be one per account_id)
    binding = bindings[0]

    # Parse and convert field types
    reputation_data = {
        "account_id": account_id,
        "platform": binding.get("platform", {}).get("value"),
        "score": float(binding.get("score", {}).get("value")),
        "confidence": binding.get("confidence", {}).get("value"),
        "sybil_suspected": binding.get("sybil", {}).get("value", "false").lower() == "true",
        "algorithm_version": binding.get("algorithm", {}).get("value"),
        "calculated_at": binding.get("timestamp", {}).get("value")
    }

    return reputation_data


def print_results(reputation_data: dict):
    """
    Print reputation data in human-readable format.

    Args:
        reputation_data: Structured reputation data dictionary or None
    """
    if reputation_data is None:
        print("\n⚠️  No reputation data found for the specified account")
        print("\nThis is expected if the account has not been published to the DKG yet.")
        return

    print("\n✅ Reputation Data Retrieved:\n")
    print(f"Account ID:        {reputation_data['account_id']}")
    print(f"Platform:          {reputation_data['platform']}")
    print(f"Reputation Score:  {reputation_data['score']}")
    print(f"Confidence:        {reputation_data['confidence']}")
    print(f"Sybil Suspected:   {reputation_data['sybil_suspected']}")
    print(f"Algorithm Version: {reputation_data['algorithm_version']}")
    print(f"Calculated At:     {reputation_data['calculated_at']}")
    print("\n✅ SUCCESS: Query validation complete")


def main():
    """
    Main execution function with command-line argument handling.
    """
    # Parse command-line arguments
    parser = argparse.ArgumentParser(
        description="Query DKG for reputation data via SPARQL"
    )
    parser.add_argument(
        "--account-id",
        type=str,
        default="twitter:@test_user",
        help="Account ID to query (format: platform:username)"
    )
    args = parser.parse_args()

    account_id = args.account_id

    try:
        # Validate account_id format
        if not validate_account_id(account_id):
            logging.error(f"Invalid account_id format: {account_id}")
            logging.error("Expected format: platform:username (e.g., twitter:@test_user)")
            sys.exit(1)

        # Execute SPARQL query
        results = execute_sparql_query(account_id)

        # Parse results
        reputation_data = parse_sparql_results(results, account_id)

        # Handle empty results gracefully (AC 6)
        if reputation_data is None:
            logging.info(f"Account not found: {account_id}")
            print_results(None)
            sys.exit(0)  # Graceful exit

        # Print results
        print_results(reputation_data)
        sys.exit(0)

    except EndPointNotFound:
        logging.error(f"DKG SPARQL endpoint unreachable at {SPARQL_ENDPOINT}")
        logging.error("Ensure DKG Edge Node is running (see dkg-node/README.md)")
        print("\n❌ FAILED: Could not connect to DKG")
        sys.exit(1)

    except QueryBadFormed as e:
        logging.error(f"Invalid SPARQL query syntax: {e}")
        sys.exit(1)

    except Exception as e:
        logging.error(f"Unexpected error: {e}")
        print(f"\n❌ FAILED: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
