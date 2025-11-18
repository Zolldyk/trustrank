/**
 * x402 Payment Token Validation Middleware
 * Simulates micropayment-gated API access per x402 protocol concept
 * MVP implementation uses UUID whitelist; production would use cryptographic proofs
 */

const fs = require('fs');
const path = require('path');
const logger = require('../config/logger');

// Load payment tokens from mock data file at module initialization
const tokensPath = path.join(__dirname, '../../mock-data/payment-tokens.json');
let validTokens = new Set();

try {
  const tokensData = JSON.parse(fs.readFileSync(tokensPath, 'utf8'));

  // Filter for valid tokens only and store in Set for O(1) lookup
  validTokens = new Set(
    tokensData.tokens
      .filter(t => t.valid === true)
      .map(t => t.token)
  );

  logger.info(`Loaded ${validTokens.size} valid payment tokens from ${tokensPath}`);
} catch (error) {
  // Fail-safe behavior: empty Set means all requests will be rejected with 402
  // This is intentional security-by-default behavior
  logger.error('Failed to load payment tokens - all requests will be rejected with 402', {
    error: error.message,
    path: tokensPath,
    stack: error.stack
  });
}

/**
 * Validates x402 payment token from request header
 * @param {Object} req - Express request object
 * @param {Object} res - Express response object
 * @param {Function} next - Express next middleware function
 */
function validatePaymentToken(req, res, next) {
  // Extract payment token from header (Express lowercases header keys)
  const token = req.headers['x-payment-token'];

  // Check if token is missing
  if (!token) {
    return res.status(402).json({
      error: 'Payment Required',
      message: 'Include X-Payment-Token header',
      statusCode: 402,
      details: {
        cost: '$0.01'
      }
    });
  }

  // Check if token is invalid (not in validTokens Set)
  if (!validTokens.has(token)) {
    return res.status(402).json({
      error: 'Payment Required',
      message: 'Invalid payment token',
      statusCode: 402
    });
  }

  // Token is valid, proceed to next middleware/route handler
  next();
}

module.exports = { validatePaymentToken };
