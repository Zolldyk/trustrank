/**
 * Environment Configuration Module
 * Centralizes environment variable access per coding standards
 */

require('dotenv').config();

module.exports = {
  PORT: process.env.PORT || 3000,
  DKG_SPARQL_ENDPOINT: process.env.DKG_SPARQL_ENDPOINT || 'http://localhost:8900/sparql',
  NODE_ENV: process.env.NODE_ENV || 'development'
};
