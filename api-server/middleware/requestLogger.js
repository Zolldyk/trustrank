/**
 * Request Logging Middleware
 * Logs incoming requests with ISO 8601 timestamp per coding standards
 * Uses Winston with JSON format per tech stack requirements
 */

const logger = require('../config/logger');

function requestLogger(req, res, next) {
  logger.info('Incoming request', {
    method: req.method,
    path: req.path,
    query: req.query,
    ip: req.ip
  });
  next();
}

module.exports = requestLogger;
