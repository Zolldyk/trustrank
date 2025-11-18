/**
 * DKG Client Service
 * Encapsulates SPARQL query logic for DKG reputation data
 * Implements repository pattern per backend architecture
 */

const axios = require('axios');
const config = require('../config/env');
const logger = require('../config/logger');

class DKGClient {
  constructor() {
    this.endpoint = config.DKG_SPARQL_ENDPOINT;
    this.axiosInstance = axios.create({
      timeout: 5000, // 5s timeout for SPARQL queries
      headers: {
        'Content-Type': 'application/json'
      }
    });
  }

  /**
   * Get reputation data for a specific account
   * @param {string} platform - Platform name (twitter, reddit, tiktok, youtube)
   * @param {string} accountId - Account identifier (e.g., @username)
   * @returns {Promise<Object|null>} Reputation data or null if not found
   * @throws {Error} If DKG is unavailable or other errors occur
   */
  async getReputationByAccount(platform, accountId) {
    // Defensive validation: Even though routes validate, service layer should be defensive
    // Prevents SPARQL injection if called from other contexts
    const platformPattern = /^(twitter|reddit|tiktok|youtube)$/;
    const accountIdPattern = /^[@\w\-\.]+$/;

    if (!platformPattern.test(platform)) {
      throw new Error('INVALID_PLATFORM');
    }

    if (!accountIdPattern.test(accountId)) {
      throw new Error('INVALID_ACCOUNT_ID');
    }

    const compositeId = `${platform}:${accountId}`;

    const query = `
      PREFIX schema: <https://schema.org/>
      SELECT ?score ?confidence ?sybil ?algorithm ?timestamp
      WHERE {
        ?asset schema:reputation_data ?repData .
        ?repData schema:account_id "${compositeId}" .
        ?repData schema:score ?score .
        ?repData schema:confidence ?confidence .
        ?repData schema:sybil_suspected ?sybil .
        ?repData schema:algorithm_version ?algorithm .
        ?repData schema:calculated_at ?timestamp .
      }
    `;

    try {
      const response = await this.axiosInstance.post(this.endpoint, { query });
      const bindings = response.data.results.bindings;

      if (bindings.length === 0) {
        return null; // Account not found - return null, not error
      }

      const result = bindings[0];
      return {
        account_id: compositeId,
        platform,
        score: parseFloat(result.score.value),
        confidence: result.confidence.value,
        sybil_suspected: result.sybil.value === 'true',
        algorithm_version: result.algorithm.value,
        calculated_at: result.timestamp.value
      };
    } catch (error) {
      // Connection errors (network issues)
      if (error.code === 'ECONNREFUSED' || error.code === 'ETIMEDOUT' || error.code === 'ENOTFOUND') {
        logger.error('DKG connection error', {
          code: error.code,
          message: error.message,
          endpoint: this.endpoint
        });
        throw new Error('DKG_UNAVAILABLE');
      }

      // HTTP errors from DKG (4xx/5xx responses)
      if (error.response) {
        logger.error('DKG API error', {
          status: error.response.status,
          data: error.response.data,
          endpoint: this.endpoint
        });
        throw new Error('DKG_UNAVAILABLE');
      }

      // Unknown errors - log and rethrow
      logger.error('Unexpected DKG error', {
        error: error.message,
        stack: error.stack
      });
      throw error;
    }
  }

  /**
   * Get top accounts by platform sorted by reputation score
   * @param {string} platform - Platform name
   * @param {number} limit - Maximum number of results (default 10, max 100)
   * @returns {Promise<Array>} Array of {account_id, score} objects
   * @throws {Error} If DKG is unavailable or other errors occur
   */
  async getTopAccountsByPlatform(platform, limit = 10) {
    // Defensive validation: Prevent SPARQL injection
    const platformPattern = /^(twitter|reddit|tiktok|youtube)$/;

    if (!platformPattern.test(platform)) {
      throw new Error('INVALID_PLATFORM');
    }

    // Validate limit is a safe positive integer
    const limitNum = parseInt(limit, 10);
    if (isNaN(limitNum) || limitNum < 1 || limitNum > 100) {
      throw new Error('INVALID_LIMIT');
    }

    const query = `
      PREFIX schema: <https://schema.org/>
      SELECT ?account_id ?score
      WHERE {
        ?asset schema:reputation_data ?repData .
        ?repData schema:account_id ?account_id .
        ?repData schema:score ?score .
        FILTER(STRSTARTS(?account_id, "${platform}:"))
      }
      ORDER BY DESC(?score)
      LIMIT ${limitNum}
    `;

    try {
      const response = await this.axiosInstance.post(this.endpoint, { query });
      const bindings = response.data.results.bindings;

      return bindings.map(result => ({
        account_id: result.account_id.value,
        score: parseFloat(result.score.value)
      }));
    } catch (error) {
      // Connection errors (network issues)
      if (error.code === 'ECONNREFUSED' || error.code === 'ETIMEDOUT' || error.code === 'ENOTFOUND') {
        logger.error('DKG connection error', {
          code: error.code,
          message: error.message,
          endpoint: this.endpoint
        });
        throw new Error('DKG_UNAVAILABLE');
      }

      // HTTP errors from DKG (4xx/5xx responses)
      if (error.response) {
        logger.error('DKG API error', {
          status: error.response.status,
          data: error.response.data,
          endpoint: this.endpoint
        });
        throw new Error('DKG_UNAVAILABLE');
      }

      // Unknown errors - log and rethrow
      logger.error('Unexpected DKG error', {
        error: error.message,
        stack: error.stack
      });
      throw error;
    }
  }
}

// Export singleton instance
module.exports = new DKGClient();
