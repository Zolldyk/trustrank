/**
 * TrustRank API Server
 * Express.js server for reputation query endpoints
 */

const express = require('express');
const cors = require('cors');
const path = require('path');
const swaggerUi = require('swagger-ui-express');
const YAML = require('yamljs');
const config = require('./config/env');
const logger = require('./config/logger');
const requestLogger = require('./middleware/requestLogger');
const { errorHandler } = require('./middleware/errorHandler');
const reputationRoutes = require('./routes/reputation');

const app = express();

// Load OpenAPI specification
const apiSpec = YAML.load(path.join(__dirname, 'public/api-spec.yaml'));

// Middleware
app.use(cors()); // Allow all origins for demo per AC3
app.use(express.json());
app.use(express.static(path.join(__dirname, 'public'))); // Serve static files from public directory
app.use('/api-docs', swaggerUi.serve, swaggerUi.setup(apiSpec)); // Swagger UI for interactive API documentation
app.use(requestLogger);

// Health check endpoint
app.get('/health', async (req, res) => {
  try {
    res.status(200).json({
      status: 'ok',
      service: 'TrustRank API',
      timestamp: new Date().toISOString()
    });
  } catch (error) {
    res.status(500).json({
      status: 'error',
      message: error.message
    });
  }
});

// Root endpoint
app.get('/', async (req, res) => {
  try {
    res.status(200).json({
      message: 'TrustRank API Server',
      version: '1.0.0',
      endpoints: {
        health: '/health',
        reputation: '/reputation/:platform/:account_id',
        verify: '/verify/:platform/:account_id?threshold=0.5',
        topAccounts: '/top-accounts?platform=twitter&limit=10'
      }
    });
  } catch (error) {
    res.status(500).json({
      status: 'error',
      message: error.message
    });
  }
});

// Register reputation routes
app.use('/', reputationRoutes);

// 404 handler for unmatched routes
app.use((req, res) => {
  res.status(404).json({
    error: 'Not Found',
    message: `Cannot ${req.method} ${req.path}`,
    statusCode: 404
  });
});

// Centralized error handler (must be last middleware)
app.use(errorHandler);

// Export app for testing (don't start server if imported)
if (require.main === module) {
  app.listen(config.PORT, () => {
    logger.info('TrustRank API Server started', {
      port: config.PORT,
      environment: config.NODE_ENV,
      dkgEndpoint: config.DKG_SPARQL_ENDPOINT
    });
  });
}

module.exports = app;
