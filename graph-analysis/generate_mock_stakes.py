#!/usr/bin/env python3
"""
Mock Token Staking Data Generation Script

Generates simulated token staking data for Guardian accounts to weight PageRank algorithm.
Selects 20% of accounts as verified/staked with stake amounts ranging from 10-1000 TRAC tokens.

Usage:
    python3 generate_mock_stakes.py [options]

Options:
    --input: Path to accounts CSV (default: ../mock-data/guardian-dataset/accounts.csv)
    --output: Path to output JSON (default: ../mock-data/token-stakes.json)
    --stake-percentage: Percentage to stake (default: 20)
    --min-stake: Minimum stake amount (default: 10)
    --max-stake: Maximum stake amount (default: 1000)
    --seed: Random seed for reproducibility (default: 42)
"""

import csv
import json
import random
import sys
import logging
import time
import argparse
import os
from pathlib import Path
from typing import List, Dict, Any


# Configure logging with ISO 8601 format
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%dT%H:%M:%SZ'
)


def load_accounts(input_path: str) -> List[str]:
    """
    Load Guardian accounts from CSV file.

    Args:
        input_path: Path to accounts.csv file

    Returns:
        List of account_id strings

    Raises:
        FileNotFoundError: If input file doesn't exist
        ValueError: If CSV format is invalid
    """
    try:
        accounts = []
        with open(input_path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                account_id = row.get('account_id', '').strip()

                # Validate account_id format: platform:username
                if ':' not in account_id:
                    logging.warning(f"Invalid account_id format (missing ':'): {account_id}")
                    continue

                accounts.append(account_id)

        logging.info(f"Loaded {len(accounts)} accounts from {input_path}")
        return accounts

    except FileNotFoundError:
        logging.error(f"Input file not found: {input_path}")
        raise
    except Exception as e:
        logging.error(f"Error loading accounts: {e}")
        raise


def generate_stakes(account_ids: List[str], stake_percentage: int, min_stake: int, max_stake: int, seed: int) -> List[Dict[str, Any]]:
    """
    Generate token stake assignments for accounts.

    Args:
        account_ids: List of account_id strings
        stake_percentage: Percentage of accounts to stake (e.g., 20)
        min_stake: Minimum stake amount
        max_stake: Maximum stake amount
        seed: Random seed for reproducibility

    Returns:
        List of TokenStake dictionaries
    """
    # Set random seed for reproducibility
    random.seed(seed)

    total_accounts = len(account_ids)
    staked_count = int(total_accounts * (stake_percentage / 100))
    unstaked_count = total_accounts - staked_count

    logging.info(f"Generating stakes: {stake_percentage}% staked ({staked_count} accounts), "
                 f"{100-stake_percentage}% unstaked ({unstaked_count} accounts)")
    logging.info(f"Stake amount range: {min_stake}-{max_stake} TRAC tokens")
    logging.info(f"Random seed: {seed} (reproducible)")

    # Validate minimum staked accounts requirement
    if staked_count < 50:
        logging.error(f"Insufficient staked accounts: {staked_count} (requirement: ≥50)")
        logging.error(f"Total accounts: {total_accounts} (need ≥250 for 50 staked at 20%)")
        sys.exit(1)

    # Randomly select accounts for staking
    staked_accounts = set(random.sample(account_ids, staked_count))

    # Generate TokenStake records
    stakes = []
    for account_id in account_ids:
        if account_id in staked_accounts:
            # Staked account: random stake amount [min_stake, max_stake]
            stake_amount = random.randint(min_stake, max_stake)
            verified = True
            stake_weight = 1 + (stake_amount / 1000)
        else:
            # Unstaked account: zero stake
            stake_amount = 0
            verified = False
            stake_weight = 1.0

        stakes.append({
            "account_id": account_id,
            "stake_amount": stake_amount,
            "verified": verified,
            "stake_weight": stake_weight
        })

    # Log summary
    staked_stakes = [s for s in stakes if s['verified']]
    unstaked_stakes = [s for s in stakes if not s['verified']]

    logging.info(f"Summary:")
    logging.info(f"  Total accounts: {len(stakes)}")
    logging.info(f"  Staked accounts: {len(staked_stakes)} ({len(staked_stakes)/len(stakes)*100:.1f}%)")
    logging.info(f"  Unstaked accounts: {len(unstaked_stakes)} ({len(unstaked_stakes)/len(stakes)*100:.1f}%)")

    return stakes


def export_to_json(stakes: List[Dict[str, Any]], output_path: str) -> None:
    """
    Export token stakes to JSON file.

    Args:
        stakes: List of TokenStake dictionaries
        output_path: Path to output JSON file
    """
    try:
        # Ensure output directory exists
        output_dir = os.path.dirname(output_path)
        if output_dir:
            os.makedirs(output_dir, exist_ok=True)

        # Write JSON with proper indentation
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(stakes, f, indent=2, ensure_ascii=False)

        # Get file size
        file_size = os.path.getsize(output_path)
        file_size_kb = file_size / 1024

        logging.info(f"Exported to {output_path}")
        logging.info(f"Output file size: {file_size_kb:.1f} KB")

    except Exception as e:
        logging.error(f"Error exporting JSON: {e}")
        raise


def main() -> None:
    """Main execution function."""

    # Parse command-line arguments
    parser = argparse.ArgumentParser(
        description='Generate mock token staking data for Guardian accounts'
    )

    # Get script directory for relative path defaults
    script_dir = Path(__file__).parent
    default_input = script_dir / '..' / 'mock-data' / 'guardian-dataset' / 'accounts.csv'
    default_output = script_dir / '..' / 'mock-data' / 'token-stakes.json'

    parser.add_argument(
        '--input',
        type=str,
        default=str(default_input),
        help='Path to accounts CSV (default: ../mock-data/guardian-dataset/accounts.csv)'
    )
    parser.add_argument(
        '--output',
        type=str,
        default=str(default_output),
        help='Path to output JSON (default: ../mock-data/token-stakes.json)'
    )
    parser.add_argument(
        '--stake-percentage',
        type=int,
        default=20,
        help='Percentage of accounts to stake (default: 20)'
    )
    parser.add_argument(
        '--min-stake',
        type=int,
        default=10,
        help='Minimum stake amount (default: 10)'
    )
    parser.add_argument(
        '--max-stake',
        type=int,
        default=1000,
        help='Maximum stake amount (default: 1000)'
    )
    parser.add_argument(
        '--seed',
        type=int,
        default=42,
        help='Random seed for reproducibility (default: 42)'
    )

    args = parser.parse_args()

    # Start performance timer
    start_time = time.time()

    try:
        # Load accounts
        logging.info(f"Loading accounts from {args.input}")
        accounts = load_accounts(args.input)

        # Validate minimum account count
        if len(accounts) < 250:
            logging.error(f"Insufficient accounts: {len(accounts)} (need ≥250 for 50 staked at 20%)")
            staked_count_projected = int(len(accounts) * 0.20)
            logging.error(f"Current stake count would be: {staked_count_projected} (requirement: ≥50)")
            sys.exit(1)

        # Generate stakes
        stakes = generate_stakes(
            account_ids=accounts,
            stake_percentage=args.stake_percentage,
            min_stake=args.min_stake,
            max_stake=args.max_stake,
            seed=args.seed
        )

        # Export to JSON
        export_to_json(stakes, args.output)

        # Calculate execution time
        elapsed = time.time() - start_time
        logging.info(f"Execution completed in {elapsed:.2f} seconds")

        # Validate performance requirement
        if elapsed >= 60:
            logging.error(f"Performance requirement violated: {elapsed:.2f}s (must be <60s)")
            sys.exit(1)
        elif elapsed > 30:
            logging.warning(f"Execution slower than expected: {elapsed:.2f}s (target <10s)")

        logging.info("✅ Token staking data generated successfully")
        sys.exit(0)

    except FileNotFoundError as e:
        logging.error(f"Input file not found: {e}")
        sys.exit(1)
    except Exception as e:
        logging.error(f"Unexpected error: {e}")
        sys.exit(1)


if __name__ == '__main__':
    main()
