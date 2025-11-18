/**
 * Centralized Error Handler Middleware
 * Maps errors to appropriate HTTP status codes
 * Ensures consistent error response format across all endpoints
 */

const logger = require('../config/logger');

/**
 * Main error handler middleware
 * Must be the last middleware in the chain
 * @param {Error} err - Error object
 * @param {Request} req - Express request
 * @param {Response} res - Express response
 * @param {Function} next - Next middleware (not used, but required signature)
 */
function errorHandler(err, req, res, next) {
  // DKG connection errors - 503 Service Unavailable
  if (err.message === 'DKG_UNAVAILABLE') {
    logger.error('DKG Edge Node unreachable', {
      error: err.message,
      path: req.path,
      method: req.method
    });
    return res.status(503)
      .set('Retry-After', '30') // Retry after 30 seconds
      .json({
        error: 'Service Unavailable',
        message: 'DKG Edge Node is unreachable. Please try again later.',
        statusCode: 503
      });
  }

  // Account not found - 404 Not Found
  if (err.message === 'ACCOUNT_NOT_FOUND') {
    logger.info('Account not found', {
      path: req.path,
      details: err.details
    });
    return res.status(404).json({
      error: 'Not Found',
      message: err.details || 'Account not found in reputation database',
      statusCode: 404
    });
  }

  // Validation errors - 400 Bad Request
  if (err.message === 'VALIDATION_ERROR') {
    logger.info('Validation error', {
      path: req.path,
      details: err.details
    });
    return res.status(400).json({
      error: 'Bad Request',
      message: err.details || 'Invalid request parameters',
      statusCode: 400
    });
  }

  // Invalid platform/account_id from service layer
  if (err.message === 'INVALID_PLATFORM' || err.message === 'INVALID_ACCOUNT_ID' || err.message === 'INVALID_LIMIT') {
    logger.info('Service layer validation failed', {
      error: err.message,
      path: req.path
    });
    return res.status(400).json({
      error: 'Bad Request',
      message: 'Invalid request parameters',
      statusCode: 400
    });
  }

  // Default: Internal Server Error - 500
  logger.error('Unhandled error', {
    error: err.message,
    stack: err.stack,
    path: req.path,
    method: req.method
  });

  res.status(500).json({
    error: 'Internal Server Error',
    message: 'An unexpected error occurred',
    statusCode: 500
  });
}

module.exports = { errorHandler };
