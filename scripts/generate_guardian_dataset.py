#!/usr/bin/env python3
"""
Generate synthetic Guardian dataset for TrustRank development.
Creates realistic social media accounts and relationships across multiple platforms.
"""

import csv
import random
import logging
from pathlib import Path
from datetime import datetime, timedelta

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%dT%H:%M:%SZ'
)

# Configuration
NUM_ACCOUNTS = 1500  # Exceeds minimum requirement of 1,000
PLATFORMS = ['twitter', 'reddit', 'tiktok', 'youtube']
PLATFORM_DISTRIBUTION = {
    'twitter': 0.35,
    'reddit': 0.25,
    'tiktok': 0.20,
    'youtube': 0.20
}
AVG_RELATIONSHIPS_PER_ACCOUNT = 5
VERIFIED_RATIO = 0.05  # 5% of accounts are verified

# Sample usernames for realistic data
SAMPLE_USERNAMES = [
    'tech_guru', 'data_scientist', 'ai_researcher', 'crypto_enthusiast', 'web3_builder',
    'security_expert', 'blockchain_dev', 'ml_engineer', 'cloud_architect', 'devops_pro',
    'content_creator', 'digital_artist', 'game_streamer', 'tech_reviewer', 'code_mentor',
    'startup_founder', 'innovation_lab', 'research_team', 'open_source', 'community_leader'
]

RELATIONSHIP_TYPES = ['follow', 'reply', 'retweet', 'mention', 'interaction']


def generate_username(platform, index):
    """Generate platform-specific username."""
    base = random.choice(SAMPLE_USERNAMES)
    suffix = random.randint(1, 9999)

    if platform == 'twitter':
        return f"@{base}_{suffix}"
    elif platform == 'reddit':
        return f"u/{base}{suffix}"
    elif platform == 'tiktok':
        return f"@{base}.{suffix}"
    elif platform == 'youtube':
        return f"{base}_{suffix}"

    return f"{base}_{suffix}"


def generate_follower_count():
    """
    Generate follower count using power law distribution.
    Most accounts have few followers, few accounts have many.
    """
    # Use exponential distribution to simulate power law
    base = random.expovariate(1/1000)
    # Cap at realistic maximum
    return min(int(base), 10000000)


def generate_account_creation_date():
    """Generate random account creation date within last 5 years."""
    days_ago = random.randint(0, 365 * 5)
    created_at = datetime.now() - timedelta(days=days_ago)
    return created_at.strftime('%Y-%m-%dT%H:%M:%SZ')


def generate_accounts(num_accounts):
    """Generate synthetic social media accounts."""
    accounts = []

    for i in range(num_accounts):
        # Select platform based on distribution
        platform = random.choices(
            list(PLATFORM_DISTRIBUTION.keys()),
            weights=list(PLATFORM_DISTRIBUTION.values())
        )[0]

        username = generate_username(platform, i)
        account_id = f"{platform}:{username}"
        followers_count = generate_follower_count()
        verified = random.random() < VERIFIED_RATIO
        created_at = generate_account_creation_date()

        accounts.append({
            'account_id': account_id,
            'platform': platform,
            'username': username,
            'followers_count': followers_count,
            'verified': verified,
            'created_at': created_at
        })

    return accounts


def generate_relationships(accounts):
    """
    Generate relationships using preferential attachment (scale-free network).
    Accounts with more followers are more likely to receive new connections.
    """
    relationships = []

    # Create weighted list based on follower counts for preferential attachment
    account_weights = [acc['followers_count'] + 1 for acc in accounts]  # +1 to avoid zero weight

    for account in accounts:
        # Number of relationships follows Poisson-like distribution
        num_relationships = max(1, int(random.expovariate(1/AVG_RELATIONSHIPS_PER_ACCOUNT)))

        # Select target accounts with preferential attachment
        targets = random.choices(accounts, weights=account_weights, k=num_relationships)

        for target in targets:
            # Avoid self-loops
            if target['account_id'] == account['account_id']:
                continue

            relationship_type = random.choice(RELATIONSHIP_TYPES)
            timestamp = generate_account_creation_date()

            relationships.append({
                'from_account_id': account['account_id'],
                'to_account_id': target['account_id'],
                'relationship_type': relationship_type,
                'timestamp': timestamp
            })

    return relationships


def save_to_csv(data, filepath, fieldnames):
    """Save data to CSV file."""
    with open(filepath, 'w', newline='', encoding='utf-8') as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(data)
    logging.info(f"Saved {len(data)} records to {filepath}")


def main():
    """Generate Guardian dataset."""
    logging.info("Starting Guardian dataset generation...")

    # Create output directory
    output_dir = Path(__file__).parent.parent / 'mock-data' / 'guardian-dataset'
    output_dir.mkdir(parents=True, exist_ok=True)

    # Generate accounts
    logging.info(f"Generating {NUM_ACCOUNTS} accounts...")
    accounts = generate_accounts(NUM_ACCOUNTS)

    # Generate relationships
    logging.info("Generating relationships...")
    relationships = generate_relationships(accounts)

    # Save to CSV files
    accounts_file = output_dir / 'accounts.csv'
    relationships_file = output_dir / 'relationships.csv'

    save_to_csv(
        accounts,
        accounts_file,
        ['account_id', 'platform', 'username', 'followers_count', 'verified', 'created_at']
    )

    save_to_csv(
        relationships,
        relationships_file,
        ['from_account_id', 'to_account_id', 'relationship_type', 'timestamp']
    )

    # Print summary
    platform_counts = {}
    for account in accounts:
        platform = account['platform']
        platform_counts[platform] = platform_counts.get(platform, 0) + 1

    logging.info("=== GENERATION SUMMARY ===")
    logging.info(f"Total Accounts: {len(accounts)}")
    logging.info(f"Total Relationships: {len(relationships)}")
    logging.info(f"Platforms: {list(platform_counts.keys())}")
    for platform, count in platform_counts.items():
        logging.info(f"  - {platform}: {count} accounts")
    logging.info(f"Average Relationships per Account: {len(relationships) / len(accounts):.2f}")
    logging.info(f"Verified Accounts: {sum(1 for a in accounts if a['verified'])}")
    logging.info("\n✅ Dataset generation complete!")


if __name__ == '__main__':
    main()
