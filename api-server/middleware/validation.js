/**
 * Input Validation Middleware
 * Validates request parameters before processing
 * Prevents SPARQL injection and enforces API constraints
 */

const logger = require('../config/logger');
const {
  isValidPlatform,
  isValidAccountId,
  isValidThreshold,
  isValidLimit,
  VALID_PLATFORMS
} = require('../utils/validators');

/**
 * Validate platform parameter
 * Checks that platform is one of: twitter, reddit, tiktok, youtube
 */
function validatePlatform(req, res, next) {
  const { platform } = req.params;

  if (!platform) {
    logger.info('Validation failed: missing platform', { path: req.path });
    return res.status(400).json({
      error: 'Bad Request',
      message: 'Platform parameter is required',
      statusCode: 400
    });
  }

  if (!isValidPlatform(platform)) {
    logger.info('Validation failed: invalid platform', {
      platform,
      path: req.path
    });
    return res.status(400).json({
      error: 'Bad Request',
      message: `Invalid platform '${platform}'. Must be one of: ${VALID_PLATFORMS.join(', ')}`,
      statusCode: 400
    });
  }

  next();
}

/**
 * Validate account_id parameter
 * Prevents SPARQL injection by checking for dangerous characters
 */
function validateAccountId(req, res, next) {
  const { account_id } = req.params;

  if (!account_id) {
    logger.info('Validation failed: missing account_id', { path: req.path });
    return res.status(400).json({
      error: 'Bad Request',
      message: 'Account ID parameter is required',
      statusCode: 400
    });
  }

  // Check length
  if (account_id.length > 100) {
    logger.info('Validation failed: account_id too long', {
      account_id: account_id.substring(0, 20) + '...',
      length: account_id.length,
      path: req.path
    });
    return res.status(400).json({
      error: 'Bad Request',
      message: 'Account ID must not exceed 100 characters',
      statusCode: 400
    });
  }

  // Check for SQL/SPARQL injection characters
  const dangerousChars = /['";\\]/;
  if (dangerousChars.test(account_id)) {
    logger.info('Validation failed: dangerous characters in account_id', {
      account_id,
      path: req.path
    });
    return res.status(400).json({
      error: 'Bad Request',
      message: 'Invalid account_id format. Contains dangerous characters (quotes, semicolons, backslashes)',
      statusCode: 400
    });
  }

  if (!isValidAccountId(account_id)) {
    logger.info('Validation failed: invalid account_id format', {
      account_id,
      path: req.path
    });
    return res.status(400).json({
      error: 'Bad Request',
      message: 'Invalid account_id format. Must contain only alphanumeric characters, @, underscores, hyphens, or dots',
      statusCode: 400
    });
  }

  next();
}

/**
 * Validate threshold query parameter (for /verify endpoint)
 * Must be a number between 0.0 and 1.0 (inclusive)
 */
function validateThreshold(req, res, next) {
  const { threshold } = req.query;

  // Threshold is optional, defaults to 0.5
  if (!threshold) {
    req.query.threshold = '0.5';
    return next();
  }

  if (!isValidThreshold(threshold)) {
    logger.info('Validation failed: invalid threshold', {
      threshold,
      path: req.path
    });
    return res.status(400).json({
      error: 'Bad Request',
      message: 'Invalid threshold. Must be a number between 0.0 and 1.0',
      statusCode: 400
    });
  }

  next();
}

/**
 * Validate limit query parameter (for /top-accounts endpoint)
 * Must be a positive integer between 1 and 100
 */
function validateLimit(req, res, next) {
  const { limit } = req.query;

  // Limit is optional, defaults to 10
  if (!limit) {
    req.query.limit = '10';
    return next();
  }

  // Check if it's an integer
  const num = parseInt(limit, 10);
  if (num.toString() !== limit.toString()) {
    logger.info('Validation failed: limit is not an integer', {
      limit,
      path: req.path
    });
    return res.status(400).json({
      error: 'Bad Request',
      message: 'Invalid limit. Must be an integer',
      statusCode: 400
    });
  }

  if (!isValidLimit(limit)) {
    logger.info('Validation failed: invalid limit', {
      limit,
      path: req.path
    });
    return res.status(400).json({
      error: 'Bad Request',
      message: 'Invalid limit. Must be a positive integer between 1 and 100',
      statusCode: 400
    });
  }

  next();
}

module.exports = {
  validatePlatform,
  validateAccountId,
  validateThreshold,
  validateLimit
};
