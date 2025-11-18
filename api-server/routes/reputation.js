/**
 * Reputation Routes
 * Endpoints for querying DKG reputation data
 */

const express = require('express');
const router = express.Router();
const dkgClient = require('../services/dkg-client');
const { validatePaymentToken } = require('../middleware/x402');
const {
  validatePlatform,
  validateAccountId,
  validateThreshold,
  validateLimit
} = require('../middleware/validation');

/**
 * GET /reputation/:platform/:account_id
 * Returns reputation data for a specific account
 */
router.get('/reputation/:platform/:account_id',
  validatePaymentToken,
  validatePlatform,
  validateAccountId,
  async (req, res, next) => {
    try {
      const { platform, account_id } = req.params;

      // Query DKG
      const reputationData = await dkgClient.getReputationByAccount(platform, account_id);

      // Check if account was found
      if (reputationData === null) {
        return res.status(404).json({
          error: 'Not Found',
          message: `Account ${platform}:${account_id} not found in reputation database`,
          statusCode: 404
        });
      }

      res.status(200).json(reputationData);
    } catch (error) {
      // Let centralized error handler deal with it
      next(error);
    }
  }
);

/**
 * GET /verify/:platform/:account_id?threshold=0.5
 * Verifies if an account meets a reputation threshold
 */
router.get('/verify/:platform/:account_id',
  validatePaymentToken,
  validatePlatform,
  validateAccountId,
  validateThreshold,
  async (req, res, next) => {
    try {
      const { platform, account_id } = req.params;
      const threshold = req.query.threshold || '0.5';
      const thresholdNum = parseFloat(threshold);

      // Query DKG
      const reputationData = await dkgClient.getReputationByAccount(platform, account_id);

      // Check if account was found
      if (reputationData === null) {
        return res.status(404).json({
          error: 'Not Found',
          message: `Account ${platform}:${account_id} not found in reputation database`,
          statusCode: 404
        });
      }

      // Calculate trustworthy status
      const trustworthy = reputationData.score >= thresholdNum;

      res.status(200).json({
        account_id: reputationData.account_id,
        trustworthy,
        score: reputationData.score,
        threshold: thresholdNum
      });
    } catch (error) {
      // Let centralized error handler deal with it
      next(error);
    }
  }
);

/**
 * GET /top-accounts?platform=twitter&limit=10
 * Returns top accounts by reputation score for a platform
 */
router.get('/top-accounts',
  validatePaymentToken,
  validateLimit,
  async (req, res, next) => {
    try {
      const { platform, limit = '10' } = req.query;

      // Validate platform (required) - platform is in query params for this endpoint
      if (!platform) {
        return res.status(400).json({
          error: 'Bad Request',
          message: 'Platform query parameter is required',
          statusCode: 400
        });
      }

      // Import validation helper for platform check
      const { VALID_PLATFORMS } = require('../utils/validators');
      if (!VALID_PLATFORMS.includes(platform)) {
        return res.status(400).json({
          error: 'Bad Request',
          message: `Invalid platform '${platform}'. Must be one of: ${VALID_PLATFORMS.join(', ')}`,
          statusCode: 400
        });
      }

      const limitNum = parseInt(limit, 10);

      // Query DKG
      const topAccounts = await dkgClient.getTopAccountsByPlatform(platform, limitNum);

      res.status(200).json(topAccounts);
    } catch (error) {
      // Let centralized error handler deal with it
      next(error);
    }
  }
);

module.exports = router;
