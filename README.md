# TrustRank - DKG-Based Reputation System

A decentralized reputation system for AI agents powered by OriginTrail DKG (Decentralized Knowledge Graph).

## Overview

TrustRank provides trustworthy reputation scores for social media accounts using graph-based algorithms (PageRank) and stores reputation data on the OriginTrail DKG for provenance and verifiability. The system enables AI agents to query reputation data via a micropayment-gated API using the x402 protocol.

## Features

- **Graph-Based Reputation Scoring**: Uses PageRank algorithm to calculate trust scores
- **Sybil Attack Detection**: Identifies and mitigates fake account networks
- **DKG Integration**: Stores reputation data as Knowledge Assets on OriginTrail DKG
- **Micropayment API**: x402 protocol-based API for AI agent consumption
- **Provenance Tracking**: PROV-O metadata for all reputation calculations

## Technology Stack

### Backend
- **Python 3.10+**: Graph analysis and data processing
- **Node.js 18+**: REST API server
- **NetworkX 3.1+**: Graph algorithms (PageRank, community detection)
- **Express.js 4.18+**: API framework

### Testing
- **pytest 7.0+**: Python unit tests
- **Jest + Supertest 6.3+**: API integration tests

### Data Layer
- **OriginTrail DKG**: Decentralized knowledge storage and SPARQL queries

## Project Structure

```
trustrank/
├── api-server/           # Node.js Express API
│   ├── server.js         # Main API server
│   ├── routes/           # API route handlers
│   ├── middleware/       # Express middleware (x402, logging)
│   ├── services/         # Business logic (DKG client)
│   ├── config/           # Configuration modules
│   └── tests/            # API integration tests
├── graph-analysis/       # Python graph analysis
│   ├── utils/            # Graph utilities
│   ├── tests/            # pytest unit tests
│   └── requirements.txt  # Python dependencies
├── demo-agent/           # Python AI agent demo
├── dkg-node/             # DKG Edge Node configuration
├── mock-data/            # Test datasets and mock data
├── scripts/              # Setup and utility scripts
└── tests/                # End-to-end integration tests

```

## Setup Instructions

### Prerequisites

- **Python 3.10+** ([Download](https://www.python.org/downloads/))
- **Node.js 18+ LTS** ([Download](https://nodejs.org/))
- **Git** ([Download](https://git-scm.com/))

### Installation

1. **Clone the repository**
   ```bash
   git clone https://github.com/Zolldyk/trustrank.git
   cd trustrank
   ```

2. **Set up Python environment**
   ```bash
   # Create virtual environment
   python3 -m venv venv

   # Activate virtual environment
   source venv/bin/activate  # On macOS/Linux
   # or
   venv\Scripts\activate     # On Windows

   # Install dependencies
   pip install -r graph-analysis/requirements.txt
   ```

3. **Set up Node.js environment**
   ```bash
   cd api-server
   npm install
   cd ..
   ```

4. **Verify installation**
   ```bash
   # Test Python environment
   pytest graph-analysis/tests/

   # Test Node.js environment
   cd api-server && npm test && cd ..
   ```

## Development Commands

### Python (Graph Analysis)

```bash
# Activate virtual environment
source venv/bin/activate

# Run tests
pytest graph-analysis/tests/

# Run tests with verbose output
pytest graph-analysis/tests/ -v

# Run specific test file
pytest graph-analysis/tests/test_sample.py
```

### Node.js (API Server)

```bash
# Start API server
cd api-server
npm start

# Run tests
npm test

# Run tests in watch mode
npm test -- --watch
```

## Testing

### Python Testing (pytest)
- **Location**: `graph-analysis/tests/`
- **Framework**: pytest 7.0+
- **Run Command**: `pytest graph-analysis/tests/`
- **Test Files**: `test_*.py`

### Node.js Testing (Jest + Supertest)
- **Location**: `api-server/tests/`
- **Framework**: Jest + Supertest 6.3+
- **Run Command**: `cd api-server && npm test`
- **Test Files**: `*.test.js`

## API Endpoints

### Health Check
```bash
GET /health
```
Returns server health status and timestamp.

### Root
```bash
GET /
```
Returns API information and available endpoints.

## Contributing

This project is currently in active development. Contributions are welcome!

## License

MIT License - see [LICENSE](LICENSE) file for details.

## Repository

GitHub: [https://github.com/Zolldyk/trustrank](https://github.com/Zolldyk/trustrank)

---

**Status**: In Development
**Version**: 1.0.0
