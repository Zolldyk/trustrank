#!/usr/bin/env python3
"""
TrustRank Demo Agent - Demonstrates reputation-based source filtering
"""

import json
import logging
import os
import re
import sys
import time
from pathlib import Path
import requests
from typing import Dict, List, Optional, Tuple
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

# Configuration
API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:3000")
REPUTATION_THRESHOLD = 0.5
API_TIMEOUT = 5  # seconds
PAYMENT_TOKENS_PATH = Path(__file__).parent.parent / "mock-data" / "payment-tokens.json"
SAMPLE_POSTS_PATH = Path(__file__).parent / "sample-posts.json"


def load_payment_token() -> str:
    """
    Load a valid payment token from payment-tokens.json

    Returns:
        str: First valid payment token

    Raises:
        SystemExit: If no valid tokens found
    """
    try:
        with open(PAYMENT_TOKENS_PATH, 'r') as f:
            data = json.load(f)

        valid_tokens = [t for t in data['tokens'] if t['valid']]

        if not valid_tokens:
            logger.error("No valid payment tokens found")
            sys.exit(1)

        return valid_tokens[0]['token']

    except FileNotFoundError:
        logger.error(f"Payment tokens file not found at {PAYMENT_TOKENS_PATH}")
        sys.exit(1)
    except (json.JSONDecodeError, KeyError) as e:
        logger.error(f"Invalid payment tokens file format: {e}")
        sys.exit(1)


def get_reputation(platform: str, account_id: str, payment_token: str, retry_count: int = 0) -> Optional[Dict]:
    """
    Get reputation score for an account from TrustRank API

    Args:
        platform: Social media platform (twitter, reddit, tiktok, youtube)
        account_id: Account username (with or without @ prefix)
        payment_token: Valid payment token for API access
        retry_count: Number of retries attempted (for 402 handling)

    Returns:
        Dict with reputation data, or None if request failed
        Format: {"score": float, "confidence": str, "sybil_suspected": bool, ...}
        Returns {"score": 0.0} for 404 responses (unknown account)
    """
    url = f"{API_BASE_URL}/reputation/{platform}/{account_id}"
    headers = {"X-Payment-Token": payment_token}

    try:
        response = requests.get(url, headers=headers, timeout=API_TIMEOUT)

        # Success case
        if response.status_code == 200:
            return response.json()

        # Payment required - retry once with valid token
        elif response.status_code == 402:
            if retry_count == 0:
                logger.warning("Payment failed - retrying with valid token")
                # Load fresh valid token and retry
                new_token = load_payment_token()
                return get_reputation(platform, account_id, new_token, retry_count=1)
            else:
                logger.warning("Payment failed after retry - skipping source")
                return None

        # Account not found - treat as untrusted (score 0.0)
        elif response.status_code == 404:
            logger.info("Account not found in reputation database - treating as untrusted (score: 0.0)")
            return {"score": 0.0, "confidence": "unknown", "sybil_suspected": False}

        # DKG service unavailable
        elif response.status_code == 503:
            logger.error(f"TrustRank API unavailable (503): {response.text}")
            raise ConnectionError("DKG node unreachable")

        # Other errors
        else:
            logger.error(f"API error {response.status_code}: {response.text}")
            return None

    except requests.exceptions.Timeout:
        logger.warning(f"Request timeout after {API_TIMEOUT}s")
        return None
    except requests.exceptions.ConnectionError:
        logger.error(f"Connection error - is API server running at {API_BASE_URL}?")
        raise
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        return None


def load_sample_posts() -> Tuple[str, List[Dict]]:
    """
    Load sample posts from sample-posts.json

    Returns:
        Tuple of (question: str, posts: List[Dict])

    Raises:
        SystemExit: If file not found or invalid format
    """
    try:
        with open(SAMPLE_POSTS_PATH, 'r') as f:
            data = json.load(f)

        return data['question'], data['posts']

    except FileNotFoundError:
        logger.error(f"Sample posts file not found at {SAMPLE_POSTS_PATH}")
        sys.exit(1)
    except (json.JSONDecodeError, KeyError) as e:
        logger.error(f"Invalid sample posts file format: {e}")
        sys.exit(1)


def filter_sources_by_reputation(posts: List[Dict], payment_token: str) -> Tuple[List[Dict], List[Dict]]:
    """
    Filter posts by source reputation using TrustRank API

    Args:
        posts: List of post dictionaries with platform, author, content
        payment_token: Valid payment token for API access

    Returns:
        Tuple of (trusted_posts, filtered_posts)
    """
    trusted_posts = []
    filtered_posts = []

    for post in posts:
        platform = post['platform']
        author = post['author']

        logger.info(f"Checking reputation for {platform}:{author}...")

        # Get reputation from API
        reputation = get_reputation(platform, author, payment_token)

        if reputation is None:
            # API error - treat as filtered for safety
            logger.info("  ✗ API error - filtering source")
            filtered_posts.append(post)
            continue

        score = reputation.get('score', 0.0)
        confidence = reputation.get('confidence', 'unknown')
        sybil_suspected = reputation.get('sybil_suspected', False)

        # Apply filtering logic: FR8 requirement - filter sources with score <0.5
        # Also filter if sybil suspected
        if sybil_suspected:
            logger.info(f"  Score: {score:.2f} ✗ Sybil suspected")
            filtered_posts.append(post)
        elif score >= REPUTATION_THRESHOLD:
            logger.info(f"  Score: {score:.2f} ✓ Trusted ({confidence} confidence)")
            trusted_posts.append({**post, 'reputation': reputation})
        else:
            logger.info(f"  Score: {score:.2f} ✗ Low reputation (below {REPUTATION_THRESHOLD} threshold)")
            filtered_posts.append(post)

    return trusted_posts, filtered_posts


def generate_answer(question: str, trusted_posts: List[Dict]) -> str:
    """
    Generate answer to question citing only trusted sources

    Args:
        question: User's question
        trusted_posts: List of posts from trusted sources

    Returns:
        str: Answer with citations
    """
    if not trusted_posts:
        return (
            "Warning: Unable to generate reliable answer. All sources failed reputation "
            f"threshold (minimum {REPUTATION_THRESHOLD}). Please provide higher-quality "
            "sources or consult verified experts."
        )

    # Group posts by topic/sentiment for better answer structure
    # For MVP, create simple concatenation with citations
    answer_parts = []
    citations = []

    for post in trusted_posts:
        author = post['author']
        score = post['reputation']['score']
        platform = post['platform']

        # Extract key phrase from content (first sentence or up to 100 chars)
        content_snippet = post['content'].split('.')[0]
        if len(content_snippet) > 100:
            content_snippet = content_snippet[:100] + "..."

        citations.append(f"{author} ({platform}, score: {score:.2f})")

    # Build answer (simplified for demo)
    answer = f"Based on {len(trusted_posts)} trusted sources:\n\n"

    # Summarize key themes from trusted posts
    answer += "Key insights:\n"
    for i, post in enumerate(trusted_posts[:5], 1):  # Show top 5
        author = post['author']
        score = post['reputation']['score']
        snippet = post['content'].split('.')[0][:150]
        answer += f"{i}. {snippet}... ({author}, score: {score:.2f})\n"

    if len(trusted_posts) > 5:
        answer += f"\n[...and {len(trusted_posts) - 5} more trusted sources]\n"

    return answer


def validate_question(question: str) -> str:
    """
    Validate and sanitize user question input

    Args:
        question: User-provided question string

    Returns:
        str: Sanitized question

    Raises:
        ValueError: If question is invalid
    """
    if not question or not question.strip():
        raise ValueError("Question cannot be empty")

    # Remove any potentially dangerous characters for future SPARQL/injection protection
    # Allow alphanumeric, spaces, and common punctuation
    sanitized = re.sub(r'[^\w\s\?\.\,\!\-\'\"]', '', question)

    # Limit length to prevent abuse
    max_length = 500
    if len(sanitized) > max_length:
        logger.warning(f"Question truncated from {len(sanitized)} to {max_length} characters")
        sanitized = sanitized[:max_length]

    return sanitized.strip()


def main():
    """Main agent workflow"""

    # Accept question from command line or use default
    if len(sys.argv) > 1:
        try:
            question = validate_question(sys.argv[1])
        except ValueError as e:
            logger.error(f"Invalid question: {e}")
            return 1
        # Load sample posts
        _, posts = load_sample_posts()
    else:
        # Use question from sample-posts.json
        question, posts = load_sample_posts()

    # Display header
    logger.info("=" * 60)
    logger.info("TrustRank Demo Agent")
    logger.info("=" * 60)
    logger.info(f"Question: {question}")
    logger.info("")

    # Start timer
    start_time = time.time()
    logger.info(f"Processing started at {time.strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info("")

    # Load payment token
    try:
        payment_token = load_payment_token()
    except SystemExit:
        return 1

    logger.info("Loaded sample posts from sample-posts.json...")
    logger.info(f"Found {len(posts)} posts to analyze")
    logger.info("")

    # Filter sources by reputation
    try:
        trusted_posts, filtered_posts = filter_sources_by_reputation(posts, payment_token)
    except ConnectionError as e:
        logger.info("")
        logger.error(f"FATAL ERROR: {e}")
        logger.error("Cannot verify sources without TrustRank API access.")
        logger.error(f"Please ensure the API server is running at {API_BASE_URL}")
        return 1

    # Display filtering summary
    logger.info("")
    logger.info("=" * 60)
    logger.info("Filtering Complete")
    logger.info("=" * 60)
    logger.info(f"Trusted sources: {len(trusted_posts)}")
    logger.info(f"Filtered sources: {len(filtered_posts)}")
    logger.info("")

    # Generate and display answer
    logger.info("=" * 60)
    logger.info("Answer")
    logger.info("=" * 60)
    answer = generate_answer(question, trusted_posts)
    logger.info(answer)
    logger.info("")

    # Display execution time
    elapsed_time = time.time() - start_time
    logger.info("=" * 60)
    logger.info(f"Processing completed in {elapsed_time:.2f}s")
    logger.info("=" * 60)

    return 0


if __name__ == "__main__":
    sys.exit(main())
