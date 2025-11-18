/**
 * Input Validation Utilities
 * Prevents SPARQL injection and validates input formats per coding standards
 */

const VALID_PLATFORMS = ['twitter', 'reddit', 'tiktok', 'youtube'];
const ACCOUNT_ID_PATTERN = /^[@\w\-\.]+$/;

/**
 * Validate platform name
 * @param {string} platform - Platform name to validate
 * @returns {boolean} True if valid
 */
function isValidPlatform(platform) {
  return VALID_PLATFORMS.includes(platform);
}

/**
 * Validate account ID format (prevents SPARQL injection)
 * @param {string} accountId - Account ID to validate
 * @returns {boolean} True if valid
 */
function isValidAccountId(accountId) {
  return ACCOUNT_ID_PATTERN.test(accountId);
}

/**
 * Validate threshold value
 * @param {any} threshold - Threshold value to validate
 * @returns {boolean} True if valid
 */
function isValidThreshold(threshold) {
  const num = parseFloat(threshold);
  return !isNaN(num) && num >= 0.0 && num <= 1.0;
}

/**
 * Validate limit value
 * @param {any} limit - Limit value to validate
 * @returns {boolean} True if valid
 */
function isValidLimit(limit) {
  const num = parseInt(limit, 10);
  return !isNaN(num) && num > 0 && num <= 100;
}

module.exports = {
  isValidPlatform,
  isValidAccountId,
  isValidThreshold,
  isValidLimit,
  VALID_PLATFORMS
};
