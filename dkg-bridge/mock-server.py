#!/usr/bin/env python3
"""
Mock DKG Publishing Bridge Server

Simulates the dkg-bridge server for testing purposes.
Returns instant successful responses with fake UAIs.

Usage:
    python3 mock-server.py

Endpoint: POST http://localhost:8900/api/knowledge-assets
"""

from flask import Flask, request, jsonify
from flask_cors import CORS
import hashlib
import time
import json
import pickle
from datetime import datetime
from pathlib import Path

app = Flask(__name__)
CORS(app)

# Load published scores and assets map
PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCORES_FILE = PROJECT_ROOT / "mock-data" / "reputation_scores_final.pkl"
ASSETS_MAP_FILE = PROJECT_ROOT / "mock-data" / "published_assets_map.json"
SYBIL_FILE = PROJECT_ROOT / "mock-data" / "sybil_accounts.json"

# Global cache for scores
_scores_cache = None
_assets_map_cache = None
_sybil_cache = None

def load_scores():
    """Load reputation scores from pickle file"""
    global _scores_cache
    if _scores_cache is None:
        try:
            with open(SCORES_FILE, 'rb') as f:
                _scores_cache = pickle.load(f)
        except:
            _scores_cache = {}
    return _scores_cache

def load_assets_map():
    """Load published assets map"""
    global _assets_map_cache
    if _assets_map_cache is None:
        try:
            with open(ASSETS_MAP_FILE, 'r') as f:
                data = json.load(f)
                _assets_map_cache = data.get('assets', {})
        except:
            _assets_map_cache = {}
    return _assets_map_cache

def load_sybil_accounts():
    """Load Sybil accounts list"""
    global _sybil_cache
    if _sybil_cache is None:
        try:
            with open(SYBIL_FILE, 'r') as f:
                data = json.load(f)
                sybil_list = data.get('sybil_accounts', [])
                _sybil_cache = set(acc['account_id'] for acc in sybil_list if 'account_id' in acc)
        except:
            _sybil_cache = set()
    return _sybil_cache

def generate_mock_uai(account_id: str) -> str:
    """Generate a deterministic fake UAI based on account_id"""
    # Create a hash from the account_id for consistency
    hash_obj = hashlib.sha256(account_id.encode())
    contract_address = hash_obj.hexdigest()[:40]
    token_id = str(int(hash_obj.hexdigest()[40:48], 16))

    return f"did:dkg:hardhat2:31337/0x{contract_address}/{token_id}"

@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint"""
    return jsonify({
        'status': 'ok',
        'service': 'Mock DKG Publishing Bridge',
        'version': '1.0.0-mock',
        'dkgEndpoint': 'mock://localhost:8900'
    })

@app.route('/api/knowledge-assets', methods=['POST'])
def publish_knowledge_asset():
    """
    Mock publish Knowledge Asset endpoint

    POST /api/knowledge-assets
    Body: JSON-LD Knowledge Asset

    Returns: { UAI: "...", status: "published" }
    """
    try:
        knowledge_asset = request.json

        # Extract account_id from the Knowledge Asset
        # Fixed: account_id is in reputation_data, not identifier field
        account_id = knowledge_asset.get('reputation_data', {}).get('account_id', 'unknown')

        timestamp = datetime.utcnow().isoformat() + 'Z'

        print(f"[{timestamp}] Mock Publishing Knowledge Asset...")
        print(f"  Account: {account_id}")
        print(f"  Asset name: {knowledge_asset.get('name', 'N/A')}")

        # Generate fake UAI
        uai = generate_mock_uai(account_id)

        # Simulate slight processing delay (10-50ms)
        time.sleep(0.01 + (hash(account_id) % 40) / 1000.0)

        print(f"  Mock UAI: {uai}")
        print(f"  Status: published (mock)")

        # Return response compatible with Python script
        return jsonify({
            'UAI': uai,
            'status': 'published'
        }), 200

    except Exception as error:
        timestamp = datetime.utcnow().isoformat() + 'Z'
        print(f"[{timestamp}] Mock publishing failed: {str(error)}")

        return jsonify({
            'error': 'Publishing failed',
            'message': str(error)
        }), 500

@app.route('/api/knowledge-assets/<path:uai>', methods=['GET'])
def get_knowledge_asset(uai):
    """
    Mock get Knowledge Asset endpoint

    GET /api/knowledge-assets/:uai
    """
    try:
        timestamp = datetime.utcnow().isoformat() + 'Z'
        print(f"[{timestamp}] Mock retrieving asset: {uai}")

        # Return mock asset data
        return jsonify({
            'UAI': uai,
            'data': {
                'public': {
                    '@context': ['https://schema.org'],
                    'name': 'Mock Knowledge Asset',
                    'description': 'This is a mock asset for testing'
                }
            }
        }), 200

    except Exception as error:
        timestamp = datetime.utcnow().isoformat() + 'Z'
        print(f"[{timestamp}] Mock retrieval failed: {str(error)}")

        return jsonify({
            'error': 'Asset not found',
            'message': str(error)
        }), 404

@app.route('/sparql', methods=['GET', 'POST'])
def sparql_query():
    """
    Mock SPARQL endpoint for querying reputation scores

    GET/POST /sparql
    Content-Type: application/sparql-query
    Body (POST) or query param (GET): SPARQL query string

    Returns SPARQL JSON Results Format
    """
    try:
        # Get SPARQL query from request (support both GET and POST)
        if request.method == 'POST':
            # Try JSON format first (DKG client sends {query: "..."})
            try:
                json_data = request.get_json()
                sparql_query_text = json_data.get('query', '') if json_data else ''
            except:
                # Fallback to raw body
                sparql_query_text = request.data.decode('utf-8')
        else:  # GET
            sparql_query_text = request.args.get('query', '')

        timestamp = datetime.utcnow().isoformat() + 'Z'
        print(f"[{timestamp}] Mock SPARQL query received")

        # Load data
        scores = load_scores()
        assets_map = load_assets_map()
        sybil_accounts = load_sybil_accounts()

        # Extract account_id from query (simple pattern matching)
        # Support multiple query formats:
        # 1. FILTER(?accountId = "platform:username")
        # 2. ?repData schema:account_id "platform:username"
        import re
        # Try schema:account_id pattern first (used by TrustRank API)
        account_match = re.search(r'schema:account_id\s+"([^"]+)"', sparql_query_text)
        if not account_match:
            # Fallback to FILTER pattern
            account_match = re.search(r'FILTER\s*\(\s*\?accountId\s*=\s*"([^"]+)"\s*\)', sparql_query_text)

        if account_match:
            account_id = account_match.group(1)
            print(f"  Querying account: {account_id}")

            # Get score and UAI
            score = scores.get(account_id, 0.0)
            uai = assets_map.get(account_id, '')
            is_sybil = account_id in sybil_accounts

            # Determine confidence based on score
            if score >= 0.7:
                confidence = 'high'
            elif score >= 0.4:
                confidence = 'medium'
            else:
                confidence = 'low'

            # Return SPARQL JSON Results Format matching DKG client expectations
            return jsonify({
                'head': {
                    'vars': ['score', 'confidence', 'sybil', 'algorithm', 'timestamp']
                },
                'results': {
                    'bindings': [
                        {
                            'score': {'type': 'literal', 'value': str(score)},
                            'confidence': {'type': 'literal', 'value': confidence},
                            'sybil': {'type': 'literal', 'value': str(is_sybil).lower()},
                            'algorithm': {'type': 'literal', 'value': 'token-weighted-pagerank-v1.0'},
                            'timestamp': {'type': 'literal', 'value': '2025-11-13T00:00:00Z'}
                        }
                    ]
                }
            }), 200
        else:
            # Return empty results for queries without account filter
            return jsonify({
                'head': {
                    'vars': ['accountId', 'score', 'sybilSuspected', 'uai']
                },
                'results': {
                    'bindings': []
                }
            }), 200

    except Exception as error:
        timestamp = datetime.utcnow().isoformat() + 'Z'
        print(f"[{timestamp}] Mock SPARQL query failed: {str(error)}")

        return jsonify({
            'error': 'SPARQL query failed',
            'message': str(error)
        }), 500

if __name__ == '__main__':
    print("=" * 50)
    print("Mock DKG Publishing Bridge Server")
    print("=" * 50)
    print("Status: Running (MOCK MODE)")
    print("Port: 8900")
    print("API Endpoint: http://localhost:8900/api/knowledge-assets")
    print("Health Check: http://localhost:8900/health")
    print("=" * 50)
    print("⚠️  MOCK MODE - No real DKG publishing ⚠️")
    print("=" * 50)
    print("Ready to accept mock publishing requests!")
    print()

    app.run(host='0.0.0.0', port=8900, debug=False)
